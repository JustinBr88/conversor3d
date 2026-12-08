"""Base de pruebas compartida (design §7).

Solo tocan este archivo las tareas 2.1, 2.2 y 6.1 (tasks.md, "Archivos compartidos");
las demás fixtures viven en su archivo de prueba.

Esta base (tarea 2.1) trae mallas sintéticas (icoesfera y caja), imágenes
sintéticas, el doble ``QuitadorFondoFalso`` y la fixture *autouse* ``sin_red``.
Las fixtures de mallas, imágenes y dobles son fábricas: devuelven una función (o la
clase del doble) que la prueba llama con los argumentos que necesita.

La tarea 2.2 suma la fixture *autouse* ``sin_pesos``: ninguna prueba puede cargar
pesos reales, salvo las marcadas con ``@pytest.mark.integracion``.

La tarea 6.1 suma los dobles del pipeline: ``ReconstructorFalso`` (fixture
``reconstructor_falso``) y ``DepsFalsas`` (fixture ``deps_falsas``), que usan también
las pruebas de la CLI, la web y el servidor MCP.
"""

from __future__ import annotations

import functools
import ipaddress
import socket
import sys
import threading
import time
from collections.abc import Callable, Iterator
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import FunctionType, ModuleType
from typing import Final, Literal

import numpy as np
import numpy.typing as npt
import pytest
from PIL import Image

from conversor3d.modelos import ARCHIVOS_OBLIGATORIOS, VARIABLE_MODELOS
from conversor3d.pipeline import Dependencias
from conversor3d.reconstruccion import elegir_dispositivo
from conversor3d.tipos import (
    ArchivoModelo,
    Aviso,
    Dispositivo,
    Escena,
    EstadoModelos,
    Malla,
    QuitadorFondo,
)

# --- Mallas sintéticas ------------------------------------------------------------

_PHI = (1 + 5**0.5) / 2
_ICOSAEDRO_VERTICES = np.array(
    [
        (-1, _PHI, 0), (1, _PHI, 0), (-1, -_PHI, 0), (1, -_PHI, 0),
        (0, -1, _PHI), (0, 1, _PHI), (0, -1, -_PHI), (0, 1, -_PHI),
        (_PHI, 0, -1), (_PHI, 0, 1), (-_PHI, 0, -1), (-_PHI, 0, 1),
    ],
    dtype=np.float64,
)  # fmt: skip
_ICOSAEDRO_CARAS = np.array(
    [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ],
    dtype=np.int64,
)  # fmt: skip
# Esquinas de la caja unidad centrada: índice = 4·ix + 2·iy + iz.
_CAJA_VERTICES = np.array(
    [(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)],
    dtype=np.float64,
)
_CAJA_CUADRILATEROS = np.array(
    [(0, 1, 3, 2), (4, 5, 7, 6), (0, 4, 5, 1), (2, 6, 7, 3), (0, 2, 6, 4), (1, 5, 7, 3)],
    dtype=np.int64,
)  # x−, x+, y−, y+, z−, z+; cada uno en orden cíclico


def _orientar_hacia_afuera(vertices: np.ndarray, caras: np.ndarray) -> np.ndarray:
    """Invierte las caras cuya normal apunta hacia el centro. Vale solo para mallas convexas."""
    v0, v1, v2 = (vertices[caras[:, i]] for i in range(3))
    normales = np.cross(v1 - v0, v2 - v0)
    hacia_adentro = np.einsum("ij,ij->i", normales, (v0 + v1 + v2) / 3 - vertices.mean(0)) < 0
    caras = caras.copy()
    caras[hacia_adentro] = caras[hacia_adentro][:, ::-1]
    return caras


def _subdividir(vertices: np.ndarray, caras: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Parte cada triángulo en 4 por los puntos medios de sus aristas, llevados a la esfera.

    Las cuatro caras nuevas conservan el sentido de giro de la original.
    """
    aristas = np.concatenate([caras[:, [0, 1]], caras[:, [1, 2]], caras[:, [2, 0]]])
    unicas, inversa = np.unique(np.sort(aristas, axis=1), axis=0, return_inverse=True)
    medios = (vertices[unicas[:, 0]] + vertices[unicas[:, 1]]) / 2
    medios /= np.linalg.norm(medios, axis=1, keepdims=True)
    m01, m12, m20 = inversa.reshape(3, -1) + len(vertices)
    a, b, c = caras.T
    nuevas = np.concatenate(
        [
            np.stack([a, m01, m20], axis=1),
            np.stack([m01, b, m12], axis=1),
            np.stack([m20, m12, c], axis=1),
            np.stack([m01, m12, m20], axis=1),
        ]
    )
    return np.concatenate([vertices, medios]), nuevas


@functools.cache
def _icosfera_unidad(k: int) -> tuple[np.ndarray, np.ndarray]:
    vertices = _ICOSAEDRO_VERTICES / np.linalg.norm(_ICOSAEDRO_VERTICES, axis=1, keepdims=True)
    caras = _orientar_hacia_afuera(vertices, _ICOSAEDRO_CARAS)
    for _ in range(k):
        vertices, caras = _subdividir(vertices, caras)
    vertices.flags.writeable = False  # la caché se comparte: nadie la modifica
    caras.flags.writeable = False
    return vertices, caras


def _icosfera(k: int, radio: float = 1.0) -> Malla:
    """Icoesfera centrada en el origen: 20·4ᵏ caras y 10·4ᵏ + 2 vértices.

    k = 3, 4 y 6 dan las mallas de las specs: 1 280, 5 120 y 81 920 caras. Caras en
    sentido antihorario vistas desde afuera. Cada llamada devuelve arrays propios.
    """
    if k < 0:
        raise ValueError(f"k debe ser ≥ 0: {k}")
    vertices, caras = _icosfera_unidad(k)
    return Malla(vertices * radio, caras.copy())


def _caja(
    tamano: tuple[float, float, float] = (2.0, 4.0, 1.0),
    centro: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Malla:
    """Caja alineada con los ejes de lados ``tamano`` (x, y, z): 8 vértices y 12 caras.

    Por defecto, la caja de 2 × 4 × 1 de la spec postproceso-utilizable; ``centro``
    la desplaza del origen. Caras en sentido antihorario vistas desde afuera.
    """
    vertices = _CAJA_VERTICES * np.asarray(tamano, np.float64) + np.asarray(centro, np.float64)
    a, b, c, d = _CAJA_CUADRILATEROS.T
    caras = np.concatenate([np.stack([a, b, c], axis=1), np.stack([a, c, d], axis=1)])
    return Malla(vertices, _orientar_hacia_afuera(vertices, caras))


@pytest.fixture
def icosfera() -> Callable[..., Malla]:
    """Fábrica ``icosfera(k, radio=1.0) -> Malla`` (design §7)."""
    return _icosfera


@pytest.fixture
def caja() -> Callable[..., Malla]:
    """Fábrica ``caja(tamano=(2, 4, 1), centro=(0, 0, 0)) -> Malla``."""
    return _caja


# --- Imágenes sintéticas ----------------------------------------------------------

AlfaSintetico = Literal["circulo", "opaco", "transparente"]


def _mascara_circulo(
    alto: int,
    ancho: int,
    radio: float = 0.3,
    centro: tuple[float, float] = (0.5, 0.5),
) -> np.ndarray:
    """Máscara booleana (alto, ancho) de un círculo.

    ``radio`` es relativo al lado menor y ``centro`` es (x, y) relativo al ancho y al
    alto. Un píxel es parte del círculo si su centro cae dentro.
    """
    filas, columnas = np.ogrid[:alto, :ancho]
    dx = columnas + 0.5 - centro[0] * ancho
    dy = filas + 0.5 - centro[1] * alto
    return dx**2 + dy**2 <= (radio * min(alto, ancho)) ** 2


def _imagen_sintetica(
    ancho: int = 800,
    alto: int = 600,
    *,
    alfa: AlfaSintetico | None = None,
    radio: float = 0.3,
    centro: tuple[float, float] = (0.5, 0.5),
    color_objeto: tuple[int, int, int] = (200, 60, 40),
    color_fondo: tuple[int, int, int] = (60, 140, 200),
) -> np.ndarray:
    """Foto sintética: un círculo de ``color_objeto`` sobre ``color_fondo``.

    Sin ``alfa`` devuelve (alto, ancho, 3) uint8. Con alfa devuelve (alto, ancho, 4)
    uint8: ``"circulo"`` (el círculo opaco sobre fondo transparente), ``"opaco"``
    (α = 255 en todos los píxeles) o ``"transparente"`` (α = 0 en todos).
    """
    circulo = _mascara_circulo(alto, ancho, radio, centro)
    rgb = np.empty((alto, ancho, 3), np.uint8)
    rgb[...] = color_fondo
    rgb[circulo] = color_objeto
    if alfa is None:
        return rgb
    valores = {
        "circulo": np.where(circulo, 255, 0),
        "opaco": np.full((alto, ancho), 255),
        "transparente": np.zeros((alto, ancho)),
    }
    return np.dstack([rgb, valores[alfa].astype(np.uint8)])


@pytest.fixture
def mascara_circulo() -> Callable[..., np.ndarray]:
    """Fábrica ``mascara_circulo(alto, ancho, radio=0.3, centro=(0.5, 0.5))``."""
    return _mascara_circulo


@pytest.fixture
def imagen_sintetica() -> Callable[..., np.ndarray]:
    """Fábrica ``imagen_sintetica(ancho=800, alto=600, *, alfa=None, ...)``."""
    return _imagen_sintetica


@pytest.fixture
def archivo_imagen(tmp_path: Path) -> Callable[..., Path]:
    """Fábrica ``archivo_imagen(pixeles, nombre="foto.png", formato=None, **opciones)``.

    Guarda los píxeles con Pillow en ``tmp_path`` y devuelve la ruta. Sin ``formato``,
    Pillow lo deduce de la extensión; con ``formato`` se puede escribir un contenido
    que no corresponde a la extensión (p. ej. un JPEG llamado ``falso.png``).
    """

    def guardar(
        pixeles: np.ndarray, nombre: str = "foto.png", formato: str | None = None, **opciones
    ) -> Path:
        ruta = tmp_path / nombre
        Image.fromarray(pixeles).save(ruta, format=formato, **opciones)
        return ruta

    return guardar


# --- Dobles de prueba -------------------------------------------------------------


class QuitadorFondoFalso:
    """Doble de ``QuitadorFondo`` (design §2.2): devuelve un círculo y cuenta las llamadas.

    Con ``vacia=True`` devuelve una máscara vacía, para "No se encuentra objeto". El
    círculo es ``mascara_circulo`` con el mismo ``radio`` y ``centro``.
    """

    def __init__(
        self, radio: float = 0.3, centro: tuple[float, float] = (0.5, 0.5), vacia: bool = False
    ) -> None:
        self.radio = radio
        self.centro = centro
        self.vacia = vacia
        self.llamadas = 0

    def __call__(self, rgb: np.ndarray) -> np.ndarray:
        assert rgb.ndim == 3 and rgb.shape[2] == 3 and rgb.dtype == np.uint8, (
            f"QuitadorFondo recibe rgb (H, W, 3) uint8, no {rgb.shape} {rgb.dtype}"
        )
        self.llamadas += 1
        alto, ancho = rgb.shape[:2]
        if self.vacia:
            return np.zeros((alto, ancho), np.uint8)
        circulo = _mascara_circulo(alto, ancho, self.radio, self.centro)
        return np.where(circulo, 255, 0).astype(np.uint8)


@pytest.fixture
def quitador_fondo_falso() -> type[QuitadorFondoFalso]:
    """La clase ``QuitadorFondoFalso``: ``quitador_fondo_falso(vacia=True)`` crea uno."""
    return QuitadorFondoFalso


MetodoReconstructor = Literal["codificar", "extraer_malla", "consultar_color", "liberar"]


class _EscenaFalsa:
    """La ``Escena`` del doble: un número de serie y si sigue viva."""

    def __init__(self, numero: int) -> None:
        self.numero = numero
        self.viva = True

    def __repr__(self) -> str:
        return f"_EscenaFalsa({self.numero}, viva={self.viva})"


class ReconstructorFalso:
    """Doble de ``Reconstructor`` (design §3.2 y §7): sin torch, sin pesos y determinista.

    - ``malla``: la que devuelve ``extraer_malla`` (una copia nueva cada vez), en el
      marco del motor. Por defecto, la icoesfera de 1 280 caras; una malla sin caras
      simula "Malla vacía".
    - Campo de color: la posición normalizada a [0, 1] dentro de la caja de ``malla``,
      en el marco del motor. Así una prueba puede comprobar que el horneado consultó
      con ``T⁻¹``.
    - ``rotacion``: ``rotacion_a_gltf``; por defecto la identidad, como dice design §3.2.
    - ``demora``: segundos que tarda ``codificar``, para las pruebas de concurrencia.
    - ``error``, ``falla_en`` y ``fallos``: el método ``falla_en`` lanza ``error`` en sus
      primeras ``fallos`` llamadas y después funciona. ``error_memoria_cuda()`` da el
      error de VRAM agotada.
    - ``registro``: ``(metodo, instante)`` de cada llamada, en orden (``codificar`` marca
      el inicio de una conversión y ``liberar`` el fin); ``metodos()`` da solo los
      nombres y ``vivas()`` cuántas escenas no se liberaron.

    Usar una escena liberada da ``ValueError``, como en el adaptador real.
    """

    def __init__(
        self,
        malla: Malla | None = None,
        *,
        dispositivo: Dispositivo = "cpu",
        rotacion: npt.ArrayLike | None = None,
        demora: float = 0.0,
        error: BaseException | None = None,
        falla_en: MetodoReconstructor = "extraer_malla",
        fallos: int = 1,
    ) -> None:
        self.dispositivo: Dispositivo = dispositivo
        self.rotacion_a_gltf = np.eye(3) if rotacion is None else np.array(rotacion, np.float64)
        self.malla = _icosfera(3) if malla is None else malla
        vertices = np.asarray(self.malla.vertices, np.float64).reshape(-1, 3)
        self._minimo = vertices.min(axis=0) if len(vertices) else np.zeros(3)
        extension = vertices.max(axis=0) - self._minimo if len(vertices) else np.ones(3)
        self._extension = np.where(extension > 0, extension, 1.0)
        self.demora = demora
        self.error = error
        self.falla_en = falla_en
        self.fallos_pendientes = fallos if error is not None else 0
        self.registro: list[tuple[MetodoReconstructor, float]] = []
        self._escenas: list[_EscenaFalsa] = []
        self._candado = threading.Lock()

    @staticmethod
    def error_memoria_cuda() -> RuntimeError:
        """El error de torch al agotarse la VRAM, sin importar torch.

        ``torch.cuda.OutOfMemoryError`` hereda de ``RuntimeError`` y su mensaje empieza
        con "CUDA out of memory": ``es_error_memoria`` lo reconoce por ese texto.
        """
        return RuntimeError(
            "CUDA out of memory. Tried to allocate 2.00 GiB "
            "(GPU 0; 4.00 GiB total capacity; 3.10 GiB already allocated)"
        )

    def metodos(self) -> list[MetodoReconstructor]:
        """Los métodos llamados, en orden."""
        return [metodo for metodo, _ in self.registro]

    def vivas(self) -> int:
        """Escenas que se crearon y todavía no se liberaron."""
        return sum(escena.viva for escena in self._escenas)

    def color(self, puntos: npt.ArrayLike) -> npt.NDArray[np.float32]:
        """El campo de color del doble: posición normalizada a la caja de ``malla``."""
        normalizados = (np.asarray(puntos, np.float64) - self._minimo) / self._extension
        return np.clip(normalizados, 0, 1).astype(np.float32)

    def _anotar(self, metodo: MetodoReconstructor) -> None:
        with self._candado:
            self.registro.append((metodo, time.perf_counter()))
            fallar = self.fallos_pendientes > 0 and metodo == self.falla_en
            if fallar:
                self.fallos_pendientes -= 1
        if fallar:
            raise self.error  # type: ignore[misc]

    def _viva(self, escena: Escena) -> _EscenaFalsa:
        if not isinstance(escena, _EscenaFalsa):
            raise TypeError(f"la escena no es del doble: {type(escena).__name__}")
        if not escena.viva:
            raise ValueError("la escena ya se liberó")
        return escena

    def codificar(self, imagen: npt.NDArray[np.uint8]) -> Escena:
        assert imagen.shape == (512, 512, 3) and imagen.dtype == np.uint8, (
            f"codificar recibe la imagen preparada (512, 512, 3) uint8, no "
            f"{imagen.shape} {imagen.dtype}"
        )
        self._anotar("codificar")
        if self.demora:
            time.sleep(self.demora)
        with self._candado:
            escena = _EscenaFalsa(len(self._escenas))
            self._escenas.append(escena)
        return Escena(escena)

    def extraer_malla(self, escena: Escena, resolucion: int) -> Malla:
        self._viva(escena)
        self._anotar("extraer_malla")
        return Malla(
            np.array(self.malla.vertices, np.float64).reshape(-1, 3),
            np.array(self.malla.caras, np.int64).reshape(-1, 3),
        )

    def consultar_color(
        self, escena: Escena, puntos: npt.NDArray[np.floating]
    ) -> npt.NDArray[np.float32]:
        self._viva(escena)
        self._anotar("consultar_color")
        return self.color(puntos)

    def liberar(self, escena: Escena) -> None:
        if not isinstance(escena, _EscenaFalsa):
            raise TypeError(f"la escena no es del doble: {type(escena).__name__}")
        self._anotar("liberar")
        escena.viva = False


@pytest.fixture
def reconstructor_falso() -> type[ReconstructorFalso]:
    """La clase ``ReconstructorFalso``: ``reconstructor_falso(malla, dispositivo="cuda")``."""
    return ReconstructorFalso


class DepsFalsas:
    """``Dependencias`` de prueba (design §7) y lo que pasó con ellas.

    ``deps`` es lo que recibe el pipeline. Sus fábricas son perezosas y cacheadas, como
    las de ``dependencias_reales``: ``cargas`` cuenta las veces que se cargó el
    reconstructor (0 o 1) y ``cargas_quitador`` la quita de fondo; ``demora_carga``
    simula lo que tarda la primera carga del reconstructor.

    - ``dispositivo``: ``"cpu"`` (con el aviso de CPU) o ``"cuda"``; por defecto, el del
      reconstructor.
    - ``faltantes``: archivos de modelo ausentes, como en ``ARCHIVOS_OBLIGATORIOS``
      (p. ej. ``"triposr/model.ckpt"``). ``estado`` es el ``EstadoModelos`` que se
      informa; no toca el disco.
    """

    def __init__(
        self,
        reconstructor: ReconstructorFalso | None = None,
        *,
        dispositivo: Dispositivo | None = None,
        quitador: QuitadorFondo | None = None,
        faltantes: tuple[str, ...] = (),
        dir_modelos: Path = Path("models-falsos"),
        demora_carga: float = 0.0,
    ) -> None:
        if reconstructor is None:
            reconstructor = ReconstructorFalso(dispositivo=dispositivo or "cpu")
        if dispositivo is not None and dispositivo != reconstructor.dispositivo:
            raise ValueError(
                f"dispositivo {dispositivo!r} y reconstructor en {reconstructor.dispositivo!r}"
            )
        conocidos = {str(relativa) for _, relativa in ARCHIVOS_OBLIGATORIOS}
        if not set(faltantes) <= conocidos:
            raise ValueError(f"faltantes desconocidos: {sorted(set(faltantes) - conocidos)}")

        self.reconstructor = reconstructor
        self.quitador = QuitadorFondoFalso() if quitador is None else quitador
        self.dispositivo: Dispositivo = reconstructor.dispositivo
        base = Path(dir_modelos).absolute()
        archivos = (
            ArchivoModelo(
                componente, base.joinpath(*relativa.parts), str(relativa) not in faltantes
            )
            for componente, relativa in ARCHIVOS_OBLIGATORIOS
        )
        self.estado = EstadoModelos(base, tuple(archivos))
        self.demora_carga = demora_carga
        self.cargas = 0
        self.cargas_quitador = 0
        self.deps = Dependencias(
            estado_modelos=lambda: self.estado,
            dispositivo=self._dispositivo,
            quitador_fondo=self._quitador_fondo,
            reconstructor=self._reconstructor,
        )

    def _dispositivo(self) -> tuple[Dispositivo, tuple[Aviso, ...]]:
        return elegir_dispositivo(lambda: self.dispositivo == "cuda")

    def _quitador_fondo(self) -> QuitadorFondo:
        if self.cargas_quitador == 0:
            self.cargas_quitador = 1
        return self.quitador

    def _reconstructor(self) -> ReconstructorFalso:
        if self.cargas == 0:
            if self.demora_carga:
                time.sleep(self.demora_carga)
            self.cargas = 1
        return self.reconstructor


@pytest.fixture
def deps_falsas(tmp_path: Path) -> Callable[..., DepsFalsas]:
    """Fábrica ``deps_falsas(reconstructor=None, *, dispositivo=None, faltantes=(), ...)``.

    Devuelve un ``DepsFalsas``: su ``deps`` va al pipeline y sus contadores, a las
    aserciones. Los modelos "están" en ``tmp_path/models``, que no se crea.
    """
    return functools.partial(DepsFalsas, dir_modelos=tmp_path / "models")


# --- Sin red (autouse) ------------------------------------------------------------


class ConexionBloqueada(RuntimeError):
    """Una prueba intentó salir de la máquina (RNF-01, RNF-05).

    No hereda de ``OSError`` a propósito: las bibliotecas de red capturan ``OSError``
    y podrían reintentar o seguir en silencio; esta excepción las atraviesa y la
    prueba falla.
    """


def _host_local(host: object) -> bool:
    """True para la propia máquina: ``localhost``, 127.0.0.0/8, ::1 o un host vacío."""
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host is None or host == "":
        return True
    host = str(host).split("%", 1)[0]  # IPv6 con zona: "fe80::1%eth0"
    if host.lower() == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False  # otro nombre: resolverlo ya sería usar la red
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_loopback


def _destino_local(direccion: object) -> bool:
    if isinstance(direccion, (str, bytes)):  # socket AF_UNIX: una ruta local
        return True
    return isinstance(direccion, tuple) and len(direccion) >= 1 and _host_local(direccion[0])


def _bloquear(destino: object) -> ConexionBloqueada:
    return ConexionBloqueada(
        f"sin_red: la prueba intentó conectarse a {destino!r}; las pruebas no usan la red"
    )


@pytest.fixture(autouse=True)
def sin_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hace fallar cualquier conexión fuera de la máquina, en todas las pruebas.

    Bloquea la resolución de nombres (``getaddrinfo``, ``gethostbyname``) y
    ``connect``, ``connect_ex`` y ``sendto`` de los sockets hacia otra dirección
    que no sea la propia máquina. El loopback queda permitido: en Windows, asyncio
    (y por lo tanto anyio y el cliente MCP en memoria) crea su ``socketpair`` con
    una conexión a 127.0.0.1.

    Límites conocidos: un bucle de asyncio con Proactor (Windows) que conecta a una IP
    literal no pasa por ``socket.connect`` (por nombre sí falla, porque pasa por
    ``getaddrinfo``), y tampoco se vigilan los sockets creados con ``_socket.socket``
    directamente.
    """
    getaddrinfo = socket.getaddrinfo
    gethostbyname = socket.gethostbyname
    gethostbyname_ex = socket.gethostbyname_ex
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    sendto = socket.socket.sendto

    def getaddrinfo_local(host, *args, **kwargs):
        if not _host_local(host):
            raise _bloquear(host)
        return getaddrinfo(host, *args, **kwargs)

    def gethostbyname_local(host):
        if not _host_local(host):
            raise _bloquear(host)
        return gethostbyname(host)

    def gethostbyname_ex_local(host):
        if not _host_local(host):
            raise _bloquear(host)
        return gethostbyname_ex(host)

    def connect_local(self, direccion):
        if not _destino_local(direccion):
            raise _bloquear(direccion)
        return connect(self, direccion)

    def connect_ex_local(self, direccion):
        if not _destino_local(direccion):
            raise _bloquear(direccion)
        return connect_ex(self, direccion)

    def sendto_local(self, datos, *args):
        if not args:  # llamada mal formada: que la rechace el socket real
            return sendto(self, datos)
        direccion = args[-1]  # sendto(datos, direccion) o sendto(datos, flags, direccion)
        if not _destino_local(direccion):
            raise _bloquear(direccion)
        return sendto(self, datos, *args)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo_local)
    monkeypatch.setattr(socket, "gethostbyname", gethostbyname_local)
    monkeypatch.setattr(socket, "gethostbyname_ex", gethostbyname_ex_local)
    monkeypatch.setattr(socket.socket, "connect", connect_local)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex_local)
    monkeypatch.setattr(socket.socket, "sendto", sendto_local)


# --- Sin pesos (autouse) ----------------------------------------------------------


class PesosBloqueados(RuntimeError):
    """Una prueba intentó cargar pesos reales de un modelo (RNF-05).

    Como ``ConexionBloqueada``, no hereda de ``OSError``: una biblioteca que captura
    ``OSError`` para probar otra ruta no la traga, y la prueba falla.
    """


_CARGADORES_DE_PESOS: Final[dict[str, tuple[str, ...]]] = {
    "torch.serialization": ("load",),
    "torch": ("load",),
    "onnxruntime": ("InferenceSession",),
    "safetensors": ("safe_open",),
    "safetensors.torch": ("safe_open", "load_file", "load"),
    "safetensors.numpy": ("safe_open", "load_file", "load"),
}
"""Por módulo, lo que lee pesos de disco: ``torch.load`` (TripoSR, design §6.6, y
``from_pretrained`` de transformers), ``onnxruntime.InferenceSession`` (rembg, A14) y
safetensors (tarea 3.8 y transformers)."""

_BLOQUEO_PESOS = threading.Event()
"""Activo mientras corre una prueba con ``sin_pesos``. Es global del proceso, así que
también bloquea los hilos que abre la prueba (p. ej. ``completar`` en la web, A21)."""


def _vigilada(original: Callable[..., object], nombre: str) -> Callable[..., object]:
    """Envuelve un cargador: falla con ``PesosBloqueados`` si ``_BLOQUEO_PESOS`` está activo."""

    @functools.wraps(original, updated=())
    def cargar(*args: object, **kwargs: object) -> object:
        if _BLOQUEO_PESOS.is_set():
            raise PesosBloqueados(
                f"sin_pesos: la prueba intentó cargar pesos con {nombre}; las pruebas usan "
                "dobles, y las que necesitan los pesos llevan @pytest.mark.integracion"
            )
        return original(*args, **kwargs)

    cargar.vigilada_por_sin_pesos = True  # type: ignore[attr-defined]
    return cargar


def _vigilar(modulo: ModuleType) -> None:
    """Vigila los cargadores de ``modulo`` (una sola vez).

    Una clase que define su ``__init__`` en Python (``InferenceSession``) conserva su
    identidad: se envuelve ese ``__init__``, así ``isinstance`` y las subclases siguen
    funcionando. Una clase de una extensión (``safe_open``, que construye y abre el
    archivo en ``__new__``) y una función se reemplazan por su versión vigilada.
    """
    for atributo in _CARGADORES_DE_PESOS.get(modulo.__name__, ()):
        original = getattr(modulo, atributo, None)
        if original is None or getattr(original, "vigilada_por_sin_pesos", False):
            continue
        nombre = f"{modulo.__name__}.{atributo}"
        init = vars(original).get("__init__") if isinstance(original, type) else None
        if isinstance(init, FunctionType):
            if not getattr(init, "vigilada_por_sin_pesos", False):
                original.__init__ = _vigilada(init, nombre)  # type: ignore[misc]
            continue
        setattr(modulo, atributo, _vigilada(original, nombre))


class _CargadorVigilado:
    """Cargador de importación que ejecuta el módulo con el cargador real y lo vigila."""

    def __init__(self, original: object) -> None:
        self._original = original

    def create_module(self, spec: ModuleSpec) -> ModuleType | None:
        crear = getattr(self._original, "create_module", None)
        return None if crear is None else crear(spec)  # None: el módulo por defecto

    def exec_module(self, modulo: ModuleType) -> None:
        self._original.exec_module(modulo)  # type: ignore[attr-defined]
        _vigilar(modulo)

    def __getattr__(self, nombre: str) -> object:  # get_code, get_source, get_resource_reader…
        return getattr(self._original, nombre)


class _BuscadorVigilante:
    """Buscador de ``sys.meta_path`` que vigila los módulos de ``_CARGADORES_DE_PESOS``.

    Hace falta porque los adaptadores importan torch y rembg adentro de sus funciones
    (A11, A14): el módulo puede llegar a mitad de una prueba. Como el ``from torch.
    serialization import load`` de ``torch/__init__.py`` corre después de vigilar el
    submódulo, también los alias que se toman al importar quedan vigilados.
    """

    def find_spec(
        self, nombre: str, ruta: object, objetivo: ModuleType | None = None
    ) -> ModuleSpec | None:
        if nombre not in _CARGADORES_DE_PESOS:
            return None
        for buscador in sys.meta_path:
            if buscador is self or not hasattr(buscador, "find_spec"):
                continue
            spec = buscador.find_spec(nombre, ruta, objetivo)
            if spec is None:
                continue
            if spec.loader is not None and not isinstance(spec.loader, _CargadorVigilado):
                spec.loader = _CargadorVigilado(spec.loader)
            return spec
        return None


def _instalar_vigilancia_de_pesos() -> None:
    """Se instala al cargar este conftest, antes de recolectar las pruebas.

    Así también quedan vigilados los módulos que un archivo de prueba importa arriba
    de todo. Los envoltorios no se quitan: fuera de ``sin_pesos`` delegan sin más.
    """
    sys.meta_path.insert(0, _BuscadorVigilante())
    for nombre in _CARGADORES_DE_PESOS:
        if nombre in sys.modules:
            _vigilar(sys.modules[nombre])


_instalar_vigilancia_de_pesos()


@pytest.fixture(autouse=True)
def sin_pesos(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Path | None]:
    """Hace fallar toda carga real de pesos, en todas las pruebas (RNF-05, design §7).

    Dos capas:

    1. ``CONVERSOR3D_MODELOS`` apunta a una carpeta que no existe (una por prueba):
       ``dir_modelos()`` no tiene pesos y ``estado_modelos`` informa los 4 archivos
       como faltantes, el "entorno sin pesos en models/" de la spec calidad. La
       fixture devuelve esa ruta.
    2. ``torch.load``, ``onnxruntime.InferenceSession`` y los cargadores de
       safetensors lanzan ``PesosBloqueados``, aunque reciban una ruta explícita a
       ``models/`` o a una caché fuera del repo (``~/.u2net``, la de Hugging Face).

    Las pruebas con ``@pytest.mark.integracion`` quedan fuera: usan los pesos de
    ``models/``, y la fixture devuelve ``None``.

    Límites conocidos: no vigila otros cargadores (``numpy.load``, ``pickle``, un
    ``open`` a mano) ni un alias que se haya tomado antes de cargar este conftest.
    """
    if request.node.get_closest_marker("integracion") is not None:
        yield None
        return
    sin_modelos = tmp_path_factory.mktemp("sin_pesos") / "models"
    monkeypatch.setenv(VARIABLE_MODELOS, str(sin_modelos))
    _BLOQUEO_PESOS.set()
    try:
        yield sin_modelos
    finally:
        _BLOQUEO_PESOS.clear()
