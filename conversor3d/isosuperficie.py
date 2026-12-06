"""Isosuperficie de un volumen NumPy con marching cubes (design §2.2, §3.2 y §6.6).

Solo depende de NumPy y scikit-image: no importa torch (RNF-05). ``marching_cubes_skimage``
es el ``ExtractorIsosuperficie`` por defecto de ``cargar_triposr`` (tarea 3.5); cualquier
otro extractor con la misma firma lo reemplaza (A3 del design: ``torchmcubes``, PyMCubes).

Convención del extractor: **el objeto es donde el volumen supera el nivel**, como la
densidad de TripoSR. Los vértices salen en **índices del volumen** (``vertices[:, i]``
mide a lo largo del eje ``i`` de ``volumen``), así que con la grilla propia de
``extraer_malla`` no hace falta reordenar ejes. El paso de índices a coordenadas lo da
``indices_a_coordenadas``.

Medido con scikit-image 0.26.0 (2026-12-06), con una esfera "radio - distancia": el
``gradient_direction="descent"`` por defecto de ``skimage.measure.marching_cubes`` deja
el 0 % de las normales hacia afuera para un objeto que supera el nivel; con ``"ascent"``
sale el 100 %. El nombre engaña porque skimage sigue la regla de la mano izquierda. Aquí
el sentido de las caras cumple el invariante de ``Malla``: antihorario visto desde afuera.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from skimage import measure


def marching_cubes_skimage(
    volumen: npt.NDArray[np.floating], nivel: float
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.int64]]:
    """Superficie ``volumen == nivel``: (vértices en índices del volumen, caras).

    Devuelve vértices ``(N, 3)`` ``float64`` y caras ``(M, 3)`` ``int64``, los dtypes de
    ``Malla``, con las caras en sentido antihorario visto desde afuera. ``volumen`` tiene
    que ser 3D.

    Si ``nivel`` no cruza el volumen (el volumen es constante, ``nivel`` queda fuera de su
    rango o es su máximo, o el volumen tiene NaN) devuelve una malla sin caras, no un
    error: skimage lanza ``ValueError`` o ``RuntimeError``, y eso llegaría al usuario como
    "error interno". Con la malla vacía el núcleo falla con "la reconstrucción no produjo
    geometría".
    """
    if volumen.ndim != 3:
        raise ValueError(f"el volumen tiene que ser 3D, no {volumen.ndim}D")
    if not (volumen.min() < nivel < volumen.max()):  # también falso con NaN
        return np.empty((0, 3), np.float64), np.empty((0, 3), np.int64)
    vertices, caras, _, _ = measure.marching_cubes(volumen, nivel, gradient_direction="ascent")
    return vertices.astype(np.float64), caras.astype(np.int64)


def indices_a_coordenadas(
    vertices: npt.NDArray[np.floating], minimo: float, maximo: float, resolucion: int
) -> npt.NDArray[np.float64]:
    """Pasa vértices en índices de una grilla ``linspace(minimo, maximo, resolucion)`` a
    coordenadas.

    El índice 0 queda en ``minimo`` y el índice ``resolucion - 1`` en ``maximo``. La grilla
    es **cúbica**: los tres ejes tienen los mismos límites y la misma ``resolucion``; con
    un volumen que no es cubo, los ejes de otro tamaño saldrían con el paso equivocado.
    Es la grilla de ``extraer_malla`` (design §6.6), simétrica: ``(-radio, radio)``. No
    modifica ``vertices``.
    """
    if resolucion < 2:
        raise ValueError(f"resolucion tiene que ser ≥ 2 para tener paso: {resolucion}")
    paso = (maximo - minimo) / (resolucion - 1)
    return minimo + np.asarray(vertices, np.float64) * paso
