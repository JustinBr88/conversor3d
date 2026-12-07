"""Exportación (spec exportacion, RF-07; design §4, §7, A7 y B8).

- ``nombre_seguro`` (tarea 2.3, B4).
- La serialización en memoria (tarea 5.1): escenarios "Inspección del glb" y "glb
  contra obj". El glb se lee con un parser propio, que también comprueba la
  estructura binaria de glTF 2.0, y con trimesh como lector independiente.
- La publicación atómica (tarea 5.2, design §6.1 y B9): escenarios "Exportación por
  defecto", "Carpeta movida", "Falla a mitad de la escritura" y "Carpeta no
  escribible", más la reversión al fallar cada publicación. Las fallas se simulan
  con monkeypatch de ``_escribir``, ``os.replace``, ``os.remove`` y ``shutil.rmtree``,
  así las pruebas valen igual en Windows y en Linux (el CI).
"""

import dataclasses
import errno
import io
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

import numpy as np
import pytest
import trimesh
from PIL import Image

import conversor3d.exportacion as exportacion
from conversor3d import __version__
from conversor3d.errores import ErrorSalida
from conversor3d.exportacion import (
    GENERADOR,
    MATERIAL,
    NOMBRE_POR_DEFECTO,
    PREFIJO_TEMPORAL,
    SUFIJO_TEXTURA,
    exportar,
    glb_bytes,
    mtl_texto,
    nombre_seguro,
    obj_texto,
    png_bytes,
)
from conversor3d.tipos import Archivos, Malla, ModeloFinal

PESADAS = ("torch", "gradio", "mcp", "rembg", "transformers")

# Los cuatro archivos que la fase 5 arma con el nombre (spec exportacion).
SUFIJOS_SALIDA = (".glb", ".obj", ".mtl", "_textura.png")

# (ruta de entrada, nombre esperado). Las rutas con "\" o ":" en el nombre son
# PurePosixPath: en Windows no pueden existir, pero en Linux sí.
CASOS = [
    # El nombre base, sin la extensión ni las carpetas (spec exportacion).
    (Path("taza.jpg"), "taza"),
    (Path("fotos") / "taza.jpg", "taza"),
    (Path("foto.tar.jpg"), "foto.tar"),
    (Path("café ñandú.webp"), "café ñandú"),
    (Path("mi foto.png"), "mi foto"),
    # Caracteres no válidos en nombres de archivo de Windows → "_".
    (PurePosixPath('a<b>c:d"e|f?g*h.png'), "a_b_c_d_e_f_g_h"),
    (PurePosixPath("fotos/a\\b.jpg"), "a_b"),
    (PurePosixPath("a\tb\x01c\x1f.jpg"), "a_b_c_"),
    # Puntos o espacios finales → "_" (B4), uno por uno.
    (Path("foto..jpg"), "foto_"),
    (Path("foto .jpg"), "foto_"),
    (Path("foto. .jpg"), "foto__"),
    # Nombres reservados de Windows → sufijo "_" (B4), sin distinguir mayúsculas.
    (Path("CON.jpg"), "CON_"),
    (Path("con.png"), "con_"),
    (Path("Nul.webp"), "Nul_"),
    (Path("PRN.jpg"), "PRN_"),
    (Path("AUX.jpg"), "AUX_"),
    (Path("COM1.jpg"), "COM1_"),
    (Path("lpt9.jpg"), "lpt9_"),
    (Path("COM0.jpg"), "COM0_"),
    (Path("LPT0.jpg"), "LPT0_"),
    (Path("COM¹.jpg"), "COM¹_"),
    (Path("LPT³.jpg"), "LPT³_"),
    (Path("CONIN$.jpg"), "CONIN$_"),
    (Path("CONOUT$.jpg"), "CONOUT$_"),
    # Windows mira la parte anterior al primer punto: "NUL.tar.glb" equivale a NUL.
    (Path("NUL.tar.jpg"), "NUL_.tar"),
    (Path("con.v2.jpg"), "con_.v2"),
    # Un espacio final se reemplaza antes de mirar si es reservado.
    (Path("CON .jpg"), "CON_"),
    # Windows también quita los espacios antes del punto: "CON .v2" es CON.
    (Path("CON .v2.jpg"), "CON _.v2"),
    # Parecidos a los reservados que no lo son: quedan igual.
    (Path("CONSOLA.jpg"), "CONSOLA"),
    (Path("COM10.jpg"), "COM10"),
    (Path("LPT.jpg"), "LPT"),
    (Path("icon.jpg"), "icon"),
    (Path("ACON.jpg"), "ACON"),
    # Nombre vacío → "modelo" (B4).
    (PurePosixPath(""), NOMBRE_POR_DEFECTO),
    (PurePosixPath("."), NOMBRE_POR_DEFECTO),
    (PurePosixPath("fotos/"), "fotos"),
]


@pytest.mark.parametrize(("ruta", "esperado"), CASOS, ids=[str(r) for r, _ in CASOS])
def test_nombre_seguro(ruta: PurePath, esperado: str):
    assert nombre_seguro(ruta) == esperado


def test_nombre_por_defecto():
    assert NOMBRE_POR_DEFECTO == "modelo"


@pytest.mark.parametrize(("ruta", "_esperado"), CASOS, ids=[str(r) for r, _ in CASOS])
def test_los_archivos_de_salida_son_validos_en_windows(ruta: PurePath, _esperado: str):
    # Oráculo independiente: PureWindowsPath.is_reserved() de Python 3.12 (sin COM0
    # ni LPT0, que también son reservados) y las reglas de nombres de Windows.
    nombre = nombre_seguro(ruta)
    assert nombre
    assert not set(nombre) & set('<>:"/\\|?*')
    assert all(ord(c) >= 32 for c in nombre)
    assert not nombre.endswith((".", " "))
    for sufijo in SUFIJOS_SALIDA:
        assert not PureWindowsPath(nombre + sufijo).is_reserved(), nombre + sufijo


def test_nombre_seguro_es_idempotente():
    for ruta, _ in CASOS:
        nombre = nombre_seguro(ruta)
        assert nombre_seguro(PurePosixPath(nombre + ".jpg")) == nombre


def test_importar_exportacion_no_carga_dependencias_pesadas():
    # En un proceso aparte, como tests/test_humo.py (RNF-05).
    codigo = (
        "import sys, conversor3d.exportacion; "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == ""


# --- Serialización (tarea 5.1) ----------------------------------------------------

LADO_TEXTURA = 32  # px; chica para que las pruebas vayan rápido
COSTURAS = 10  # vértices duplicados con otro UV, como los que agrega xatlas
NOMBRE = "taza"

FIRMA_PNG = b"\x89PNG\r\n\x1a\n"
MAGIA_GLB = b"glTF"
TROZO_JSON = 0x4E4F534A
TROZO_BIN = 0x004E4942
FLOAT, UNSIGNED_INT = 5126, 5125
COMPONENTES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}
DTYPES = {FLOAT: np.dtype("<f4"), UNSIGNED_INT: np.dtype("<u4")}


def _modelo_sintetico(malla: Malla, semilla: int = 7) -> ModeloFinal:
    """Una icoesfera texturizada, desplazada del origen, con costuras de UV.

    Los UV caen en texeles exactos (i / (R − 1)) para que el muestreo no dependa de
    cómo redondea cada lector, e incluyen las esquinas 0 y 1. Los ``COSTURAS``
    primeros vértices se duplican con otro UV, y una de las esquinas que los usan
    pasa a la copia, como en un modelo desplegado con xatlas. Todos los vértices
    quedan referenciados, como en el modelo real.
    """
    rng = np.random.default_rng(semilla)
    vertices = malla.vertices * 0.37 + (0.1, 0.5, -0.2)
    normales = malla.vertices / np.linalg.norm(malla.vertices, axis=1, keepdims=True)
    n = len(vertices)
    vertices = np.vstack([vertices, vertices[:COSTURAS]])
    normales = np.vstack([normales, normales[:COSTURAS]])
    esquinas = malla.caras.reshape(-1).copy()
    for i in range(COSTURAS):  # cada vértice de la icoesfera está en 5 o 6 caras
        esquinas[np.flatnonzero(esquinas == i)[0]] = n + i
    caras = esquinas.reshape(-1, 3)
    assert np.unique(caras).size == len(vertices)
    uv = rng.integers(0, LADO_TEXTURA, (len(vertices), 2)) / (LADO_TEXTURA - 1)
    uv[:4] = ((0, 0), (1, 1), (0, 1), (1, 0))
    textura = rng.integers(0, 256, (LADO_TEXTURA, LADO_TEXTURA, 3), dtype=np.uint8)
    return ModeloFinal(
        vertices=vertices.astype(np.float32),
        normales=normales.astype(np.float32),
        uv=uv.astype(np.float32),
        caras=caras.astype(np.uint32),
        textura=textura,
    )


@pytest.fixture
def modelo(icosfera: Callable[..., Malla]) -> ModeloFinal:
    return _modelo_sintetico(icosfera(2))


def _leer_glb(datos: bytes) -> tuple[dict, bytes]:
    """Parser propio de GLB: (JSON, trozo BIN). Comprueba la estructura de glTF 2.0.

    Cabecera de 12 bytes, un trozo JSON relleno con espacios y un trozo BIN relleno
    con ceros, los dos alineados a 4 bytes y sin bytes sobrantes al final.
    """
    magia, version, longitud = struct.unpack_from("<4sII", datos, 0)
    assert (magia, version, longitud) == (MAGIA_GLB, 2, len(datos))
    largo_json, tipo_json = struct.unpack_from("<II", datos, 12)
    assert tipo_json == TROZO_JSON
    assert largo_json % 4 == 0
    texto = datos[20 : 20 + largo_json].decode("utf-8")
    documento, fin_json = json.JSONDecoder().raw_decode(texto)
    assert texto[fin_json:] == " " * (len(texto) - fin_json)  # relleno con espacios
    assert len(texto) - fin_json < 4
    inicio_bin = 20 + largo_json
    largo_bin, tipo_bin = struct.unpack_from("<II", datos, inicio_bin)
    assert tipo_bin == TROZO_BIN
    assert largo_bin % 4 == 0
    assert inicio_bin + 8 + largo_bin == len(datos)
    binario = datos[inicio_bin + 8 :]
    fin_vistas = max(v.get("byteOffset", 0) + v["byteLength"] for v in documento["bufferViews"])
    assert binario[fin_vistas:] == b"\0" * (len(binario) - fin_vistas)  # relleno con ceros
    assert len(binario) - fin_vistas < 4
    return documento, binario


def _vista(documento: dict, binario: bytes, indice: int) -> bytes:
    vista = documento["bufferViews"][indice]
    inicio = vista.get("byteOffset", 0)
    return binario[inicio : inicio + vista["byteLength"]]


def _accesor(documento: dict, binario: bytes, indice: int) -> np.ndarray:
    """Los datos de un accesor, como (count, componentes), comprobando la alineación."""
    accesor = documento["accessors"][indice]
    dtype = DTYPES[accesor["componentType"]]
    componentes = COMPONENTES[accesor["type"]]
    vista = documento["bufferViews"][accesor["bufferView"]]
    desplazamiento = vista.get("byteOffset", 0) + accesor.get("byteOffset", 0)
    assert desplazamiento % dtype.itemsize == 0
    assert "byteStride" not in vista  # datos contiguos, uno por vista
    cantidad = accesor["count"] * componentes
    datos = np.frombuffer(binario, dtype=dtype, count=cantidad, offset=desplazamiento)
    assert desplazamiento + datos.nbytes <= vista.get("byteOffset", 0) + vista["byteLength"]
    return datos.reshape(accesor["count"], componentes)


def _primitivo(documento: dict) -> dict:
    (malla,) = documento["meshes"]
    (primitivo,) = malla["primitives"]
    return primitivo


def _imagen_de_color_base(documento: dict) -> dict:
    (material,) = documento["materials"]
    textura = documento["textures"][material["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
    return documento["images"][textura["source"]]


def _png_a_array(datos: bytes) -> np.ndarray:
    assert datos.startswith(FIRMA_PNG)
    with Image.open(io.BytesIO(datos)) as imagen:
        assert imagen.format == "PNG"
        assert imagen.mode == "RGB"
        return np.asarray(imagen).copy()


def _leer_obj(texto: str) -> dict[str, list]:
    """Parser propio de OBJ: solo las claves que escribe ``obj_texto``."""
    datos: dict[str, list] = {"v": [], "vt": [], "vn": [], "f": [], "mtllib": [], "usemtl": []}
    for linea in texto.splitlines():
        if linea.startswith("#"):
            continue
        clave, _, resto = linea.partition(" ")
        if clave in ("mtllib", "usemtl"):
            datos[clave].append(resto)
        elif clave == "f":
            datos["f"].append([[int(i) for i in esquina.split("/")] for esquina in resto.split()])
        else:
            datos[clave].append([float(x) for x in resto.split()])
    return datos


def _leer_mtl(texto: str) -> dict[str, str]:
    """Clave → resto de la línea; el MTL tiene un solo material."""
    lineas = (linea for linea in texto.splitlines() if not linea.startswith("#"))
    return dict(linea.partition(" ")[::2] for linea in lineas)


def _color_en(textura: np.ndarray, u: np.ndarray, fila: np.ndarray) -> np.ndarray:
    """Color del texel más cercano a (u, fila), con la fila contada desde arriba (glTF)."""
    alto, ancho = textura.shape[:2]
    x = np.rint(np.asarray(u, np.float64) * (ancho - 1)).astype(np.int64)
    y = np.rint(np.asarray(fila, np.float64) * (alto - 1)).astype(np.int64)
    return textura[y, x]


def _escribir_archivos(m: ModeloFinal, carpeta: Path, nombre: str = NOMBRE) -> Path:
    """Escribe los cuatro archivos como ``exportar`` (5.2), pero sin staging: bytes, sin CRLF."""
    (carpeta / f"{nombre}.glb").write_bytes(glb_bytes(m))
    (carpeta / f"{nombre}.obj").write_bytes(obj_texto(m, nombre).encode("utf-8"))
    (carpeta / f"{nombre}.mtl").write_bytes(mtl_texto(nombre).encode("utf-8"))
    (carpeta / f"{nombre}{SUFIJO_TEXTURA}").write_bytes(png_bytes(m.textura))
    return carpeta


def _malla_trimesh(fuente: Path | io.BytesIO, **opciones: object) -> trimesh.Trimesh:
    escena = trimesh.load_scene(fuente, process=False, **opciones)
    (malla,) = escena.geometry.values()
    return malla


# --- Escenario "Inspección del glb" ------------------------------------------------


def test_glb_estructura_binaria(modelo: ModeloFinal):
    datos = glb_bytes(modelo)
    documento, binario = _leer_glb(datos)
    assert documento["asset"] == {"version": "2.0", "generator": f"conversor3d {__version__}"}
    assert GENERADOR == f"conversor3d {__version__}"
    (buffer,) = documento["buffers"]
    assert buffer["byteLength"] == len(binario)
    for vista in documento["bufferViews"]:
        assert vista["buffer"] == 0
        assert vista["byteOffset"] % 4 == 0
        assert vista["byteOffset"] + vista["byteLength"] <= len(binario)


def test_glb_vistas_sin_solaparse_y_relleno_con_ceros(modelo: ModeloFinal):
    documento, binario = _leer_glb(glb_bytes(modelo))
    vistas = documento["bufferViews"]
    tramos = sorted((v["byteOffset"], v["byteOffset"] + v["byteLength"]) for v in vistas)
    for (_, fin), (inicio, _) in zip(tramos, tramos[1:]):
        assert fin <= inicio
        assert binario[fin:inicio] == b"\0" * (inicio - fin)
    assert binario[tramos[-1][1] :] == b"\0" * (len(binario) - tramos[-1][1])


def test_glb_rellenos_de_todos_los_largos(modelo: ModeloFinal, monkeypatch: pytest.MonkeyPatch):
    # Alargar el generador y el PNG byte a byte hace que cada trozo necesite de 0 a 3
    # bytes de relleno. _leer_glb comprueba espacios en el JSON y ceros en el BIN.
    png = png_bytes(modelo.textura)
    rellenos_json, rellenos_bin = set(), set()
    for alargar in range(8):
        extra = b"\1" * alargar
        monkeypatch.setattr(exportacion, "GENERADOR", GENERADOR + "x" * alargar)
        monkeypatch.setattr(exportacion, "png_bytes", lambda _textura, extra=extra: png + extra)
        datos = glb_bytes(modelo)
        documento, binario = _leer_glb(datos)
        texto = datos[20 : 20 + struct.unpack_from("<I", datos, 12)[0]]
        rellenos_json.add(len(texto) - len(texto.rstrip(b" ")))
        fin = max(v["byteOffset"] + v["byteLength"] for v in documento["bufferViews"])
        rellenos_bin.add(len(binario) - fin)
    assert rellenos_json == rellenos_bin == {0, 1, 2, 3}


def test_glb_una_malla_con_sus_atributos(modelo: ModeloFinal):
    documento, _ = _leer_glb(glb_bytes(modelo))
    assert documento["scenes"][documento["scene"]] == {"nodes": [0]}
    assert documento["nodes"] == [{"mesh": 0}]
    primitivo = _primitivo(documento)
    assert set(primitivo["attributes"]) == {"POSITION", "NORMAL", "TEXCOORD_0"}
    assert primitivo.get("mode", 4) == 4
    accesores = documento["accessors"]
    for atributo, tipo in (("POSITION", "VEC3"), ("NORMAL", "VEC3"), ("TEXCOORD_0", "VEC2")):
        accesor = accesores[primitivo["attributes"][atributo]]
        assert (accesor["componentType"], accesor["type"]) == (FLOAT, tipo)
        assert accesor["count"] == len(modelo.vertices)
    indices = accesores[primitivo["indices"]]
    assert (indices["componentType"], indices["type"]) == (UNSIGNED_INT, "SCALAR")  # B8
    assert indices["count"] == modelo.caras.size
    vistas = documento["bufferViews"]
    assert vistas[indices["bufferView"]]["target"] == 34963
    for indice in primitivo["attributes"].values():
        assert vistas[accesores[indice]["bufferView"]]["target"] == 34962


def test_glb_datos_iguales_al_modelo(modelo: ModeloFinal):
    documento, binario = _leer_glb(glb_bytes(modelo))
    primitivo = _primitivo(documento)
    atributos = primitivo["attributes"]
    for atributo, esperado in (
        ("POSITION", modelo.vertices),
        ("NORMAL", modelo.normales),
        ("TEXCOORD_0", modelo.uv),
    ):
        np.testing.assert_array_equal(_accesor(documento, binario, atributos[atributo]), esperado)
    indices = _accesor(documento, binario, primitivo["indices"]).reshape(-1, 3)
    np.testing.assert_array_equal(indices, modelo.caras)


def test_glb_min_y_max_de_posiciones_exactos(modelo: ModeloFinal):
    documento, _ = _leer_glb(glb_bytes(modelo))
    posicion = documento["accessors"][_primitivo(documento)["attributes"]["POSITION"]]
    # Igualdad exacta, como la exige el glTF Validator (ACCESSOR_MIN_MISMATCH).
    assert posicion["min"] == modelo.vertices.min(axis=0).tolist()
    assert posicion["max"] == modelo.vertices.max(axis=0).tolist()


def test_glb_material_pbr(modelo: ModeloFinal):
    documento, _ = _leer_glb(glb_bytes(modelo))
    assert _primitivo(documento)["material"] == 0
    (material,) = documento["materials"]
    pbr = material["pbrMetallicRoughness"]
    assert pbr["metallicFactor"] == 0
    assert pbr["roughnessFactor"] == 1
    assert pbr.get("baseColorFactor", [1, 1, 1, 1]) == [1, 1, 1, 1]
    assert material["doubleSided"] is False  # B8, escrito aunque sea el valor por defecto


def test_glb_textura_png_embebida_sin_uri(modelo: ModeloFinal):
    documento, binario = _leer_glb(glb_bytes(modelo))
    imagen = _imagen_de_color_base(documento)
    assert imagen["mimeType"] == "image/png"
    assert "bufferView" in imagen
    assert all("uri" not in buffer for buffer in documento["buffers"])
    assert all("uri" not in imagen for imagen in documento["images"])
    assert "target" not in documento["bufferViews"][imagen["bufferView"]]
    png = _vista(documento, binario, imagen["bufferView"])
    assert png == png_bytes(modelo.textura)
    np.testing.assert_array_equal(_png_a_array(png), modelo.textura)


def test_glb_leido_con_trimesh(modelo: ModeloFinal):
    # Lector independiente: trimesh (spec, "se lee con un lector glTF").
    malla = _malla_trimesh(io.BytesIO(glb_bytes(modelo)), file_type="glb")
    np.testing.assert_array_equal(malla.vertices, modelo.vertices)
    np.testing.assert_array_equal(malla.faces, modelo.caras)
    np.testing.assert_array_equal(malla.vertex_normals, modelo.normales)
    # trimesh lleva el UV a la convención del OBJ al leer glTF: v → 1 − v.
    np.testing.assert_allclose(malla.visual.uv[:, 0], modelo.uv[:, 0], rtol=0, atol=1e-7)
    np.testing.assert_allclose(malla.visual.uv[:, 1], 1 - modelo.uv[:, 1], rtol=0, atol=1e-7)
    material = malla.visual.material
    assert isinstance(material, trimesh.visual.material.PBRMaterial)
    assert material.metallicFactor == 0
    assert material.roughnessFactor == 1
    assert material.doubleSided is False
    textura = np.asarray(material.baseColorTexture.convert("RGB"))
    np.testing.assert_array_equal(textura, modelo.textura)


def test_glb_indices_mayores_que_uint16():
    # Con más de 65 535 vértices, uint16 no alcanza: los índices tienen que ser uint32.
    n = 70_000
    rng = np.random.default_rng(3)
    vertices = rng.random((n, 3), dtype=np.float32)
    normales = np.tile(np.array([0, 0, 1], np.float32), (n, 1))
    caras = np.array([[0, 69_999, 65_536], [65_535, 1, 69_998]], dtype=np.uint32)
    modelo = ModeloFinal(vertices, normales, np.zeros((n, 2), np.float32), caras,
                         np.zeros((4, 4, 3), np.uint8))  # fmt: skip
    documento, binario = _leer_glb(glb_bytes(modelo))
    indices = _accesor(documento, binario, _primitivo(documento)["indices"]).reshape(-1, 3)
    np.testing.assert_array_equal(indices, caras)


def test_glb_es_determinista(modelo: ModeloFinal):
    # Las tres puertas tienen que dar el mismo archivo (paridad, tarea 7.x).
    assert glb_bytes(modelo) == glb_bytes(modelo)


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("vertices", np.zeros((5, 2), np.float32)),
        ("normales", np.zeros((3, 3), np.float32)),
        ("uv", np.zeros((5, 3), np.float32)),
        ("caras", np.zeros((4,), np.uint32)),
        ("textura", np.zeros((4, 4), np.uint8)),
    ],
)
def test_glb_rechaza_formas_equivocadas(campo: str, valor: np.ndarray):
    with pytest.raises(ValueError, match=campo):
        glb_bytes(_modelo_minimo(**{campo: valor}))


def _modelo_minimo(**cambios: np.ndarray) -> ModeloFinal:
    """Un triángulo de 5 vértices (dos sin usar), con los campos de ``cambios``."""
    campos = {
        "vertices": np.zeros((5, 3), np.float32),
        "normales": np.zeros((5, 3), np.float32),
        "uv": np.zeros((5, 2), np.float32),
        "caras": np.array([[0, 1, 2]], np.uint32),
        "textura": np.zeros((4, 4, 3), np.uint8),
    } | cambios
    return ModeloFinal(**campos)


@pytest.mark.parametrize(
    ("cambios", "mensaje"),
    [
        ({"uv": np.zeros((4, 2), np.float32)}, "mismas filas"),
        ({"normales": np.zeros((6, 3), np.float32)}, "mismas filas"),
        ({"caras": np.zeros((0, 3), np.uint32)}, "vacío"),
        ({"caras": np.array([[0, 1, 5]], np.uint32)}, "fuera de"),
        ({"caras": np.array([[0, 1, -1]], np.int64)}, "fuera de"),
    ],
    ids=["uv-corto", "normales-largo", "sin-caras", "indice-5", "indice-negativo"],
)
@pytest.mark.parametrize(
    "serializar", [glb_bytes, lambda m: obj_texto(m, NOMBRE)], ids=["glb", "obj"]
)
def test_glb_y_obj_rechazan_lo_mismo(serializar, cambios: dict, mensaje: str):
    # Los dos formatos describen el mismo modelo: ninguno escribe uno inválido.
    with pytest.raises(ValueError, match=mensaje):
        serializar(_modelo_minimo(**cambios))


# --- OBJ, MTL y PNG ----------------------------------------------------------------


def test_obj_cabecera_y_referencia_al_mtl(modelo: ModeloFinal):
    texto = obj_texto(modelo, NOMBRE)
    lineas = texto.split("\n")
    assert lineas[:2] == [f"# {GENERADOR}", f"mtllib {NOMBRE}.mtl"]
    assert texto.endswith("\n")
    assert "\r" not in texto
    obj = _leer_obj(texto)
    assert obj["mtllib"] == [f"{NOMBRE}.mtl"]  # relativa y sin carpetas
    assert obj["usemtl"] == [MATERIAL]
    assert lineas.index(f"usemtl {MATERIAL}") < next(
        i for i, linea in enumerate(lineas) if linea.startswith("f ")
    )


def test_obj_un_vertice_por_fila_del_modelo(modelo: ModeloFinal):
    obj = _leer_obj(obj_texto(modelo, NOMBRE))
    assert len(obj["v"]) == len(obj["vt"]) == len(obj["vn"]) == len(modelo.vertices)
    caras = np.array(obj["f"])  # (M, 3 esquinas, v/vt/vn)
    assert caras.shape == (len(modelo.caras), 3, 3)
    # v, vt y vn usan el mismo índice, desde 1: el vértice i del glb es el i del OBJ.
    np.testing.assert_array_equal(caras[..., 0], caras[..., 1])
    np.testing.assert_array_equal(caras[..., 0], caras[..., 2])
    np.testing.assert_array_equal(caras[..., 0] - 1, modelo.caras)


def test_obj_nueve_cifras_significativas_vuelven_al_float32(modelo: ModeloFinal):
    texto = obj_texto(modelo, NOMBRE)
    for clave, esperado in (("v", modelo.vertices), ("vn", modelo.normales)):
        filas = [linea.split()[1:] for linea in texto.splitlines() if linea.startswith(clave + " ")]
        for fila in filas:
            for numero in fila:
                cifras = numero.lstrip("-").split("e")[0].replace(".", "").lstrip("0")
                assert len(cifras) <= 9, numero
        leido = np.array(filas, dtype=np.float64).astype(np.float32)
        np.testing.assert_array_equal(leido, esperado)  # sin pérdida (design §4)


def test_obj_vt_invierte_v(modelo: ModeloFinal):
    obj = _leer_obj(obj_texto(modelo, NOMBRE))
    vt = np.array(obj["vt"])
    np.testing.assert_allclose(vt[:, 0], modelo.uv[:, 0], rtol=0, atol=1e-7)
    np.testing.assert_allclose(vt[:, 1], 1 - modelo.uv[:, 1].astype(np.float64), rtol=0, atol=1e-7)


def test_mtl_material_y_textura(modelo: ModeloFinal):
    texto = mtl_texto(NOMBRE)
    assert texto.endswith("\n")
    assert "\r" not in texto
    mtl = _leer_mtl(texto)
    assert mtl["newmtl"] == MATERIAL == _leer_obj(obj_texto(modelo, NOMBRE))["usemtl"][0]
    assert mtl["map_Kd"] == f"{NOMBRE}_textura.png"  # relativa y sin carpetas
    assert mtl["Kd"] == "1 1 1"
    assert mtl["d"] == "1"


def test_png_conserva_la_textura(modelo: ModeloFinal):
    datos = png_bytes(modelo.textura)
    np.testing.assert_array_equal(_png_a_array(datos), modelo.textura)
    assert png_bytes(modelo.textura) == datos  # determinista: sin fecha ni metadatos


def test_png_acepta_una_vista_no_contigua(modelo: ModeloFinal):
    vista = modelo.textura[:, ::-1]
    np.testing.assert_array_equal(_png_a_array(png_bytes(vista)), vista)


@pytest.mark.parametrize(
    "textura",
    [
        np.zeros((4, 4), np.uint8),
        np.zeros((4, 4, 4), np.uint8),
        np.zeros((4, 4, 3), np.float32),
    ],
    ids=["gris", "rgba", "float"],
)
def test_png_rechaza_lo_que_no_es_rgb_uint8(textura: np.ndarray):
    with pytest.raises(ValueError, match="textura"):
        png_bytes(textura)


# --- Escenario "glb contra obj" -----------------------------------------------------


def test_glb_contra_obj(modelo: ModeloFinal, tmp_path: Path):
    carpeta = _escribir_archivos(modelo, tmp_path)
    documento, binario = _leer_glb((carpeta / f"{NOMBRE}.glb").read_bytes())
    primitivo = _primitivo(documento)
    obj = _leer_obj((carpeta / f"{NOMBRE}.obj").read_text(encoding="utf-8"))

    # Triángulos.
    caras_glb = _accesor(documento, binario, primitivo["indices"]).reshape(-1, 3)
    caras_obj = np.array(obj["f"])[..., 0] - 1
    assert len(caras_glb) == len(caras_obj) == len(modelo.caras)
    np.testing.assert_array_equal(caras_glb, caras_obj)

    # Posiciones (tolerancia 1e-6) y normales.
    posiciones_glb = _accesor(documento, binario, primitivo["attributes"]["POSITION"])
    np.testing.assert_allclose(np.array(obj["v"]), posiciones_glb, rtol=0, atol=1e-6)
    normales_glb = _accesor(documento, binario, primitivo["attributes"]["NORMAL"])
    np.testing.assert_allclose(np.array(obj["vn"]), normales_glb, rtol=0, atol=1e-6)

    # Textura píxel a píxel: la del glb contra la que nombra el MTL del OBJ.
    (mtllib,) = obj["mtllib"]
    mtl = _leer_mtl((carpeta / mtllib).read_text(encoding="utf-8"))
    textura_obj = _png_a_array((carpeta / mtl["map_Kd"]).read_bytes())
    imagen = _imagen_de_color_base(documento)
    textura_glb = _png_a_array(_vista(documento, binario, imagen["bufferView"]))
    np.testing.assert_array_equal(textura_obj, textura_glb)

    # Color muestreado en el UV de cada vértice, cada formato con su convención.
    uv_glb = _accesor(documento, binario, primitivo["attributes"]["TEXCOORD_0"])
    vt = np.array(obj["vt"])
    color_glb = _color_en(textura_glb, uv_glb[:, 0], uv_glb[:, 1])  # fila 0 = v 0
    color_obj = _color_en(textura_obj, vt[:, 0], 1 - vt[:, 1])  # origen abajo
    np.testing.assert_array_equal(color_glb, color_obj)
    esperado = _color_en(modelo.textura, modelo.uv[:, 0], modelo.uv[:, 1])
    np.testing.assert_array_equal(color_glb, esperado)


def test_glb_contra_obj_con_trimesh(modelo: ModeloFinal, tmp_path: Path):
    # Lector independiente: trimesh resuelve mtllib y map_Kd desde la carpeta del OBJ.
    carpeta = _escribir_archivos(modelo, tmp_path)
    glb = _malla_trimesh(carpeta / f"{NOMBRE}.glb")
    obj = _malla_trimesh(carpeta / f"{NOMBRE}.obj")
    assert len(glb.faces) == len(obj.faces) == len(modelo.caras)
    np.testing.assert_array_equal(glb.faces, obj.faces)
    np.testing.assert_allclose(obj.vertices, glb.vertices, rtol=0, atol=1e-6)
    np.testing.assert_array_equal(obj.vertices.astype(np.float32), glb.vertices.astype(np.float32))
    np.testing.assert_array_equal(
        np.asarray(obj.visual.material.image.convert("RGB")),
        np.asarray(glb.visual.material.baseColorTexture.convert("RGB")),
    )
    color_glb = glb.visual.to_color().vertex_colors
    color_obj = obj.visual.to_color().vertex_colors
    np.testing.assert_array_equal(color_glb, color_obj)
    esperado = _color_en(modelo.textura, modelo.uv[:, 0], modelo.uv[:, 1])
    np.testing.assert_array_equal(color_glb[:, :3], esperado)


def test_obj_con_espacios_en_el_nombre(modelo: ModeloFinal, tmp_path: Path):
    # nombre_seguro conserva los espacios ("mi foto"): trimesh lee mtllib y map_Kd hasta
    # el fin de línea. Otros lectores que separan por espacios quedan sin verificar.
    nombre = nombre_seguro(Path("mi foto.png"))
    carpeta = _escribir_archivos(modelo, tmp_path, nombre)
    obj = _malla_trimesh(carpeta / f"{nombre}.obj")
    textura = np.asarray(obj.visual.material.image.convert("RGB"))
    np.testing.assert_array_equal(textura, modelo.textura)


# --- Publicación atómica (tarea 5.2) ------------------------------------------------

ARCHIVOS = tuple(f"{NOMBRE}{sufijo}" for sufijo in SUFIJOS_SALIDA)  # en orden de publicación
ERROR_EN_USO = "el archivo está abierto en otro programa"


def _foto(carpeta: Path) -> dict[str, bytes | None]:
    """Todo lo que hay bajo ``carpeta``, también lo oculto: ruta relativa → bytes.

    Las carpetas valen ``None``. Comparar dos fotos comprueba a la vez el contenido,
    que no haya archivos nuevos y que no quede ninguna carpeta ``.conversor3d-*``.
    """
    foto: dict[str, bytes | None] = {}
    for raiz, carpetas, archivos in os.walk(carpeta):
        for nombre in carpetas:
            foto[(Path(raiz) / nombre).relative_to(carpeta).as_posix()] = None
        for nombre in archivos:
            ruta = Path(raiz) / nombre
            foto[ruta.relative_to(carpeta).as_posix()] = ruta.read_bytes()
    return foto


def _temporales(carpeta: Path) -> list[str]:
    return [nombre for nombre in os.listdir(carpeta) if nombre.startswith(PREFIJO_TEMPORAL)]


def _esperados(m: ModeloFinal, nombre: str = NOMBRE) -> dict[str, bytes]:
    """Los cuatro archivos que publica ``exportar``, con su contenido exacto."""
    return {
        f"{nombre}.glb": glb_bytes(m),
        f"{nombre}.obj": obj_texto(m, nombre).encode("utf-8"),
        f"{nombre}.mtl": mtl_texto(nombre).encode("utf-8"),
        f"{nombre}{SUFIJO_TEXTURA}": png_bytes(m.textura),
    }


def _anteriores(carpeta: Path, *archivos: str) -> dict[str, bytes | None]:
    """Crea ``carpeta`` con una versión anterior de cada archivo y devuelve su foto."""
    carpeta.mkdir(parents=True, exist_ok=True)
    for archivo in archivos:
        (carpeta / archivo).write_bytes(f"{archivo} anterior".encode())
    return _foto(carpeta)


def _replace_que_falla(
    monkeypatch: pytest.MonkeyPatch, *fallos: int, error: BaseException | None = None
) -> list[tuple[str, str]]:
    """Cambia ``os.replace`` por uno que falla en las llamadas ``fallos`` (desde 1).

    Devuelve las llamadas como (origen, archivo): "staging" al publicar y "respaldo"
    al revertir. El error por defecto es el de Windows con un archivo abierto.
    """
    original = os.replace
    llamadas: list[tuple[str, str]] = []

    def falso(origen: os.PathLike[str], destino: os.PathLike[str]) -> None:
        ruta = Path(origen)
        llamadas.append(("respaldo" if ruta.parent.name == "respaldo" else "staging", ruta.name))
        if len(llamadas) in fallos:
            raise error if error is not None else PermissionError(errno.EACCES, ERROR_EN_USO)
        original(origen, destino)

    monkeypatch.setattr(exportacion.os, "replace", falso)
    return llamadas


def _rmtree_que_falla(monkeypatch: pytest.MonkeyPatch, veces: int | None = None) -> list[Path]:
    """Cambia ``shutil.rmtree`` por uno que falla ``veces`` veces (``None``: siempre)."""
    original = shutil.rmtree
    llamadas: list[Path] = []

    def falso(ruta: Path, *args: object, **opciones: object) -> None:
        llamadas.append(Path(ruta))
        if veces is None or len(llamadas) <= veces:
            raise PermissionError(errno.EACCES, "lo usa otro proceso")
        original(ruta, *args, **opciones)

    monkeypatch.setattr(exportacion.shutil, "rmtree", falso)
    monkeypatch.setattr(exportacion.time, "sleep", lambda _segundos: None)
    return llamadas


def _mkdtemp_que_falla(monkeypatch: pytest.MonkeyPatch) -> None:
    def falso(*_args: object, **_opciones: object) -> str:
        raise PermissionError(errno.EACCES, "permiso denegado")

    monkeypatch.setattr(exportacion.tempfile, "mkdtemp", falso)


# --- Escenario "Exportación por defecto" ---------------------------------------------


def test_exportacion_por_defecto(modelo: ModeloFinal, tmp_path: Path):
    # taza.jpg con textura de 1024 px, exportado a out/, donde ya hay un archivo ajeno.
    textura = np.random.default_rng(3).integers(0, 256, (1024, 1024, 3), dtype=np.uint8)
    m = dataclasses.replace(modelo, textura=textura)
    nombre = nombre_seguro(Path("taza.jpg"))
    salida = tmp_path / "out"
    salida.mkdir()
    (salida / "notas.txt").write_bytes(b"notas del usuario\r\n")

    archivos = exportar(m, salida, nombre)

    assert _foto(salida) == {"notas.txt": b"notas del usuario\r\n", **_esperados(m, nombre)}
    carpeta = salida.resolve()
    assert archivos == Archivos(
        glb=carpeta / "taza.glb",
        obj=carpeta / "taza.obj",
        mtl=carpeta / "taza.mtl",
        textura=carpeta / "taza_textura.png",
    )


def test_los_textos_se_escriben_con_saltos_de_linea_unix(modelo: ModeloFinal, tmp_path: Path):
    # En Windows, write_text cambiaría "\n" por "\r\n" (hallazgo de la 5.1).
    archivos = exportar(modelo, tmp_path, NOMBRE)
    for ruta in (archivos.obj, archivos.mtl):
        assert b"\r" not in ruta.read_bytes()


def test_rutas_absolutas_con_una_salida_relativa(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.chdir(tmp_path)
    archivos = exportar(modelo, Path("out"), NOMBRE)
    rutas = (archivos.glb, archivos.obj, archivos.mtl, archivos.textura)
    assert all(ruta.is_absolute() and ruta.is_file() for ruta in rutas)
    assert rutas == tuple((tmp_path / "out").resolve() / archivo for archivo in ARCHIVOS)


def test_crea_la_carpeta_con_sus_padres(modelo: ModeloFinal, tmp_path: Path):
    salida = tmp_path / "a" / "b" / "out"
    exportar(modelo, salida, NOMBRE)
    assert _foto(salida) == _esperados(modelo)


def test_reemplaza_los_archivos_anteriores(modelo: ModeloFinal, tmp_path: Path):
    salida = tmp_path / "out"
    _anteriores(salida, *ARCHIVOS)
    exportar(modelo, salida, NOMBRE)
    assert _foto(salida) == _esperados(modelo)


def test_carpeta_y_nombre_con_espacios(modelo: ModeloFinal, tmp_path: Path):
    # nombre_seguro conserva los espacios y el "#" (B4, decisión del Director del 6-dic).
    nombre = nombre_seguro(Path("mi taza #2.jpg"))
    salida = tmp_path / "mis modelos" / "salida 1"
    archivos = exportar(modelo, salida, nombre)
    assert _foto(salida) == _esperados(modelo, nombre)
    assert archivos.obj == salida.resolve() / "mi taza #2.obj"
    textura = _malla_trimesh(archivos.obj).visual.material.image.convert("RGB")
    np.testing.assert_array_equal(np.asarray(textura), modelo.textura)


# --- Escenario "Carpeta movida" ------------------------------------------------------


def test_carpeta_movida(modelo: ModeloFinal, tmp_path: Path):
    archivos = exportar(modelo, tmp_path / "out", NOMBRE)
    otra = tmp_path / "otra carpeta"
    otra.mkdir()
    for ruta in (archivos.glb, archivos.obj, archivos.mtl, archivos.textura):
        shutil.copy2(ruta, otra)
    shutil.rmtree(tmp_path / "out")  # nada puede seguir apuntando a la carpeta original

    obj = _leer_obj((otra / f"{NOMBRE}.obj").read_text(encoding="utf-8"))
    assert obj["mtllib"] == [f"{NOMBRE}.mtl"]  # relativas y sin carpetas
    assert _leer_mtl((otra / f"{NOMBRE}.mtl").read_text(encoding="utf-8"))["map_Kd"] == (
        f"{NOMBRE}{SUFIJO_TEXTURA}"
    )
    # trimesh resuelve el material y la textura desde la carpeta nueva.
    malla_obj = _malla_trimesh(otra / f"{NOMBRE}.obj")
    textura_obj = np.asarray(malla_obj.visual.material.image.convert("RGB"))
    np.testing.assert_array_equal(textura_obj, modelo.textura)
    malla_glb = _malla_trimesh(otra / f"{NOMBRE}.glb")
    textura_glb = np.asarray(malla_glb.visual.material.baseColorTexture.convert("RGB"))
    np.testing.assert_array_equal(textura_glb, modelo.textura)


# --- Escenario "Falla a mitad de la escritura" ---------------------------------------


@pytest.mark.parametrize("sufijo", SUFIJOS_SALIDA)
def test_falla_a_mitad_de_la_escritura(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sufijo: str
):
    # La spec simula la falla en el .obj; aquí también en cada uno de los otros.
    salida = tmp_path / "out"
    antes = _anteriores(salida, f"{NOMBRE}.glb")
    original = exportacion._escribir

    def falso(ruta: Path, datos: bytes) -> None:
        if ruta.name == f"{NOMBRE}{sufijo}":
            ruta.write_bytes(datos[: len(datos) // 2])  # queda truncado en el staging
            raise OSError(errno.ENOSPC, "no queda espacio en el disco")
        original(ruta, datos)

    monkeypatch.setattr(exportacion, "_escribir", falso)
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    assert str(fallo.value) == (
        f"no se puede escribir en {salida.resolve() / f'{NOMBRE}{sufijo}'}: "
        "no queda espacio en el disco"
    )
    assert _foto(salida) == antes  # el .glb anterior, intacto, y ningún temporal


def test_falla_del_fsync(modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    salida = tmp_path / "out"
    antes = _anteriores(salida, *ARCHIVOS)

    def falso(_descriptor: int) -> None:
        raise OSError(errno.EIO, "error de entrada/salida")

    monkeypatch.setattr(exportacion.os, "fsync", falso)
    with pytest.raises(ErrorSalida, match="error de entrada/salida"):
        exportar(modelo, salida, NOMBRE)
    assert _foto(salida) == antes


def test_cada_archivo_llega_al_disco_antes_de_publicarse(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    eventos: list[str] = []
    fsync, replace = os.fsync, os.replace

    def fsync_falso(descriptor: int) -> None:
        eventos.append("fsync")
        fsync(descriptor)

    def replace_falso(origen: os.PathLike[str], destino: os.PathLike[str]) -> None:
        eventos.append("replace")
        replace(origen, destino)

    monkeypatch.setattr(exportacion.os, "fsync", fsync_falso)
    monkeypatch.setattr(exportacion.os, "replace", replace_falso)
    exportar(modelo, tmp_path / "out", NOMBRE)
    # Después puede venir el fsync de la carpeta, que Windows no permite.
    assert eventos[:8] == ["fsync"] * 4 + ["replace"] * 4


def test_sincronizar_la_carpeta_nunca_falla(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    exportacion._sincronizar_carpeta(tmp_path)  # en Windows, os.open no abre carpetas
    exportacion._sincronizar_carpeta(tmp_path / "no existe")

    def falso(_descriptor: int) -> None:
        raise OSError(errno.EINVAL, "no admitido")

    monkeypatch.setattr(exportacion.os, "fsync", falso)
    exportacion._sincronizar_carpeta(tmp_path)


def test_un_error_al_serializar_no_toca_el_disco(tmp_path: Path):
    with pytest.raises(ValueError, match="vacío"):
        exportar(_modelo_minimo(caras=np.zeros((0, 3), np.uint32)), tmp_path / "out", NOMBRE)
    assert _foto(tmp_path) == {}


@pytest.mark.parametrize("nombre", ["", "fotos/taza", "..\\taza"])
def test_rechaza_un_nombre_con_carpetas(modelo: ModeloFinal, tmp_path: Path, nombre: str):
    with pytest.raises(ValueError, match="sin carpetas"):
        exportar(modelo, tmp_path / "out", nombre)
    assert _foto(tmp_path) == {}


# --- Falla al publicar, con reversión ------------------------------------------------


def test_falla_al_publicar_el_tercer_archivo(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # El .glb y el .mtl ya existían; el .obj y la textura no. Falla el .mtl.
    salida = tmp_path / "out"
    antes = _anteriores(salida, f"{NOMBRE}.glb", f"{NOMBRE}.mtl")
    llamadas = _replace_que_falla(monkeypatch, 3)
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    assert str(fallo.value) == (
        f"no se puede escribir en {salida.resolve() / f'{NOMBRE}.mtl'}: {ERROR_EN_USO}"
    )
    assert isinstance(fallo.value.__cause__, PermissionError)
    # Se publicaron el .glb y el .obj; al revertir, el .glb vuelve del respaldo y el
    # .obj, que no existía, se borra.
    assert llamadas == [
        ("staging", f"{NOMBRE}.glb"),
        ("staging", f"{NOMBRE}.obj"),
        ("staging", f"{NOMBRE}.mtl"),
        ("respaldo", f"{NOMBRE}.glb"),
    ]
    assert _foto(salida) == antes


@pytest.mark.parametrize("fallo", [1, 2, 3, 4])
@pytest.mark.parametrize(
    "existentes",
    [(), ARCHIVOS, (f"{NOMBRE}.obj", f"{NOMBRE}{SUFIJO_TEXTURA}")],
    ids=["ninguno", "todos", "algunos"],
)
def test_si_falla_cualquier_publicacion_queda_el_conjunto_anterior(
    modelo: ModeloFinal,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fallo: int,
    existentes: tuple[str, ...],
):
    salida = tmp_path / "out"
    antes = _anteriores(salida, *existentes)
    _replace_que_falla(monkeypatch, fallo)
    with pytest.raises(ErrorSalida, match=ERROR_EN_USO):
        exportar(modelo, salida, NOMBRE)
    assert _foto(salida) == antes


def test_una_interrupcion_al_publicar_tambien_se_revierte(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    salida = tmp_path / "out"
    antes = _anteriores(salida, f"{NOMBRE}.glb")
    _replace_que_falla(monkeypatch, 2, error=KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        exportar(modelo, salida, NOMBRE)
    assert _foto(salida) == antes


@pytest.mark.parametrize("existentes", [(), ARCHIVOS], ids=["nuevos", "reemplazados"])
def test_una_interrupcion_justo_despues_de_publicar_tambien_se_revierte(
    modelo: ModeloFinal,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    existentes: tuple[str, ...],
):
    # Ctrl+C llega después de que el 2.º os.replace movió el archivo y antes de que
    # exportar lo anote: ese archivo también se revierte, y su respaldo no se pierde.
    salida = tmp_path / "out"
    antes = _anteriores(salida, *existentes)
    original = os.replace
    llamadas: list[str] = []

    def falso(origen: os.PathLike[str], destino: os.PathLike[str]) -> None:
        original(origen, destino)
        llamadas.append(Path(origen).name)
        if len(llamadas) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(exportacion.os, "replace", falso)
    with pytest.raises(KeyboardInterrupt):
        exportar(modelo, salida, NOMBRE)
    assert _foto(salida) == antes


def test_si_no_puede_restaurar_un_original_conserva_el_respaldo(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # Falla la publicación del .mtl (3.ª llamada) y la restauración del .glb (4.ª).
    # Borrar el staging perdería la única copia del .glb anterior: se conserva.
    salida = tmp_path / "out"
    _anteriores(salida, f"{NOMBRE}.glb")
    _replace_que_falla(monkeypatch, 3, 4)
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    (temporal,) = _temporales(salida)
    respaldo = salida.resolve() / temporal / "respaldo"
    assert str(fallo.value) == (
        f"no se puede escribir en {salida.resolve() / f'{NOMBRE}.mtl'}: {ERROR_EN_USO}; "
        f"no se pudo deshacer el cambio en {NOMBRE}.glb; "
        f"los archivos anteriores quedaron en {respaldo}"
    )
    assert (respaldo / f"{NOMBRE}.glb").read_bytes() == f"{NOMBRE}.glb anterior".encode()
    # El .glb nuevo quedó completo, y el .obj, que no existía, se borró.
    assert sorted(os.listdir(salida)) == sorted([temporal, f"{NOMBRE}.glb"])
    assert (salida / f"{NOMBRE}.glb").read_bytes() == glb_bytes(modelo)


def test_si_no_puede_borrar_un_archivo_nuevo_lo_dice(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # No hay ningún original en riesgo: el staging se borra igual.
    salida = tmp_path / "out"
    salida.mkdir()
    _replace_que_falla(monkeypatch, 3)
    original = os.remove

    def falso(ruta: os.PathLike[str]) -> None:
        if Path(ruta).name == f"{NOMBRE}.obj":
            raise PermissionError(errno.EACCES, "acceso denegado")
        original(ruta)

    monkeypatch.setattr(exportacion.os, "remove", falso)
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    assert str(fallo.value).endswith(
        f"{ERROR_EN_USO}; no se pudo deshacer el cambio en {NOMBRE}.obj"
    )
    assert _foto(salida) == {f"{NOMBRE}.obj": obj_texto(modelo, NOMBRE).encode("utf-8")}


@pytest.mark.skipif(sys.platform != "win32", reason="solo Windows bloquea un archivo abierto")
def test_archivo_abierto_en_otro_programa(modelo: ModeloFinal, tmp_path: Path):
    # El caso real de B9: os.replace no reemplaza un archivo abierto (verificado).
    salida = tmp_path / "out"
    antes = _anteriores(salida, f"{NOMBRE}.glb", f"{NOMBRE}.mtl")
    with open(salida / f"{NOMBRE}.mtl", "rb"), pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    mtl = salida.resolve() / f"{NOMBRE}.mtl"
    assert str(fallo.value).startswith(f"no se puede escribir en {mtl}: ")
    assert _foto(salida) == antes


# --- Limpieza del staging ------------------------------------------------------------


def test_borra_el_respaldo_de_un_original_de_solo_lectura(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # copy2 copia el modo: el respaldo queda de solo lectura, y en Windows rmtree no
    # lo borra sin quitarle ese atributo. En Windows, el os.replace real también falla.
    salida = tmp_path / "out"
    textura = salida / f"{NOMBRE}{SUFIJO_TEXTURA}"
    antes = _anteriores(salida, textura.name)
    textura.chmod(stat.S_IREAD)
    try:
        _replace_que_falla(monkeypatch, 4)
        with pytest.raises(ErrorSalida, match=ERROR_EN_USO):
            exportar(modelo, salida, NOMBRE)
        assert _foto(salida) == antes
    finally:
        textura.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_quitar_solo_lectura_reintenta_solo_por_permisos(tmp_path: Path):
    archivo = tmp_path / "respaldo.glb"
    archivo.write_bytes(b"x")
    archivo.chmod(stat.S_IREAD)
    exportacion._quitar_solo_lectura(os.remove, str(archivo), PermissionError(errno.EACCES, "x"))
    assert not archivo.exists()
    with pytest.raises(FileNotFoundError):
        exportacion._quitar_solo_lectura(
            os.remove, str(archivo), FileNotFoundError(errno.ENOENT, "y")
        )


def test_la_limpieza_reintenta(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    llamadas = _rmtree_que_falla(monkeypatch, veces=2)
    exportar(modelo, tmp_path / "out", NOMBRE)
    assert len(llamadas) == 3
    assert _foto(tmp_path / "out") == _esperados(modelo)


def test_si_falla_la_limpieza_tras_un_error_no_tapa_la_causa(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    salida = tmp_path / "out"
    _anteriores(salida, f"{NOMBRE}.glb")
    _replace_que_falla(monkeypatch, 3)
    _rmtree_que_falla(monkeypatch)
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    (temporal,) = _temporales(salida)
    assert str(fallo.value) == (
        f"no se puede escribir en {salida.resolve() / f'{NOMBRE}.mtl'}: {ERROR_EN_USO}; "
        f"quedó la carpeta temporal {salida.resolve() / temporal}, que se puede borrar"
    )
    assert isinstance(fallo.value.__cause__, PermissionError)
    assert (salida / f"{NOMBRE}.glb").read_bytes() == f"{NOMBRE}.glb anterior".encode()


def test_si_falla_la_limpieza_tras_publicar_avisa_que_se_exporto(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    salida = tmp_path / "out"
    _rmtree_que_falla(monkeypatch)
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    (temporal,) = _temporales(salida)
    assert str(fallo.value) == (
        f"no se puede escribir en {salida.resolve() / temporal}: los cuatro archivos se "
        "exportaron completos, pero no se pudo borrar la carpeta temporal (lo usa otro proceso)"
    )
    publicados = {k: v for k, v in _foto(salida).items() if not k.startswith(PREFIJO_TEMPORAL)}
    assert publicados == _esperados(modelo)


# --- Escenario "Carpeta no escribible" -----------------------------------------------


def test_carpeta_no_escribible(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    salida = tmp_path / "out"
    salida.mkdir()
    _mkdtemp_que_falla(monkeypatch)
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    assert str(fallo.value) == f"no se puede escribir en {salida.resolve()}: permiso denegado"
    assert _foto(salida) == {}  # la carpeta ya existía: queda, vacía


def test_carpeta_nueva_no_escribible_se_borra(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # B9: esta exportación creó a/out/ y falló, así que no deja ninguna de las dos.
    _mkdtemp_que_falla(monkeypatch)
    with pytest.raises(ErrorSalida, match="permiso denegado"):
        exportar(modelo, tmp_path / "a" / "out", NOMBRE)
    assert _foto(tmp_path) == {}


@pytest.mark.parametrize("falla", ["escritura", "publicacion"])
def test_falla_en_una_carpeta_nueva_no_la_deja(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, falla: str
):
    # B9 después del staging: tras revertir, a/out/ queda vacía y se borra con a/.
    if falla == "escritura":
        monkeypatch.setattr(exportacion.os, "fsync", lambda _d: _lanzar(OSError(errno.EIO, "E/S")))
    else:
        _replace_que_falla(monkeypatch, 2)
    with pytest.raises(ErrorSalida):
        exportar(modelo, tmp_path / "a" / "out", NOMBRE)
    assert _foto(tmp_path) == {}


def _lanzar(error: BaseException) -> None:
    raise error


def test_carpeta_que_no_se_puede_crear(
    modelo: ModeloFinal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # mkdir(parents=True) crea a/ y b/ y falla al crear out/: no queda ninguna.
    original = Path.mkdir

    def falso(self: Path, *args: object, **opciones: object) -> None:
        if self.name == "out" and self.parent.exists():
            raise PermissionError(errno.EACCES, "permiso denegado")
        original(self, *args, **opciones)

    monkeypatch.setattr(Path, "mkdir", falso)
    salida = tmp_path / "a" / "b" / "out"
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    assert str(fallo.value) == f"no se puede escribir en {salida.resolve()}: permiso denegado"
    assert _foto(tmp_path) == {}


def test_salida_con_un_byte_nulo(modelo: ModeloFinal, tmp_path: Path):
    # Path.resolve lanza ValueError: llega como ErrorSalida, no como "error interno".
    salida = tmp_path / "o\0ut"
    with pytest.raises(ErrorSalida, match="no se puede escribir en"):
        exportar(modelo, salida, NOMBRE)
    assert _foto(tmp_path) == {}


def test_salida_que_es_un_archivo(modelo: ModeloFinal, tmp_path: Path):
    salida = tmp_path / "out"
    salida.write_bytes(b"no es una carpeta")
    with pytest.raises(ErrorSalida) as fallo:
        exportar(modelo, salida, NOMBRE)
    assert str(fallo.value).startswith(f"no se puede escribir en {salida.resolve()}: ")
    assert _foto(tmp_path) == {"out": b"no es una carpeta"}


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="chmod no impide escribir en una carpeta en Windows ni para root",
)
def test_carpeta_sin_permiso_de_escritura(modelo: ModeloFinal, tmp_path: Path):
    salida = tmp_path / "out"
    salida.mkdir()
    salida.chmod(0o555)
    try:
        with pytest.raises(ErrorSalida) as fallo:
            exportar(modelo, salida, NOMBRE)
    finally:
        salida.chmod(0o755)
    assert str(fallo.value).startswith(f"no se puede escribir en {salida.resolve()}: ")
    assert _foto(salida) == {}
