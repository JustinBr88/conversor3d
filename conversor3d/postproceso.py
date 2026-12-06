"""Post-proceso de la malla: de la malla densa del motor a un modelo utilizable.

Spec postproceso-utilizable (RF-04), design §3.2, §6.5 y las decisiones B5 y B6 de
§9. Esta parte (tarea 4.1) limpia y decima; la normalización, las normales y la
validación final (tarea 4.2) van en este mismo archivo.

Núcleo puro: NumPy, SciPy y fast-simplification, sin E/S. No importa torch, gradio,
mcp, rembg ni transformers (RNF-05).
"""

from __future__ import annotations

import threading
from typing import Final

import fast_simplification
import numpy as np
import numpy.typing as npt
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from conversor3d.errores import ErrorGeometriaVacia, ErrorInterno, aviso_pocos_triangulos
from conversor3d.tipos import (
    AREA_DEGENERADA,
    CARAS_MIN_COMPONENTE,
    TOLERANCIA_TRIANGULOS,
    Aviso,
    Malla,
)

__all__ = ["decimar", "limpiar"]

Vertices = npt.NDArray[np.float64]  # (N, 3)
Caras = npt.NDArray[np.int64]  # (M, 3)

PLANTILLA_DETALLE_DECIMACION: Final = (
    "la decimación quedó fuera de ± 10 %: {triangulos} triángulos para un objetivo de "
    "{objetivo}"
)
"""Detalle de ``ErrorInterno`` cuando la decimación no llega al objetivo (B6)."""


# --- Limpieza (B5) ----------------------------------------------------------------


def limpiar(m: Malla) -> Malla:
    """Deja la malla sin basura geométrica y con las caras hacia afuera (B5, RF-04).

    En este orden:

    1. fusiona los vértices duplicados exactos (mismas tres coordenadas);
    2. quita las caras degeneradas: índices repetidos, área ≤ ``AREA_DEGENERADA``
       o algún vértice con NaN o infinito;
    3. quita las caras duplicadas (los mismos tres vértices), dejando la primera;
    4. descarta las componentes conexas con menos de ``CARAS_MIN_COMPONENTE`` (1 %)
       de las caras, y conserva siempre la más grande;
    5. quita los vértices sin referenciar;
    6. si el volumen con signo de toda la malla es negativo, invierte todas las caras.

    Las componentes se unen por vértices compartidos. La orientación supone un
    sentido de giro coherente, como el que da marching cubes, y se decide para toda
    la malla y no por componente: así una cavidad interior, que mira hacia adentro,
    no se invierte.

    Una malla que ya está limpia vuelve igual: los vértices conservan su orden de
    primera aparición. No modifica ``m``.

    Raises:
        ErrorGeometriaVacia: si la malla no tiene caras, antes o después de limpiar.
    """
    vertices = np.asarray(m.vertices, dtype=np.float64)
    caras = np.asarray(m.caras, dtype=np.int64).reshape(-1, 3)
    if len(caras) == 0:
        raise ErrorGeometriaVacia()

    vertices, caras = _fusionar_duplicados(vertices, caras)
    caras = caras[~_degeneradas(vertices, caras)]
    caras = _sin_caras_duplicadas(caras)
    if len(caras) == 0:
        raise ErrorGeometriaVacia()
    caras = _sin_componentes_chicas(caras, len(vertices))
    vertices, caras = _sin_vertices_sueltos(vertices, caras)
    if _volumen_con_signo(vertices, caras) < 0:
        caras = caras[:, [0, 2, 1]]
    return Malla(vertices, np.ascontiguousarray(caras))


def _fusionar_duplicados(vertices: Vertices, caras: Caras) -> tuple[Vertices, Caras]:
    """Une los vértices con las mismas coordenadas, en orden de primera aparición."""
    _, primeros, inversa = np.unique(
        vertices, axis=0, return_index=True, return_inverse=True
    )
    orden = np.argsort(primeros)  # índices de ``np.unique`` por primera aparición
    nuevo_indice = np.empty_like(orden)
    nuevo_indice[orden] = np.arange(len(orden))
    return vertices[primeros[orden]], nuevo_indice[inversa.reshape(-1)][caras]


def _areas(vertices: Vertices, caras: Caras) -> npt.NDArray[np.float64]:
    v0, v1, v2 = (vertices[caras[:, i]] for i in range(3))
    return 0.5 * np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)


def _degeneradas(vertices: Vertices, caras: Caras) -> npt.NDArray[np.bool_]:
    """Caras con índices repetidos, un vértice no finito o área ≤ ``AREA_DEGENERADA``.

    Un área no finita (NaN, o infinita por desbordamiento) también cuenta como
    degenerada.
    """
    a, b, c = caras.T
    repetidas = (a == b) | (b == c) | (a == c)
    no_finitas = ~np.isfinite(vertices).all(axis=1)[caras].any(axis=1)
    with np.errstate(invalid="ignore", over="ignore"):
        areas = _areas(vertices, caras)
    area_valida = np.isfinite(areas) & (areas > AREA_DEGENERADA)
    return repetidas | no_finitas | ~area_valida


def _sin_caras_duplicadas(caras: Caras) -> Caras:
    """Deja la primera de cada grupo de caras con los mismos tres vértices."""
    _, primeras = np.unique(np.sort(caras, axis=1), axis=0, return_index=True)
    return caras[np.sort(primeras)]


def _sin_componentes_chicas(caras: Caras, n_vertices: int) -> Caras:
    """Quita las componentes con menos del 1 % de las caras; la mayor queda siempre."""
    origen = caras.ravel()
    destino = caras[:, [1, 2, 0]].ravel()
    grafo = coo_matrix(
        (np.ones(len(origen)), (origen, destino)), shape=(n_vertices, n_vertices)
    )
    _, etiqueta_vertice = connected_components(grafo, directed=False)
    etiqueta_cara = etiqueta_vertice[caras[:, 0]]
    caras_por_componente = np.bincount(etiqueta_cara)
    conservar = caras_por_componente >= CARAS_MIN_COMPONENTE * len(caras)
    conservar[np.argmax(caras_por_componente)] = True
    return caras[conservar[etiqueta_cara]]


def _sin_vertices_sueltos(vertices: Vertices, caras: Caras) -> tuple[Vertices, Caras]:
    """Quita los vértices que ninguna cara usa; los demás conservan su orden."""
    usados, nuevas = np.unique(caras, return_inverse=True)
    return vertices[usados], nuevas.reshape(caras.shape).astype(np.int64)


def _volumen_con_signo(vertices: Vertices, caras: Caras) -> float:
    """Volumen con signo (positivo con las caras hacia afuera), medido desde el centro.

    Restar el centro de los vértices no cambia el volumen de una malla cerrada y
    evita perder precisión cuando la malla está lejos del origen.
    """
    centrados = vertices - vertices.mean(axis=0)
    v0, v1, v2 = (centrados[caras[:, i]] for i in range(3))
    return float(np.einsum("ij,ij->", v0, np.cross(v1, v2)) / 6)


# --- Decimación (§6.5, B6) --------------------------------------------------------

_CANDADO_SIMPLIFICACION = threading.Lock()
"""fast-simplification guarda la malla en un estado global de C++ entre ``load``,
``simplify`` y ``return_points``: dos decimaciones en hilos distintos se pisarían."""


def decimar(m: Malla, objetivo: int) -> tuple[Malla, tuple[Aviso, ...]]:
    """Reduce la malla a ``objetivo`` ± 10 % triángulos con fast-simplification (RF-04).

    - Con ``M ≤ objetivo`` caras devuelve la misma malla, sin decimar ni subdividir,
      y el aviso ``pocos_triangulos`` con la cantidad real.
    - Si no, pide ``objetivo`` caras, lo mismo que ``r = 1 − objetivo/M`` (§6.5).
      El conteo de fast-simplification es aproximado: si el resultado cae fuera de
      ``objetivo`` ± ``TOLERANCIA_TRIANGULOS``, hace un único reintento desde la
      malla original con el pedido corregido en proporción (``pedido · objetivo /
      obtenido``, acotado a ``[1, M]``).

    La malla decimada no tiene vértices sin referenciar. No modifica ``m``.

    Raises:
        ErrorInterno: si después del reintento sigue fuera de ± 10 % (B6).
        ValueError: si ``objetivo < 1``; el rango de usuario lo valida antes
            ``pipeline.validar_parametros``.
    """
    if objetivo < 1:
        raise ValueError(f"el objetivo de triángulos debe ser ≥ 1: {objetivo}")
    total = len(m.caras)
    if total <= objetivo:
        return m, (aviso_pocos_triangulos(total, objetivo),)

    vertices = np.asarray(m.vertices, dtype=np.float64)
    caras = np.asarray(m.caras, dtype=np.int64)
    pedido = objetivo
    for _ in range(2):  # el intento y un único reintento correctivo
        nuevos_vertices, nuevas_caras = _simplificar(vertices, caras, pedido)
        obtenidas = len(nuevas_caras)
        if abs(obtenidas - objetivo) <= TOLERANCIA_TRIANGULOS * objetivo:
            return Malla(*_sin_vertices_sueltos(nuevos_vertices, nuevas_caras)), ()
        pedido = min(total, max(1, round(pedido * objetivo / max(obtenidas, 1))))
    raise ErrorInterno.con_detalle(
        PLANTILLA_DETALLE_DECIMACION.format(triangulos=obtenidas, objetivo=objetivo)
    )


def _simplificar(vertices: Vertices, caras: Caras, objetivo: int) -> tuple[Vertices, Caras]:
    """Adaptador de ``fast_simplification.simplify`` (§6.5): pide ``objetivo`` caras.

    Usa ``target_count``, que la versión instalada (0.2.0) convierte igual que
    ``target_reduction = 1 − objetivo/M``, sin el redondeo de pasar por un real.
    Las pruebas lo reemplazan para forzar el reintento y el error.
    """
    with _CANDADO_SIMPLIFICACION:
        puntos, triangulos = fast_simplification.simplify(vertices, caras, target_count=objetivo)
    return np.asarray(puntos, dtype=np.float64), np.asarray(triangulos, dtype=np.int64)
