"""Exportación: por ahora solo ``nombre_seguro`` (tarea 2.3, design B4).

La fase 5 amplía este archivo con la serialización y la publicación atómica.
"""

import subprocess
import sys
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

import pytest

from conversor3d.exportacion import NOMBRE_POR_DEFECTO, nombre_seguro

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
