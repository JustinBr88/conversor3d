"""Entrada de imagen: valida y carga la foto (spec entrada-imagen, RF-01; design B2 y B14).

``cargar_imagen`` es el primer paso del pipeline, antes de verificar los modelos:
una foto inexistente, vacía, dañada o de otro formato se rechaza con ``ErrorEntrada``
sin cargar nada pesado y sin crear archivos. Solo usa Pillow y NumPy (RNF-05).
"""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO, Final

import numpy as np
from PIL import Image, ImageOps

from conversor3d.errores import ErrorEntrada, aviso_reduccion
from conversor3d.exportacion import nombre_seguro
from conversor3d.tipos import LADO_MAX_ENTRADA, Aviso, ImagenCargada

FORMATOS_ADMITIDOS: Final = ("JPEG", "PNG", "WEBP")
"""Los decodificadores de Pillow que se prueban: JPG, PNG y WebP, por contenido."""

# Modos de Pillow para un PNG en gris de 16 bits. Su convert() a RGB recorta a 255
# en vez de escalar (un gris medio queda blanco): se escalan aparte.
_MODOS_16_BITS: Final = frozenset({"I;16", "I;16B", "I;16L", "I"})
_MAXIMO_16_BITS: Final = 65_535


def cargar_imagen(origen: Path | str) -> ImagenCargada:
    """Carga la foto ``origen`` como RGB, o RGB y alfa (RF-01).

    1. Si ``origen`` no es un archivo: ``ErrorEntrada`` "no existe la imagen: {ruta}".
    2. El formato se detecta por el contenido, no por la extensión: solo JPG, PNG o
       WebP (``FORMATOS_ADMITIDOS``). Otro formato, o un archivo vacío, truncado o
       dañado: ``ErrorEntrada`` que nombra el archivo y "JPG, PNG o WebP".
    3. Se decodifica el primer cuadro (WebP animado y APNG) y se aplica la
       orientación EXIF, antes de mirar el tamaño (B2).
    4. Una foto con transparencia (canal alfa, paleta con alfa o color transparente)
       pasa a RGBA; cualquier otra, a RGB (gris, paleta, blanco y negro, CMYK).
    5. Si el lado largo supera ``LADO_MAX_ENTRADA``, la imagen y su alfa se reducen
       con LANCZOS a ese lado largo, con el lado corto redondeado, y se emite el
       aviso ``reduccion`` con los dos tamaños.

    Si la foto supera el límite de Pillow contra bombas de descompresión, lanza
    ``ErrorEntrada`` "imagen demasiado grande"; la advertencia de Pillow por debajo
    de ese límite se deja pasar (B14). ``tamano_original`` es el tamaño ya orientado.
    Un EXIF ilegible no rechaza la foto: queda sin rotar. El rechazo de los archivos
    truncados depende de que ``PIL.ImageFile.LOAD_TRUNCATED_IMAGES`` siga en
    ``False``, su valor por defecto; nadie en el proyecto debe cambiarlo.
    Un archivo que existe pero no se puede abrir (sin permiso de lectura) no tiene
    plantilla propia: su ``OSError`` sigue de largo y cada puerta lo muestra como
    error inesperado.
    """
    origen = Path(origen)
    if not origen.is_file():
        raise ErrorEntrada.no_existe(origen)
    with origen.open("rb") as archivo:
        imagen = _decodificar(archivo, origen.name)

    tamano_original = imagen.size
    imagen = _a_rgb_o_rgba(imagen)
    avisos: tuple[Aviso, ...] = ()
    tamano = _tamano_reducido(tamano_original)
    if tamano != tamano_original:
        imagen = imagen.resize(tamano, Image.Resampling.LANCZOS)  # RGBA: alfa premultiplicado
        avisos = (aviso_reduccion(tamano_original, tamano),)

    datos = np.asarray(imagen)
    if imagen.mode == "RGBA":
        rgb, alfa = np.ascontiguousarray(datos[..., :3]), np.ascontiguousarray(datos[..., 3])
    else:
        rgb, alfa = np.array(datos), None
    return ImagenCargada(
        rgb=rgb,
        alfa=alfa,
        nombre=nombre_seguro(origen),
        tamano_original=tamano_original,
        avisos=avisos,
    )


def _tamano_reducido(tamano: tuple[int, int]) -> tuple[int, int]:
    """Tamaño (ancho, alto) con el lado largo en ``LADO_MAX_ENTRADA`` como máximo.

    Si el lado largo ya entra, devuelve el mismo tamaño. Si no, el lado largo pasa
    a ser exactamente ``LADO_MAX_ENTRADA`` y el corto se redondea, con la mitad
    hacia arriba y nunca por debajo de 1 px: 8000×6000 → 4096×3072.
    """
    ancho, alto = tamano
    largo, corto = max(ancho, alto), min(ancho, alto)
    if largo <= LADO_MAX_ENTRADA:
        return tamano
    # round(corto · LADO / largo) en enteros, con la mitad hacia arriba.
    corto_nuevo = max(1, (corto * LADO_MAX_ENTRADA + largo // 2) // largo)
    if ancho >= alto:
        return LADO_MAX_ENTRADA, corto_nuevo
    return corto_nuevo, LADO_MAX_ENTRADA


def _decodificar(archivo: BinaryIO, nombre: str) -> Image.Image:
    """Decodifica el primer cuadro de ``archivo`` y lo orienta según su EXIF (B2).

    Devuelve la imagen ya en memoria: el llamador puede cerrar ``archivo``.
    """
    try:
        imagen = Image.open(archivo, formats=FORMATOS_ADMITIDOS)
        imagen.load()
    except Image.DecompressionBombError as exc:  # B14
        raise ErrorEntrada.demasiado_grande(nombre) from exc
    except (OSError, ValueError) as exc:
        # Pillow informa un formato desconocido o un archivo vacío con
        # UnidentifiedImageError (un OSError), los datos truncados o dañados con
        # OSError, y algunas cabeceras inválidas con ValueError.
        raise ErrorEntrada.formato_no_admitido(nombre) from exc
    try:
        ImageOps.exif_transpose(imagen, in_place=True)
    except Exception:  # noqa: BLE001 — metadato opcional
        # Un bloque EXIF ilegible no invalida los píxeles, que ya se decodificaron:
        # la foto sigue sin rotar. Pillow lo informa con excepciones de varios tipos
        # (en WebP, SyntaxError "not a TIFF file").
        pass
    return imagen


def _a_rgb_o_rgba(imagen: Image.Image) -> Image.Image:
    """RGBA si la imagen tiene transparencia; si no, RGB."""
    if imagen.mode in _MODOS_16_BITS:
        imagen = _gris_16_a_8_bits(imagen)
    modo = "RGBA" if imagen.has_transparency_data else "RGB"
    return imagen if imagen.mode == modo else imagen.convert(modo)


def _gris_16_a_8_bits(imagen: Image.Image) -> Image.Image:
    """Escala un gris de 16 bits a 8 (L), o a L con alfa si tiene un color transparente."""
    niveles = np.asarray(imagen).astype(np.int64)
    gris = (np.clip(niveles, 0, _MAXIMO_16_BITS) * 255 + _MAXIMO_16_BITS // 2) // _MAXIMO_16_BITS
    gris = gris.astype(np.uint8)
    transparente = imagen.info.get("transparency")
    if isinstance(transparente, int):
        alfa = np.where(niveles == transparente, 0, 255).astype(np.uint8)
        return Image.fromarray(np.dstack([gris, alfa]))  # LA
    return Image.fromarray(gris)  # L
