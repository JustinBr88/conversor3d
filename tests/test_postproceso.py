"""Pruebas del post-proceso (spec postproceso-utilizable · RF-04, RF-06 y RNF-07).

Cubren los escenarios "Fragmentos sueltos", "Decimación al objetivo", "Objetivo
mayor que la malla" (tarea 4.1), "Caja sintética" y "Verificación final" (tarea
4.2), más las decisiones B5 y B6 de design §9, el uso de fast-simplification de
§6.5 y las verificaciones de ``ModeloFinal`` de §2.2. Usan la ``icosfera(k)`` y la
``caja`` de ``conftest.py``; las ayudas propias de estas tareas viven en este
archivo (tasks.md, "Archivos compartidos").

Ninguna prueba carga pesos: todas las mallas son sintéticas (RNF-05).
"""

from __future__ import annotations

import subprocess
import sys

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from conversor3d import postproceso
from conversor3d.errores import (
    MENSAJE_GEOMETRIA_VACIA,
    ErrorGeometriaVacia,
    ErrorInterno,
    aviso_pocos_triangulos,
)
from conversor3d.postproceso import (
    aplicar,
    decimar,
    en_tolerancia,
    inversa,
    limpiar,
    normales_vertice,
    normalizacion,
    validar_final,
)
from conversor3d.reconstruccion import ROTACION_TRIPOSR
from conversor3d.textura import desplegar_uv
from conversor3d.tipos import (
    AREA_DEGENERADA,
    TOLERANCIA_TRIANGULOS,
    Malla,
    ModeloFinal,
    Similitud,
)

# --- Ayudas -----------------------------------------------------------------------


def _unir(*mallas: Malla) -> Malla:
    """Junta varias mallas en una sola, sin fusionar vértices."""
    vertices, caras, desplazamiento = [], [], 0
    for malla in mallas:
        vertices.append(malla.vertices)
        caras.append(malla.caras + desplazamiento)
        desplazamiento += len(malla.vertices)
    return Malla(np.concatenate(vertices), np.concatenate(caras))


def _mover(malla: Malla, desplazamiento: tuple[float, float, float]) -> Malla:
    return Malla(malla.vertices + np.asarray(desplazamiento), malla.caras.copy())


def _invertir(malla: Malla) -> Malla:
    """Misma malla con todas las caras en sentido horario vistas desde afuera."""
    return Malla(malla.vertices.copy(), malla.caras[:, ::-1].copy())


def _tetraedro(centro: tuple[float, float, float] = (5.0, 0.0, 0.0)) -> Malla:
    """Tetraedro aislado de 4 caras, orientado hacia afuera."""
    vertices = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], np.float64) * 0.3
    caras = np.array([(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)], np.int64)
    return Malla(vertices + np.asarray(centro), caras)


def _volumen_con_signo(malla: Malla) -> float:
    v0, v1, v2 = (malla.vertices[malla.caras[:, i]] for i in range(3))
    return float(np.einsum("ij,ij->", v0, np.cross(v1, v2)) / 6)


def _areas(malla: Malla) -> np.ndarray:
    v0, v1, v2 = (malla.vertices[malla.caras[:, i]] for i in range(3))
    return 0.5 * np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)


def _caras_por_coordenadas(malla: Malla) -> set[tuple[tuple[float, ...], ...]]:
    """Cada cara como sus 3 vértices, rotados para empezar por el menor.

    No depende de la numeración de los vértices, pero sí del sentido de giro: una
    cara invertida da otra tupla.
    """
    resultado = set()
    for cara in malla.caras:
        puntos = [tuple(malla.vertices[i]) for i in cara]
        inicio = puntos.index(min(puntos))
        resultado.add(tuple(puntos[inicio:] + puntos[:inicio]))
    return resultado


def _assert_sin_vertices_sueltos(malla: Malla) -> None:
    np.testing.assert_array_equal(np.unique(malla.caras), np.arange(len(malla.vertices)))


def _assert_hacia_afuera(malla: Malla) -> None:
    """Cada normal de cara apunta lejos del centro (vale para mallas convexas)."""
    v0, v1, v2 = (malla.vertices[malla.caras[:, i]] for i in range(3))
    normales = np.cross(v1 - v0, v2 - v0)
    centroides = (v0 + v1 + v2) / 3 - malla.vertices.mean(axis=0)
    assert np.all(np.einsum("ij,ij->i", normales, centroides) > 0)


def _con_fragmentos(esfera: Malla) -> Malla:
    """La entrada de "Fragmentos sueltos": la esfera, un tetraedro y 3 caras de área cero.

    Las 3 caras degeneradas son de tres tipos: un índice repetido, tres puntos
    alineados y un duplicado exacto de un vértice de la esfera (que al fusionarse
    repite el índice). Las tres tocan la esfera, así que solo las quita el criterio
    de cara degenerada.
    """
    a = esfera.vertices[0]
    alineados = Malla(np.array([a, a + 0.5, a + 1.0]), np.array([(0, 1, 2)]))
    duplicado = Malla(
        np.array([esfera.vertices[0], esfera.vertices[0].copy(), esfera.vertices[5]]),
        np.array([(0, 1, 2)]),
    )
    malla = _unir(esfera, _tetraedro(), alineados, duplicado)
    return Malla(
        malla.vertices, np.concatenate([malla.caras, np.array([(0, 0, 1)])])
    )  # índice repetido sobre vértices de la esfera


# --- Limpieza (B5) ----------------------------------------------------------------


def test_fragmentos_sueltos(icosfera):
    # Escenario "Fragmentos sueltos": icoesfera de 1 280 caras, un tetraedro aislado
    # y 3 caras de área cero.
    esfera = icosfera(3)
    malla = _con_fragmentos(esfera)
    assert len(malla.caras) == 1_280 + 4 + 3

    limpia = limpiar(malla)

    assert len(limpia.caras) == 1_280
    assert len(limpia.vertices) == 642  # 10·4³ + 2
    _assert_sin_vertices_sueltos(limpia)
    assert _caras_por_coordenadas(limpia) == _caras_por_coordenadas(esfera)


def test_una_malla_limpia_vuelve_igual(icosfera):
    esfera = icosfera(3)

    limpia = limpiar(esfera)

    np.testing.assert_array_equal(limpia.vertices, esfera.vertices)
    np.testing.assert_array_equal(limpia.caras, esfera.caras)
    assert limpia.vertices.dtype == np.float64
    assert limpia.caras.dtype == np.int64


def test_fusiona_vertices_duplicados_exactos(icosfera):
    # Cada cara con sus propios 3 vértices, como una "sopa de triángulos". Sin
    # fusionar, cada cara sería una componente de 1/320 (< 1 %) y se perderían.
    esfera = icosfera(2)
    sopa = Malla(
        esfera.vertices[esfera.caras].reshape(-1, 3),
        np.arange(3 * len(esfera.caras)).reshape(-1, 3),
    )

    limpia = limpiar(sopa)

    assert len(limpia.caras) == 320
    assert len(limpia.vertices) == 162
    assert _caras_por_coordenadas(limpia) == _caras_por_coordenadas(esfera)


def test_quita_caras_duplicadas(icosfera):
    esfera = icosfera(2)
    repetidas = esfera.caras[:5][:, [1, 2, 0]]  # mismas caras, otra rotación
    malla = Malla(esfera.vertices, np.concatenate([esfera.caras, repetidas]))

    limpia = limpiar(malla)

    assert len(limpia.caras) == 320
    assert _caras_por_coordenadas(limpia) == _caras_por_coordenadas(esfera)


@pytest.mark.parametrize(
    "tercer_vertice",
    [
        pytest.param((2.0, 0.0, 0.0), id="area-cero"),
        pytest.param((0.5, 1e-13, 0.0), id="area-bajo-el-umbral"),
        pytest.param((0.5, np.nan, 0.0), id="nan"),
        pytest.param((0.5, np.inf, 0.0), id="inf"),
    ],
)
def test_quita_caras_degeneradas_o_no_finitas(icosfera, tercer_vertice):
    # La cara comparte un vértice con la esfera: es de la componente grande, así que
    # solo la quita el criterio de cara degenerada, no el de componentes chicas.
    esfera = icosfera(2)
    a = esfera.vertices[0]
    cara = Malla(np.array([a, a + (1.0, 0.0, 0.0), a + tercer_vertice]), np.array([(0, 1, 2)]))

    limpia = limpiar(_unir(esfera, cara))

    assert len(limpia.caras) == 320
    assert np.isfinite(limpia.vertices).all()
    _assert_sin_vertices_sueltos(limpia)


def test_conserva_una_cara_justo_sobre_el_umbral_de_area(icosfera):
    # Un triángulo rectángulo de catetos 1 y 4e-12 tiene área 2e-12 > 1e-12: no es
    # degenerado. Va pegado a la esfera (comparte un vértice) para no ser una
    # componente aparte de menos del 1 %.
    esfera = icosfera(2)
    a = esfera.vertices[0]
    cara = Malla(np.array([a, a + (1.0, 0.0, 0.0), a + (0.0, 4e-12, 0.0)]), np.array([(0, 1, 2)]))

    limpia = limpiar(_unir(esfera, cara))

    assert len(limpia.caras) == 321
    assert _areas(limpia).min() > AREA_DEGENERADA


def test_conserva_componentes_de_al_menos_el_1_por_ciento(icosfera):
    # 1 280 caras de la esfera grande + 36 icosaedros de 20 caras = 2 000 caras:
    # cada icosaedro tiene justo el 1 % y se conserva.
    grande = icosfera(3)
    chicas = [_mover(icosfera(0, radio=0.1), (3.0 + i, 0.0, 0.0)) for i in range(36)]

    limpia = limpiar(_unir(grande, *chicas))

    assert len(limpia.caras) == 2_000


def test_descarta_componentes_de_menos_del_1_por_ciento(icosfera):
    # Con 37 icosaedros el total es 2 020 caras y cada uno tiene el 0,99 %.
    grande = icosfera(3)
    chicas = [_mover(icosfera(0, radio=0.1), (3.0 + i, 0.0, 0.0)) for i in range(37)]

    limpia = limpiar(_unir(grande, *chicas))

    assert len(limpia.caras) == 1_280
    assert _caras_por_coordenadas(limpia) == _caras_por_coordenadas(grande)


def test_conserva_siempre_la_componente_mas_grande():
    # 101 tetraedros iguales: cada uno tiene 4/404 = 0,99 % de las caras, todos por
    # debajo del 1 %. Igual queda uno.
    tetraedros = [_tetraedro((2.0 * i, 0.0, 0.0)) for i in range(101)]

    limpia = limpiar(_unir(*tetraedros))

    assert len(limpia.caras) == 4
    assert len(limpia.vertices) == 4


def test_orienta_las_caras_hacia_afuera(icosfera):
    esfera = icosfera(3)

    limpia = limpiar(_invertir(esfera))

    assert _volumen_con_signo(limpia) > 0
    _assert_hacia_afuera(limpia)
    assert _caras_por_coordenadas(limpia) == _caras_por_coordenadas(esfera)


def test_orienta_hacia_afuera_lejos_del_origen(icosfera):
    # El volumen con signo se mide desde el centro de la malla: lejos del origen
    # sigue siendo correcto.
    lejana = _mover(_invertir(icosfera(3)), (1e3, -2e3, 5e2))

    limpia = limpiar(lejana)

    _assert_hacia_afuera(limpia)


def test_no_invierte_una_cavidad_interior(icosfera):
    # Una esfera hueca: la cáscara de afuera mira hacia afuera y la de adentro,
    # hacia la cavidad (hacia el centro). El volumen total es positivo y nada cambia.
    afuera = icosfera(3)
    adentro = _invertir(icosfera(3, radio=0.5))

    limpia = limpiar(_unir(afuera, adentro))

    assert len(limpia.caras) == 2 * 1_280
    esperadas = _caras_por_coordenadas(afuera) | _caras_por_coordenadas(adentro)
    assert _caras_por_coordenadas(limpia) == esperadas


def test_no_modifica_la_malla_de_entrada(icosfera):
    malla = _unir(_invertir(icosfera(2)), _tetraedro())
    vertices, caras = malla.vertices.copy(), malla.caras.copy()

    limpiar(malla)

    np.testing.assert_array_equal(malla.vertices, vertices)
    np.testing.assert_array_equal(malla.caras, caras)


def test_malla_vacia():
    vacia = Malla(np.zeros((0, 3)), np.zeros((0, 3), np.int64))

    with pytest.raises(ErrorGeometriaVacia) as error:
        limpiar(vacia)

    assert str(error.value) == MENSAJE_GEOMETRIA_VACIA


def test_vacia_despues_de_limpiar():
    # Vértices sin caras válidas: solo un índice repetido y tres puntos alineados.
    malla = Malla(
        np.array([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (2.0, 0.0, 0.0)]),
        np.array([(0, 0, 1), (0, 1, 2)]),
    )

    with pytest.raises(ErrorGeometriaVacia):
        limpiar(malla)


# --- Decimación (§6.5, B6) --------------------------------------------------------


def test_decimacion_al_objetivo(icosfera):
    # Escenario "Decimación al objetivo": 81 920 → 18 000–22 000 y caja ≤ 2 %.
    esfera = icosfera(6)
    assert len(esfera.caras) == 81_920

    decimada, avisos = decimar(esfera, 20_000)

    assert 18_000 <= len(decimada.caras) <= 22_000
    assert avisos == ()
    dimension_mayor = np.ptp(esfera.vertices, axis=0).max()
    for extremo in (np.min, np.max):
        diferencia = np.abs(extremo(decimada.vertices, axis=0) - extremo(esfera.vertices, axis=0))
        assert np.all(diferencia <= 0.02 * dimension_mayor), diferencia
    assert decimada.vertices.dtype == np.float64
    assert decimada.caras.dtype == np.int64
    _assert_sin_vertices_sueltos(decimada)
    _assert_hacia_afuera(decimada)


@pytest.mark.parametrize("objetivo", [1_000, 5_000, 60_000, 81_919])
def test_decimacion_dentro_de_la_tolerancia(icosfera, objetivo):
    decimada, avisos = decimar(icosfera(6), objetivo)

    assert abs(len(decimada.caras) - objetivo) <= TOLERANCIA_TRIANGULOS * objetivo
    assert avisos == ()
    assert _areas(decimada).min() > AREA_DEGENERADA


def test_objetivo_mayor_que_la_malla(icosfera):
    # Escenario "Objetivo mayor que la malla": 5 120 caras intactas y el aviso.
    esfera = icosfera(4)
    assert len(esfera.caras) == 5_120

    resultado, avisos = decimar(esfera, 20_000)

    np.testing.assert_array_equal(resultado.vertices, esfera.vertices)
    np.testing.assert_array_equal(resultado.caras, esfera.caras)
    assert avisos == (aviso_pocos_triangulos(5_120, 20_000),)
    assert avisos[0].codigo == "pocos_triangulos"
    assert "5120" in avisos[0].texto


def test_objetivo_igual_a_la_malla_no_simplifica(icosfera, monkeypatch):
    # La spec dice "≤ objetivo": con justo el objetivo tampoco se toca la malla.
    def no_llamar(*args):
        raise AssertionError("no debía simplificar")

    monkeypatch.setattr(postproceso, "_simplificar", no_llamar)
    esfera = icosfera(4)

    resultado, avisos = decimar(esfera, 5_120)

    assert len(resultado.caras) == 5_120
    assert [aviso.codigo for aviso in avisos] == ["pocos_triangulos"]


class _SimplificadorFalso:
    """Doble de ``_simplificar``: devuelve las primeras ``n`` caras de la lista ``conteos``."""

    def __init__(self, *conteos: int) -> None:
        self.conteos = list(conteos)
        self.pedidos: list[int] = []

    def __call__(self, vertices, caras, objetivo):
        self.pedidos.append(objetivo)
        n = self.conteos.pop(0)
        return vertices.copy(), caras[:n].copy()


def test_sin_reintento_si_cumple_al_primer_intento(icosfera, monkeypatch):
    falso = _SimplificadorFalso(20_500)
    monkeypatch.setattr(postproceso, "_simplificar", falso)

    decimada, _ = decimar(icosfera(6), 20_000)

    assert falso.pedidos == [20_000]
    assert len(decimada.caras) == 20_500


def test_reintento_correctivo(icosfera, monkeypatch):
    # Pidió 20 000 y dejó 25 000 (fuera de ± 10 %): el reintento corrige el pedido
    # en proporción, 20 000 · 20 000 / 25 000 = 16 000.
    falso = _SimplificadorFalso(25_000, 19_000)
    monkeypatch.setattr(postproceso, "_simplificar", falso)

    decimada, avisos = decimar(icosfera(6), 20_000)

    assert falso.pedidos == [20_000, 16_000]
    assert len(decimada.caras) == 19_000
    assert avisos == ()


def test_reintento_si_se_pasa_de_largo(icosfera, monkeypatch):
    falso = _SimplificadorFalso(16_000, 20_000)
    monkeypatch.setattr(postproceso, "_simplificar", falso)

    decimar(icosfera(6), 20_000)

    assert falso.pedidos == [20_000, 25_000]


def test_el_pedido_corregido_no_supera_la_malla(icosfera, monkeypatch):
    # Si el primer intento deja casi nada, el pedido corregido se acota a la malla.
    falso = _SimplificadorFalso(0, 20_000)
    monkeypatch.setattr(postproceso, "_simplificar", falso)

    decimar(icosfera(6), 20_000)

    assert falso.pedidos == [20_000, 81_920]


def test_error_interno_si_sigue_fuera_de_rango(icosfera, monkeypatch):
    falso = _SimplificadorFalso(25_000, 23_000)
    monkeypatch.setattr(postproceso, "_simplificar", falso)

    with pytest.raises(ErrorInterno) as error:
        decimar(icosfera(6), 20_000)

    assert len(falso.pedidos) == 2  # un solo reintento
    mensaje = str(error.value)
    assert mensaje.startswith("error interno (")
    assert "± 10 %" in mensaje
    assert "23000" in mensaje and "20000" in mensaje


def test_decimar_no_modifica_la_malla_de_entrada(icosfera):
    esfera = icosfera(5)
    vertices, caras = esfera.vertices.copy(), esfera.caras.copy()

    decimar(esfera, 5_000)

    np.testing.assert_array_equal(esfera.vertices, vertices)
    np.testing.assert_array_equal(esfera.caras, caras)


def test_objetivo_no_positivo(icosfera):
    with pytest.raises(ValueError):
        decimar(icosfera(2), 0)


def test_limpiar_y_decimar_encadenados(icosfera):
    # El orden del pipeline (design §5): limpiar y después decimar.
    malla = _unir(_invertir(icosfera(6)), _tetraedro((3.0, 0.0, 0.0)))

    decimada, avisos = decimar(limpiar(malla), 20_000)

    assert 18_000 <= len(decimada.caras) <= 22_000
    assert avisos == ()
    _assert_hacia_afuera(decimada)


@pytest.mark.parametrize(
    ("triangulos", "dentro"),
    [(900, True), (899, False), (1_100, True), (1_101, False), (1_000, True)],
)
def test_en_tolerancia_incluye_los_bordes_del_10_por_ciento(triangulos, dentro):
    # El mismo control que usan decimar y el pipeline (B6): intervalo cerrado.
    assert en_tolerancia(triangulos, 1_000) is dentro


# --- Normalización (RF-06) ----------------------------------------------------------

_CICLICA = np.array([(0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)])  # (x,y,z)→(y,z,x)
_OBLICUA = Rotation.from_euler("xyz", (17.0, -40.0, 63.0), degrees=True).as_matrix()


def _transformar(malla: Malla, t: Similitud) -> Malla:
    return Malla(aplicar(t, malla.vertices), malla.caras.copy())


def _dimensiones(vertices: np.ndarray) -> np.ndarray:
    return np.ptp(vertices.astype(np.float64), axis=0)


def _assert_apoyada_y_centrada(vertices: np.ndarray, dimension_max: float) -> None:
    """Base en y = 0, centro de la caja en x = z = 0 y dimensión mayor pedida (RF-06)."""
    vertices = vertices.astype(np.float64)
    minimo, maximo = vertices.min(axis=0), vertices.max(axis=0)
    centro = (minimo + maximo) / 2
    holgura = 1e-6 * dimension_max
    assert abs(minimo[1]) <= holgura
    assert abs(centro[0]) <= holgura
    assert abs(centro[2]) <= holgura
    assert (maximo - minimo).max() == pytest.approx(dimension_max, rel=1e-6)


def test_caja_sintetica(caja):
    # Escenario "Caja sintética": 2 × 4 × 1 desplazada del origen, ya con Y arriba.
    desplazada = caja((2.0, 4.0, 1.0), centro=(3.0, -7.0, 5.0))

    t = normalizacion(desplazada, np.eye(3), 1.0)
    final = limpiar(_transformar(desplazada, t))

    np.testing.assert_allclose(_dimensiones(final.vertices), (0.5, 1.0, 0.25), rtol=1e-6)
    _assert_apoyada_y_centrada(final.vertices, 1.0)
    _assert_hacia_afuera(final)
    centro = (final.vertices.min(axis=0) + final.vertices.max(axis=0)) / 2
    normales = normales_vertice(final)
    assert np.all(np.einsum("ij,ij->i", normales, final.vertices - centro) > 0)


def test_la_rotacion_se_aplica_antes_de_medir(caja):
    # En el marco del motor (Z arriba) la caja mide 1 × 2 × 4; con la rotación real
    # de TripoSR queda en 2 × 4 × 1 y recién ahí se escala y se apoya.
    del_motor = caja((1.0, 2.0, 4.0), centro=(-2.0, 6.0, 9.0))

    t = normalizacion(del_motor, ROTACION_TRIPOSR, 1.0)
    final = _transformar(del_motor, t)

    np.testing.assert_array_equal(t.rotacion, ROTACION_TRIPOSR)
    np.testing.assert_allclose(_dimensiones(final.vertices), (0.5, 1.0, 0.25), rtol=1e-6)
    _assert_apoyada_y_centrada(final.vertices, 1.0)
    _assert_hacia_afuera(final)  # una rotación propia no invierte las caras


@pytest.mark.parametrize("dimension_max", [0.01, 1.0, 2.5, 100.0])
def test_dimension_mayor_con_una_rotacion_oblicua(icosfera, dimension_max):
    malla = _mover(icosfera(3, radio=7.0), (40.0, -3.0, 11.0))
    malla = Malla(malla.vertices * (1.0, 0.3, 2.0), malla.caras)

    t = normalizacion(malla, _OBLICUA, dimension_max)

    _assert_apoyada_y_centrada(aplicar(t, malla.vertices), dimension_max)
    assert isinstance(t.escala, float) and t.escala > 0
    assert np.linalg.det(t.rotacion) == pytest.approx(1.0)
    assert t.traslacion.shape == (3,)


def test_una_malla_plana_se_normaliza():
    # Sin espesor en z: la dimensión mayor sigue definida.
    plana = Malla(
        np.array([(0.0, 0.0, 5.0), (4.0, 0.0, 5.0), (0.0, 2.0, 5.0)]), np.array([(0, 1, 2)])
    )

    t = normalizacion(plana, np.eye(3), 1.0)

    _assert_apoyada_y_centrada(aplicar(t, plana.vertices), 1.0)


def test_la_caja_se_mide_con_la_malla_ya_limpia(icosfera):
    # Un tetraedro (4 de 1 284 caras, menos del 1 %) lejos de la esfera, como la
    # pieza que la decimación puede dejar por debajo del umbral. Si se limpia
    # después de normalizar, la caja medida lo incluía y el modelo queda chico.
    sucia = _unir(icosfera(3), _tetraedro((0.0, 5.0, 0.0)))

    antes = limpiar(_transformar(sucia, normalizacion(sucia, np.eye(3), 1.0)))
    limpia = limpiar(sucia)
    despues = _transformar(limpia, normalizacion(limpia, np.eye(3), 1.0))

    assert _dimensiones(antes.vertices).max() < 0.5
    _assert_apoyada_y_centrada(despues.vertices, 1.0)


def test_la_similitud_no_comparte_la_rotacion_recibida(caja):
    rotacion = np.eye(3)

    t = normalizacion(caja(), rotacion, 1.0)
    rotacion[0, 0] = -1.0

    np.testing.assert_array_equal(t.rotacion, np.eye(3))


@pytest.mark.parametrize(
    "rotacion",
    [
        pytest.param(np.diag((1.0, 1.0, -1.0)), id="reflejo"),
        pytest.param(_CICLICA[[1, 0, 2]], id="permutacion-impar"),
        pytest.param(-np.eye(3), id="inversion"),
        pytest.param(np.diag((2.0, 0.5, 1.0)), id="escala-no-uniforme"),
        pytest.param(2.0 * np.eye(3), id="escala"),
        pytest.param(np.array([(1.0, 0.1, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]), id="cizalla"),
        pytest.param(np.eye(4), id="forma"),
        pytest.param(np.full((3, 3), np.nan), id="nan"),
    ],
)
def test_rechaza_lo_que_no_es_una_rotacion_propia(caja, rotacion):
    with pytest.raises(ValueError, match="rotación"):
        normalizacion(caja(), rotacion, 1.0)


@pytest.mark.parametrize("dimension_max", [0.0, -1.0, float("nan"), float("inf")])
def test_rechaza_una_dimension_que_no_es_positiva(caja, dimension_max):
    with pytest.raises(ValueError, match="dimensión"):
        normalizacion(caja(), np.eye(3), dimension_max)


@pytest.mark.parametrize(
    "vertices",
    [
        pytest.param(np.zeros((0, 3)), id="sin-vertices"),
        pytest.param(np.full((3, 3), 2.0), id="un-solo-punto"),
        pytest.param(np.array([(0.0, 0.0, 0.0), (1.0, np.nan, 0.0), (0.0, 1.0, 0.0)]), id="nan"),
        pytest.param(np.array([(0.0, 0.0, 0.0), (np.inf, 0.0, 0.0), (0.0, 1.0, 0.0)]), id="inf"),
        pytest.param(
            np.array([(-1e308, 0.0, 0.0), (1e308, 0.0, 0.0), (0.0, 1.0, 0.0)]),
            id="extension-que-desborda",
        ),
    ],
)
def test_normalizar_una_malla_degenerada(vertices):
    caras = np.array([(0, 1, 2)]) if len(vertices) else np.zeros((0, 3), np.int64)

    with pytest.raises(ErrorGeometriaVacia):
        normalizacion(Malla(vertices, caras), np.eye(3), 1.0)


# --- aplicar e inversa --------------------------------------------------------------


def test_aplicar_rota_despues_escala_y_al_final_traslada():
    # p' = escala · R · p + t. Con la cíclica, (1, 2, 3) → (2, 3, 1) → ×10 → +t.
    t = Similitud(_CICLICA, 10.0, np.array([1.0, 2.0, 3.0]))

    np.testing.assert_allclose(aplicar(t, np.array([1.0, 2.0, 3.0])), (21.0, 32.0, 13.0))


def test_aplicar_devuelve_float64_y_no_modifica_los_puntos():
    t = Similitud(_OBLICUA, 3.0, np.array([1.0, 2.0, 3.0]))
    puntos = np.random.default_rng(0).random((5, 3)).astype(np.float32)
    copia = puntos.copy()

    resultado = aplicar(t, puntos)

    assert resultado.dtype == np.float64 and resultado.shape == (5, 3)
    np.testing.assert_array_equal(puntos, copia)
    assert aplicar(t, np.zeros((0, 3))).shape == (0, 3)


@pytest.mark.parametrize("escala", [1e-3, 0.37, 250.0])
def test_inversa_deshace_la_transformacion(escala):
    # La usa el horneado: consulta el color con T⁻¹ (design §5).
    t = Similitud(_OBLICUA, escala, np.array([4.0, -2.0, 9.0]))
    puntos = np.random.default_rng(1).uniform(-5, 5, (200, 3))

    vuelta = inversa(t)

    np.testing.assert_allclose(aplicar(vuelta, aplicar(t, puntos)), puntos, atol=1e-9 / escala)
    np.testing.assert_allclose(aplicar(t, aplicar(vuelta, puntos)), puntos, atol=1e-9)
    assert vuelta.escala == pytest.approx(1 / escala)
    assert np.linalg.det(vuelta.rotacion) == pytest.approx(1.0)


def test_inversa_de_una_normalizacion(icosfera):
    esfera = _mover(icosfera(2, radio=3.0), (1.0, 2.0, 3.0))
    t = normalizacion(esfera, ROTACION_TRIPOSR, 1.0)

    de_vuelta = aplicar(inversa(t), aplicar(t, esfera.vertices))

    np.testing.assert_allclose(de_vuelta, esfera.vertices, atol=1e-12)


# --- Normales por vértice -----------------------------------------------------------


def _assert_unitarias(normales: np.ndarray) -> None:
    np.testing.assert_allclose(np.linalg.norm(normales, axis=1), 1.0, atol=1e-12)


def test_normales_de_una_esfera_apuntan_hacia_afuera(icosfera):
    esfera = icosfera(3)

    normales = normales_vertice(esfera)

    assert normales.shape == esfera.vertices.shape and normales.dtype == np.float64
    _assert_unitarias(normales)
    assert np.einsum("ij,ij->i", normales, esfera.vertices).min() > 0.999


def test_las_normales_se_ponderan_por_area():
    # El vértice 0 toca una cara de área 2 que mira a +Z y otra de área 0,5 que
    # mira a +Y: la normal es (0, 1, 4)/√17 y no el promedio simple (0, 1, 1)/√2.
    vertices = np.array(
        [(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, 2.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)]
    )
    malla = Malla(vertices, np.array([(0, 1, 2), (0, 3, 4)]))

    normales = normales_vertice(malla)

    np.testing.assert_allclose(normales[0], np.array((0.0, 1.0, 4.0)) / np.sqrt(17))
    np.testing.assert_allclose(normales[1], (0.0, 0.0, 1.0))
    np.testing.assert_allclose(normales[3], (0.0, 1.0, 0.0))


def test_las_normales_son_unitarias_aunque_no_haya_direccion():
    # Vértice 0: dos caras iguales y opuestas que se anulan. Vértice 3: ninguna
    # cara. Vértices 4 a 6: solo una cara de área cero. Todos reciben longitud 1.
    vertices = np.array(
        [(0, 0, 0), (1, 0, 0), (0, 1, 0), (9, 9, 9), (2, 2, 2), (3, 3, 3), (4, 4, 4)],
        np.float64,
    )
    malla = Malla(vertices, np.array([(0, 1, 2), (0, 2, 1), (4, 5, 6)]))

    normales = normales_vertice(malla)

    _assert_unitarias(normales)
    np.testing.assert_array_equal(normales[0], (0.0, 1.0, 0.0))
    np.testing.assert_array_equal(normales[3], (0.0, 1.0, 0.0))


def test_normales_no_modifica_la_malla(icosfera):
    esfera = icosfera(2)
    vertices, caras = esfera.vertices.copy(), esfera.caras.copy()

    normales_vertice(esfera)

    np.testing.assert_array_equal(esfera.vertices, vertices)
    np.testing.assert_array_equal(esfera.caras, caras)


# --- Validación final (RNF-07, §2.2) ------------------------------------------------


def _finalizar(malla: Malla, dimension_max: float = 1.0) -> Malla:
    """El tramo de design §5 que sigue a decimar: limpiar, normalizar y limpiar.

    La primera limpieza hace que la caja se mida sobre lo que de verdad queda. La
    última va sobre la geometría redondeada a float32, que es la que se exporta.
    """
    malla = limpiar(malla)
    t = normalizacion(malla, np.eye(3), dimension_max)
    return limpiar(Malla(aplicar(t, malla.vertices).astype(np.float32), malla.caras))


def _modelo(malla: Malla, **cambios: np.ndarray) -> ModeloFinal:
    campos = {
        "vertices": malla.vertices.astype(np.float32),
        "normales": normales_vertice(malla).astype(np.float32),
        "uv": np.random.default_rng(0).random((len(malla.vertices), 2), np.float32),
        "caras": malla.caras.astype(np.uint32),
        "textura": np.zeros((4, 4, 3), np.uint8),
    }
    campos.update(cambios)
    return ModeloFinal(**campos)


@pytest.mark.parametrize("escenario", ["fragmentos", "decimacion", "objetivo-mayor", "caja"])
def test_verificacion_final(icosfera, caja, escenario):
    # Escenario "Verificación final" sobre la malla final de cada escenario anterior.
    entrada, objetivo = {
        "fragmentos": (lambda: _con_fragmentos(icosfera(3)), 20_000),
        "decimacion": (lambda: icosfera(6), 20_000),
        "objetivo-mayor": (lambda: icosfera(4), 20_000),
        "caja": (lambda: caja((2.0, 4.0, 1.0), centro=(3.0, -7.0, 5.0)), 1_000),
    }[escenario]

    decimada, _ = decimar(limpiar(entrada()), objetivo)
    modelo = _modelo(_finalizar(decimada))

    assert validar_final(modelo) is None
    _assert_apoyada_y_centrada(modelo.vertices, 1.0)


def test_verificacion_final_con_las_uv_de_xatlas(icosfera):
    # Como en el pipeline (§6.2): normales sobre la malla soldada, reindexadas con
    # el vmapping de xatlas, y las UV y caras que devuelve ``desplegar_uv``.
    malla = _finalizar(limpiar(_con_fragmentos(icosfera(3))))
    vmapping, caras, uv = desplegar_uv(malla, 512)

    modelo = ModeloFinal(
        vertices=malla.vertices[vmapping].astype(np.float32),
        normales=normales_vertice(malla)[vmapping].astype(np.float32),
        uv=uv,
        caras=caras.astype(np.uint32),
        textura=np.zeros((512, 512, 3), np.uint8),
    )

    validar_final(modelo)


def test_uv_en_los_bordes_y_normales_con_redondeo_son_validas(caja):
    modelo = _modelo(caja())
    modelo.uv[0] = (0.0, 1.0)
    modelo.uv[1] = (1.0, 0.0)
    modelo.normales[0] *= 1 + 5e-6

    validar_final(modelo)


def _cambiar(campo: str, indice, valor):
    def cambio(modelo: ModeloFinal) -> dict[str, np.ndarray]:
        copia = getattr(modelo, campo).copy()
        copia[indice] = valor
        return {campo: copia}

    return cambio


def _reemplazar(campo: str, funcion):
    return lambda modelo: {campo: funcion(getattr(modelo, campo))}


def _vertice_suelto(modelo: ModeloFinal) -> dict[str, np.ndarray]:
    return {
        campo: np.concatenate([getattr(modelo, campo), getattr(modelo, campo)[:1]])
        for campo in ("vertices", "normales", "uv")
    }


def _cara_de_area_cero(modelo: ModeloFinal) -> dict[str, np.ndarray]:
    """Agrega el punto medio de una arista y la cara (extremo, medio, extremo)."""
    medio = (modelo.vertices[0] + modelo.vertices[1]) / 2
    nuevo = len(modelo.vertices)
    return {
        "vertices": np.concatenate([modelo.vertices, [medio]]),
        "normales": np.concatenate([modelo.normales, modelo.normales[:1]]),
        "uv": np.concatenate([modelo.uv, modelo.uv[:1]]),
        "caras": np.concatenate([modelo.caras, np.array([(0, nuevo, 1)], np.uint32)]),
    }


@pytest.mark.parametrize(
    ("cambio", "motivo"),
    [
        pytest.param(
            _cambiar("vertices", (0, 0), np.nan),
            "vertices tiene valores NaN o infinitos",
            id="nan-en-vertices",
        ),
        pytest.param(
            _cambiar("normales", (0, 1), np.inf),
            "normales tiene valores NaN o infinitos",
            id="inf-en-normales",
        ),
        pytest.param(
            _cambiar("uv", (0, 0), np.nan), "uv tiene valores NaN o infinitos", id="nan-en-uv"
        ),
        pytest.param(
            _cambiar("caras", (0, 0), 8), "índices de cara fuera de [0, 8)", id="indice-fuera"
        ),
        pytest.param(
            _cambiar("caras", 0, (0, 0, 1)), "caras degeneradas: 1", id="indice-repetido"
        ),
        pytest.param(_cara_de_area_cero, "caras degeneradas: 1", id="area-cero"),
        pytest.param(_vertice_suelto, "vértices sin referenciar: 1", id="vertice-suelto"),
        pytest.param(
            _cambiar("normales", 0, (1.01, 0.0, 0.0)),
            "normales que no son unitarias: 1",
            id="normal-larga",
        ),
        pytest.param(
            _cambiar("normales", 0, 0.0), "normales que no son unitarias: 1", id="normal-nula"
        ),
        pytest.param(_cambiar("uv", (0, 0), -0.001), "UV fuera de [0, 1]", id="uv-negativa"),
        pytest.param(_cambiar("uv", (0, 1), 1.001), "UV fuera de [0, 1]", id="uv-mayor-que-1"),
        pytest.param(
            _reemplazar("normales", lambda a: a[:-1]),
            "hay 8 vértices, 7 normales y 8 UV",
            id="faltan-normales",
        ),
        pytest.param(
            _reemplazar("vertices", lambda a: a.astype(np.float64)),
            "vertices debe ser (n, 3) float32",
            id="vertices-float64",
        ),
        pytest.param(
            _reemplazar("uv", lambda a: np.zeros((8, 3), np.float32)),
            "uv debe ser (n, 2) float32",
            id="uv-3-columnas",
        ),
        pytest.param(
            _reemplazar("caras", lambda a: a.astype(np.int64)),
            "caras debe ser (n, 3) uint32",
            id="caras-int64",
        ),
        pytest.param(
            _reemplazar("caras", lambda a: a.ravel()),
            "caras debe ser (n, 3) uint32",
            id="caras-planas",
        ),
        pytest.param(_reemplazar("caras", lambda a: a[:0]), "no tiene caras", id="sin-caras"),
        pytest.param(
            _reemplazar("textura", lambda a: np.zeros((4, 5, 3), np.uint8)),
            "textura debe ser (R, R, 3) uint8",
            id="textura-no-cuadrada",
        ),
        pytest.param(
            _reemplazar("textura", lambda a: np.zeros((4, 4, 4), np.uint8)),
            "textura debe ser (R, R, 3) uint8",
            id="textura-con-alfa",
        ),
        pytest.param(
            _reemplazar("textura", lambda a: a.astype(np.float32)),
            "textura debe ser (R, R, 3) uint8",
            id="textura-float",
        ),
        pytest.param(
            _reemplazar("textura", lambda a: np.zeros((0, 0, 3), np.uint8)),
            "textura debe ser (R, R, 3) uint8",
            id="textura-vacia",
        ),
    ],
)
def test_validacion_final_rechaza(caja, cambio, motivo):
    valido = _modelo(caja())
    validar_final(valido)

    with pytest.raises(ErrorInterno) as error:
        validar_final(_modelo(caja(), **cambio(valido)))

    assert str(error.value).startswith("error interno (la malla final no pasó la validación: ")
    assert motivo in str(error.value)


def test_validacion_final_mide_la_geometria_en_float32(icosfera):
    # Una astilla que pasa la limpieza en float64 (área 2e-11) queda con área cero
    # al redondear a float32, que es lo que se exporta: por eso se redondea antes de
    # la última limpieza (``_finalizar``).
    esfera = icosfera(3)
    a = esfera.vertices[0]
    astilla = Malla(
        np.array([a, a + (0.01, 0.0, 0.0), a + (0.005, 4e-9, 0.0)]), np.array([(0, 1, 2)])
    )
    en_float64 = limpiar(_unir(esfera, astilla))
    assert len(en_float64.caras) == 1_281

    with pytest.raises(ErrorInterno, match="caras degeneradas: 1"):
        validar_final(_modelo(en_float64))

    redondeada = Malla(en_float64.vertices.astype(np.float32), en_float64.caras)
    validar_final(_modelo(limpiar(redondeada)))


# --- El módulo ----------------------------------------------------------------------


def test_el_modulo_declara_su_api():
    assert {
        "limpiar",
        "decimar",
        "en_tolerancia",
        "normalizacion",
        "aplicar",
        "inversa",
        "normales_vertice",
        "validar_final",
    } <= set(postproceso.__all__)


def test_postproceso_no_importa_dependencias_pesadas():
    # En un proceso aparte, como test_humo: importa el módulo y pasa una malla por
    # todas sus funciones. Nada de eso debe cargar torch, gradio, mcp, rembg ni
    # transformers (RNF-05).
    codigo = """
import sys
import numpy as np
from conversor3d.postproceso import (
    aplicar, decimar, inversa, limpiar, normales_vertice, normalizacion, validar_final,
)
from conversor3d.tipos import Malla, ModeloFinal

t = np.linspace(0, 2 * np.pi, 40, endpoint=False)
anillo = np.stack([np.cos(t), np.sin(t), np.zeros_like(t)], axis=1)
vertices = np.concatenate([anillo, [(0, 0, 1), (0, 0, -1)]])
caras = [(i, (i + 1) % 40, 40) for i in range(40)] + [((i + 1) % 40, i, 41) for i in range(40)]
malla, _ = decimar(limpiar(Malla(vertices, np.array(caras))), 40)
similitud = normalizacion(malla, np.eye(3), 1.0)
aplicar(inversa(similitud), aplicar(similitud, malla.vertices))
validar_final(
    ModeloFinal(
        malla.vertices.astype(np.float32),
        normales_vertice(malla).astype(np.float32),
        np.zeros((len(malla.vertices), 2), np.float32),
        malla.caras.astype(np.uint32),
        np.zeros((1, 1, 3), np.uint8),
    )
)
pesadas = ("torch", "gradio", "mcp", "rembg", "transformers", "onnxruntime")
print(",".join(m for m in pesadas if m in sys.modules))
"""
    salida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    assert salida.stdout.strip() == ""
