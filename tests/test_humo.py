"""Pruebas de humo del paquete (tarea 1.3).

Sin al menos una prueba, pytest termina con el código 5 y el CI fallaría.
Ninguna de estas pruebas importa torch ni gradio (RNF-05).
"""

import importlib.metadata
import subprocess
import sys

import conversor3d

PESADAS = ("torch", "gradio", "mcp", "rembg", "transformers")


def test_version_coincide_con_la_instalada():
    assert conversor3d.__version__ == importlib.metadata.version("conversor3d")


def test_importar_el_paquete_no_carga_dependencias_pesadas():
    # En un proceso aparte, para que no influyan los módulos que ya cargó pytest.
    codigo = (
        "import sys, conversor3d; "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert salida.stdout.strip() == ""
