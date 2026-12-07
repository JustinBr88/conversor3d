"""Proceso auxiliar de ``textura.desplegar_uv``: corre xatlas aislado (tarea 4.3).

xatlas 0.0.11 puede terminar el proceso con una violación de acceso (0xC0000005 en
Windows), sin una excepción de Python que se pueda atrapar: le pasa con la icoesfera
regular de 81 920 caras (``docs/compatibilidad.md``, sección 1.6). Por eso
``desplegar_uv`` corre xatlas en un proceso hijo con este script. Si xatlas se cae,
cae solo el hijo, y el padre lo traduce a ``ErrorInterno``; la web, que corre en un
solo proceso, sigue en pie.

El padre lo lanza con ``python -I <ruta de este archivo>``: el paquete no está en
``sys.path`` y el script solo importa NumPy y xatlas.

Protocolo, en arrays ``.npy`` sin pickle, uno detrás de otro:

- **stdin**: posiciones float32 (N, 3), caras uint32 (M, 3) y opciones int64
  ``[resolucion, padding]``;
- **stdout**: ``vmapping`` uint32 (N',), caras uint32 (M, 3), UV float32 (N', 2)
  normalizadas por el ancho y el alto del atlas, y el atlas int64
  ``[ancho, alto, cantidad]``.
"""

from __future__ import annotations

import io
import sys

import numpy as np
import numpy.typing as npt
from numpy.lib import format as formato_npy

_SEM_FAILCRITICALERRORS = 0x0001
_SEM_NOGPFAULTERRORBOX = 0x0002
_SEM_NOOPENFILEERRORBOX = 0x8000


def desplegar(
    posiciones: npt.NDArray[np.float32],
    caras: npt.NDArray[np.uint32],
    resolucion: int,
    padding: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Despliega la malla con ``Atlas.generate`` (API verificada en xatlas 0.0.11).

    Usa ``PackOptions.resolution = resolucion`` y ``padding`` texeles, con las demás
    opciones por defecto (``texels_per_unit = 0``, ``bilinear = True``). Con esas
    opciones xatlas da un solo atlas de tamaño aproximado a ``resolucion``, no
    exacto: el padre reescala las UV.
    """
    import xatlas

    atlas = xatlas.Atlas()
    atlas.add_mesh(posiciones, caras)
    opciones = xatlas.PackOptions()
    opciones.resolution = resolucion
    opciones.padding = padding
    atlas.generate(pack_options=opciones)
    vmapping, nuevas, uv = atlas.get_mesh(0)
    tamano = np.array([atlas.width, atlas.height, atlas.atlas_count], np.int64)
    return vmapping, nuevas, uv, tamano


def _sin_dialogos_de_error() -> None:
    """En Windows, que una caída no abra el diálogo de error y bloquee al padre."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetErrorMode(
            _SEM_FAILCRITICALERRORS | _SEM_NOGPFAULTERRORBOX | _SEM_NOOPENFILEERRORBOX
        )


CODIGO_EXCEPCION = 3
"""Código de salida cuando el hijo termina por una excepción de Python (no una caída).

Va con ``Tipo: mensaje`` en la última línea de stderr. El padre no reintenta: una
excepción (falta xatlas, memoria, datos inválidos) se repetiría igual."""


def main() -> None:
    _sin_dialogos_de_error()
    try:
        entrada = io.BytesIO(sys.stdin.buffer.read())
        posiciones = formato_npy.read_array(entrada, allow_pickle=False)
        caras = formato_npy.read_array(entrada, allow_pickle=False)
        opciones = formato_npy.read_array(entrada, allow_pickle=False)
        resolucion, padding = (int(v) for v in opciones)
        salida = io.BytesIO()
        for arreglo in desplegar(posiciones, caras, resolucion, padding):
            formato_npy.write_array(salida, np.ascontiguousarray(arreglo), allow_pickle=False)
    except Exception as exc:  # noqa: BLE001 — se informa al padre, que decide
        sys.stderr.write(f"\n{type(exc).__name__}: {exc}\n")
        sys.stderr.flush()
        sys.exit(CODIGO_EXCEPCION)
    sys.stdout.buffer.write(salida.getvalue())
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
