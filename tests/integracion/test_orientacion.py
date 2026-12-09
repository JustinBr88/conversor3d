"""Orientación con los pesos reales de TripoSR (tarea 3.6, design §6.3).

Fija la calibración de ``scripts/calibrar_ejes.py``: con las fotos de referencia
reconstruidas por TripoSR, ``ROTACION_TRIPOSR`` tiene que seguir siendo la mejor de las
24 rotaciones propias. Spec postproceso-utilizable (RF-06), escenario "Orientación real".

- **(b) silueta**, con la taza: el IoU de su silueta vista desde +Z frente a la máscara de
  la foto es ≥ ``IOU_MINIMO`` (0,8, provisional) y ninguna otra rotación queda a menos de
  ``MARGEN_EMPATE``.
- **(a) eje largo**, con la botella de pie: el eje largo queda sobre Y. **Pendiente**
  mientras no esté ``tests/datos/botella.jpg`` (tarea 3.1): la prueba se salta y lo dice.

Corre aparte del CI (``addopts`` excluye el marcador ``integracion``)::

    CONVERSOR3D_MODELOS=<carpeta de modelos> uv run pytest -m integracion -k orientacion -s

Reconstruye cada foto desde cero (unos 2 min en el i7) y no usa la caché del script: la
prueba tiene que ver lo que hoy da TripoSR. Con ``-s`` imprime los puntajes.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from typing import Final

import numpy as np
import pytest

from conversor3d.errores import COMANDO_OBTENER_MODELOS
from conversor3d.modelos import VARIABLE_MODELOS, dir_modelos, estado_modelos
from conversor3d.postproceso import limpiar
from conversor3d.reconstruccion import ROTACION_TRIPOSR
from conversor3d.tipos import Parametros

pytestmark = [
    pytest.mark.integracion,
    # NumPy 2.5 da por obsoleto un `ar.shape = …` de skimage 0.26.0, como en test_isosuperficie.
    pytest.mark.filterwarnings(
        "ignore:Setting the shape on a NumPy array has been deprecated:DeprecationWarning"
    ),
]

RAIZ_REPO: Final = Path(__file__).resolve().parents[2]
FOTO_TAZA: Final = RAIZ_REPO / "tests" / "datos" / "taza.jpg"
FOTO_BOTELLA: Final = RAIZ_REPO / "tests" / "datos" / "botella.jpg"

IOU_MINIMO: Final = 0.8
"""Umbral provisional de design §6.3. La calibración del 2026-12-07 dio 0,8429."""

EJE_LARGO_MINIMO: Final = math.cos(math.radians(30))
"""Provisional: el eje largo a 30° o menos de Y. Una foto tomada desde arriba inclina la
malla hacia la cámara (la taza sale a 23°), y una rotación alineada a los ejes no lo
corrige."""


def _cargar_script():
    ruta = RAIZ_REPO / "scripts" / "calibrar_ejes.py"
    spec = importlib.util.spec_from_file_location("calibrar_ejes", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses busca el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


cal = _cargar_script()


def _modelos() -> Path:
    """Carpeta de modelos, o ``pytest.skip`` si falta algún archivo."""
    estado = estado_modelos(dir_modelos())
    if estado.faltantes:
        faltan = ", ".join(str(archivo.ruta) for archivo in estado.faltantes)
        pytest.skip(
            f"faltan archivos de modelo: {faltan}; obténlos con {COMANDO_OBTENER_MODELOS} "
            f"o apunta {VARIABLE_MODELOS} a la carpeta que los tiene"
        )
    return estado.dir_modelos


def _reconstruida(foto: Path, criterio: str):
    """Malla nativa limpia y máscara de ``foto``, o ``pytest.skip`` si falta la foto."""
    if not foto.is_file():
        pytest.skip(
            f"falta la foto de referencia {foto} (la sube la tarea 3.1): "
            f"el criterio {criterio} de la calibración de ejes queda pendiente"
        )
    malla, mascara = cal.reconstruir(foto, _modelos(), Parametros().mc_resolucion)
    return limpiar(malla), mascara


def _la_de_triposr(puntajes):
    return next(p for p in puntajes if np.array_equal(p.rotacion, ROTACION_TRIPOSR))


def test_silueta_de_la_taza(capsys):
    taza = _reconstruida(FOTO_TAZA, "(b) silueta")
    puntajes = cal.puntuar(taza=taza)
    orden = cal.ordenar(puntajes)
    propia = _la_de_triposr(puntajes)
    with capsys.disabled():
        print(f"\n[3.6] taza: {len(taza[0].caras)} caras tras limpiar")
        print(cal.tabla(puntajes))

    assert propia.iou >= IOU_MINIMO, f"IoU de ROTACION_TRIPOSR = {propia.iou:.4f}"
    assert orden[0] is propia, (
        f"la mejor rotación es {orden[0].nombre} (IoU {orden[0].iou:.4f}), "
        f"no ROTACION_TRIPOSR {propia.nombre} (IoU {propia.iou:.4f})"
    )
    segunda = orden[1]
    assert propia.iou - segunda.iou >= cal.MARGEN_EMPATE, (
        f"empate con {segunda.nombre}: {propia.iou:.4f} frente a {segunda.iou:.4f}"
    )


def test_eje_largo_de_la_botella(capsys):
    botella, _ = _reconstruida(FOTO_BOTELLA, "(a) eje largo")
    puntajes = cal.puntuar(botella=botella)
    propia = _la_de_triposr(puntajes)
    with capsys.disabled():
        print(f"\n[3.6] botella: {len(botella.caras)} caras tras limpiar")
        print(cal.tabla(puntajes))

    assert propia.eje_largo >= EJE_LARGO_MINIMO, (
        f"el eje largo de la botella queda a {math.degrees(math.acos(propia.eje_largo)):.1f}° "
        "de Y con ROTACION_TRIPOSR"
    )
    assert propia.eje_largo == pytest.approx(max(p.eje_largo for p in puntajes))
