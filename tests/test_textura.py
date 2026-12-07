"""Pruebas del despliegue de UV y el horneado (tarea 4.3, spec postproceso-utilizable · RF-05).

Cubren el escenario "Campo de color sintético", las UV en [0, 1] sin solapamiento
(ningún texel en dos caras), la rasterización de design §6.2, la dilatación y el color
medio de B7, y la mitigación de la caída de xatlas con la icoesfera regular de 81 920
caras (``docs/compatibilidad.md``, sección 1.6).

Usan la ``icosfera(k)`` de ``conftest.py``; las ayudas propias de esta tarea viven en
este archivo (tasks.md, "Archivos compartidos"). xatlas corre siempre en un proceso
hijo, así que una caída no se lleva a pytest. Ninguna prueba carga pesos (RNF-05).
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from conversor3d import textura
from conversor3d.errores import (
    DETALLE_COLOR_NO_FINITO,
    DETALLE_HORNEADO_VACIO,
    ErrorGeometriaVacia,
    ErrorInterno,
)
from conversor3d.textura import desplegar_uv, hornear, padding_texeles, rasterizar_uv
from conversor3d.tipos import Malla

TOLERANCIA_COLOR = 8 / 255  # escenario "Campo de color sintético"
VIOLACION_DE_ACCESO = 0xC0000005

# --- Ayudas -----------------------------------------------------------------------

Despliegue = tuple[Malla, np.ndarray, np.ndarray, np.ndarray]
_DESPLIEGUES: dict[tuple[int, int], Despliegue] = {}
"""Caché del módulo: cada icoesfera se despliega una sola vez (xatlas tarda)."""


@pytest.fixture
def desplegada(icosfera: Callable[..., Malla]) -> Callable[[int, int], Despliegue]:
    """Fábrica ``desplegada(k, R) -> (malla, vmapping, caras, uv)``, con caché."""

    def desplegar(k: int, resolucion: int) -> Despliegue:
        if (k, resolucion) not in _DESPLIEGUES:
            malla = icosfera(k)
            despliegue = (malla, *desplegar_uv(malla, resolucion))
            for arreglo in (malla.vertices, malla.caras, *despliegue[1:]):
                arreglo.flags.writeable = False  # la caché se comparte: nadie la modifica
            _DESPLIEGUES[k, resolucion] = despliegue
        return _DESPLIEGUES[k, resolucion]

    return desplegar


def _campo_posicion(vertices: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
    """El campo de la spec: la posición normalizada a [0, 1] con la caja de la malla."""
    minimo, maximo = vertices.min(axis=0), vertices.max(axis=0)

    def campo(puntos: np.ndarray) -> np.ndarray:
        return ((puntos - minimo) / (maximo - minimo)).astype(np.float32)

    return campo


def _fraccion_de_caras_que_coinciden(
    vertices: np.ndarray, uv: np.ndarray, caras: np.ndarray, imagen: np.ndarray, campo
) -> float:
    """Fracción de caras cuyo texel en el UV del centroide coincide con el campo ± 8/255."""
    lado = imagen.shape[0]
    centroide_uv = uv[caras].astype(np.float64).mean(axis=1)
    columna, fila = np.minimum((centroide_uv * lado).astype(np.int64), lado - 1).T
    muestra = imagen[fila, columna] / 255
    esperado = campo(vertices[caras].mean(axis=1))
    return float((np.abs(muestra - esperado) <= TOLERANCIA_COLOR + 1e-9).all(axis=1).mean())


def _cobertura_estricta(
    uv: np.ndarray, caras: np.ndarray, lado: int
) -> tuple[np.ndarray, np.ndarray]:
    """Cuántas caras contienen estrictamente el centro de cada texel, y cuál.

    Implementación independiente de ``rasterizar_uv`` (sin agrupar ni partir en
    lotes): evalúa la caja entera de cada triángulo, rellenada al tamaño máximo.
    "Estrictamente" (λ > 1e-9): el texel de una arista compartida no cuenta dos veces,
    así que una cuenta ≥ 2 solo puede salir de caras que se solapan.

    Returns:
        ``(cuenta, cara)``, ambos (R, R) int64: ``cara`` es la de mayor índice entre
        las que contienen el texel (la única, si ``cuenta == 1``), o −1.
    """
    triangulos = uv[caras].astype(np.float64) * lado - 0.5
    minimo = np.maximum(np.ceil(triangulos.min(axis=1)), 0).astype(np.int64)
    maximo = np.minimum(np.floor(triangulos.max(axis=1)), lado - 1).astype(np.int64)
    tamano = np.maximum(maximo - minimo + 1, 0)
    cuenta = np.zeros(lado * lado, dtype=np.int64)
    dx = np.arange(tamano[:, 0].max())
    dy = np.arange(tamano[:, 1].max())
    x = minimo[:, 0, None, None] + dx[None, None, :]
    y = minimo[:, 1, None, None] + dy[None, :, None]
    dentro = (dx[None, None, :] < tamano[:, 0, None, None]) & (dy[None, :, None] < tamano[:, 1, None, None])
    a, b, c = (triangulos[:, i, :, None, None] for i in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    for p, q in ((b, c), (c, a), (a, b)):
        arista = (p[:, 0] - x) * (q[:, 1] - y) - (p[:, 1] - y) * (q[:, 0] - x)
        with np.errstate(divide="ignore", invalid="ignore"):
            dentro &= arista / area > 1e-9
    texeles = np.broadcast_to(y * lado + x, dentro.shape)[dentro]
    np.add.at(cuenta, texeles, 1)
    cara = np.full(lado * lado, -1, dtype=np.int64)
    np.maximum.at(cara, texeles, np.nonzero(dentro)[0])
    return cuenta.reshape(lado, lado), cara.reshape(lado, lado)


def _script(tmp_path: Path, codigo: str) -> Path:
    """Escribe un script de reemplazo del proceso hijo de xatlas."""
    ruta = tmp_path / "hijo_falso.py"
    ruta.write_text(textwrap.dedent(codigo), encoding="utf-8")
    return ruta


SCRIPT_QUE_SE_CAE = """
    import faulthandler, sys
    from pathlib import Path

    contador = Path(__file__).with_name("intentos.txt")
    contador.write_text(contador.read_text() + "x" if contador.exists() else "x")
    sys.stdin.buffer.read()
    # Lee NULL desde C: violación de acceso real (0xC0000005 en Windows, SIGSEGV en
    # POSIX), como la de xatlas. ctypes.string_at(0) no sirve: en Windows, ctypes
    # convierte la violación en OSError. _read_null es la ayuda de las pruebas de
    # CPython y, en Windows, suprime el diálogo de error.
    faulthandler._read_null()
"""


def _intentos(tmp_path: Path) -> int:
    return len((tmp_path / "intentos.txt").read_text())


# --- Escenario "Campo de color sintético" -----------------------------------------


def test_escenario_campo_de_color_sintetico(desplegada):
    # Dado una icoesfera y el campo de color = posición normalizada a [0, 1]
    malla, vmapping, caras, uv = desplegada(4, 1024)
    vertices = malla.vertices[vmapping]
    campo = _campo_posicion(vertices)
    # Cuando se hornea a 1024 px
    imagen = hornear(vertices, uv, caras, campo, 1024)
    # Entonces la textura mide 1024×1024 y coincide con el campo en ≥ 95 % de las caras
    assert imagen.shape == (1024, 1024, 3)
    assert imagen.dtype == np.uint8
    assert _fraccion_de_caras_que_coinciden(vertices, uv, caras, imagen, campo) >= 0.95


# --- desplegar_uv -----------------------------------------------------------------


def test_desplegar_uv_cumple_el_contrato(desplegada):
    malla, vmapping, caras, uv = desplegada(4, 1024)
    assert vmapping.dtype == np.int64 and caras.dtype == np.int64 and uv.dtype == np.float32
    assert len(vmapping) >= len(malla.vertices)  # las costuras duplican vértices
    assert uv.shape == (len(vmapping), 2)
    # Mismas caras, en el mismo orden y con el mismo giro.
    np.testing.assert_array_equal(vmapping[caras], malla.caras)


def test_uv_en_cero_uno_y_reescaladas_sin_deformar(desplegada):
    _, _, _, uv = desplegada(4, 1024)
    assert np.isfinite(uv).all()
    assert uv.min() >= 0 and uv.max() <= 1
    # El lado mayor del atlas ocupa todo [0, 1]; el otro, a lo sumo eso.
    assert uv.max(axis=0).max() > 0.99


def test_uv_sin_solapamiento_ningun_texel_en_dos_caras(desplegada):
    _, _, caras, uv = desplegada(4, 1024)
    cuenta, unica = _cobertura_estricta(uv, caras, 1024)
    assert cuenta.max() == 1  # ningún texel dentro de dos caras
    # Y rasterizar_uv asigna cada uno de esos texeles a la única cara que lo contiene.
    cara, _ = rasterizar_uv(uv, caras, 1024)
    np.testing.assert_array_equal(cara[cuenta == 1], unica[cuenta == 1])


def test_desplegar_uv_es_determinista(desplegada, icosfera):
    _, vmapping, caras, uv = desplegada(3, 512)
    otro = desplegar_uv(icosfera(3), 512)
    for esperado, obtenido in zip((vmapping, caras, uv), otro, strict=True):
        np.testing.assert_array_equal(obtenido, esperado)


def test_desplegar_uv_sin_caras_lanza_error_geometria_vacia():
    with pytest.raises(ErrorGeometriaVacia):
        desplegar_uv(Malla(np.zeros((3, 3)), np.zeros((0, 3), np.int64)), 1024)


def test_desplegar_uv_rechaza_una_resolucion_no_positiva(icosfera):
    with pytest.raises(ValueError, match="≥ 1"):
        desplegar_uv(icosfera(1), 0)


@pytest.mark.parametrize(("resolucion", "padding"), [(512, 2), (1024, 4), (2048, 8), (256, 2)])
def test_padding_es_max_2_r_sobre_256(resolucion, padding):
    assert padding_texeles(resolucion) == padding


# --- Mitigación de la caída de xatlas ---------------------------------------------


def test_icoesfera_regular_de_81920_caras_no_mata_el_proceso(icosfera):
    # La malla que tumba a xatlas 0.0.11 (docs/compatibilidad.md, sección 1.6). Si
    # xatlas se cayera dentro de pytest, esta prueba no llegaría a fallar: se cortaría
    # la corrida entera.
    malla = icosfera(6)
    assert len(malla.caras) == 81_920
    try:
        vmapping, caras, uv = desplegar_uv(malla, 1024)
    except ErrorInterno as error:  # un error claro también es aceptable
        assert "xatlas" in error.mensaje and "triángulos" in error.mensaje
        return
    # O un resultado válido: con el reintento perturbado, en este i7 lo es.
    np.testing.assert_array_equal(vmapping[caras], malla.caras)
    assert uv.min() >= 0 and uv.max() <= 1
    vertices = malla.vertices[vmapping]  # la geometría original, sin el ruido
    campo = _campo_posicion(vertices)
    imagen = hornear(vertices, uv, caras, campo, 1024)
    assert _fraccion_de_caras_que_coinciden(vertices, uv, caras, imagen, campo) >= 0.95


def test_una_caida_real_del_hijo_da_error_interno_tras_un_reintento(
    icosfera, tmp_path, monkeypatch
):
    monkeypatch.setattr(textura, "_SCRIPT_XATLAS", _script(tmp_path, SCRIPT_QUE_SE_CAE))
    with pytest.raises(ErrorInterno) as error:
        desplegar_uv(icosfera(1), 512)
    assert _intentos(tmp_path) == 2  # el intento y un único reintento
    mensaje = error.value.mensaje
    assert mensaje.startswith("error interno (xatlas se cerró al desplegar las UV (")
    assert "también al reintentar" in mensaje
    assert "prueba con otro número de triángulos" in mensaje
    if sys.platform == "win32":
        assert "código 0xC0000005" in mensaje


def test_una_excepcion_del_hijo_da_error_claro_sin_reintento(icosfera, tmp_path, monkeypatch):
    # El hijo real, en un entorno donde no se puede importar xatlas.
    sin_xatlas = _script(
        tmp_path,
        f"""
        import sys
        from pathlib import Path

        contador = Path(__file__).with_name("intentos.txt")
        contador.write_text(contador.read_text() + "x" if contador.exists() else "x")
        sys.modules["xatlas"] = None  # import xatlas → ImportError
        exec(Path({str(textura._SCRIPT_XATLAS)!r}).read_text(encoding="utf-8"))
        """,
    )
    monkeypatch.setattr(textura, "_SCRIPT_XATLAS", sin_xatlas)
    with pytest.raises(ErrorInterno) as error:
        desplegar_uv(icosfera(1), 512)
    assert _intentos(tmp_path) == 1  # una excepción se repetiría: no se reintenta
    assert error.value.mensaje.startswith(
        "error interno (xatlas falló al desplegar las UV: ModuleNotFoundError"
    )


def test_una_cara_astilla_conserva_todas_las_caras(icosfera):
    # xatlas 0.0.11 no descarta las caras de área nula o casi nula (verificado): el
    # contrato vmapping[caras] == m.caras se cumple igual.
    malla = icosfera(2)
    a, b = malla.vertices[malla.caras[0, :2]]
    vertices = np.vstack([malla.vertices, (a + b) / 2 + 1e-11])
    caras = np.vstack([malla.caras, [(malla.caras[0, 0], malla.caras[0, 1], len(vertices) - 1)]])
    vmapping, nuevas, _ = desplegar_uv(Malla(vertices, caras), 512)
    np.testing.assert_array_equal(vmapping[nuevas], caras)


def test_el_reintento_perturba_solo_lo_que_ve_xatlas(icosfera, monkeypatch):
    malla = icosfera(2)
    real = textura._desplegar_aislado
    recibidas: list[np.ndarray] = []

    def cae_la_primera_vez(posiciones, caras, resolucion, padding):
        recibidas.append(posiciones.copy())
        if len(recibidas) == 1:
            raise textura._CaidaXatlas(VIOLACION_DE_ACCESO)
        return real(posiciones, caras, resolucion, padding)

    monkeypatch.setattr(textura, "_desplegar_aislado", cae_la_primera_vez)
    vmapping, caras, uv = desplegar_uv(malla, 512)

    original, perturbada = recibidas
    np.testing.assert_array_equal(original, malla.vertices)
    diagonal = np.linalg.norm(malla.vertices.max(0) - malla.vertices.min(0))
    desvio = np.abs(perturbada - original)
    assert 0 < desvio.max() < 10 * textura.RUIDO_REINTENTO * diagonal
    # Las UV indexan los vértices originales: la geometría no cambia.
    np.testing.assert_array_equal(vmapping[caras], malla.caras)
    assert uv.min() >= 0 and uv.max() <= 1


def test_la_perturbacion_es_determinista(icosfera):
    vertices = icosfera(2).vertices
    np.testing.assert_array_equal(textura._perturbar(vertices), textura._perturbar(vertices))


def test_si_el_hijo_no_termina_se_lo_corta_con_error_interno(icosfera, tmp_path, monkeypatch):
    lento = _script(tmp_path, "import sys, time\nsys.stdin.buffer.read()\ntime.sleep(60)\n")
    monkeypatch.setattr(textura, "_SCRIPT_XATLAS", lento)
    monkeypatch.setattr(textura, "SEGUNDOS_MAX_XATLAS", 1.0)
    with pytest.raises(ErrorInterno, match=r"no terminó de desplegar las UV en 1 s"):
        desplegar_uv(icosfera(1), 512)


def test_una_salida_ilegible_del_hijo_da_error_interno(icosfera, tmp_path, monkeypatch):
    mudo = _script(tmp_path, "import sys\nsys.stdin.buffer.read()\n")
    monkeypatch.setattr(textura, "_SCRIPT_XATLAS", mudo)
    with pytest.raises(ErrorInterno, match="salida ilegible"):
        desplegar_uv(icosfera(1), 512)


@pytest.mark.parametrize(
    ("codigo", "texto"),
    [(-11, "señal 11"), (VIOLACION_DE_ACCESO, "código 0xC0000005"), (1, "código 1")],
)
def test_describir_codigo(codigo, texto):
    assert textura._describir_codigo(codigo) == texto


def _salida_falsa(atlas=(200, 100, 1)):
    """Salida del hijo para un triángulo: vmapping, caras, UV y atlas."""
    return (
        np.array([0, 1, 2], np.uint32),
        np.array([[0, 1, 2]], np.uint32),
        np.array([[0, 0], [1, 0], [0, 1]], np.float32),
        np.array(atlas, np.int64),
    )


def test_las_uv_se_reescalan_con_un_solo_factor():
    _, _, uv = textura._validar_y_escalar(_salida_falsa(), np.array([[0, 1, 2]]), 3)
    # Atlas de 200×100: u ocupa [0, 1] y v la mitad, sin deformar.
    np.testing.assert_allclose(uv, [[0, 0], [1, 0], [0, 0.5]])


@pytest.mark.parametrize(
    ("salida", "caras", "motivo"),
    [
        (_salida_falsa(atlas=(200, 100, 2)), [[0, 1, 2]], "se esperaba un atlas"),
        (_salida_falsa(), [[0, 2, 1]], "las caras no corresponden"),
        (_salida_falsa()[:2] + (np.full((3, 2), 1.5, np.float32),) + _salida_falsa()[3:],
         [[0, 1, 2]], "UV fuera de"),
    ],
)  # fmt: skip
def test_una_salida_que_no_cumple_el_contrato_da_error_interno(salida, caras, motivo):
    with pytest.raises(ErrorInterno, match=motivo):
        textura._validar_y_escalar(salida, np.array(caras), 3)


def test_textura_no_carga_xatlas_ni_dependencias_pesadas_en_el_proceso():
    # En un proceso aparte: xatlas solo se importa en el hijo, nunca en el proceso
    # que hornea (la web), y nada de esto carga torch, gradio, mcp, rembg ni
    # transformers (RNF-05).
    codigo = textwrap.dedent(
        """
        import sys
        import numpy as np
        from conversor3d.textura import desplegar_uv, hornear
        from conversor3d.tipos import Malla

        vertices = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], float)
        caras = np.array([(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)])
        vmapping, nuevas, uv = desplegar_uv(Malla(vertices, caras), 512)
        hornear(vertices[vmapping], uv, nuevas, lambda p: np.full(p.shape, 0.5, np.float32), 512)
        pesadas = ("xatlas", "torch", "gradio", "mcp", "rembg", "transformers")
        print(",".join(m for m in pesadas if m in sys.modules))
        """
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=120
    )
    assert salida.stdout.strip() == ""


# --- rasterizar_uv ----------------------------------------------------------------

# Dos triángulos que parten el cuadrado UV por la diagonal u + v = 1. Con R = 4, los
# centros de los texeles (fila, columna) con fila + columna = 3 caen sobre la diagonal.
UV_CUADRADO = np.array([(0, 0), (1, 0), (0, 1), (1, 1)], np.float64)
INFERIOR = (0, 1, 2)  # cubre u + v ≤ 1
SUPERIOR = (1, 3, 2)  # cubre u + v ≥ 1


@pytest.mark.parametrize("orden", [(INFERIOR, SUPERIOR), (SUPERIOR, INFERIOR)])
def test_un_texel_de_arista_compartida_es_de_la_cara_de_menor_indice(orden):
    cara, _ = rasterizar_uv(UV_CUADRADO, np.array(orden), 4)
    filas, columnas = np.indices((4, 4))
    sobre_la_diagonal = filas + columnas == 3
    assert (cara[sobre_la_diagonal] == 0).all()
    inferior = orden.index(INFERIOR)
    np.testing.assert_array_equal(cara[filas + columnas < 3], inferior)
    np.testing.assert_array_equal(cara[filas + columnas > 3], 1 - inferior)


def test_la_fila_sigue_a_v_y_la_columna_a_u():
    # Un triángulo chico en la esquina u alta, v baja: fila 0, columna R − 1.
    uv = np.array([(0.80, 0.0), (1.0, 0.0), (1.0, 0.2)])
    cara, _ = rasterizar_uv(uv, np.array([(0, 1, 2)]), 8)
    assert cara[0, 7] == 0
    assert cara[7, 0] == -1


def test_las_baricentricas_reconstruyen_el_centro_del_texel(desplegada):
    _, _, caras, uv = desplegada(3, 512)
    cara, bary = rasterizar_uv(uv, caras, 512)
    filas, columnas = np.nonzero(cara >= 0)
    pesos = bary[filas, columnas].astype(np.float64)
    np.testing.assert_allclose(pesos.sum(axis=1), 1, atol=1e-6)
    assert pesos.min() >= -1e-5  # tolerancia de 1e-6, más el redondeo a float32
    punto_uv = np.einsum("kj,kjd->kd", pesos, uv[caras[cara[filas, columnas]]].astype(np.float64))
    centro = (np.stack([columnas, filas], axis=1) + 0.5) / 512
    np.testing.assert_allclose(punto_uv, centro, atol=1e-6)
    assert (bary[cara < 0] == 0).all()


def test_rasterizar_en_lotes_chicos_da_lo_mismo(desplegada, monkeypatch):
    _, _, caras, uv = desplegada(3, 512)
    # Un triángulo enorme suma una caja que no entra en un lote y se parte en franjas.
    uv = np.concatenate([uv, [(0.02, 0.98), (0.6, 0.99), (0.01, 0.2)]]).astype(np.float32)
    caras = np.concatenate([caras, [(len(uv) - 3, len(uv) - 2, len(uv) - 1)]])
    referencia = rasterizar_uv(uv, caras, 512)
    monkeypatch.setattr(textura, "CANDIDATOS_POR_LOTE", 64)
    en_lotes = rasterizar_uv(uv, caras, 512)
    for esperado, obtenido in zip(referencia, en_lotes, strict=True):
        np.testing.assert_array_equal(obtenido, esperado)


def test_rasterizar_es_determinista(desplegada):
    _, _, caras, uv = desplegada(3, 512)
    primera, segunda = rasterizar_uv(uv, caras, 512), rasterizar_uv(uv, caras, 512)
    for esperado, obtenido in zip(primera, segunda, strict=True):
        np.testing.assert_array_equal(obtenido, esperado)


def test_caras_degeneradas_o_no_finitas_no_cubren_texeles():
    uv = np.array([(0.1, 0.1), (0.9, 0.9), (0.5, 0.5), (np.nan, 0.2), (0.3, 0.1)])
    cara, bary = rasterizar_uv(uv, np.array([(0, 1, 2), (3, 4, 0)]), 64)
    assert (cara == -1).all()
    assert (bary == 0).all()


def test_rasterizar_rechaza_formas_invalidas():
    with pytest.raises(ValueError, match="uv"):
        rasterizar_uv(np.zeros((3, 3)), np.array([(0, 1, 2)]), 16)


# --- hornear ----------------------------------------------------------------------

UN_TRIANGULO_UV = np.array([(0.40, 0.40), (0.60, 0.40), (0.40, 0.60)], np.float32)
UN_TRIANGULO_3D = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0)], np.float64)
UNA_CARA = np.array([(0, 1, 2)])


def test_un_campo_constante_da_una_textura_constante(desplegada):
    malla, vmapping, caras, uv = desplegada(3, 512)
    gris = np.array([0.2, 0.5, 0.9], np.float32)
    imagen = hornear(malla.vertices[vmapping], uv, caras, lambda p: np.tile(gris, (len(p), 1)), 512)
    esperado = np.rint(gris.astype(np.float64) * 255).astype(np.uint8)
    assert (imagen == esperado).all()  # cubiertos, dilatados y vacíos


def test_el_color_se_guarda_como_round_c_por_255_y_se_recorta():
    def campo(puntos):
        return np.tile(np.array([1.3, -0.2, 0.5], np.float32), (len(puntos), 1))

    imagen = hornear(UN_TRIANGULO_3D, UN_TRIANGULO_UV, UNA_CARA, campo, 64)
    assert tuple(imagen[30, 30]) == (255, 0, 128)  # 0,5·255 = 127,5 → 128 (par)


def test_dilata_padding_texeles_y_rellena_el_resto_con_el_color_medio():
    # Campo: rojo = x. Las islas se dilatan padding_texeles(64) = 2 texeles; más allá,
    # el color medio de los texeles horneados.
    def campo(puntos):
        return np.stack([puntos[:, 0], np.zeros(len(puntos)), np.zeros(len(puntos))], axis=1)

    imagen = hornear(UN_TRIANGULO_3D, UN_TRIANGULO_UV, UNA_CARA, campo, 64)
    cara, _ = rasterizar_uv(UN_TRIANGULO_UV, UNA_CARA, 64)
    cubierto = cara >= 0
    rojo_horneado = imagen[cubierto][:, 0]
    medio = np.rint(rojo_horneado.mean())
    assert rojo_horneado.min() < medio < rojo_horneado.max()  # el campo varía
    # El texel de la esquina del triángulo en u alta está cubierto; dos texeles a su
    # derecha, dilatado con un valor de borde; muy lejos, el color medio.
    filas, columnas = np.nonzero(cubierto)
    derecha = columnas.argmax()
    fila, columna = filas[derecha], columnas[derecha]
    assert imagen[fila, columna + 2, 0] >= rojo_horneado.max() - 1
    assert imagen[0, 0, 0] == medio and imagen[63, 63, 0] == medio


def test_dilatar_promedia_los_vecinos_llenos_con_redondeo_entero():
    imagen = np.zeros((9, 9, 3), np.uint8)
    lleno = np.zeros((9, 9), bool)
    imagen[4, 4] = (10, 20, 30)
    lleno[4, 4] = True
    imagen[4, 6] = (11, 20, 0)
    lleno[4, 6] = True
    dilatada, llena = textura._dilatar(imagen, lleno, 1)
    assert llena[3:6, 3:8].all() and llena.sum() == 15
    assert tuple(dilatada[4, 5]) == (11, 20, 15)  # (10+11+1)//2, 20, (30+0+1)//2
    assert tuple(dilatada[3, 3]) == (10, 20, 30)
    np.testing.assert_array_equal(imagen[4, 5], 0)  # no modifica la entrada
    _, llena_dos_pasos = textura._dilatar(imagen, lleno, 2)
    assert llena_dos_pasos[2:7, 2:9].all() and llena_dos_pasos.sum() == 35


def test_el_campo_se_evalua_en_lotes_de_float32(desplegada, monkeypatch):
    malla, vmapping, caras, uv = desplegada(3, 512)
    vertices = malla.vertices[vmapping]
    campo = _campo_posicion(vertices)
    referencia = hornear(vertices, uv, caras, campo, 512)
    tamanos: list[int] = []

    def campo_vigilado(puntos):
        assert puntos.dtype == np.float32 and puntos.ndim == 2 and puntos.shape[1] == 3
        tamanos.append(len(puntos))
        return campo(puntos)

    monkeypatch.setattr(textura, "PUNTOS_POR_LOTE_CAMPO", 1000)
    en_lotes = hornear(vertices, uv, caras, campo_vigilado, 512)
    np.testing.assert_array_equal(en_lotes, referencia)
    assert len(tamanos) > 1 and max(tamanos) == 1000


def test_hornear_es_determinista(desplegada):
    malla, vmapping, caras, uv = desplegada(3, 512)
    vertices = malla.vertices[vmapping]
    campo = _campo_posicion(vertices)
    primera = hornear(vertices, uv, caras, campo, 512)
    assert hornear(vertices, uv, caras, campo, 512).tobytes() == primera.tobytes()


def test_un_campo_con_nan_da_error_interno():
    def campo(puntos):
        return np.full((len(puntos), 3), np.nan, np.float32)

    with pytest.raises(ErrorInterno) as error:
        hornear(UN_TRIANGULO_3D, UN_TRIANGULO_UV, UNA_CARA, campo, 64)
    assert DETALLE_COLOR_NO_FINITO in error.value.mensaje


def test_un_campo_con_otra_forma_da_value_error():
    with pytest.raises(ValueError, match="campo de color"):
        hornear(UN_TRIANGULO_3D, UN_TRIANGULO_UV, UNA_CARA, lambda p: p[:, :2], 64)


def test_sin_texeles_cubiertos_da_error_interno():
    uv_degenerado = np.array([(0.5, 0.5), (0.5, 0.5), (0.5, 0.5)], np.float32)
    with pytest.raises(ErrorInterno) as error:
        hornear(UN_TRIANGULO_3D, uv_degenerado, UNA_CARA, lambda p: p, 64)
    assert DETALLE_HORNEADO_VACIO in error.value.mensaje
