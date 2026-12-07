"""Exportación del modelo (spec exportacion, RF-07; design §3.2, §4 y §6.1).

- ``nombre_seguro`` (B4) arma el nombre base de los archivos; también lo usa
  ``entrada``.
- ``glb_bytes``, ``obj_texto``, ``mtl_texto`` y ``png_bytes`` serializan en memoria
  los cuatro archivos de la spec (A7, B8 y §4), sin tocar el disco.
- La publicación atómica (``exportar``, §6.1) llega con la tarea 5.2.
"""

from __future__ import annotations

import io
import json
import re
import struct
from pathlib import PurePath
from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image

from conversor3d import __version__
from conversor3d.tipos import ModeloFinal

NOMBRE_POR_DEFECTO: Final = "modelo"
SUFIJO_TEXTURA: Final = "_textura.png"  # <nombre>_textura.png (spec exportacion)
GENERADOR: Final = f"conversor3d {__version__}"  # asset.generator del glb (B8)
MATERIAL: Final = "material"  # newmtl del .mtl y usemtl del .obj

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


# --- Serialización en memoria (A7, B8, §4) ----------------------------------------
#
# GLB y OBJ escriben los mismos arrays de ``ModeloFinal``, en el mismo orden: un
# vértice del glb es el vértice del mismo índice en el OBJ (spec exportacion,
# "Equivalencia entre formatos").

# Constantes de glTF 2.0 (especificación de Khronos, §4.4 y §5).
_MAGIA_GLB: Final = 0x46546C67  # "glTF" en little-endian
_VERSION_GLB: Final = 2
_TROZO_JSON: Final = 0x4E4F534A  # "JSON"
_TROZO_BIN: Final = 0x004E4942  # "BIN\0"
_CABECERA_GLB: Final = 12  # magia, versión y longitud total
_CABECERA_TROZO: Final = 8  # longitud y tipo del trozo
_FLOAT: Final = 5126
_UNSIGNED_INT: Final = 5125
_ARRAY_BUFFER: Final = 34962  # bufferView de atributos de vértice
_ELEMENT_ARRAY_BUFFER: Final = 34963  # bufferView de índices
_TRIANGULOS: Final = 4  # mode del primitivo
_LINEAR: Final = 9729
_LINEAR_MIPMAP_LINEAR: Final = 9987
_CLAMP_TO_EDGE: Final = 33071  # el atlas no se repite: sin sangrado en los bordes


def glb_bytes(m: ModeloFinal) -> bytes:
    """El modelo como glTF 2.0 binario (``.glb``), autocontenido (A7, B8).

    Una escena con un nodo y una malla de un solo primitivo de triángulos:

    - ``POSITION`` (float32, metros, con ``min`` y ``max``), ``NORMAL`` (float32) y
      ``TEXCOORD_0`` (float32, convención de glTF: fila 0 de la textura = v 0, §4);
    - índices uint32 (B8);
    - material PBR con ``baseColorTexture``, ``metallicFactor`` 0,
      ``roughnessFactor`` 1 y ``doubleSided: false`` (B8);
    - la textura es el PNG de ``png_bytes``, en un ``bufferView`` con ``mimeType``
      ``image/png``. Ningún buffer ni imagen tiene ``uri``.

    El trozo BIN guarda, en este orden, posiciones, normales, UV, índices y el PNG,
    en little-endian. Cada ``bufferView`` empieza en un múltiplo de 4 bytes, y los
    dos trozos (JSON relleno con espacios y BIN con ceros) también miden un múltiplo
    de 4.
    """
    posiciones, normales, uv, caras = _arrays(m)
    indices = caras.reshape(-1)

    binario = bytearray()
    vistas: list[dict[str, int]] = []
    for datos, destino in (
        (posiciones.tobytes(), _ARRAY_BUFFER),
        (normales.tobytes(), _ARRAY_BUFFER),
        (uv.tobytes(), _ARRAY_BUFFER),
        (indices.tobytes(), _ELEMENT_ARRAY_BUFFER),
        (png_bytes(m.textura), None),
    ):
        binario += _relleno(len(binario), b"\0")
        vista = {"buffer": 0, "byteOffset": len(binario), "byteLength": len(datos)}
        if destino is not None:
            vista["target"] = destino
        vistas.append(vista)
        binario += datos
    binario += _relleno(len(binario), b"\0")

    vertices = len(posiciones)
    documento = {
        "asset": {"version": "2.0", "generator": GENERADOR},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                        "indices": 3,
                        "material": 0,
                        "mode": _TRIANGULOS,
                    }
                ]
            }
        ],
        "materials": [
            {
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 0},
                    "metallicFactor": 0.0,
                    "roughnessFactor": 1.0,
                },
                "doubleSided": False,
            }
        ],
        "textures": [{"sampler": 0, "source": 0}],
        "samplers": [
            {
                "magFilter": _LINEAR,
                "minFilter": _LINEAR_MIPMAP_LINEAR,
                "wrapS": _CLAMP_TO_EDGE,
                "wrapT": _CLAMP_TO_EDGE,
            }
        ],
        "images": [{"bufferView": 4, "mimeType": "image/png"}],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": _FLOAT,
                "count": vertices,
                "type": "VEC3",
                # float32 → float de Python es exacto, y json escribe el float con
                # repr, que vuelve al mismo valor: min y max coinciden con los datos.
                "min": posiciones.min(axis=0).tolist(),
                "max": posiciones.max(axis=0).tolist(),
            },
            {"bufferView": 1, "componentType": _FLOAT, "count": vertices, "type": "VEC3"},
            {"bufferView": 2, "componentType": _FLOAT, "count": vertices, "type": "VEC2"},
            {
                "bufferView": 3,
                "componentType": _UNSIGNED_INT,
                "count": indices.size,
                "type": "SCALAR",
            },
        ],
        "bufferViews": vistas,
        "buffers": [{"byteLength": len(binario)}],
    }
    texto = json.dumps(documento, separators=(",", ":"), allow_nan=False).encode("utf-8")
    texto += _relleno(len(texto), b" ")

    total = _CABECERA_GLB + _CABECERA_TROZO + len(texto) + _CABECERA_TROZO + len(binario)
    return b"".join(
        (
            struct.pack("<III", _MAGIA_GLB, _VERSION_GLB, total),
            struct.pack("<II", len(texto), _TROZO_JSON),
            texto,
            struct.pack("<II", len(binario), _TROZO_BIN),
            bytes(binario),
        )
    )


def obj_texto(m: ModeloFinal, nombre: str) -> str:
    """El modelo como Wavefront OBJ, con ``mtllib <nombre>.mtl`` (spec exportacion).

    Un ``v``, un ``vt`` y un ``vn`` por vértice, en el orden del glb, y una cara
    ``f a/a/a b/b/b c/c/c`` por triángulo, con índices desde 1. Los números llevan
    9 cifras significativas, que alcanzan para volver al mismo float32 (§4). El OBJ
    pone el origen de UV abajo a la izquierda, así que escribe ``vt u (1−v)``.

    Las referencias van sin carpetas, y las resuelve el lector junto al ``.obj``.
    """
    vertices, normales, uv32, caras = _arrays(m)
    uv = uv32.astype(np.float64)
    uv[:, 1] = 1.0 - uv[:, 1]  # en float64, sin el redondeo que agregaría float32

    lineas = [f"# {GENERADOR}", f"mtllib {nombre}.mtl"]
    lineas += _filas("v", vertices)
    lineas += _filas("vt", uv)
    lineas += _filas("vn", normales)
    lineas.append(f"usemtl {MATERIAL}")
    esquinas = (caras.astype(np.int64) + 1).tolist()  # el OBJ cuenta desde 1
    lineas += [f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}" for a, b, c in esquinas]
    return "\n".join(lineas) + "\n"


def mtl_texto(nombre: str) -> str:
    """El material del OBJ, con ``map_Kd <nombre>_textura.png`` (spec exportacion).

    Equivale al material del glb: la textura multiplicada por blanco (``Kd 1 1 1``),
    sin brillo especular (``Ks 0 0 0``, ``Ns 0``, ``illum 1``) y opaco (``d 1``).
    """
    lineas = (
        f"# {GENERADOR}",
        f"newmtl {MATERIAL}",
        "Kd 1 1 1",
        "Ks 0 0 0",
        "Ns 0",
        "d 1",
        "illum 1",
        f"map_Kd {nombre}{SUFIJO_TEXTURA}",
    )
    return "\n".join(lineas) + "\n"


def png_bytes(textura: npt.NDArray[np.uint8]) -> bytes:
    """La textura (R, R, 3) uint8 como PNG RGB de 8 bits.

    Pillow no escribe la fecha ni otros datos variables: la misma textura da siempre
    los mismos bytes, así el ``.glb`` y el ``_textura.png`` llevan el mismo PNG.
    """
    datos = np.ascontiguousarray(textura)
    if datos.dtype != np.uint8 or datos.ndim != 3 or datos.shape[2] != 3:
        raise ValueError(
            f"la textura debe ser (R, R, 3) uint8: llegó {datos.shape} {datos.dtype}"
        )
    salida = io.BytesIO()
    Image.fromarray(datos).save(salida, format="PNG")
    return salida.getvalue()


def _arrays(m: ModeloFinal) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Vértices, normales y UV float32, y caras uint32, en little-endian y contiguos.

    Lo comparten el glb y el OBJ, así los dos rechazan lo mismo: formas equivocadas,
    filas distintas entre vértices, normales y UV, una malla sin caras (glTF no admite
    un accesor con ``count`` 0) o un índice fuera de rango. El resto de las
    invariantes (finitos, normales unitarias, UV en [0, 1]) es de
    ``postproceso.validar_final`` (RNF-07), que corre antes de exportar.
    """
    vertices = _matriz(m.vertices, "<f4", 3, "vertices")
    normales = _matriz(m.normales, "<f4", 3, "normales")
    uv = _matriz(m.uv, "<f4", 2, "uv")
    # Un índice negativo pasa a uint32 como un número enorme: lo atrapa el rango.
    caras = _matriz(m.caras, "<u4", 3, "caras")
    if not len(vertices) == len(normales) == len(uv):
        raise ValueError(
            f"vertices, normales y uv deben tener las mismas filas: "
            f"{len(vertices)}, {len(normales)} y {len(uv)}"
        )
    if len(caras) == 0:
        raise ValueError("caras está vacío: no hay triángulos que exportar")
    if caras.max() >= len(vertices):
        raise ValueError(f"caras tiene un índice fuera de [0, {len(vertices)})")
    return vertices, normales, uv, caras


def _matriz(array: npt.ArrayLike, dtype: npt.DTypeLike, columnas: int, campo: str) -> np.ndarray:
    """``array`` como matriz contigua (N, ``columnas``) de ``dtype``.

    Un glb con una forma equivocada sería ilegible sin aviso: aquí falla.
    """
    datos = np.ascontiguousarray(array, dtype=dtype)
    if datos.ndim != 2 or datos.shape[1] != columnas:
        raise ValueError(f"{campo} debe ser (N, {columnas}): llegó {datos.shape}")
    return datos


def _filas(clave: str, valores: np.ndarray) -> list[str]:
    """Una línea ``clave x y [z]`` por fila, con 9 cifras significativas."""
    return [f"{clave} " + " ".join(f"{x:.9g}" for x in fila) for fila in valores.tolist()]


def _relleno(longitud: int, byte: bytes) -> bytes:
    """Los bytes ``byte`` que llevan ``longitud`` al siguiente múltiplo de 4."""
    return byte * (-longitud % 4)
