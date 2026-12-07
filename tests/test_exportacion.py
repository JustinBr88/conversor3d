"""Exportación (spec exportacion, RF-07; design §4, §7, A7 y B8).

- ``nombre_seguro`` (tarea 2.3, B4).
- La serialización en memoria (tarea 5.1): escenarios "Inspección del glb" y "glb
  contra obj". El glb se lee con un parser propio, que también comprueba la
  estructura binaria de glTF 2.0, y con trimesh como lector independiente.

La publicación atómica (tarea 5.2) amplía este archivo.
"""

import io
import json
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
from conversor3d.exportacion import (
    GENERADOR,
    MATERIAL,
    NOMBRE_POR_DEFECTO,
    SUFIJO_TEXTURA,
    glb_bytes,
    mtl_texto,
    nombre_seguro,
    obj_texto,
    png_bytes,
)
from conversor3d.tipos import Malla, ModeloFinal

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
    """Escribe los cuatro archivos como lo hará ``exportar`` (5.2): bytes, sin CRLF."""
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
