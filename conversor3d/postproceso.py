"""Post-proceso de la malla: de la malla densa del motor a un modelo utilizable.

Spec postproceso-utilizable (RF-04, RF-06 y RNF-07), design §2.2, §3.2, §6.3, §6.5
y las decisiones B5 y B6 de §9. Limpia y decima (tarea 4.1), y normaliza, calcula
las normales y valida el modelo final (tarea 4.2).

Núcleo puro: NumPy, SciPy y fast-simplification, sin E/S. No importa torch, gradio,
mcp, rembg ni transformers (RNF-05).
"""

from __future__ import annotations

import math
import threading
from typing import Final

import fast_simplification
import numpy as np
import numpy.typing as npt
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from conversor3d.errores import (
    MOTIVO_CARAS_DEGENERADAS,
    MOTIVO_FILAS,
    MOTIVO_FORMA,
    MOTIVO_INDICES,
    MOTIVO_NO_FINITOS,
    MOTIVO_NORMALES,
    MOTIVO_SIN_CARAS,
    MOTIVO_UV,
    MOTIVO_VERTICES_SUELTOS,
    ErrorGeometriaVacia,
    ErrorInterno,
    aviso_pocos_triangulos,
)
from conversor3d.tipos import (
    AREA_DEGENERADA,
    CARAS_MIN_COMPONENTE,
    TOLERANCIA_TRIANGULOS,
    Aviso,
    Malla,
    ModeloFinal,
    Similitud,
)

__all__ = [
    "aplicar",
    "decimar",
    "en_tolerancia",
    "inversa",
    "limpiar",
    "normales_vertice",
    "normalizacion",
    "validar_final",
]

Vertices = npt.NDArray[np.float64]  # (N, 3)
Caras = npt.NDArray[np.int64]  # (M, 3)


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
``simplify`` y ``return_points``: dos decimaciones en hilos distintos se pisarían.
Toda decimación del proceso tiene que pasar por ``_simplificar``; una llamada directa a
fast-simplification (o a ``trimesh.simplify_quadric_decimation``, que delega en ella)
se salta el candado."""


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
        if en_tolerancia(obtenidas, objetivo):
            return Malla(*_sin_vertices_sueltos(nuevos_vertices, nuevas_caras)), ()
        pedido = min(total, max(1, round(pedido * objetivo / max(obtenidas, 1))))
    raise ErrorInterno.decimacion_fuera_de_rango(obtenidas, objetivo)


def en_tolerancia(triangulos: int, objetivo: int) -> bool:
    """``triangulos`` cae en ``objetivo`` ± ``TOLERANCIA_TRIANGULOS`` (RF-04, B6).

    La usan ``decimar`` y el pipeline, que repite el control con las caras que quedan
    después de las limpiezas que siguen a la decimación.
    """
    return abs(triangulos - objetivo) <= TOLERANCIA_TRIANGULOS * objetivo


def _simplificar(vertices: Vertices, caras: Caras, objetivo: int) -> tuple[Vertices, Caras]:
    """Adaptador de ``fast_simplification.simplify`` (§6.5): pide ``objetivo`` caras.

    Usa ``target_count``, que la versión instalada (0.2.0) convierte igual que
    ``target_reduction = 1 − objetivo/M``, sin el redondeo de pasar por un real.
    Las pruebas lo reemplazan para forzar el reintento y el error.
    """
    with _CANDADO_SIMPLIFICACION:
        puntos, triangulos = fast_simplification.simplify(vertices, caras, target_count=objetivo)
    return np.asarray(puntos, dtype=np.float64), np.asarray(triangulos, dtype=np.int64)


# --- Normalización (RF-06, §6.3) --------------------------------------------------

_TOLERANCIA_ROTACION: Final = 1e-6  # desvío admitido de R·Rᵀ respecto de la identidad
_ARRIBA: Final = (0.0, 1.0, 0.0)  # +Y, el eje vertical de glTF


def normalizacion(m: Malla, rotacion: npt.ArrayLike, dimension_max: float) -> Similitud:
    """La similitud que deja la malla de pie, apoyada y a escala (RF-06).

    Primero rota con ``rotacion`` y sobre la malla ya rotada mide la caja: la escala
    uniforme lleva su lado mayor a ``dimension_max`` metros, y la traslación pone la
    base en y = 0 y el centro de la caja en x = z = 0.

    ``rotacion`` es la del motor (``rotacion_a_gltf``, §6.3): este módulo no conoce
    sus ejes.

    La malla tiene que llegar ya limpia, **también después de decimar**: la caja se
    mide con todos sus vértices. Si una limpieza posterior quita una componente (la
    decimación puede dejar una pieza plana por debajo del 1 % de las caras), la
    caja medida deja de valer y el modelo sale chico o sin apoyar.

    No transforma ``m``: eso lo hace ``aplicar``.

    Raises:
        ErrorGeometriaVacia: sin vértices, con NaN o infinitos, o con una extensión
            nula o que desborda.
        ValueError: si ``rotacion`` no es una rotación propia (det = +1; un reflejo
            daría vuelta las caras) o ``dimension_max`` no es positiva y finita. El
            rango de usuario lo valida antes ``pipeline.validar_parametros``.
    """
    r = np.array(rotacion, dtype=np.float64)  # copia: la Similitud no comparte el array
    if not (
        r.shape == (3, 3)
        and np.allclose(r @ r.T, np.eye(3), rtol=0, atol=_TOLERANCIA_ROTACION)
        and np.linalg.det(r) > 0
    ):
        raise ValueError(f"no es una rotación propia (ortonormal y con det = +1): {r.tolist()}")
    if not (math.isfinite(dimension_max) and dimension_max > 0):
        raise ValueError(f"la dimensión mayor debe ser positiva y finita: {dimension_max}")

    vertices = np.asarray(m.vertices, dtype=np.float64)
    if len(vertices) == 0 or not np.isfinite(vertices).all():
        raise ErrorGeometriaVacia()
    rotados = vertices @ r.T
    minimo, maximo = rotados.min(axis=0), rotados.max(axis=0)
    with np.errstate(over="ignore"):  # un desborde da infinito, que se rechaza abajo
        mayor = float((maximo - minimo).max())
    if not 0 < mayor < math.inf:
        raise ErrorGeometriaVacia()

    escala = float(dimension_max) / mayor
    ancla = (minimo + maximo) / 2  # el punto de la malla rotada que va al origen
    ancla[1] = minimo[1]
    return Similitud(r, escala, -escala * ancla)


def aplicar(t: Similitud, puntos: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """``escala · R · p + traslación`` para puntos ``(3,)`` o ``(K, 3)``. Devuelve float64."""
    p = np.asarray(puntos, dtype=np.float64)
    return t.escala * (p @ t.rotacion.T) + t.traslacion


def inversa(t: Similitud) -> Similitud:
    """La similitud que deshace ``t``: ``p = (1/escala) · Rᵀ · (p' − traslación)``.

    El horneado la usa para consultar el color en el marco del motor (design §5).
    """
    r = t.rotacion.T.copy()
    escala = 1.0 / t.escala
    return Similitud(r, escala, -escala * (r @ t.traslacion))


# --- Normales por vértice ---------------------------------------------------------


def normales_vertice(m: Malla) -> npt.NDArray[np.float64]:
    """Normales por vértice ``(N, 3)``, unitarias y ponderadas por el área de las caras.

    Cada cara suma a sus tres vértices el producto vectorial de dos aristas, que
    mide el doble de su área: sumarlo sin normalizar ya pondera. Con las caras en
    sentido antihorario vistas desde afuera, las normales miran hacia afuera.

    Un vértice sin dirección (sin caras con área, o con caras que se anulan) recibe
    +Y: ahí cualquier dirección es arbitraria, y la longitud tiene que ser 1.

    En el pipeline se calculan sobre la malla soldada y se reindexan con el
    ``vmapping`` de xatlas, así las costuras no se notan (§6.2).
    """
    vertices = np.asarray(m.vertices, dtype=np.float64)
    caras = np.asarray(m.caras, dtype=np.int64)
    v0, v1, v2 = (vertices[caras[:, i]] for i in range(3))
    por_cara = np.cross(v1 - v0, v2 - v0)

    suma = np.zeros_like(vertices)
    np.add.at(suma, caras, por_cara[:, None, :])
    largo = np.linalg.norm(suma, axis=1, keepdims=True)
    sin_direccion = largo[:, 0] == 0
    suma[sin_direccion] = _ARRIBA
    largo[sin_direccion] = 1.0
    return suma / largo


# --- Validación final (RNF-07, §2.2) ----------------------------------------------

_TOLERANCIA_NORMAL: Final = 1e-5  # desvío admitido de la longitud 1, ya en float32


def validar_final(m: ModeloFinal) -> None:
    """Verifica los invariantes de ``ModeloFinal`` antes de exportar (RNF-07, §2.2).

    En este orden, y se detiene en el primero que falla:

    1. formas y dtypes de §2.2, textura cuadrada, al menos una cara y las mismas
       filas en vértices, normales y UV;
    2. sin NaN ni infinitos;
    3. índices de cara en ``[0, N)``;
    4. sin caras degeneradas, con el mismo criterio que ``limpiar``;
    5. sin vértices sin referenciar;
    6. normales unitarias;
    7. UV en [0, 1].

    Las áreas se miden en float32, que es lo que se exporta: una cara que apenas
    supera el umbral en float64 puede quedar en cero al redondear. Por eso quien
    arma el modelo redondea a float32 antes de la última limpieza.

    Raises:
        ErrorInterno: con el primer invariante que no se cumple.
    """
    _validar_formas(m)
    for campo, valores in (("vertices", m.vertices), ("normales", m.normales), ("uv", m.uv)):
        if not np.isfinite(valores).all():
            raise ErrorInterno.modelo_invalido(MOTIVO_NO_FINITOS.format(campo=campo))

    total = len(m.vertices)
    caras = m.caras.astype(np.int64)
    if caras.max() >= total:  # vienen de uint32: nunca son negativos
        raise ErrorInterno.modelo_invalido(MOTIVO_INDICES.format(vertices=total))
    degeneradas = int(_degeneradas(m.vertices.astype(np.float64), caras).sum())
    if degeneradas:
        raise ErrorInterno.modelo_invalido(MOTIVO_CARAS_DEGENERADAS.format(cantidad=degeneradas))
    sueltos = total - len(np.unique(caras))
    if sueltos:
        raise ErrorInterno.modelo_invalido(MOTIVO_VERTICES_SUELTOS.format(cantidad=sueltos))

    largos = np.linalg.norm(m.normales.astype(np.float64), axis=1)
    no_unitarias = int((np.abs(largos - 1) > _TOLERANCIA_NORMAL).sum())
    if no_unitarias:
        raise ErrorInterno.modelo_invalido(MOTIVO_NORMALES.format(cantidad=no_unitarias))
    if m.uv.min() < 0 or m.uv.max() > 1:
        raise ErrorInterno.modelo_invalido(MOTIVO_UV)


def _validar_formas(m: ModeloFinal) -> None:
    """Formas, dtypes y cantidades de §2.2; lo demás se puede medir recién después."""
    for campo, valores, columnas, tipo in (
        ("vertices", m.vertices, 3, np.float32),
        ("normales", m.normales, 3, np.float32),
        ("uv", m.uv, 2, np.float32),
        ("caras", m.caras, 3, np.uint32),
    ):
        if valores.ndim != 2 or valores.shape[1] != columnas or valores.dtype != tipo:
            raise _forma_invalida(campo, valores, f"(n, {columnas}) {tipo.__name__}")

    textura = m.textura
    if not (
        textura.ndim == 3
        and textura.shape[0] == textura.shape[1] > 0
        and textura.shape[2] == 3
        and textura.dtype == np.uint8
    ):
        raise _forma_invalida("textura", textura, "(R, R, 3) uint8")

    if len(m.caras) == 0:
        raise ErrorInterno.modelo_invalido(MOTIVO_SIN_CARAS)
    if not len(m.vertices) == len(m.normales) == len(m.uv):
        motivo = MOTIVO_FILAS.format(
            vertices=len(m.vertices), normales=len(m.normales), uv=len(m.uv)
        )
        raise ErrorInterno.modelo_invalido(motivo)


def _forma_invalida(campo: str, valores: np.ndarray, esperado: str) -> ErrorInterno:
    motivo = MOTIVO_FORMA.format(
        campo=campo, esperado=esperado, forma=valores.shape, tipo=valores.dtype
    )
    return ErrorInterno.modelo_invalido(motivo)
