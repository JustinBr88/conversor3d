"""Reconstrucción con los pesos reales de TripoSR (tarea 3.5, hito H2).

Escenario "Objeto de referencia" de la spec reconstruccion-3d (RF-03): con la foto de la
taza y los pesos en ``models/``, la reconstrucción con los valores por defecto da una
malla con caras que no es un relieve. De paso cubre RNF-01: la fixture autouse
``sin_red`` (``tests/conftest.py``) sigue activa, así que si cargar o usar el modelo
intentara salir a la red, la prueba fallaría con ``ConexionBloqueada``.

Corre aparte del CI (``addopts`` excluye el marcador ``integracion``)::

    uv run pytest -m integracion -k reconstruccion -s

Usa ``dir_modelos()``: la variable ``CONVERSOR3D_MODELOS`` o ``<repo>/models``. Si faltan
la foto (``tests/datos/taza.jpg``, tarea 3.1) o los pesos (tarea 3.3), se salta con un
mensaje que los nombra: un "skipped" no es un verde. Con ``-s`` imprime el tiempo de cada
paso y deja la malla con color por vértice en ``taza.ply``, dentro de la carpeta temporal
de pytest. pytest conserva solo las 3 últimas, y otras corridas en paralelo la borran:
para guardarla, hay que sumar ``--basetemp=<carpeta propia fuera del repo>``.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Final

import numpy as np
import pytest

from conversor3d.entrada import cargar_imagen
from conversor3d.errores import COMANDO_OBTENER_MODELOS
from conversor3d.modelos import VARIABLE_MODELOS, dir_modelos, estado_modelos
from conversor3d.reconstruccion import (
    CHUNK_TRIPOSR,
    ROTACION_TRIPOSR,
    Reconstructor,
    cargar_triposr,
    elegir_dispositivo,
)
from conversor3d.segmentacion import mascara_objeto, preparar_imagen, quitador_rembg
from conversor3d.tipos import LADO_PREPARADA, Parametros

pytestmark = [
    pytest.mark.integracion,
    # NumPy 2.5 da por obsoleto un `ar.shape = …` de skimage 0.26.0, como en test_isosuperficie.
    pytest.mark.filterwarnings(
        "ignore:Setting the shape on a NumPy array has been deprecated:DeprecationWarning"
    ),
]

FOTO_TAZA: Final = Path(__file__).resolve().parents[1] / "datos" / "taza.jpg"
EXTENSION_MINIMA: Final = 0.25
"""Spec: la extensión sobre el eje de la cámara es ≥ 25 % de la dimensión mayor."""


def _requisitos() -> Path:
    """Carpeta de modelos, o ``pytest.skip`` si faltan la foto o algún archivo de modelo."""
    if not FOTO_TAZA.is_file():
        pytest.skip(f"falta la foto de referencia {FOTO_TAZA} (la sube la tarea 3.1)")
    estado = estado_modelos(dir_modelos())
    if estado.faltantes:
        faltan = ", ".join(str(archivo.ruta) for archivo in estado.faltantes)
        pytest.skip(
            f"faltan archivos de modelo: {faltan}; obténlos con {COMANDO_OBTENER_MODELOS} "
            f"o apunta {VARIABLE_MODELOS} a la carpeta que los tiene"
        )
    return estado.dir_modelos


def test_objeto_de_referencia_la_taza_da_una_malla_360(tmp_path, capsys):
    modelos = _requisitos()
    tiempos: dict[str, float] = {}

    def medir(paso: str, inicio: float) -> None:
        tiempos[paso] = time.perf_counter() - inicio

    # Imagen preparada, como la arma el pipeline (entrada-imagen).
    inicio = time.perf_counter()
    imagen = cargar_imagen(FOTO_TAZA)
    mascara, alfa_suave, _ = mascara_objeto(
        imagen, quitador_rembg(modelos / "rembg" / "u2net.onnx")
    )
    preparada = preparar_imagen(imagen.rgb, alfa_suave, mascara)
    medir("recorte", inicio)
    assert preparada.shape == (LADO_PREPARADA, LADO_PREPARADA, 3)

    dispositivo, _ = elegir_dispositivo()
    inicio = time.perf_counter()
    reconstructor = cargar_triposr(modelos, dispositivo)
    medir("carga", inicio)

    assert isinstance(reconstructor, Reconstructor)
    assert reconstructor.dispositivo == dispositivo
    assert reconstructor.rotacion_a_gltf is ROTACION_TRIPOSR
    assert reconstructor._modelo.renderer.chunk_size == CHUNK_TRIPOSR

    resolucion = Parametros().mc_resolucion  # 256, el valor por defecto (RF-03)
    inicio = time.perf_counter()
    escena = reconstructor.codificar(preparada)
    medir("codificar", inicio)
    try:
        inicio = time.perf_counter()
        malla = reconstructor.extraer_malla(escena, resolucion)
        medir("extraer_malla", inicio)
        inicio = time.perf_counter()
        colores = reconstructor.consultar_color(escena, malla.vertices)
        medir("consultar_color", inicio)
    finally:
        reconstructor.liberar(escena)

    # La malla tiene caras, es válida y está dentro del cubo de TripoSR.
    vertices, caras = malla.vertices, malla.caras
    assert vertices.dtype == np.float64 and caras.dtype == np.int64
    assert len(caras) > 0, "la reconstrucción no produjo geometría"
    assert np.isfinite(vertices).all()
    assert caras.min() >= 0 and caras.max() < len(vertices)
    assert np.abs(vertices).max() <= reconstructor.radio + 1e-6

    # No es un relieve. La spec mide el eje de la cámara, que en el marco nativo es +X
    # según la hipótesis de design §6.3 (la calibra la 3.6). Se exige en los tres ejes:
    # así la prueba vale cualquiera sea el eje de la cámara.
    extension = vertices.max(axis=0) - vertices.min(axis=0)
    proporciones = extension / extension.max()
    assert proporciones.min() >= EXTENSION_MINIMA, (
        f"extensión (x, y, z) = {np.round(extension, 3)}: un eje mide menos del "
        f"{EXTENSION_MINIMA:.0%} de la dimensión mayor"
    )

    # Caras hacia afuera (invariante de Malla): volumen con signo positivo.
    v0, v1, v2 = (vertices[caras[:, i]] for i in range(3))
    volumen = np.einsum("ij,ij->i", v0, np.cross(v1, v2)).sum() / 6
    assert volumen > 0, f"volumen con signo {volumen}: caras hacia adentro"

    # El color se puede consultar en cualquier punto 3D (RF-03), en [0, 1] y en orden RGB:
    # la taza es azul, así que en promedio el azul supera al rojo.
    assert colores.shape == vertices.shape and colores.dtype == np.float32
    assert np.isfinite(colores).all() and colores.min() >= 0 and colores.max() <= 1
    rojo, verde, azul = colores.mean(axis=0)
    assert azul > rojo, f"color medio RGB = ({rojo:.2f}, {verde:.2f}, {azul:.2f})"

    # El modelo se carga una vez por proceso (spec "Pesos locales", A11).
    inicio = time.perf_counter()
    assert cargar_triposr(modelos, dispositivo) is reconstructor
    assert time.perf_counter() - inicio < 1.0

    # Una escena liberada ya no se puede usar.
    with pytest.raises(ValueError, match="liberó"):
        reconstructor.consultar_color(escena, vertices[:1])

    ruta_ply = _guardar_ply(tmp_path / "taza.ply", vertices, caras, colores)
    with capsys.disabled():
        print(f"\n[3.5] dispositivo {dispositivo}, resolución {resolucion}")
        for paso, segundos in tiempos.items():
            print(f"[3.5] {paso}: {segundos:.1f} s")
        print(f"[3.5] malla: {len(vertices)} vértices, {len(caras)} caras")
        print(f"[3.5] extensión (x, y, z): {np.round(extension, 4)}; volumen {volumen:.5f}")
        print(f"[3.5] color medio RGB: ({rojo:.3f}, {verde:.3f}, {azul:.3f})")
        print(f"[3.5] pico de RAM del proceso: {_pico_ram()}")
        print(f"[3.5] malla guardada en {ruta_ply}")


def _guardar_ply(
    ruta: Path, vertices: np.ndarray, caras: np.ndarray, colores: np.ndarray
) -> Path:
    """PLY con color por vértice, para mirar la malla en Blender o MeshLab."""
    import trimesh

    color = np.round(colores * 255).astype(np.uint8)
    trimesh.Trimesh(vertices, caras, vertex_colors=color, process=False).export(ruta)
    return ruta


def _pico_ram() -> str:
    """Pico del conjunto de trabajo del proceso (Windows), si psutil lo informa."""
    import psutil

    pico = getattr(psutil.Process().memory_info(), "peak_wset", None)
    return "sin dato en este sistema" if pico is None else f"{pico / 2**30:.2f} GiB"
