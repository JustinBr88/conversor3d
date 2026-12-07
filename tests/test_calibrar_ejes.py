"""Calibración de ejes (tarea 3.6): ``scripts/calibrar_ejes.py`` sin pesos (RNF-05).

Las mallas son sintéticas: una "taza" de dos cajas (el cuerpo y un asa arriba a la
derecha, asimétrica como la de la foto) y una "botella" alargada. Se arman en el marco de
glTF y se llevan a un marco "nativo" con una rotación conocida: el script tiene que
recuperarla. La corrida con TripoSR real está en ``tests/integracion/test_orientacion.py``.
Spec postproceso-utilizable (RF-06), design §6.3.
"""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conversor3d.modelos import ARCHIVOS_OBLIGATORIOS
from conversor3d.reconstruccion import ROTACION_TRIPOSR
from conversor3d.tipos import Malla

RAIZ_REPO = Path(__file__).resolve().parents[1]


def _cargar_script():
    ruta = RAIZ_REPO / "scripts" / "calibrar_ejes.py"
    spec = importlib.util.spec_from_file_location("calibrar_ejes", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses busca el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


cal = _cargar_script()

ESCALA = 100  # px por unidad en la máscara sintética
MARGEN = 40  # px de fondo alrededor del objeto en la máscara

# La taza en glTF (Y arriba, frente hacia +Z): cuerpo de 2 × 3 × 1,5 y asa a la derecha,
# arriba del centro, separada del cuerpo. (tamaño, centro) de cada caja.
CUERPO = ((2.0, 3.0, 1.5), (0.0, 0.0, 0.0))
ASA = ((0.6, 1.0, 0.4), (1.4, 0.7, 0.0))


def _unir(*mallas: Malla) -> Malla:
    vertices, caras, desplazamiento = [], [], 0
    for m in mallas:
        vertices.append(m.vertices)
        caras.append(m.caras + desplazamiento)
        desplazamiento += len(m.vertices)
    return Malla(np.concatenate(vertices), np.concatenate(caras))


def _al_marco_nativo(m: Malla, r: np.ndarray) -> Malla:
    """La malla que, rotada con ``r`` (``p' = R · p``), da ``m``: ``p = Rᵀ · p'``."""
    return Malla(m.vertices @ r, m.caras.copy())


def _taza_gltf(caja) -> Malla:
    return _unir(caja(*CUERPO), caja(*ASA))


def _mascara_frente() -> np.ndarray:
    """La foto de la taza: su vista desde +Z (x a la derecha, y arriba), con margen."""
    cajas = [CUERPO, ASA]
    x0 = min(c[0] - t[0] / 2 for t, c in cajas)
    x1 = max(c[0] + t[0] / 2 for t, c in cajas)
    y0 = min(c[1] - t[1] / 2 for t, c in cajas)
    y1 = max(c[1] + t[1] / 2 for t, c in cajas)
    alto = round((y1 - y0) * ESCALA) + 2 * MARGEN
    ancho = round((x1 - x0) * ESCALA) + 2 * MARGEN
    mascara = np.zeros((alto, ancho), bool)
    for tamano, centro in cajas:
        columna0 = round((centro[0] - tamano[0] / 2 - x0) * ESCALA) + MARGEN
        columna1 = round((centro[0] + tamano[0] / 2 - x0) * ESCALA) + MARGEN
        fila0 = round((y1 - (centro[1] + tamano[1] / 2)) * ESCALA) + MARGEN
        fila1 = round((y1 - (centro[1] - tamano[1] / 2)) * ESCALA) + MARGEN
        mascara[fila0:fila1, columna0:columna1] = True
    return mascara


def _rotacion(nombre: str) -> np.ndarray:
    return next(r for r in cal.rotaciones_propias() if cal.nombre_rotacion(r) == nombre)


# --- Las 24 rotaciones -------------------------------------------------------------


def test_son_las_24_rotaciones_propias_alineadas_a_los_ejes():
    rotaciones = cal.rotaciones_propias()
    assert len(rotaciones) == 24
    for r in rotaciones:
        np.testing.assert_allclose(r @ r.T, np.eye(3), atol=0)
        assert np.linalg.det(r) == pytest.approx(1.0)  # propia: sin reflejos
        assert set(np.unique(np.abs(r))) == {0.0, 1.0}
        assert not r.flags.writeable
    assert len({r.tobytes() for r in rotaciones}) == 24  # todas distintas
    assert any((r == np.eye(3)).all() for r in rotaciones)
    assert any((r == ROTACION_TRIPOSR).all() for r in rotaciones)


def test_el_orden_es_estable():
    primeras = [r.tobytes() for r in cal.rotaciones_propias()]
    assert [r.tobytes() for r in cal.rotaciones_propias()] == primeras


@pytest.mark.parametrize(
    ("matriz", "nombre"),
    [
        (np.eye(3), "(x, y, z)"),
        (ROTACION_TRIPOSR, "(y, z, x)"),  # la hipótesis de design §6.3
        (np.diag([1.0, -1.0, -1.0]), "(x, -y, -z)"),
        ([[0, -1, 0], [0, 0, 1], [-1, 0, 0]], "(-y, z, -x)"),  # to_gradio_3d_orientation
    ],
)
def test_nombre_de_la_rotacion(matriz, nombre):
    assert cal.nombre_rotacion(matriz) == nombre


def test_codigo_python_reproduce_la_matriz():
    r = _rotacion("(-y, z, -x)")
    espacio = {"np": np}
    exec(cal.codigo_python(r), espacio)
    np.testing.assert_array_equal(espacio["ROTACION_TRIPOSR"], r)


# --- Criterio (b): silueta ---------------------------------------------------------


def test_la_silueta_de_la_malla_coincide_con_su_mascara(caja):
    silueta = cal.silueta_malla(_taza_gltf(caja), np.eye(3))
    objetivo = cal.silueta_mascara(_mascara_frente())
    assert silueta.shape == objetivo.shape == (cal.LADO_SILUETA, cal.LADO_SILUETA)
    assert cal.iou(silueta, objetivo) > 0.97


def test_la_silueta_se_ve_desde_mas_z_con_y_arriba(caja):
    silueta = cal.silueta_malla(_taza_gltf(caja), np.eye(3))
    lado = cal.LADO_SILUETA
    # La caja proyectada mide 2,7 × 3 y se centra en el cuadrado: el centro del asa
    # (x = 1,4) cae en u = 0,85, fuera del cuerpo (u ≤ 0,72). El asa está a la derecha y
    # arriba (filas bajas): en esa columna hay silueta arriba y no en el cuarto de abajo.
    columna_asa = round(lado * 0.85)
    assert silueta[: lado // 2, columna_asa].any()
    assert not silueta[lado * 3 // 4 :, columna_asa].any()


def test_la_silueta_conserva_el_aspecto_y_se_centra(caja):
    # Caja de 1 × 2 de frente: ocupa todo el alto y la mitad del ancho, centrada.
    silueta = cal.silueta_malla(caja((1.0, 2.0, 1.0), (5.0, -3.0, 2.0)), np.eye(3))
    columnas = np.flatnonzero(silueta.any(axis=0))
    filas = np.flatnonzero(silueta.any(axis=1))
    lado = cal.LADO_SILUETA
    assert filas[0] <= 1 and filas[-1] >= lado - 2
    assert columnas[-1] - columnas[0] + 1 == pytest.approx(lado / 2, abs=2)
    assert (columnas[0] + columnas[-1]) / 2 == pytest.approx((lado - 1) / 2, abs=1)


def test_la_mascara_se_normaliza_a_su_caja():
    # El mismo rectángulo de 1 × 2, en otro lugar y a otra escala, da la misma silueta.
    chica = np.zeros((300, 500), bool)
    chica[40:140, 300:350] = True
    grande = np.zeros((1600, 1000), bool)
    grande[900:1500, 20:320] = True
    a, b = cal.silueta_mascara(chica), cal.silueta_mascara(grande)
    assert cal.iou(a, b) > 0.98
    assert np.count_nonzero(a) == pytest.approx(cal.LADO_SILUETA**2 / 2, rel=0.03)


def test_silueta_de_entradas_vacias():
    with pytest.raises(ValueError, match="vacía"):
        cal.silueta_mascara(np.zeros((10, 10), bool))
    with pytest.raises(ValueError, match="caras"):
        cal.silueta_malla(Malla(np.zeros((3, 3)), np.zeros((0, 3), np.int64)), np.eye(3))


def test_iou():
    a = np.zeros((4, 4), bool)
    a[:2] = True
    b = np.zeros((4, 4), bool)
    b[1:3] = True
    assert cal.iou(a, a) == 1.0
    assert cal.iou(a, b) == pytest.approx(4 / 12)
    assert cal.iou(a, ~a) == 0.0
    assert cal.iou(np.zeros((2, 2)), np.zeros((2, 2))) == 0.0
    with pytest.raises(ValueError, match="formas"):
        cal.iou(a, a[:2])


@pytest.mark.parametrize("verdadera", ["(y, z, x)", "(x, y, z)", "(-z, x, -y)"])
def test_el_criterio_b_recupera_la_rotacion(caja, verdadera):
    r = _rotacion(verdadera)
    nativa = _al_marco_nativo(_taza_gltf(caja), r)
    puntajes = cal.puntuar(taza=(nativa, _mascara_frente()))
    assert [p.numero for p in puntajes] == list(range(1, 25))
    mejor, segunda = cal.ordenar(puntajes)[:2]
    assert cal.nombre_rotacion(mejor.rotacion) == verdadera
    assert mejor.iou > 0.97
    # Distingue el frente del dorso y arriba de abajo: el asa cambia de lugar.
    assert segunda.iou < 0.9
    assert all(p.eje_largo is None for p in puntajes)  # sin botella: pendiente


# --- Criterio (a): eje largo -------------------------------------------------------


def test_eje_principal_de_una_caja_alargada(caja):
    eje = cal.eje_principal(caja((0.5, 0.5, 2.0), (1.0, 2.0, 3.0)).vertices)
    np.testing.assert_allclose(np.abs(eje), [0, 0, 1], atol=1e-9)
    with pytest.raises(ValueError, match="2 vértices"):
        cal.eje_principal(np.zeros((1, 3)))


def test_el_criterio_a_pone_el_eje_largo_sobre_y(caja):
    botella = caja((0.5, 0.5, 2.0))  # nativa, larga sobre Z
    puntajes = cal.puntuar(botella=botella)
    sobre_y = [p for p in puntajes if p.eje_largo == pytest.approx(1.0)]
    resto = [p for p in puntajes if p.eje_largo == pytest.approx(0.0, abs=1e-9)]
    # 8 de las 24 llevan Z a ±Y (y' = ±z); las otras 16 la dejan en el plano XZ.
    assert len(sobre_y) == 8 and len(resto) == 16
    assert all(abs(p.rotacion[1, 2]) == 1 for p in sobre_y)
    assert all(p.iou is None for p in puntajes)


def test_los_dos_criterios_se_multiplican(caja):
    r = _rotacion("(y, z, x)")
    taza = _al_marco_nativo(_taza_gltf(caja), r)
    botella = _al_marco_nativo(caja((0.5, 2.0, 0.5)), r)  # de pie en glTF
    puntajes = cal.puntuar(taza=(taza, _mascara_frente()), botella=botella)
    for p in puntajes:
        assert p.total == pytest.approx(p.eje_largo * p.iou)
    assert cal.ordenar(puntajes)[0].numero == next(
        p.numero for p in puntajes if (p.rotacion == r).all()
    )


def test_hace_falta_al_menos_una_foto():
    with pytest.raises(ValueError, match="taza"):
        cal.puntuar()
    with pytest.raises(ValueError, match="criterio"):
        _ = cal.Puntaje(1, np.eye(3), None, None).total


def test_empatadas_usa_el_margen():
    puntajes = [
        cal.Puntaje(1, np.eye(3), None, 0.80),
        cal.Puntaje(2, np.eye(3), None, 0.845),
        cal.Puntaje(3, np.eye(3), None, 0.85),
    ]
    assert [p.numero for p in cal.empatadas(puntajes)] == [3, 2]
    assert [p.numero for p in cal.empatadas(puntajes, margen=0.001)] == [3]


# --- Caché de mallas ---------------------------------------------------------------


def test_la_ruta_de_cache_depende_del_contenido_y_la_resolucion(tmp_path):
    foto = tmp_path / "taza.jpg"
    foto.write_bytes(b"una foto")
    otra = tmp_path / "otra" / "taza.jpg"
    otra.parent.mkdir()
    otra.write_bytes(b"otra foto")
    ruta = cal.ruta_cache(tmp_path / "cache", foto, 256)
    assert ruta.parent == tmp_path / "cache"
    assert ruta.name.startswith("taza-") and ruta.name.endswith("-256.npz")
    assert cal.ruta_cache(tmp_path / "cache", otra, 256) != ruta
    assert cal.ruta_cache(tmp_path / "cache", foto, 128) != ruta


def test_la_malla_se_produce_una_sola_vez(tmp_path, caja):
    llamadas = []
    malla, mascara = caja(), _mascara_frente()

    def producir():
        llamadas.append(1)
        return malla, mascara

    ruta = tmp_path / "cache" / "taza.npz"
    _, _, de_cache = cal.malla_en_cache(ruta, producir)
    assert not de_cache and len(llamadas) == 1
    leida, mascara_leida, de_cache = cal.malla_en_cache(ruta, producir)
    assert de_cache and len(llamadas) == 1
    np.testing.assert_array_equal(leida.vertices, malla.vertices)
    np.testing.assert_array_equal(leida.caras, malla.caras)
    assert leida.vertices.dtype == np.float64 and leida.caras.dtype == np.int64
    np.testing.assert_array_equal(mascara_leida, mascara)
    _, _, de_cache = cal.malla_en_cache(ruta, producir, rehacer=True)
    assert not de_cache and len(llamadas) == 2
    assert sorted(p.name for p in ruta.parent.iterdir()) == ["taza.npz"]  # sin temporales


def test_una_cache_ilegible_se_vuelve_a_producir(tmp_path, caja, capsys):
    ruta = tmp_path / "taza.npz"
    ruta.write_bytes(b"no es un npz")
    malla, mascara = caja(), _mascara_frente()
    leida, _, de_cache = cal.malla_en_cache(ruta, lambda: (malla, mascara))
    assert not de_cache
    np.testing.assert_array_equal(leida.vertices, malla.vertices)
    assert "cache ilegible" in capsys.readouterr().err
    np.savez(ruta, vertices=malla.vertices, caras=malla.caras)  # de otra versión: sin "mascara"
    _, _, de_cache = cal.malla_en_cache(ruta, lambda: (malla, mascara))
    assert not de_cache
    _, _, de_cache = cal.malla_en_cache(ruta, lambda: (malla, mascara))
    assert de_cache  # la reescrita ya se lee


def test_si_producir_falla_no_queda_cache(tmp_path):
    def producir():
        raise RuntimeError("TripoSR se cayó")

    ruta = tmp_path / "taza.npz"
    with pytest.raises(RuntimeError):
        cal.malla_en_cache(ruta, producir)
    assert not ruta.exists()


# --- main --------------------------------------------------------------------------


@pytest.fixture
def sin_offline(monkeypatch):
    """``main`` llama a ``activar_offline``, que cambia ``os.environ``: acá no hace falta."""
    monkeypatch.setattr(cal, "activar_offline", lambda: None)


def _modelos_falsos(carpeta: Path) -> Path:
    """Los 4 archivos obligatorios, vacíos: alcanza para ``estado_modelos``."""
    for _, relativa in ARCHIVOS_OBLIGATORIOS:
        ruta = carpeta.joinpath(*relativa.parts)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(b"")
    return carpeta


def test_main_sin_fotos_devuelve_1(tmp_path, capsys, sin_offline):
    codigo = cal.main(["--taza", str(tmp_path / "no.jpg"), "--botella", str(tmp_path / "no2.jpg")])
    assert codigo == 1
    salida = capsys.readouterr()
    assert "(a) eje largo queda pendiente" in salida.out
    assert "(b) silueta queda pendiente" in salida.out
    assert "ninguna foto" in salida.err


def test_main_sin_modelos_devuelve_2(tmp_path, capsys, sin_offline):
    foto = tmp_path / "taza.jpg"
    foto.write_bytes(b"foto")
    codigo = cal.main(
        ["--taza", str(foto), "--botella", str(tmp_path / "no.jpg"), "--modelos", str(tmp_path)]
    )
    assert codigo == 2
    assert "faltan archivos de modelo" in capsys.readouterr().err


def test_main_puntua_desde_la_cache_sin_reconstruir(tmp_path, capsys, caja, sin_offline):
    # Con la malla en la caché no se llama a TripoSR: la fixture sin_pesos lo haría fallar.
    foto = tmp_path / "taza.jpg"
    foto.write_bytes(b"foto de la taza")
    cache = tmp_path / "cache"
    nativa = _al_marco_nativo(_taza_gltf(caja), ROTACION_TRIPOSR)

    cal.malla_en_cache(cal.ruta_cache(cache, foto, 256), lambda: (nativa, _mascara_frente()))
    siluetas = tmp_path / "siluetas"
    codigo = cal.main(
        [
            "--taza", str(foto),
            "--botella", str(tmp_path / "no.jpg"),
            "--modelos", str(_modelos_falsos(tmp_path / "models")),
            "--cache", str(cache),
            "--siluetas", str(siluetas),
        ]
    )  # fmt: skip
    assert codigo == 0
    salida = capsys.readouterr().out
    assert "malla de la cache" in salida
    assert "Mejor total: rotacion 13 (y, z, x)" in salida
    assert "EMPATE" not in salida
    assert cal.codigo_python(ROTACION_TRIPOSR) in salida
    assert len(list(siluetas.glob("rotacion-*.png"))) == 24
    assert (siluetas / "mascara.png").is_file()


def test_main_guarda_las_siluetas_al_lado_pedido(tmp_path, caja, sin_offline):
    foto = tmp_path / "taza.jpg"
    foto.write_bytes(b"foto de la taza")
    cache = tmp_path / "cache"
    nativa = _al_marco_nativo(_taza_gltf(caja), ROTACION_TRIPOSR)
    cal.malla_en_cache(cal.ruta_cache(cache, foto, 256), lambda: (nativa, _mascara_frente()))
    siluetas = tmp_path / "siluetas"
    codigo = cal.main(
        [
            "--taza", str(foto),
            "--botella", str(tmp_path / "no.jpg"),
            "--modelos", str(_modelos_falsos(tmp_path / "models")),
            "--cache", str(cache),
            "--lado", "64",
            "--siluetas", str(siluetas),
        ]
    )  # fmt: skip
    assert codigo == 0
    for nombre in ("mascara.png", "rotacion-13.png"):
        with Image.open(siluetas / nombre) as png:
            assert png.size == (64, 64)


def test_main_sin_taza_avisa_que_no_hay_siluetas(tmp_path, capsys, caja, sin_offline):
    botella = tmp_path / "botella.jpg"
    botella.write_bytes(b"foto de la botella")
    cache = tmp_path / "cache"
    cal.malla_en_cache(
        cal.ruta_cache(cache, botella, 256), lambda: (caja((0.5, 0.5, 2.0)), _mascara_frente())
    )
    siluetas = tmp_path / "siluetas"
    codigo = cal.main(
        [
            "--taza", str(tmp_path / "no.jpg"),
            "--botella", str(botella),
            "--modelos", str(_modelos_falsos(tmp_path / "models")),
            "--cache", str(cache),
            "--siluetas", str(siluetas),
        ]
    )  # fmt: skip
    assert codigo == 0
    salida = capsys.readouterr().out
    assert "sin la foto de la taza no hay siluetas" in salida
    assert "EMPATE" in salida  # (a) no distingue entre las 8 que ponen Z sobre ±Y
    assert not siluetas.exists()
