"""Pruebas de la limpieza y la decimación (tarea 4.1, spec postproceso-utilizable · RF-04).

Cubren los escenarios "Fragmentos sueltos", "Decimación al objetivo" y "Objetivo
mayor que la malla", más las decisiones B5 y B6 de design §9 y el uso de
fast-simplification de §6.5. Usan la ``icosfera(k)`` de ``conftest.py``; las ayudas
propias de esta tarea viven en este archivo (tasks.md, "Archivos compartidos").

Ninguna prueba carga pesos: todas las mallas son sintéticas (RNF-05).
"""

from __future__ import annotations

import subprocess
import sys

import numpy as np
import pytest

from conversor3d import postproceso
from conversor3d.errores import (
    MENSAJE_GEOMETRIA_VACIA,
    ErrorGeometriaVacia,
    ErrorInterno,
    aviso_pocos_triangulos,
)
from conversor3d.postproceso import decimar, limpiar
from conversor3d.tipos import AREA_DEGENERADA, TOLERANCIA_TRIANGULOS, Malla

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


# --- Limpieza (B5) ----------------------------------------------------------------


def test_fragmentos_sueltos(icosfera):
    # Escenario "Fragmentos sueltos": icoesfera de 1 280 caras, un tetraedro aislado
    # y 3 caras de área cero. Las 3 caras degeneradas son de tres tipos: un índice
    # repetido, tres puntos alineados y un duplicado exacto de un vértice de la
    # esfera (que al fusionarse repite el índice). Las tres tocan la esfera, así
    # que solo las quita el criterio de cara degenerada.
    esfera = icosfera(3)
    a = esfera.vertices[0]
    alineados = Malla(np.array([a, a + 0.5, a + 1.0]), np.array([(0, 1, 2)]))
    duplicado = Malla(
        np.array([esfera.vertices[0], esfera.vertices[0].copy(), esfera.vertices[5]]),
        np.array([(0, 1, 2)]),
    )
    malla = _unir(esfera, _tetraedro(), alineados, duplicado)
    malla = Malla(
        malla.vertices, np.concatenate([malla.caras, np.array([(0, 0, 1)])])
    )  # índice repetido sobre vértices de la esfera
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


# --- El módulo ----------------------------------------------------------------------


def test_el_modulo_declara_su_api():
    assert {"limpiar", "decimar"} <= set(postproceso.__all__)


def test_postproceso_no_importa_dependencias_pesadas():
    # En un proceso aparte, como test_humo: importa el módulo, limpia y decima una
    # malla. Nada de eso debe cargar torch, gradio, mcp, rembg ni transformers (RNF-05).
    codigo = """
import sys
import numpy as np
from conversor3d.postproceso import decimar, limpiar
from conversor3d.tipos import Malla

t = np.linspace(0, 2 * np.pi, 40, endpoint=False)
anillo = np.stack([np.cos(t), np.sin(t), np.zeros_like(t)], axis=1)
vertices = np.concatenate([anillo, [(0, 0, 1), (0, 0, -1)]])
caras = [(i, (i + 1) % 40, 40) for i in range(40)] + [((i + 1) % 40, i, 41) for i in range(40)]
decimar(limpiar(Malla(vertices, np.array(caras))), 40)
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
