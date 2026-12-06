"""Modelo de datos del conversor (design §2.1–§2.4 y §2.6).

Dataclasses inmutables (``frozen=True``) y constantes que comparten el núcleo, los
adaptadores y las tres puertas de entrada (CLI, web y servidor MCP). Solo depende de
NumPy: no importa torch, gradio, mcp, rembg ni transformers (RNF-05).

Unidades: metros, píxeles y segundos. Los arrays se describen por forma y dtype.

Los tipos que llevan arrays usan ``eq=False``: ``==`` entre arrays devuelve otro
array, así que la igualdad que genera ``dataclass`` fallaría ("truth value of an
array is ambiguous") y el hash también. Esos tipos se comparan por identidad; las
pruebas comparan sus arrays con ``np.testing``. Los textos de avisos y errores
viven en ``errores.py``.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal, NamedTuple, NewType

import numpy as np
import numpy.typing as npt

# --- §2.1 Parámetros de conversión ------------------------------------------------


@dataclass(frozen=True)
class Parametros:
    """Parámetros de una conversión.

    Estos valores por defecto y ``RANGOS`` son la única fuente para la ayuda de la
    CLI, el esquema MCP y los controles de la web, así no pueden divergir. La clase
    no valida: lo hace ``pipeline.validar_parametros``, que lanza ``ErrorParametro``
    con el primer campo inválido, en el orden de ``RANGOS``.
    """

    triangulos: int = 20_000  # triángulos objetivo (RF-04)
    textura: int = 1024  # px por lado de la textura horneada (RF-05)
    dimension_max: float = 1.0  # m, dimensión mayor del modelo (RF-06)
    mc_resolucion: int = 256  # celdas por eje de marching cubes; solo la CLI (RF-03)


class Intervalo(NamedTuple):
    """Intervalo cerrado ``[minimo, maximo]``.

    Sigue siendo una tupla de dos valores (``Intervalo(64, 512) == (64, 512)``), como
    en design §2.1, pero se distingue de un conjunto de valores con ``isinstance``.
    """

    minimo: float
    maximo: float


RANGOS: Final[Mapping[str, Intervalo | tuple[int, ...]]] = MappingProxyType(
    {
        "triangulos": Intervalo(1_000, 100_000),  # intervalo cerrado
        "textura": (512, 1024, 2048),  # conjunto
        "dimension_max": Intervalo(0.01, 100.0),  # intervalo cerrado, valor finito
        "mc_resolucion": Intervalo(64, 512),  # intervalo cerrado
    }
)
"""Valores válidos de cada campo de ``Parametros``, en el orden en que se validan.

Un intervalo se distingue de un conjunto con ``isinstance(rango, Intervalo)``, nunca
con ``isinstance(rango, tuple)``: ``Intervalo`` también es una tupla.
"""


def _numero(valor: float) -> str:
    """Escribe un número con punto decimal y sin separador de miles (B18).

    100.0 → "100"; 0.01 → "0.01"; 100000 → "100000" (sin notación científica).
    """
    if isinstance(valor, int):
        return str(valor)
    return str(int(valor)) if valor.is_integer() else repr(valor)


def texto_rango(campo: str) -> str:
    """Texto de los valores válidos de un campo: "1000–100000" o "512, 1024 o 2048".

    Lo usan el mensaje de ``ErrorParametro``, la ayuda de la CLI y las descripciones
    del esquema MCP, para que todas las puertas escriban el mismo rango.
    """
    rango = RANGOS[campo]
    if isinstance(rango, Intervalo):
        return f"{_numero(rango.minimo)}–{_numero(rango.maximo)}"
    *primeros, ultimo = (_numero(valor) for valor in rango)
    return f"{', '.join(primeros)} o {ultimo}"


# Constantes (design §2.1).
LADO_MAX_ENTRADA: Final = 4096  # px; lado largo máximo de la foto (entrada-imagen)
LADO_PREPARADA: Final = 512  # px; lado de la imagen preparada para TripoSR (B1)
PROPORCION_OBJETO: Final = 0.85  # fracción del lado que ocupa el objeto (foreground_ratio)
GRIS_FONDO: Final = 128  # gris del fondo de la imagen preparada, sobre 255
UMBRAL_ALFA: Final = 128  # α ≥ 128 (sobre 255) es parte del objeto
AREA_MIN_OBJETO: Final = 0.001  # 0,1 % de la imagen; menos → ErrorSinObjeto
AREA_MIN_COMPONENTE: Final = 0.01  # 1 % de la máscara; menos → se descarta la componente
CARAS_MIN_COMPONENTE: Final = 0.01  # 1 % de las caras; menos → se descarta la componente
AREA_DEGENERADA: Final = 1e-12  # área de cara ≤ esto → cara degenerada
TOLERANCIA_TRIANGULOS: Final = 0.10  # la decimación queda en objetivo ± 10 %


# --- §2.4 Avisos ------------------------------------------------------------------

CodigoAviso = Literal["cpu", "reduccion", "varios_objetos", "pocos_triangulos"]


@dataclass(frozen=True)
class Aviso:
    """Aviso no fatal (RF-10). El texto sale de las fábricas de ``errores.py``."""

    codigo: CodigoAviso
    texto: str


# --- §2.2 Tipos del pipeline ------------------------------------------------------

Escena = NewType("Escena", object)
"""Opaco: triplanos en el dispositivo. Se libera siempre, también al fallar."""

CampoColor = Callable[[npt.NDArray[np.float32]], npt.NDArray[np.float32]]
"""Puntos (K, 3) en metros del marco final → colores (K, 3) en [0, 1]."""

QuitadorFondo = Callable[[npt.NDArray[np.uint8]], npt.NDArray[np.uint8]]
"""rgb (H, W, 3) uint8 → alfa (H, W) uint8."""

ExtractorIsosuperficie = Callable[
    [npt.NDArray[np.floating], float],
    tuple[npt.NDArray[np.floating], npt.NDArray[np.integer]],
]
"""(volumen, nivel) → (vértices en índices del volumen, caras)."""


@dataclass(frozen=True, eq=False)
class ImagenCargada:
    """Foto validada: de ``entrada`` a ``segmentacion``.

    Invariantes: lado largo ≤ ``LADO_MAX_ENTRADA``; ``nombre`` ya pasó por
    ``exportacion.nombre_seguro`` (B4).
    """

    rgb: npt.NDArray[np.uint8]  # (H, W, 3)
    alfa: npt.NDArray[np.uint8] | None  # (H, W), o None si la foto no tiene alfa
    nombre: str
    tamano_original: tuple[int, int]  # (ancho, alto) px, antes de reducir
    avisos: tuple[Aviso, ...] = ()


@dataclass(frozen=True, eq=False)
class Preparacion:
    """Imagen preparada: de ``segmentacion`` a la web (recorte) y a la reconstrucción.

    Invariantes: objeto al 85 % ± 1 px, centrado, fondo gris 128 ± 1.
    """

    imagen: npt.NDArray[np.uint8]  # (512, 512, 3)
    mascara: npt.NDArray[np.bool_]  # (H, W) de la foto cargada
    nombre: str
    avisos: tuple[Aviso, ...]
    segundos: float  # tiempo del recorte


@dataclass(frozen=True, eq=False)
class Malla:
    """Malla triangular: en el marco del motor antes de normalizar; en metros después.

    Invariantes: caras en sentido antihorario vistas desde afuera; índices en [0, N).
    """

    vertices: npt.NDArray[np.float64]  # (N, 3)
    caras: npt.NDArray[np.int64]  # (M, 3)


@dataclass(frozen=True, eq=False)
class Similitud:
    """Transformación p' = escala · R · p + t, de ``postproceso`` al horneado (T⁻¹).

    Invariantes: det R = +1 y escala > 0, sin reflejos (RF-06).
    """

    rotacion: npt.NDArray[np.float64]  # (3, 3)
    escala: float
    traslacion: npt.NDArray[np.float64]  # (3,) m


@dataclass(frozen=True, eq=False)
class ModeloFinal:
    """Modelo listo para exportar: de ``textura`` a ``exportacion``.

    Invariantes (``postproceso.validar_final``, RNF-07): sin NaN ni Inf, índices en
    rango, normales unitarias, UV en [0, 1] con la convención de glTF (design §4).
    """

    vertices: npt.NDArray[np.float32]  # (N', 3) m
    normales: npt.NDArray[np.float32]  # (N', 3)
    uv: npt.NDArray[np.float32]  # (N', 2)
    caras: npt.NDArray[np.uint32]  # (M, 3)
    textura: npt.NDArray[np.uint8]  # (R, R, 3)


# --- §2.3 Resultado y métricas ----------------------------------------------------

Dispositivo = Literal["cuda", "cpu"]
Etapa = Literal["recorte", "reconstruccion", "simplificacion", "horneado", "exportacion"]
ETAPAS: Final[tuple[Etapa, ...]] = (
    "recorte",
    "reconstruccion",
    "simplificacion",
    "horneado",
    "exportacion",
)
"""Etapas en el orden en que el pipeline las anuncia al observador."""


@dataclass(frozen=True)
class Archivos:
    """Rutas absolutas de los cuatro archivos exportados, y solo esos (spec exportacion)."""

    glb: Path
    obj: Path
    mtl: Path
    textura: Path


@dataclass(frozen=True)
class Tiempos:
    """Segundos por etapa, medidos con ``time.perf_counter``.

    ``carga_modelo`` vale 0 si el modelo ya estaba en caché; ``total`` = etapas + carga.
    """

    recorte: float
    carga_modelo: float
    reconstruccion: float
    simplificacion: float
    horneado: float
    exportacion: float
    total: float


@dataclass(frozen=True)
class Resultado:
    """Resultado de una conversión: lo traduce cada puerta a su formato."""

    nombre: str
    archivos: Archivos
    triangulos: int  # objetivo ± 10 %, o menos con el aviso pocos_triangulos (RF-04)
    dimensiones: tuple[float, float, float]  # m: (x ancho, y alto, z profundidad) (RF-06)
    dispositivo: Dispositivo
    tiempos: Tiempos
    avisos: tuple[Aviso, ...]  # en orden de aparición, de preparar y de completar


@dataclass(frozen=True)
class Medicion:
    """Medición de rendimiento de ``scripts/medir.py`` (RNF-02, RNF-03).

    Se vuelca en ``docs/mediciones.md``; el pipeline no la usa.
    """

    hardware: str
    fecha: dt.date
    dispositivo: Dispositivo
    modo: Literal["frio", "caliente"]
    repeticiones: int  # 3
    tiempos: Tiempos  # mediana por etapa
    pico_ram_bytes: int  # psutil
    pico_vram_bytes: int | None  # torch.cuda.max_memory_allocated; None sin CUDA
    parametros: Parametros
    cumple_meta: bool


# --- §2.6 Entorno y modelos -------------------------------------------------------

ComponenteModelo = Literal["triposr", "rembg"]


@dataclass(frozen=True)
class ArchivoModelo:
    """Un archivo de modelo obligatorio (B12) y si existe en disco."""

    componente: ComponenteModelo
    ruta: Path  # absoluta, bajo dir_modelos()
    presente: bool


@dataclass(frozen=True)
class EstadoModelos:
    """Estado de los archivos de modelo. ``estado_modelos`` solo mira si existen."""

    dir_modelos: Path
    archivos: tuple[ArchivoModelo, ...]

    @property
    def faltantes(self) -> tuple[ArchivoModelo, ...]:
        """Los archivos que no están, en el orden de ``archivos``."""
        return tuple(archivo for archivo in self.archivos if not archivo.presente)
