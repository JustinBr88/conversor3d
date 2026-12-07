"""Isosuperficie (tarea 3.4): ``marching_cubes_skimage`` e ``indices_a_coordenadas``.

Specs: reconstruccion-3d (RF-03, "Malla 360° del objeto"); design §2.2
(``ExtractorIsosuperficie``), §3.2 y §6.6 (paso 3 de ``extraer_malla``).

Convención que fijan estas pruebas, la misma de la densidad de TripoSR: **el objeto es
donde el volumen supera el nivel**. Una esfera de distancia con signo, con el signo
cambiado (positivo adentro), cumple esa convención: ``radio - distancia``.
"""

import subprocess
import sys

import numpy as np
import pytest

from conversor3d.isosuperficie import indices_a_coordenadas, marching_cubes_skimage

PESADAS = ("torch", "tsr", "gradio", "mcp", "rembg", "transformers", "onnxruntime")

# scikit-image 0.26.0 asigna ``ar.shape = …`` en ``_marching_cubes_lewiner.py`` (líneas 213
# y 237) y NumPy 2.5 lo da por obsoleto. Es ruido de la biblioteca, no de este código; si
# NumPy lo eliminara, estas pruebas fallarían y lo dirían.
pytestmark = pytest.mark.filterwarnings(
    "ignore:Setting the shape on a NumPy array has been deprecated:DeprecationWarning"
)


def _esfera(
    forma: tuple[int, int, int],
    radio: float,
    centro: tuple[float, float, float],
    dtype: type = np.float32,
) -> np.ndarray:
    """Distancia con signo de una esfera, con el signo cambiado: ``radio - |p - centro|``.

    ``p`` son los índices del volumen (un vóxel = una unidad). Vale 0 en la superficie,
    es positivo adentro y negativo afuera.
    """
    indices = np.indices(forma, dtype=np.float64)
    distancia = np.sqrt(sum((indices[i] - centro[i]) ** 2 for i in range(3)))
    return (radio - distancia).astype(dtype)


def _centro_de_cada_cara(vertices: np.ndarray, caras: np.ndarray) -> np.ndarray:
    return vertices[caras].mean(axis=1)


def _normal_de_cada_cara(vertices: np.ndarray, caras: np.ndarray) -> np.ndarray:
    """Normal sin normalizar por la regla de la mano derecha (antihorario = hacia afuera)."""
    v0, v1, v2 = (vertices[caras[:, i]] for i in range(3))
    return np.cross(v1 - v0, v2 - v0)


# --- marching_cubes_skimage --------------------------------------------------------


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_esfera_de_distancia_con_signo_da_el_radio_mas_menos_un_voxel(dtype):
    n, radio = 64, 20.0
    centro = ((n - 1) / 2,) * 3
    volumen = _esfera((n, n, n), radio, centro, dtype)

    vertices, _ = marching_cubes_skimage(volumen, 0.0)

    radios = np.linalg.norm(vertices - centro, axis=1)
    assert np.abs(radios - radio).max() <= 1.0  # la spec: radio ± 1 vóxel
    # Con una distancia exacta la interpolación es mucho mejor que un vóxel: una prueba
    # que solo mirara ± 1 dejaría pasar un desplazamiento de medio vóxel.
    assert radios.mean() == pytest.approx(radio, abs=0.05)


def test_las_normales_de_las_caras_apuntan_hacia_afuera():
    # Con el gradient_direction por defecto de skimage ("descent") sale el 0 % de las caras
    # hacia afuera para un objeto que supera el nivel (medido con scikit-image 0.26.0).
    n, radio = 48, 15.0
    centro = ((n - 1) / 2,) * 3
    vertices, caras = marching_cubes_skimage(_esfera((n, n, n), radio, centro), 0.0)

    normales = _normal_de_cada_cara(vertices, caras)
    hacia_afuera = np.einsum("ij,ij->i", normales, _centro_de_cada_cara(vertices, caras) - centro)

    assert len(caras) > 0
    assert (hacia_afuera > 0).all()


def test_devuelve_los_tipos_de_malla_del_diseno():
    n = 32
    volumen = _esfera((n, n, n), 10.0, ((n - 1) / 2,) * 3)

    vertices, caras = marching_cubes_skimage(volumen, 0.0)

    assert vertices.dtype == np.float64 and vertices.ndim == 2 and vertices.shape[1] == 3
    assert caras.dtype == np.int64 and caras.ndim == 2 and caras.shape[1] == 3
    assert caras.min() >= 0 and caras.max() < len(vertices)
    assert np.isfinite(vertices).all()


def test_los_vertices_quedan_en_indices_del_volumen_sin_reordenar_ejes():
    # Un volumen que no es cubo y una esfera descentrada: si se permutaran los ejes, el
    # centro de los vértices saldría permutado (design §6.6: con la grilla propia no hace
    # falta el reordenamiento de ejes de MarchingCubeHelper).
    forma, centro = (64, 48, 56), (30.0, 20.0, 25.0)
    vertices, _ = marching_cubes_skimage(_esfera(forma, 12.0, centro), 0.0)

    assert vertices.mean(axis=0) == pytest.approx(centro, abs=0.1)
    assert (vertices.min(axis=0) >= 0).all()
    assert (vertices.max(axis=0) <= np.array(forma) - 1).all()  # dentro de [0, forma - 1]


def test_el_nivel_desplaza_la_superficie():
    # Con la esfera "radio - distancia", el nivel 2 queda en el radio 18 (no en el 20).
    n, radio = 64, 20.0
    centro = ((n - 1) / 2,) * 3
    vertices, _ = marching_cubes_skimage(_esfera((n, n, n), radio, centro), 2.0)

    assert np.linalg.norm(vertices - centro, axis=1).mean() == pytest.approx(18.0, abs=0.05)


def _volumen_con_un_nan() -> np.ndarray:
    volumen = _esfera((16, 16, 16), 5.0, (7.5, 7.5, 7.5))
    volumen[0, 0, 0] = np.nan
    return volumen


@pytest.mark.parametrize(
    ("volumen", "nivel"),
    [
        pytest.param(_esfera((16, 16, 16), 5.0, (7.5,) * 3), 100.0, id="nivel_sobre_el_maximo"),
        pytest.param(_esfera((16, 16, 16), 5.0, (7.5,) * 3), -100.0, id="nivel_bajo_el_minimo"),
        pytest.param(np.zeros((8, 8, 8), np.float32), 0.0, id="volumen_constante"),
        pytest.param(_esfera((16, 16, 16), 5.0, (7.5,) * 3), 5.0, id="nivel_igual_al_maximo"),
        pytest.param(np.full((8, 8, 8), np.nan, np.float32), 0.0, id="todo_nan"),
        pytest.param(_volumen_con_un_nan(), 0.0, id="un_nan"),
    ],
)
def test_sin_superficie_devuelve_una_malla_vacia_y_no_falla(volumen, nivel):
    # skimage lanza ValueError o RuntimeError. Aquí se vuelve una malla sin caras, así el
    # núcleo falla con "la reconstrucción no produjo geometría" y no con "error interno".
    vertices, caras = marching_cubes_skimage(volumen, nivel)

    assert vertices.shape == (0, 3) and vertices.dtype == np.float64
    assert caras.shape == (0, 3) and caras.dtype == np.int64


def test_un_volumen_que_no_es_3d_es_un_error_de_programacion():
    with pytest.raises(ValueError):
        marching_cubes_skimage(np.zeros((8, 8), np.float32), 0.0)


def test_importar_isosuperficie_no_carga_dependencias_pesadas():
    codigo = (
        "import sys, conversor3d.isosuperficie; "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == ""


# --- indices_a_coordenadas ---------------------------------------------------------


def test_los_extremos_de_la_grilla_van_a_los_limites():
    indices = np.array([[0.0, 0.0, 0.0], [255.0, 255.0, 255.0], [0.0, 255.0, 127.5]])

    coordenadas = indices_a_coordenadas(indices, -0.87, 0.87, 256)

    esperado = np.array([[-0.87] * 3, [0.87] * 3, [-0.87, 0.87, 0.0]])
    np.testing.assert_allclose(coordenadas, esperado, atol=1e-12)


def test_indices_a_coordenadas_no_modifica_su_entrada_y_devuelve_float64():
    indices = np.array([[1.0, 2.0, 3.0]], np.float32)
    copia = indices.copy()

    coordenadas = indices_a_coordenadas(indices, -1.0, 1.0, 5)

    np.testing.assert_array_equal(indices, copia)
    assert coordenadas.dtype == np.float64 and coordenadas.shape == (1, 3)


def test_de_la_malla_en_indices_a_la_esfera_en_coordenadas():
    # De punta a punta, como lo hará extraer_malla: volumen → índices → coordenadas.
    n, radio_vox = 64, 20.0
    limite = 0.87
    voxel = 2 * limite / (n - 1)
    centro = ((n - 1) / 2,) * 3
    vertices, _ = marching_cubes_skimage(_esfera((n, n, n), radio_vox, centro), 0.0)

    coordenadas = indices_a_coordenadas(vertices, -limite, limite, n)

    radios = np.linalg.norm(coordenadas, axis=1)  # el centro de la grilla es el origen
    assert np.abs(radios - radio_vox * voxel).max() <= voxel


@pytest.mark.parametrize("resolucion", [1, 0, -3])
def test_una_grilla_de_menos_de_dos_puntos_no_tiene_paso(resolucion):
    with pytest.raises(ValueError, match="resolucion"):
        indices_a_coordenadas(np.zeros((1, 3)), -1.0, 1.0, resolucion)
