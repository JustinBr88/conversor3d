"""Exportación del modelo (spec exportacion, RF-07; design §3.2, §4 y §6.1).

Por ahora solo trae ``nombre_seguro`` (B4), que también usa ``entrada``. La fase 5
agrega la serialización GLB, OBJ, MTL y PNG en memoria y la publicación atómica.
"""

from __future__ import annotations

import re
from pathlib import PurePath
from typing import Final

NOMBRE_POR_DEFECTO: Final = "modelo"

# Caracteres que Windows no admite en un nombre de archivo, más los de control. Se
# usa la regla de Windows en todos los sistemas: los modelos se comparten entre PC.
_CARACTERES_NO_VALIDOS: Final = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# Nombres de dispositivo de Windows, sin distinguir mayúsculas. También cuentan con
# extensión ("NUL.txt", "NUL.tar.gz"): Windows mira la parte anterior al primer punto.
_NOMBRES_RESERVADOS: Final = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"{puerto}{n}" for puerto in ("COM", "LPT") for n in "0123456789¹²³"}
)


def nombre_seguro(ruta: PurePath) -> str:
    """Nombre base de los archivos de salida para la foto ``ruta`` (B4).

    Es el nombre de la foto sin la extensión (``fotos/taza.jpg`` → ``taza``), con
    estos reemplazos, en orden:

    1. cada carácter no válido en Windows (``<>:"/\\|?*`` y los de control) → ``_``;
    2. cada punto o espacio final → ``_`` (Windows los quita en silencio);
    3. un nombre vacío → ``modelo``;
    4. un nombre reservado de Windows (``CON``, ``NUL``, ``COM1``…) → sufijo ``_``
       pegado a la parte reservada: ``CON`` → ``CON_``, ``NUL.tar`` → ``NUL_.tar``.

    El resultado nunca está vacío, y ``<nombre>.glb``, ``.obj``, ``.mtl`` y
    ``_textura.png`` son nombres válidos en Windows, Linux y macOS. Los espacios
    intermedios se conservan, porque son válidos.
    """
    nombre = _CARACTERES_NO_VALIDOS.sub("_", ruta.stem)
    sin_finales = nombre.rstrip(". ")
    nombre = sin_finales + "_" * (len(nombre) - len(sin_finales))
    if not nombre:
        return NOMBRE_POR_DEFECTO
    base, punto, resto = nombre.partition(".")
    if base.rstrip(" ").upper() in _NOMBRES_RESERVADOS:  # "CON .v2" también es CON
        nombre = f"{base}_{punto}{resto}"
    return nombre
