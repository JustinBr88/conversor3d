"""Segmentación del objeto e imagen preparada (spec entrada-imagen · RF-02).

Aísla el objeto principal de la foto (D3) y arma la imagen cuadrada que recibe la
reconstrucción y que la web muestra como recorte:

- ``mascara_objeto`` (B3): usa el alfa de la foto si tiene alfa útil; si no, la quita
  de fondo. Se queda con las componentes 8-conexas de al menos el 1 % de la máscara
  y falla con ``ErrorSinObjeto`` si lo que queda cubre menos del 0,1 % de la foto.
- ``preparar_imagen`` (B1): 512×512 px, objeto al 85 % del lado, centrado, sobre gris
  128 y mezclado por alfa; remuestreo LANCZOS.
- ``quitador_rembg`` (A14): el ``QuitadorFondo`` real, con rembg y el modelo local
  ``models/rembg/u2net.onnx``. Es el único lugar que importa rembg, y lo hace al
  llamarlo: importar este módulo no carga rembg ni onnxruntime (RNF-05).

Importa NumPy, Pillow, SciPy y scikit-image.
"""

from __future__ import annotations

import functools
import math
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image
from scipy import ndimage
from skimage import measure

from conversor3d.errores import ErrorModelo, ErrorSinObjeto, aviso_varios_objetos
from conversor3d.tipos import (
    AREA_MIN_COMPONENTE,
    AREA_MIN_OBJETO,
    GRIS_FONDO,
    LADO_PREPARADA,
    PROPORCION_OBJETO,
    UMBRAL_ALFA,
    Aviso,
    ImagenCargada,
    QuitadorFondo,
)

__all__ = ["mascara_objeto", "preparar_imagen", "quitador_rembg"]

RADIO_ALFA_SUAVE: Final = 2
"""px; el alfa suave se conserva a esta distancia, o menos, de lo que queda (B3)."""

# Disco de radio 2: los píxeles a distancia euclídea ≤ 2 del centro (5×5).
_DISCO_ALFA_SUAVE: Final = (
    np.add.outer(
        np.arange(-RADIO_ALFA_SUAVE, RADIO_ALFA_SUAVE + 1) ** 2,
        np.arange(-RADIO_ALFA_SUAVE, RADIO_ALFA_SUAVE + 1) ** 2,
    )
    <= RADIO_ALFA_SUAVE**2
)

MODELO_REMBG: Final = "u2net_custom"
"""Sesión de rembg que carga un ``.onnx`` de U²-Net desde una ruta (A14)."""


# --- Máscara del objeto (B3) ------------------------------------------------------


def mascara_objeto(
    img: ImagenCargada, quitar: QuitadorFondo
) -> tuple[npt.NDArray[np.bool_], npt.NDArray[np.uint8], tuple[Aviso, ...]]:
    """Máscara del objeto principal de la foto.

    Si la foto trae alfa con al menos un píxel transparente (α < ``UMBRAL_ALFA``), ese
    alfa es la máscara y ``quitar`` no se invoca. Si no (sin alfa, o alfa opaco en
    todos los píxeles), se invoca ``quitar`` una vez con ``img.rgb``.

    El objeto son los píxeles con α ≥ ``UMBRAL_ALFA``, agrupados en componentes
    8-conexas. Se descartan las de menos de ``AREA_MIN_COMPONENTE`` de la máscara; si
    quedan varias, son un único objeto y se avisa ``varios_objetos``.

    Devuelve ``(mascara, alfa_suave, avisos)``: la máscara binaria (H, W) bool; el
    alfa (H, W) uint8 conservado a ≤ ``RADIO_ALFA_SUAVE`` px de la máscara, para
    mezclar los bordes, y 0 en el resto; y los avisos.

    Lanza ``ErrorSinObjeto`` si la máscara, ya filtrada, cubre menos de
    ``AREA_MIN_OBJETO`` de la imagen. No crea archivos.
    """
    alto, ancho = img.rgb.shape[:2]
    if img.alfa is not None and bool((img.alfa < UMBRAL_ALFA).any()):
        alfa = img.alfa
    else:
        alfa = _invocar(quitar, img.rgb)

    etiquetas, cantidad = measure.label(alfa >= UMBRAL_ALFA, connectivity=2, return_num=True)
    areas = np.bincount(etiquetas.ravel(), minlength=cantidad + 1)
    areas[0] = 0  # el fondo no es una componente
    conservar = areas >= AREA_MIN_COMPONENTE * areas.sum()
    conservar[0] = False
    mascara = conservar[etiquetas]

    if mascara.sum() < AREA_MIN_OBJETO * alto * ancho:
        raise ErrorSinObjeto()

    cerca = ndimage.binary_dilation(mascara, structure=_DISCO_ALFA_SUAVE)
    alfa_suave = np.where(cerca, alfa, 0).astype(np.uint8)
    avisos = (aviso_varios_objetos(),) if np.count_nonzero(conservar) > 1 else ()
    return mascara, alfa_suave, avisos


def _invocar(quitar: QuitadorFondo, rgb: npt.NDArray[np.uint8]) -> npt.NDArray[np.uint8]:
    """Llama a la quita de fondo y comprueba que cumpla el contrato de ``QuitadorFondo``."""
    alfa = np.asarray(quitar(rgb))
    if alfa.shape != rgb.shape[:2] or alfa.dtype != np.uint8:
        raise ValueError(
            f"el QuitadorFondo devolvió {alfa.shape} {alfa.dtype}; "
            f"se esperaba {rgb.shape[:2]} uint8"
        )
    return alfa


# --- Imagen preparada (B1) --------------------------------------------------------


def preparar_imagen(
    rgb: npt.NDArray[np.uint8],
    alfa_suave: npt.NDArray[np.uint8],
    mascara: npt.NDArray[np.bool_],
    lado: int = LADO_PREPARADA,
    proporcion: float = PROPORCION_OBJETO,
) -> npt.NDArray[np.uint8]:
    """Imagen cuadrada (lado, lado, 3) uint8 con el objeto centrado sobre gris.

    El lado mayor de la caja envolvente de ``mascara`` mide ``proporcion · lado`` px
    (± 1 px) y su centro coincide con el del cuadro; el resto vale ``GRIS_FONDO``
    (± 1). Los colores se mezclan con el gris según ``alfa_suave``.

    Primero se mezcla a la resolución de la foto, así el fondo original no se ve,
    y después se remuestrea con LANCZOS la región exacta del cuadro (en coma
    flotante, sin redondear la caja a píxeles enteros). Como el gris es uniforme y el
    remuestreo es lineal, mezclar antes o después de remuestrear da lo mismo.

    La caja del objeto es la de la máscara binaria (α ≥ 128), como pide la spec. El
    alfa suave que ``mascara_objeto`` conserva a ≤ 2 px por fuera se mezcla igual,
    así que el borde suave (α < 128) puede asomar unos 2·escala px más allá.

    Lanza ``ErrorSinObjeto`` si la máscara está vacía y ``ValueError`` si las tres
    entradas no tienen el mismo (H, W). No modifica sus entradas.
    """
    if not (rgb.shape[:2] == alfa_suave.shape == mascara.shape and rgb.shape[2:] == (3,)):
        raise ValueError(
            "preparar_imagen espera rgb (H, W, 3), alfa_suave (H, W) y mascara (H, W); "
            f"recibió {rgb.shape}, {alfa_suave.shape} y {mascara.shape}"
        )
    filas = np.flatnonzero(mascara.any(axis=1))
    columnas = np.flatnonzero(mascara.any(axis=0))
    if filas.size == 0:
        raise ErrorSinObjeto()
    y0, y1 = int(filas[0]), int(filas[-1]) + 1
    x0, x1 = int(columnas[0]), int(columnas[-1]) + 1

    # Cuadro en coordenadas continuas de la foto (el píxel i ocupa [i, i + 1)): su
    # lado es el del objeto dividido por la proporción.
    medida = max(y1 - y0, x1 - x0) / proporcion
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    izquierda, arriba = cx - medida / 2, cy - medida / 2
    derecha, abajo = cx + medida / 2, cy + medida / 2

    # Lienzo gris con los píxeles enteros que tocan el cuadro; la foto mezclada va
    # en la parte que cae adentro. El cuadro puede salirse de la foto.
    lx0, ly0 = math.floor(izquierda), math.floor(arriba)
    lx1, ly1 = math.ceil(derecha), math.ceil(abajo)
    lienzo = np.full((ly1 - ly0, lx1 - lx0, 3), GRIS_FONDO, np.uint8)
    alto, ancho = mascara.shape
    fx0, fy0 = max(lx0, 0), max(ly0, 0)
    fx1, fy1 = min(lx1, ancho), min(ly1, alto)
    lienzo[fy0 - ly0 : fy1 - ly0, fx0 - lx0 : fx1 - lx0] = _mezclar(
        rgb[fy0:fy1, fx0:fx1], alfa_suave[fy0:fy1, fx0:fx1]
    )

    caja = (izquierda - lx0, arriba - ly0, derecha - lx0, abajo - ly0)
    preparada = Image.fromarray(lienzo).resize(
        (lado, lado), Image.Resampling.LANCZOS, box=caja
    )
    return np.asarray(preparada, dtype=np.uint8).copy()


def _mezclar(rgb: npt.NDArray[np.uint8], alfa: npt.NDArray[np.uint8]) -> npt.NDArray[np.uint8]:
    """rgb·α + gris·(1 − α), redondeado, con α en [0, 255]; en enteros de 16 bits.

    El máximo intermedio es 255·255 + 127 = 65 152, que entra en uint16.
    """
    a = alfa[..., None].astype(np.uint16)
    mezcla = rgb.astype(np.uint16) * a + np.uint16(GRIS_FONDO) * (255 - a) + 127
    return (mezcla // 255).astype(np.uint8)


# --- Adaptador de rembg (A14) -----------------------------------------------------


def quitador_rembg(ruta_onnx: Path) -> QuitadorFondo:
    """``QuitadorFondo`` con rembg y el U²-Net local de ``ruta_onnx``; nunca descarga.

    Crea la sesión una sola vez, en la primera conversión, como el modelo de TripoSR
    (A11): la caché (``lru_cache(maxsize=1)``, que se vacía con
    ``quitador_rembg.cache_clear()``) usa la ruta resuelta, así una ruta relativa no
    sirve una sesión vieja después de cambiar de carpeta, y dos formas de escribir el
    mismo archivo comparten la sesión. Si el archivo no está, lanza ``ErrorModelo``
    antes de importar rembg.
    """
    if not Path(ruta_onnx).is_file():
        raise ErrorModelo.faltante(ruta_onnx)
    return _sesion_rembg(Path(ruta_onnx).resolve())


@functools.lru_cache(maxsize=1)
def _sesion_rembg(ruta: Path) -> QuitadorFondo:
    """Crea la sesión de rembg para ``ruta`` (absoluta y resuelta) y su ``QuitadorFondo``.

    rembg se importa aquí adentro, no al importar el módulo. onnxruntime se importa
    antes: si faltara, ``rembg/bg.py`` llamaría a ``sys.exit(1)``, y un ``SystemExit``
    no lo atrapa ninguna puerta; así sale un ``ImportError`` común.

    Verificado en el código de rembg 2.0.89 (el del lock), el 2026-12-05:

    - ``new_session("u2net_custom", model_path=...)`` existe: ``U2netCustomSession``
      exige ``model_path`` y su ``download_models`` solo valida la ruta, sin red.
    - Esa validación rechaza (``ValueError``) cualquier ``model_path`` fuera de
      ``U2NET_HOME`` (o de ``~/.u2net`` y ``~/.rembg`` si no está definida). Por eso
      ``U2NET_HOME`` apunta a la carpeta del modelo mientras se crea la sesión, y
      después vuelve a su valor anterior: la sesión no la vuelve a leer.
    - ``remove(rgb, session=..., only_mask=True)`` con un ndarray devuelve la máscara
      (H, W) uint8 en [0, 255], ya llevada al tamaño de la foto con LANCZOS.

    Cambiar ``os.environ`` no es seguro entre hilos; aquí basta, porque la sesión se
    crea una vez y cada puerta procesa de a una conversión (design §3.3).
    """
    import onnxruntime  # noqa: F401  (ver arriba: evita el sys.exit de rembg)
    import rembg  # perezoso: arrastra onnxruntime, pymatting y numba

    with _u2net_home(ruta.parent):
        sesion = rembg.new_session(MODELO_REMBG, model_path=str(ruta))

    def quitar(rgb: npt.NDArray[np.uint8]) -> npt.NDArray[np.uint8]:
        mascara = rembg.remove(rgb, session=sesion, only_mask=True)
        return np.asarray(mascara, dtype=np.uint8)

    return quitar


quitador_rembg.cache_clear = _sesion_rembg.cache_clear  # type: ignore[attr-defined]


@contextmanager
def _u2net_home(carpeta: Path) -> Iterator[None]:
    """Define ``U2NET_HOME`` como ``carpeta`` y al salir deja el valor anterior."""
    anterior = os.environ.get("U2NET_HOME")
    os.environ["U2NET_HOME"] = str(carpeta)
    try:
        yield
    finally:
        if anterior is None:
            del os.environ["U2NET_HOME"]
        else:
            os.environ["U2NET_HOME"] = anterior
