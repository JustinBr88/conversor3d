"""Reconstrucción 3D: contratos y adaptador de TripoSR (design §3.2, §6.3 y §6.6).

Este módulo **no importa torch ni ``tsr`` a nivel de módulo** (RNF-05): lo que necesita
de torch lo importa adentro de cada función, y solo cuando hace falta. Así el núcleo y
las pruebas lo usan sin cargar el motor.

Contiene:

- ``Reconstructor``: el contrato del motor, que el pipeline usa sin saber si es TripoSR o
  un doble de prueba (RF-03, RNF-05).
- ``ROTACION_TRIPOSR``: el único lugar de la convención de ejes (§6.3).
- ``elegir_dispositivo``: CUDA si hay, si no CPU con aviso (RF-10).
- ``es_error_memoria``: qué excepciones son "se acabó la memoria" (RNF-03).
- ``cargar_triposr`` y ``ReconstructorTripoSR``: el adaptador real (tarea 3.5), que carga
  los pesos locales una vez por proceso (RF-03, RNF-01).
"""

from __future__ import annotations

import functools
import hashlib
import pickle
import re
import sys
import zipfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final, Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt

from conversor3d.errores import ErrorModelo, aviso_cpu
from conversor3d.isosuperficie import indices_a_coordenadas, marching_cubes_skimage
from conversor3d.modelos import ARCHIVOS_OBLIGATORIOS, RAIZ_PROYECTO
from conversor3d.tipos import (
    LADO_PREPARADA,
    Aviso,
    Dispositivo,
    Escena,
    ExtractorIsosuperficie,
    Malla,
)

# --- Contrato del motor (design §3.2) ---------------------------------------------


@runtime_checkable
class Reconstructor(Protocol):
    """Motor de reconstrucción: de la imagen preparada a la malla y al color del objeto.

    El flujo (design §3.2): ``codificar`` → ``extraer_malla`` → ``consultar_color`` (tras
    simplificar, para hornear) → ``liberar``, también cuando algo falla. ``Escena`` es
    opaca: los triplanos en el dispositivo. Todo se expresa en el marco nativo del motor;
    ``rotacion_a_gltf`` lo lleva al de glTF. El adaptador real la fija con
    ``ROTACION_TRIPOSR`` y el doble de prueba con la identidad.

    ``runtime_checkable``: ``isinstance`` solo comprueba que estén los seis miembros, no
    sus firmas.
    """

    dispositivo: Dispositivo
    rotacion_a_gltf: npt.NDArray[np.float64]  # (3, 3), det = +1

    def codificar(self, imagen: npt.NDArray[np.uint8]) -> Escena:
        """Imagen preparada ``(512, 512, 3)`` ``uint8`` → triplanos en el dispositivo."""
        ...

    def extraer_malla(self, escena: Escena, resolucion: int) -> Malla:
        """Marching cubes a ``resolucion`` celdas por eje (64–512), en el marco del motor.

        Una malla sin caras no es un error del motor: el pipeline la convierte en
        "la reconstrucción no produjo geometría".
        """
        ...

    def consultar_color(
        self, escena: Escena, puntos: npt.NDArray[np.floating]
    ) -> npt.NDArray[np.float32]:
        """Puntos ``(K, 3)`` en el marco del motor → colores ``(K, 3)`` en [0, 1]."""
        ...

    def liberar(self, escena: Escena) -> None:
        """Libera la memoria de ``escena``. El modelo cargado se conserva."""
        ...


# --- Convención de ejes (design §6.3) ---------------------------------------------

ROTACION_TRIPOSR: Final[npt.NDArray[np.float64]] = np.array(
    [
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
        [1.0, 0.0, 0.0],
    ]
)
"""Rotación del marco nativo de TripoSR al de glTF (``p' = R · p``, con ``p`` columna).

El marco nativo tiene Z arriba y la cámara de entrada sobre +X, con +Y a su derecha
(``get_spherical_cameras``, confirmado en la 3.2), así que ``(x, y, z) → (y, z, x)``: la
permutación cíclica, con det = +1. Era la hipótesis de design §6.3.

**Calibrada en la tarea 3.6 (2026-12-07)** con ``scripts/calibrar_ejes.py``, solo con el
criterio (b): de las 24 rotaciones propias, esta da el mejor IoU entre la silueta de la
taza vista desde +Z y la máscara de la foto (0,8429; la segunda, ``(y, −z, −x)``, da
0,7825). El criterio (a), el eje largo de la botella sobre Y, queda pendiente hasta que
esté su foto. La fija ``tests/integracion/test_orientacion.py``; los puntajes están en
``docs/compatibilidad.md``.

Una foto tomada desde arriba deja la malla inclinada hacia la cámara (la taza, 23°): eso
viene de la cámara y ninguna rotación alineada a los ejes lo corrige.

Es el **único lugar** de la convención de ejes: el motor la expone como
``rotacion_a_gltf`` y ``postproceso.normalizacion`` la recibe como parámetro. Es de solo
lectura para que nadie la cambie por accidente.
"""
ROTACION_TRIPOSR.flags.writeable = False


# --- Dispositivo (RF-10) ------------------------------------------------------------


def elegir_dispositivo(
    cuda_disponible: Callable[[], bool] | None = None,
) -> tuple[Dispositivo, tuple[Aviso, ...]]:
    """GPU CUDA si está disponible; si no, CPU y el aviso de CPU (RF-10, design §6.6).

    Devuelve ``("cuda", ())`` o ``("cpu", (aviso_cpu(),))``. La elección es automática: no
    hay forma de forzar un dispositivo. ``cuda_disponible`` es la sonda de CUDA y se
    inyecta en las pruebas; sin ella se usa ``torch.cuda.is_available``, importado acá
    adentro para que importar el módulo no cargue torch. Pregunta una sola vez y no carga
    ningún modelo.
    """
    if cuda_disponible is None:
        import torch

        cuda_disponible = torch.cuda.is_available
    if cuda_disponible():
        return "cuda", ()
    return "cpu", (aviso_cpu(),)


# --- Memoria (RNF-03, design §6.6) --------------------------------------------------

_TEXTO_MEMORIA_CUDA: Final = "out of memory"
_TEXTOS_DE_MEMORIA: Final = (_TEXTO_MEMORIA_CUDA, "can't allocate memory", "not enough memory")
"""Fragmentos, en minúscula, de los ``RuntimeError`` de torch por falta de memoria:

- ``out of memory``: CUDA ("CUDA out of memory. Tried to allocate…").
- ``can't allocate memory``: CPU en Linux ("DefaultCPUAllocator: can't allocate memory…").
  Del design §6.6, sin verificar.
- ``not enough memory``: CPU en Windows ("DefaultCPUAllocator: not enough memory…").
  Verificado el 2026-12-06 con torch 2.15.0+cpu: ahí no sale ``torch.OutOfMemoryError``
  sino un ``RuntimeError`` con este texto, que el design §6.6 no listaba.
"""


def _es_oom_de_torch(exc: BaseException) -> bool:
    """``exc`` es una ``torch.cuda.OutOfMemoryError``, sin importar torch.

    Si el error vino de torch, torch ya está cargado: se busca la clase en ``sys.modules``
    en vez de importarlo (cargarlo cuesta segundos y no hace falta si no está).
    """
    clase = getattr(getattr(sys.modules.get("torch"), "cuda", None), "OutOfMemoryError", None)
    return isinstance(clase, type) and isinstance(exc, clase)


def es_error_memoria(exc: BaseException) -> bool:
    """``exc`` es un error por falta de memoria de la GPU o de la RAM (design §6.6).

    Reconoce ``MemoryError`` (y sus subclases, como la de NumPy), ``torch.cuda.
    OutOfMemoryError`` y un ``RuntimeError`` cuyo mensaje diga que falta memoria
    (``_TEXTOS_DE_MEMORIA``). Cualquier otra excepción, aunque su mensaje lo diga, no
    cuenta: ``completar`` vuelve ``ErrorMemoria`` todo lo que esta función reconoce, y un
    falso positivo escondería un error de programación detrás de "memoria insuficiente".
    """
    if isinstance(exc, MemoryError) or _es_oom_de_torch(exc):
        return True
    if isinstance(exc, RuntimeError):
        mensaje = str(exc).lower()
        return any(texto in mensaje for texto in _TEXTOS_DE_MEMORIA)
    return False


def dispositivo_sin_memoria(exc: BaseException, dispositivo: Dispositivo) -> Dispositivo:
    """El dispositivo que se quedó sin memoria, para un ``exc`` de ``es_error_memoria``.

    Solo ``torch.cuda.OutOfMemoryError`` y el "out of memory" de CUDA son de la GPU:
    ahí devuelve ``dispositivo``, el de la sesión. Lo demás es de la RAM y devuelve
    ``"cpu"`` aunque la sesión use CUDA: ``MemoryError`` (de Python o de NumPy, por
    ejemplo al decimar o al exportar) y el ``DefaultCPUAllocator`` de torch ("can't
    allocate memory", "not enough memory").
    """
    if isinstance(exc, MemoryError):
        return "cpu"
    if _es_oom_de_torch(exc) or _TEXTO_MEMORIA_CUDA in str(exc).lower():
        return dispositivo
    return "cpu"


# --- Adaptador TripoSR (tarea 3.5, design §6.6) -------------------------------------

UMBRAL_DENSIDAD: Final = 25.0
"""Nivel de la isosuperficie: el objeto es donde ``density_act`` supera 25,0.

Es el ``threshold`` por defecto de ``TSR.extract_mesh`` (confirmado en la 3.2,
``vendor/triposr/ORIGEN.md``).
"""

CHUNK_TRIPOSR: Final = 8192
"""Puntos por lote del decodificador al consultar los triplanos
(``renderer.set_chunk_size``, design §6.6). Si un equipo se queda sin memoria al
reconstruir, este es el número que se baja."""

PUNTOS_POR_CONSULTA_COLOR: Final = 1 << 18
"""Puntos por llamada de ``consultar_color`` (262 144). Acota los tensores intermedios
cuando el horneado pide cientos de miles de colores de una vez."""

REGISTRO_SHA256_TRIPOSR: Final = RAIZ_PROYECTO / "models" / "triposr" / "SHA256SUMS"
"""``SHA256SUMS`` versionado en git (tarea 3.3): el ancla del respaldo de B12.

Se usa el del repo y no el que esté junto a los pesos, porque quien pueda cambiar
``model.ckpt`` también puede cambiar un registro que viva en su misma carpeta.
"""

_LINEA_SHA256: Final = re.compile(r"([0-9a-fA-F]{64}) [ *](.+)")
"""Línea de ``sha256sum``: el hash, un espacio y ``" "`` (texto) o ``"*"`` (binario)."""


def cargar_triposr(
    dir_modelos: Path,
    dispositivo: Dispositivo,
    extractor: ExtractorIsosuperficie = marching_cubes_skimage,
) -> Reconstructor:
    """Carga TripoSR desde ``<dir_modelos>/triposr/``, una vez por proceso (A11, RF-03).

    Antes de importar torch comprueba que estén los tres archivos de TripoSR
    (``ARCHIVOS_OBLIGATORIOS``); si falta uno, lanza ``ErrorModelo`` con su ruta. Nunca
    descarga nada (RNF-01): ``tsr`` está parcheado para leer la configuración de DINO de
    ``dino-vitb16/`` (P2).

    El modelo queda en caché (``lru_cache(maxsize=1)``, que se vacía con
    ``cargar_triposr.cache_clear()``) por carpeta **resuelta**, dispositivo y extractor:
    dos formas de escribir la misma carpeta comparten el modelo, y otra carpeta u otro
    dispositivo lo reemplazan. Los pasos de la carga están en ``_construir_tsr``.
    """
    base = Path(dir_modelos).resolve()
    for componente, relativa in ARCHIVOS_OBLIGATORIOS:
        ruta = base.joinpath(*relativa.parts)
        if componente == "triposr" and not ruta.is_file():
            raise ErrorModelo.faltante(ruta)
    return _cargar_triposr(base, dispositivo, extractor)


@functools.lru_cache(maxsize=1)
def _cargar_triposr(
    base: Path, dispositivo: Dispositivo, extractor: ExtractorIsosuperficie
) -> Reconstructor:
    return ReconstructorTripoSR(_construir_tsr(base, dispositivo), dispositivo, extractor)


cargar_triposr.cache_clear = _cargar_triposr.cache_clear  # type: ignore[attr-defined]


def _construir_tsr(base: Path, dispositivo: Dispositivo) -> Any:
    """Arma ``TSR`` con los pesos de ``<base>/triposr/`` (design §6.6).

    1. ``OmegaConf.load(config.yaml)``, con el tokenizador apuntando a la carpeta
       **absoluta** ``dino-vitb16/`` (una relativa se resolvería contra el directorio de
       trabajo; ver ``vendor/triposr/ORIGEN.md``, P2).
    2. ``TSR(cfg)``, los pesos con ``_leer_pesos`` y ``load_state_dict`` (estricto).
    3. ``renderer.set_chunk_size(CHUNK_TRIPOSR)`` y ``.to(dispositivo).eval()``.
    """
    from omegaconf import OmegaConf
    from tsr.system import TSR

    carpeta = base / "triposr"
    cfg = OmegaConf.load(carpeta / "config.yaml")
    OmegaConf.resolve(cfg)
    cfg.image_tokenizer.pretrained_model_name_or_path = str(carpeta / "dino-vitb16")
    modelo = TSR(cfg)
    estado = _leer_pesos(carpeta / "model.ckpt")
    modelo.load_state_dict(estado)
    del estado  # suelta el mapeo del archivo antes de mover el modelo al dispositivo
    modelo.renderer.set_chunk_size(CHUNK_TRIPOSR)
    return modelo.to(dispositivo).eval()


def _leer_pesos(
    ruta: Path,
    registro: Path = REGISTRO_SHA256_TRIPOSR,
    cargar: Callable[..., Mapping[str, Any]] | None = None,
) -> Mapping[str, Any]:
    """``state_dict`` de ``ruta`` con ``torch.load(weights_only=True)`` y el respaldo de B12.

    Si ``weights_only=True`` falla (``pickle.UnpicklingError``: el archivo trae algo más
    que tensores), se calcula el SHA-256 de ``ruta`` y se compara con el de ``registro``.
    Solo si coincide se vuelve a leer con ``weights_only=False``, que puede ejecutar
    código del pickle; si no coincide o el registro no lo tiene, ``ErrorModelo``. Otras
    excepciones (archivo dañado, sin permiso) se propagan sin el respaldo.

    ``mmap=True`` mapea el archivo en lugar de copiarlo a la RAM: así no conviven dos
    copias de 1,7 GB (los parámetros del modelo y el ``state_dict``). Solo se pide con el
    formato zip de ``torch.save``, que es el de ``model.ckpt`` (verificado el 2026-12-07):
    con el formato antiguo, torch lanza ``RuntimeError`` y el archivo no cargaría.

    ``cargar`` es ``torch.load``; las pruebas inyectan un doble.
    """
    if cargar is None:
        import torch

        cargar = torch.load
    mmap = zipfile.is_zipfile(ruta)
    try:
        return cargar(ruta, map_location="cpu", weights_only=True, mmap=mmap)
    except pickle.UnpicklingError:
        pass
    if _sha256_archivo(ruta) != _sha256_registrado(registro, ruta.name):
        raise ErrorModelo.sha256_distinto(ruta)
    return cargar(ruta, map_location="cpu", weights_only=False, mmap=mmap)


def _sha256_archivo(ruta: Path) -> str:
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").hexdigest()


def _sha256_registrado(registro: Path, nombre: str) -> str | None:
    """SHA-256 (en minúsculas) de ``nombre`` en ``registro``; None si no está o no se lee.

    Formato de ``sha256sum``, como el que escribe ``scripts/obtener_modelos.py``. Una
    línea que no lo cumple se ignora: aquí solo importa encontrar la de ``nombre``.
    """
    try:
        texto = registro.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    for linea in texto.splitlines():
        coincidencia = _LINEA_SHA256.fullmatch(linea.strip())
        if coincidencia is not None and coincidencia[2] == nombre:
            return coincidencia[1].lower()
    return None


class _Triplanos:
    """La ``Escena`` de TripoSR: los triplanos ``(3, C, H, W)`` de una imagen, en el
    dispositivo. ``liberar`` suelta el tensor y deja ``None``."""

    __slots__ = ("tensor",)

    def __init__(self, tensor: Any) -> None:
        self.tensor = tensor


def _triplanos(escena: Escena) -> Any:
    if not isinstance(escena, _Triplanos):
        raise TypeError(f"la escena no es de TripoSR: {type(escena).__name__}")
    if escena.tensor is None:
        raise ValueError("la escena ya se liberó")
    return escena.tensor


class ReconstructorTripoSR:
    """``Reconstructor`` sobre un ``TSR`` ya cargado (design §3.2 y §6.6).

    Lo crea ``cargar_triposr``; las pruebas sin pesos lo arman con un modelo falso que
    imita ``renderer.query_triplane``. Todo corre bajo ``torch.no_grad()`` y en el marco
    nativo de TripoSR: Z arriba y la cámara de entrada sobre +X, como confirmó la
    calibración de la tarea 3.6. ``rotacion_a_gltf`` es ``ROTACION_TRIPOSR``.
    """

    def __init__(
        self,
        modelo: Any,
        dispositivo: Dispositivo,
        extractor: ExtractorIsosuperficie = marching_cubes_skimage,
    ) -> None:
        self.dispositivo: Dispositivo = dispositivo
        self.rotacion_a_gltf: npt.NDArray[np.float64] = ROTACION_TRIPOSR
        self._modelo = modelo
        self._extractor = extractor

    @property
    def radio(self) -> float:
        """Semilado del cubo que reconstruye TripoSR (``renderer.cfg.radius``, 0,87)."""
        return float(self._modelo.renderer.cfg.radius)

    def codificar(self, imagen: npt.NDArray[np.uint8]) -> Escena:
        """Imagen preparada ``(512, 512, 3)`` ``uint8`` → triplanos en el dispositivo.

        La imagen ya viene recortada, centrada al 85 % y sobre gris 128
        (``segmentacion.preparar_imagen``), como la espera TripoSR.
        """
        import torch

        imagen = np.asarray(imagen)
        if imagen.shape != (LADO_PREPARADA, LADO_PREPARADA, 3) or imagen.dtype != np.uint8:
            raise ValueError(
                f"codificar espera una imagen ({LADO_PREPARADA}, {LADO_PREPARADA}, 3) uint8, "
                f"no {imagen.shape} {imagen.dtype}"
            )
        with torch.no_grad():
            codigos = self._modelo([imagen], device=self.dispositivo)
        return Escena(_Triplanos(codigos[0]))

    def extraer_malla(self, escena: Escena, resolucion: int) -> Malla:
        """Marching cubes sobre una grilla propia de ``resolucion``³ puntos (design §6.6).

        La grilla es ``linspace(−radio, radio, resolucion)`` en los tres ejes, con el eje 0
        del volumen sobre X: así los vértices del extractor salen en (x, y, z) y no hace
        falta el reordenamiento de ``MarchingCubeHelper``. La densidad se consulta de a un
        corte en X por vez, que acota la memoria a ``resolucion``² puntos por llamada.
        """
        import torch

        triplanos = _triplanos(escena)
        if resolucion < 2:
            raise ValueError(f"resolucion tiene que ser ≥ 2: {resolucion}")
        radio = self.radio
        renderer, decoder = self._modelo.renderer, self._modelo.decoder
        eje = torch.linspace(-radio, radio, resolucion, device=triplanos.device)
        yz = torch.stack(torch.meshgrid(eje, eje, indexing="ij"), dim=-1)  # (R, R, 2)
        volumen = np.empty((resolucion, resolucion, resolucion), np.float32)
        with torch.no_grad():
            for i in range(resolucion):
                corte = torch.cat((eje[i].expand(resolucion, resolucion, 1), yz), dim=-1)
                densidad = renderer.query_triplane(decoder, corte, triplanos)["density_act"]
                volumen[i] = densidad[..., 0].float().cpu().numpy()
        vertices, caras = self._extractor(volumen, UMBRAL_DENSIDAD)
        return Malla(
            indices_a_coordenadas(vertices, -radio, radio, resolucion),
            np.asarray(caras, np.int64),
        )

    def consultar_color(
        self, escena: Escena, puntos: npt.NDArray[np.floating]
    ) -> npt.NDArray[np.float32]:
        """Puntos ``(K, 3)`` en el marco de TripoSR → colores ``(K, 3)`` ``float32`` en [0, 1].

        El color es el ``sigmoid`` del decodificador, el mismo que usa TripoSR para los
        colores por vértice. Consulta de a ``PUNTOS_POR_CONSULTA_COLOR`` puntos.
        """
        import torch

        triplanos = _triplanos(escena)
        puntos = np.asarray(puntos)
        if puntos.ndim != 2 or puntos.shape[1] != 3:
            raise ValueError(f"consultar_color espera puntos (K, 3), no {puntos.shape}")
        renderer, decoder = self._modelo.renderer, self._modelo.decoder
        colores = np.empty((len(puntos), 3), np.float32)
        with torch.no_grad():
            for inicio in range(0, len(puntos), PUNTOS_POR_CONSULTA_COLOR):
                fin = inicio + PUNTOS_POR_CONSULTA_COLOR
                lote = torch.as_tensor(
                    puntos[inicio:fin], dtype=torch.float32, device=triplanos.device
                )
                color = renderer.query_triplane(decoder, lote, triplanos)["color"]
                colores[inicio:fin] = color.float().cpu().numpy()
        return colores

    def liberar(self, escena: Escena) -> None:
        """Suelta los triplanos de ``escena``; el modelo cargado se conserva (A12).

        Es idempotente. En CUDA también devuelve al driver la memoria que el asignador de
        torch tenía reservada. Después de liberarla, usar la escena da ``ValueError``.
        """
        if not isinstance(escena, _Triplanos):
            raise TypeError(f"la escena no es de TripoSR: {type(escena).__name__}")
        escena.tensor = None
        if self.dispositivo == "cuda":
            import torch

            torch.cuda.empty_cache()
