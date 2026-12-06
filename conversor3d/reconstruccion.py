"""Contratos de la reconstrucción 3D (design §3.2, §6.3 y §6.6).

Este módulo **no importa torch ni ``tsr`` a nivel de módulo** (RNF-05): lo que necesita
de torch lo importa adentro de cada función, y solo cuando hace falta. Así el núcleo y
las pruebas lo usan sin cargar el motor. El adaptador real, ``cargar_triposr``, lo suma
la tarea 3.5 al final de este archivo.

Contiene:

- ``Reconstructor``: el contrato del motor, que el pipeline usa sin saber si es TripoSR o
  un doble de prueba (RF-03, RNF-05).
- ``ROTACION_TRIPOSR``: el único lugar de la convención de ejes (§6.3).
- ``elegir_dispositivo``: CUDA si hay, si no CPU con aviso (RF-10).
- ``es_error_memoria``: qué excepciones son "se acabó la memoria" (RNF-03).
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Final, Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt

from conversor3d.errores import aviso_cpu
from conversor3d.tipos import Aviso, Dispositivo, Escena, Malla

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

**Hipótesis inicial, sin verificar** (design §6.3): el marco nativo tiene Z arriba y la
cámara de entrada sobre +X (según ``get_spherical_cameras`` de TripoSR, recordado y sin
verificar), así que ``(x, y, z) → (y, z, x)``: la permutación cíclica, con det = +1. La
tarea 3.6 la calibra con ``scripts/calibrar_ejes.py`` y la fija con
``tests/integracion/test_orientacion.py``; entonces se reemplaza esta matriz y no se
toca nada más.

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

_TEXTOS_DE_MEMORIA: Final = ("out of memory", "can't allocate memory", "not enough memory")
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


# --- Adaptador TripoSR (tarea 3.5) --------------------------------------------------
#
# La tarea 3.5 suma aquí ``cargar_triposr`` (design §3.2 y §6.6), con la firma
#
#     @lru_cache(maxsize=1)
#     def cargar_triposr(dir_modelos: Path, dispositivo: Dispositivo,
#                        extractor: ExtractorIsosuperficie = marching_cubes_skimage
#                        ) -> Reconstructor
#
# El adaptador importa torch y ``tsr`` adentro de las funciones, nunca arriba de todo, y
# usa ``isosuperficie.marching_cubes_skimage`` más ``isosuperficie.indices_a_coordenadas``
# en ``extraer_malla``. Tiene que fijar ``rotacion_a_gltf = ROTACION_TRIPOSR``.
