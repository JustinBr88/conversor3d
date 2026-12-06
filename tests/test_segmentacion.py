"""Pruebas de la segmentación y la imagen preparada (tarea 2.4, spec entrada-imagen · RF-02).

Cubren los escenarios "Sin alfa útil", "PNG con alfa existente", "No se encuentra
objeto" y "Encuadre y fondo", más las decisiones B1 y B3 de design §9. Usan el
``QuitadorFondoFalso`` y las imágenes sintéticas de ``conftest.py``; las fixtures
propias de esta tarea viven en este archivo (tasks.md, "Archivos compartidos").

Ninguna prueba importa rembg ni carga ``u2net.onnx``: el adaptador se prueba con un
módulo ``rembg`` falso en ``sys.modules`` (RNF-05).
"""

from __future__ import annotations

import os
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from conversor3d import segmentacion
from conversor3d.errores import MENSAJE_SIN_OBJETO, ErrorModelo, ErrorSinObjeto
from conversor3d.segmentacion import mascara_objeto, preparar_imagen, quitador_rembg
from conversor3d.tipos import (
    GRIS_FONDO,
    LADO_PREPARADA,
    PROPORCION_OBJETO,
    ImagenCargada,
)

COLOR_OBJETO = (200, 60, 40)
COLOR_FONDO = (60, 140, 200)
LADO_OBJETO = PROPORCION_OBJETO * LADO_PREPARADA  # 435,2 px
CENTRO = LADO_PREPARADA / 2  # 256 px, en coordenadas continuas (píxel i = [i, i+1))


# --- Ayudas -----------------------------------------------------------------------


def _cargada(pixeles: np.ndarray, nombre: str = "foto") -> ImagenCargada:
    """``ImagenCargada`` desde (H, W, 3) o (H, W, 4) uint8, como la dejaría ``entrada``."""
    alto, ancho = pixeles.shape[:2]
    alfa = pixeles[..., 3].copy() if pixeles.shape[2] == 4 else None
    return ImagenCargada(
        rgb=np.ascontiguousarray(pixeles[..., :3]),
        alfa=alfa,
        nombre=nombre,
        tamano_original=(ancho, alto),
    )


def _rectangulo(
    ancho: int, alto: int, x0: int, y0: int, ancho_obj: int, alto_obj: int, alfa: int = 255
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Foto de un rectángulo: (rgb, alfa suave, máscara), con el fondo de otro color."""
    mascara = np.zeros((alto, ancho), bool)
    mascara[y0 : y0 + alto_obj, x0 : x0 + ancho_obj] = True
    rgb = np.empty((alto, ancho, 3), np.uint8)
    rgb[...] = COLOR_FONDO
    rgb[mascara] = COLOR_OBJETO
    alfa_suave = np.where(mascara, alfa, 0).astype(np.uint8)
    return rgb, alfa_suave, mascara


def _cobertura(imagen: np.ndarray) -> np.ndarray:
    """Fracción de objeto por píxel según el canal R: 0 en el gris, 1 en ``COLOR_OBJETO``.

    El remuestreo es lineal y el gris es uniforme, así que la suma de la cobertura a
    lo largo de una fila mide el ancho del objeto con precisión de subpíxel.
    """
    return (imagen[..., 0].astype(np.float64) - GRIS_FONDO) / (COLOR_OBJETO[0] - GRIS_FONDO)


def _medidas(imagen: np.ndarray) -> tuple[float, float, float, float]:
    """(ancho, alto, centro x, centro y) del objeto en la imagen preparada, en px."""
    cobertura = _cobertura(imagen)
    centros = np.arange(imagen.shape[0]) + 0.5
    por_columna = cobertura.sum(axis=0)
    por_fila = cobertura.sum(axis=1)
    fila_media = cobertura[int(CENTRO)]
    columna_media = cobertura[:, int(CENTRO)]
    return (
        float(fila_media.sum()),
        float(columna_media.sum()),
        float((por_columna * centros).sum() / por_columna.sum()),
        float((por_fila * centros).sum() / por_fila.sum()),
    )


def _fondo_gris(imagen: np.ndarray, ancho: float, alto: float, escala: float) -> np.ndarray:
    """Los píxeles fuera del alcance del objeto: deberían ser gris.

    LANCZOS mira 3 px de la foto a cada lado: al ampliar con ``escala`` > 1, el borde
    del objeto se extiende 3·escala px de la imagen preparada; al reducir, 3 px.
    """
    margen = 3 * max(1.0, escala) + 2
    columnas = np.abs(np.arange(imagen.shape[1]) + 0.5 - CENTRO) > ancho / 2 + margen
    filas = np.abs(np.arange(imagen.shape[0]) + 0.5 - CENTRO) > alto / 2 + margen
    return imagen[filas[:, None] | columnas[None, :]]


# --- mascara_objeto: alfa contra quita de fondo -----------------------------------


@pytest.mark.parametrize("alfa", [None, "opaco"], ids=["jpg-sin-alfa", "png-alfa-opaco"])
def test_sin_alfa_util_invoca_la_quita_de_fondo_una_vez(
    alfa, imagen_sintetica, mascara_circulo, quitador_fondo_falso
):
    # Escenario "Sin alfa útil".
    img = _cargada(imagen_sintetica(800, 600, alfa=alfa))
    quitar = quitador_fondo_falso()

    mascara, alfa_suave, avisos = mascara_objeto(img, quitar)

    assert quitar.llamadas == 1
    np.testing.assert_array_equal(mascara, mascara_circulo(600, 800))
    assert mascara.dtype == np.bool_ and alfa_suave.dtype == np.uint8
    np.testing.assert_array_equal(alfa_suave, np.where(mascara, 255, 0))
    assert avisos == ()


def test_la_quita_de_fondo_recibe_el_rgb_de_la_foto(imagen_sintetica):
    img = _cargada(imagen_sintetica(320, 240))
    recibidos = []

    def quitar(rgb: np.ndarray) -> np.ndarray:
        recibidos.append(rgb)
        return np.full(rgb.shape[:2], 255, np.uint8)

    mascara_objeto(img, quitar)

    assert len(recibidos) == 1
    np.testing.assert_array_equal(recibidos[0], img.rgb)


def test_png_con_alfa_existente_no_invoca_la_quita_de_fondo(
    imagen_sintetica, mascara_circulo, quitador_fondo_falso
):
    # Escenario "PNG con alfa existente": el círculo está en otro lugar que el del
    # doble, para que no coincidan por casualidad.
    img = _cargada(imagen_sintetica(800, 600, alfa="circulo", radio=0.2, centro=(0.3, 0.4)))
    quitar = quitador_fondo_falso()

    mascara, _, avisos = mascara_objeto(img, quitar)

    assert quitar.llamadas == 0
    np.testing.assert_array_equal(mascara, mascara_circulo(600, 800, 0.2, (0.3, 0.4)))
    assert avisos == ()


def test_un_solo_pixel_transparente_ya_es_alfa_util(quitador_fondo_falso):
    # α < 128 en al menos un píxel: se usa el alfa (spec, "Máscara del objeto").
    pixeles = np.zeros((100, 100, 4), np.uint8)
    pixeles[..., 3] = 255
    pixeles[0, 0, 3] = 127
    quitar = quitador_fondo_falso()

    mascara, _, _ = mascara_objeto(_cargada(pixeles), quitar)

    assert quitar.llamadas == 0
    assert mascara.sum() == 100 * 100 - 1


def test_el_umbral_de_alfa_es_128(quitador_fondo_falso):
    alfa = np.zeros((50, 50), np.uint8)
    alfa[10:30, 10:30] = 128  # parte del objeto
    alfa[30:40, 10:30] = 127  # no
    pixeles = np.dstack([np.zeros((50, 50, 3), np.uint8), alfa])

    mascara, _, _ = mascara_objeto(_cargada(pixeles), quitador_fondo_falso())

    esperado = np.zeros((50, 50), bool)
    esperado[10:30, 10:30] = True
    np.testing.assert_array_equal(mascara, esperado)


# --- mascara_objeto: sin objeto ----------------------------------------------------


def test_png_totalmente_transparente_falla_sin_objeto(
    imagen_sintetica, quitador_fondo_falso, tmp_path, monkeypatch
):
    # Escenario "No se encuentra objeto", primer caso.
    monkeypatch.chdir(tmp_path)
    quitar = quitador_fondo_falso()

    with pytest.raises(ErrorSinObjeto) as error:
        mascara_objeto(_cargada(imagen_sintetica(800, 600, alfa="transparente")), quitar)

    assert str(error.value) == MENSAJE_SIN_OBJETO == "no se encontró un objeto en la foto"
    assert quitar.llamadas == 0
    assert list(tmp_path.iterdir()) == []  # no crea archivos


def test_quita_de_fondo_vacia_falla_sin_objeto(
    imagen_sintetica, quitador_fondo_falso, tmp_path, monkeypatch
):
    # Escenario "No se encuentra objeto", segundo caso.
    monkeypatch.chdir(tmp_path)
    quitar = quitador_fondo_falso(vacia=True)

    with pytest.raises(ErrorSinObjeto, match="^no se encontró un objeto en la foto$"):
        mascara_objeto(_cargada(imagen_sintetica(800, 600)), quitar)

    assert quitar.llamadas == 1
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("lado", "falla"),
    [(31, True), (32, False)],  # 961 px < 1000 px = 0,1 % ≤ 1024 px
    ids=["menos-del-0.1%", "desde-el-0.1%"],
)
def test_minimo_de_0_1_por_ciento_de_la_imagen(lado, falla, quitador_fondo_falso):
    alfa = np.zeros((1000, 1000), np.uint8)
    alfa[100 : 100 + lado, 100 : 100 + lado] = 255
    img = _cargada(np.dstack([np.zeros((1000, 1000, 3), np.uint8), alfa]))

    if falla:
        with pytest.raises(ErrorSinObjeto):
            mascara_objeto(img, quitador_fondo_falso())
    else:
        mascara, _, _ = mascara_objeto(img, quitador_fondo_falso())
        assert mascara.sum() == lado * lado


def test_el_0_1_por_ciento_se_mide_despues_de_filtrar(quitador_fondo_falso):
    # B3: 900 px de objeto + 100 motas de 1 px suman 1000 px (el 0,1 % de 10⁶), pero
    # cada mota es < 1 % de la máscara y se descarta: quedan 900 px y falla.
    alfa = np.zeros((1000, 1000), np.uint8)
    alfa[100:130, 100:130] = 255
    filas, columnas = np.divmod(np.arange(100), 10)
    alfa[500 + 3 * filas, 500 + 3 * columnas] = 255
    assert (alfa >= 128).sum() == 1000
    img = _cargada(np.dstack([np.zeros((1000, 1000, 3), np.uint8), alfa]))

    with pytest.raises(ErrorSinObjeto):
        mascara_objeto(img, quitador_fondo_falso())


# --- mascara_objeto: componentes y avisos (B3) ------------------------------------


def _con_alfa(alfa: np.ndarray) -> ImagenCargada:
    """Foto negra con ese alfa (que siempre tiene píxeles transparentes: alfa útil)."""
    return _cargada(np.dstack([np.zeros((*alfa.shape, 3), np.uint8), alfa]))


def test_descarta_las_componentes_de_menos_del_1_por_ciento(quitador_fondo_falso):
    alfa = np.zeros((200, 200), np.uint8)
    alfa[50:60, 50:60] = 255  # 100 px
    alfa[150, 150] = 255  # 1 px: 1/101 < 1 %

    mascara, alfa_suave, avisos = mascara_objeto(_con_alfa(alfa), quitador_fondo_falso())

    assert mascara.sum() == 100 and not mascara[150, 150]
    assert alfa_suave[150, 150] == 0
    assert avisos == ()


def test_conserva_la_componente_de_exactamente_el_1_por_ciento(quitador_fondo_falso):
    alfa = np.zeros((200, 200), np.uint8)
    alfa[50:59, 50:61] = 255  # 99 px
    alfa[150, 150] = 255  # 1 px: 1/100 = 1 %, no "menos del 1 %"

    mascara, _, avisos = mascara_objeto(_con_alfa(alfa), quitador_fondo_falso())

    assert mascara.sum() == 100 and mascara[150, 150]
    assert [aviso.codigo for aviso in avisos] == ["varios_objetos"]


def test_varias_componentes_grandes_son_un_objeto_con_aviso(imagen_sintetica, quitador_fondo_falso):
    rgb = imagen_sintetica(800, 600)

    def dos_circulos(rgb: np.ndarray) -> np.ndarray:
        filas, columnas = np.ogrid[:600, :800]
        izquierdo = (columnas - 200) ** 2 + (filas - 300) ** 2 <= 80**2
        derecho = (columnas - 600) ** 2 + (filas - 300) ** 2 <= 60**2
        return np.where(izquierdo | derecho, 255, 0).astype(np.uint8)

    mascara, _, avisos = mascara_objeto(_cargada(rgb), dos_circulos)

    np.testing.assert_array_equal(mascara, dos_circulos(rgb) == 255)
    assert len(avisos) == 1
    assert avisos[0].codigo == "varios_objetos"
    assert avisos[0].texto == "varios objetos en la foto: se tratan como uno solo"


def test_las_componentes_son_8_conexas(quitador_fondo_falso):
    # Dos cuadrados que solo se tocan en una esquina: con 4-conexidad serían dos
    # objetos y saldría el aviso; con 8-conexidad son uno.
    alfa = np.zeros((100, 100), np.uint8)
    alfa[20:40, 20:40] = 255
    alfa[40:60, 40:60] = 255

    mascara, _, avisos = mascara_objeto(_con_alfa(alfa), quitador_fondo_falso())

    assert mascara.sum() == 800
    assert avisos == ()


def test_el_alfa_suave_se_conserva_a_2_px_de_lo_que_queda(quitador_fondo_falso):
    # B3: el alfa suave se conserva a ≤ 2 px de las componentes que quedan.
    alfa = np.zeros((200, 200), np.uint8)
    alfa[50:150, 50:150] = 255
    alfa[49, 50:150] = 64  # borde suave a 1 px
    alfa[48, 100] = 50  # a 2 px
    alfa[47, 100] = 40  # a 3 px: se borra
    alfa[148:150, 152] = 30  # a 3 px en horizontal: se borra
    alfa[49, 49] = 20  # en diagonal de la esquina (50, 50), a √2 px
    alfa[48, 49] = 21  # a √5 px de la esquina: se borra
    alfa[48, 48] = 22  # a √8 px de la esquina: se borra
    alfa[10, 10] = 100  # ruido suelto bajo el umbral: se borra
    alfa[190, 190] = 255  # mota < 1 %: se descarta y su alfa se borra

    mascara, alfa_suave, _ = mascara_objeto(_con_alfa(alfa), quitador_fondo_falso())

    assert mascara.sum() == 100 * 100
    np.testing.assert_array_equal(alfa_suave[50:150, 50:150], 255)
    np.testing.assert_array_equal(alfa_suave[49, 50:150], 64)
    assert alfa_suave[48, 100] == 50
    assert alfa_suave[47, 100] == 0
    np.testing.assert_array_equal(alfa_suave[148:150, 152], 0)
    # Distancia euclídea: ≤ 2 px es un disco, no el cuadrado de 5×5.
    assert alfa_suave[49, 49] == 20
    assert alfa_suave[48, 49] == 0
    assert alfa_suave[48, 48] == 0
    assert alfa_suave[10, 10] == 0
    assert alfa_suave[190, 190] == 0


@pytest.mark.parametrize(
    "salida",
    [
        np.zeros((10, 10), np.uint8),  # otra forma
        np.zeros((60, 80), np.bool_),  # otro dtype
        np.zeros((60, 80, 1), np.uint8),  # con canal
    ],
    ids=["forma", "dtype", "canal"],
)
def test_rechaza_una_quita_de_fondo_que_no_cumple_el_contrato(salida, imagen_sintetica):
    with pytest.raises(ValueError, match="QuitadorFondo"):
        mascara_objeto(_cargada(imagen_sintetica(80, 60)), lambda rgb: salida)


# --- preparar_imagen (B1) ---------------------------------------------------------


@pytest.mark.parametrize(
    ("foto", "rectangulo"),
    [
        ((1000, 800), (350, 350, 300, 100)),  # escenario "Encuadre y fondo"
        ((1000, 800), (0, 700, 300, 100)),  # pegado a una esquina de la foto
        ((1000, 800), (450, 250, 100, 300)),  # más alto que ancho
        ((1200, 1000), (100, 250, 1000, 500)),  # se reduce (escala < 1)
        ((400, 300), (190, 140, 20, 10)),  # se amplía mucho (escala > 20)
        ((1000, 800), (0, 0, 1000, 800)),  # el objeto llena la foto
    ],
    ids=["encuadre-y-fondo", "en-la-esquina", "vertical", "reduccion", "ampliacion", "llena"],
)
def test_encuadre_y_fondo(foto, rectangulo):
    # Escenario "Encuadre y fondo": cuadrada, objeto al 85 % ± 1 px del lado,
    # centrado, y gris 0,5 (128 ± 1) en las esquinas y en el resto del fondo.
    rgb, alfa_suave, mascara = _rectangulo(*foto, *rectangulo)
    ancho_obj, alto_obj = rectangulo[2:]
    escala = LADO_OBJETO / max(ancho_obj, alto_obj)

    imagen = preparar_imagen(rgb, alfa_suave, mascara)

    assert imagen.shape == (LADO_PREPARADA, LADO_PREPARADA, 3)
    assert imagen.dtype == np.uint8
    ancho, alto, centro_x, centro_y = _medidas(imagen)
    assert max(ancho, alto) == pytest.approx(LADO_OBJETO, abs=1)
    assert ancho == pytest.approx(ancho_obj * escala, abs=1)
    assert alto == pytest.approx(alto_obj * escala, abs=1)
    assert centro_x == pytest.approx(CENTRO, abs=0.5)
    assert centro_y == pytest.approx(CENTRO, abs=0.5)
    esquinas = imagen[[0, 0, -1, -1], [0, -1, 0, -1]]
    np.testing.assert_allclose(esquinas, GRIS_FONDO, atol=1)
    np.testing.assert_allclose(_fondo_gris(imagen, ancho, alto, escala), GRIS_FONDO, atol=1)


def test_el_objeto_ocupa_el_85_por_ciento_contando_pixeles():
    # La misma medida del escenario, contando los píxeles que son más objeto que gris.
    rgb, alfa_suave, mascara = _rectangulo(1000, 800, 350, 350, 300, 100)

    imagen = preparar_imagen(rgb, alfa_suave, mascara)

    fila_media = _cobertura(imagen)[int(CENTRO)]
    assert abs(int((fila_media > 0.5).sum()) - LADO_OBJETO) <= 1


def test_mezcla_por_alfa():
    # Con α = 128 el color es la mezcla del objeto y el gris: c·128/255 + 128·127/255.
    rgb, alfa_suave, mascara = _rectangulo(400, 400, 100, 100, 200, 200, alfa=128)

    imagen = preparar_imagen(rgb, alfa_suave, mascara)

    esperado = (np.array(COLOR_OBJETO) * 128 + GRIS_FONDO * 127) / 255
    np.testing.assert_allclose(imagen[int(CENTRO), int(CENTRO)], esperado, atol=1)


def test_el_fondo_de_la_foto_no_se_ve(imagen_sintetica, quitador_fondo_falso):
    # De punta a punta: la foto sintética tiene fondo azul; en la imagen preparada,
    # todo lo que no es el círculo es gris, y el círculo mide el 85 % del lado.
    img = _cargada(imagen_sintetica(800, 600, color_objeto=COLOR_OBJETO))
    mascara, alfa_suave, _ = mascara_objeto(img, quitador_fondo_falso())

    imagen = preparar_imagen(img.rgb, alfa_suave, mascara)

    ancho, alto, centro_x, centro_y = _medidas(imagen)
    assert ancho == pytest.approx(LADO_OBJETO, abs=1)
    assert alto == pytest.approx(LADO_OBJETO, abs=1)
    assert (centro_x, centro_y) == pytest.approx((CENTRO, CENTRO), abs=0.5)
    # Margen: el escalón del círculo pixelado (≤ 1 px) más el soporte de LANCZOS.
    filas, columnas = np.ogrid[:LADO_PREPARADA, :LADO_PREPARADA]
    radio_lejos = LADO_OBJETO / 2 + 6
    lejos = (columnas + 0.5 - CENTRO) ** 2 + (filas + 0.5 - CENTRO) ** 2 > radio_lejos**2
    np.testing.assert_allclose(imagen[lejos], GRIS_FONDO, atol=1)


def test_preparar_imagen_admite_otro_lado_y_otra_proporcion():
    rgb, alfa_suave, mascara = _rectangulo(300, 300, 100, 100, 100, 50)

    imagen = preparar_imagen(rgb, alfa_suave, mascara, lado=256, proporcion=0.5)

    assert imagen.shape == (256, 256, 3)
    ancho = _cobertura(imagen)[128].sum()
    assert ancho == pytest.approx(128, abs=1)


def test_preparar_imagen_con_mascara_vacia_falla_sin_objeto():
    rgb, alfa_suave, mascara = _rectangulo(100, 100, 0, 0, 0, 0)

    with pytest.raises(ErrorSinObjeto):
        preparar_imagen(rgb, alfa_suave, mascara)


def test_preparar_imagen_no_modifica_sus_entradas():
    rgb, alfa_suave, mascara = _rectangulo(1000, 800, 350, 350, 300, 100)
    copias = (rgb.copy(), alfa_suave.copy(), mascara.copy())

    preparar_imagen(rgb, alfa_suave, mascara)

    for original, copia in zip((rgb, alfa_suave, mascara), copias, strict=True):
        np.testing.assert_array_equal(original, copia)


# --- quitador_rembg (A14), con un rembg falso -------------------------------------


class _RembgFalso(types.ModuleType):
    """Módulo ``rembg`` falso: registra ``new_session`` y ``remove`` sin cargar modelos."""

    def __init__(self) -> None:
        super().__init__("rembg")
        self.sesiones: list[tuple[str, dict, str | None]] = []
        self.llamadas_remove: list[dict] = []

    def new_session(self, model_name: str, **kwargs):
        self.sesiones.append((model_name, kwargs, os.environ.get("U2NET_HOME")))
        return object()

    def remove(self, data, **kwargs):
        self.llamadas_remove.append({"data": data, **kwargs})
        alto, ancho = data.shape[:2]
        mascara = np.zeros((alto, ancho), np.uint8)
        mascara[alto // 4 : 3 * alto // 4, ancho // 4 : 3 * ancho // 4] = 255
        return mascara


@pytest.fixture
def rembg_falso(monkeypatch: pytest.MonkeyPatch) -> _RembgFalso:
    """Pone ``rembg`` y ``onnxruntime`` falsos en ``sys.modules`` y vacía la caché."""
    falso = _RembgFalso()
    monkeypatch.setitem(sys.modules, "rembg", falso)
    monkeypatch.setitem(sys.modules, "onnxruntime", types.ModuleType("onnxruntime"))
    quitador_rembg.cache_clear()
    yield falso
    quitador_rembg.cache_clear()


@pytest.fixture
def onnx_falso(tmp_path: Path) -> Path:
    """Un ``u2net.onnx`` de mentira: el rembg falso nunca lo abre."""
    ruta = tmp_path / "models" / "rembg" / "u2net.onnx"
    ruta.parent.mkdir(parents=True)
    ruta.write_bytes(b"no es un modelo")
    return ruta


def test_quitador_rembg_usa_u2net_custom_con_la_ruta_local(rembg_falso, onnx_falso, monkeypatch):
    monkeypatch.setenv("U2NET_HOME", str(onnx_falso.parent.parent / "otra"))

    quitador_rembg(onnx_falso)

    [(modelo, kwargs, u2net_home)] = rembg_falso.sesiones
    assert modelo == "u2net_custom"
    assert kwargs == {"model_path": str(onnx_falso.resolve())}
    # rembg 2.0.89 solo acepta model_path dentro de U2NET_HOME: durante new_session
    # apunta a la carpeta del modelo, y después vuelve a su valor.
    assert u2net_home == str(onnx_falso.parent.resolve())
    assert os.environ["U2NET_HOME"] == str(onnx_falso.parent.parent / "otra")


def test_quitador_rembg_restaura_u2net_home_ausente(rembg_falso, onnx_falso, monkeypatch):
    monkeypatch.delenv("U2NET_HOME", raising=False)

    quitador_rembg(onnx_falso)

    assert rembg_falso.sesiones[0][2] == str(onnx_falso.parent.resolve())
    assert "U2NET_HOME" not in os.environ


def test_quitador_rembg_restaura_u2net_home_si_new_session_falla(
    rembg_falso, onnx_falso, monkeypatch
):
    monkeypatch.setenv("U2NET_HOME", "antes")

    def falla(model_name, **kwargs):
        raise ValueError("model_path must be within the models directory")

    monkeypatch.setattr(rembg_falso, "new_session", falla)

    with pytest.raises(ValueError):
        quitador_rembg(onnx_falso)
    assert os.environ["U2NET_HOME"] == "antes"


def test_quitador_rembg_devuelve_un_quitador_fondo(rembg_falso, onnx_falso, imagen_sintetica):
    quitar = quitador_rembg(onnx_falso)
    rgb = imagen_sintetica(80, 60)

    alfa = quitar(rgb)

    assert alfa.shape == (60, 80) and alfa.dtype == np.uint8
    [llamada] = rembg_falso.llamadas_remove
    assert llamada["data"] is rgb
    assert llamada["only_mask"] is True
    assert llamada["session"] is not None


def test_quitador_rembg_sirve_a_mascara_objeto(rembg_falso, onnx_falso, imagen_sintetica):
    mascara, _, _ = mascara_objeto(_cargada(imagen_sintetica(80, 60)), quitador_rembg(onnx_falso))

    assert mascara.sum() == 40 * 30


def test_quitador_rembg_crea_la_sesion_una_sola_vez(rembg_falso, onnx_falso):
    # Carga perezosa y en caché, como el modelo de TripoSR (A11).
    assert quitador_rembg(onnx_falso) is quitador_rembg(onnx_falso)
    assert len(rembg_falso.sesiones) == 1


def test_quitador_rembg_comparte_la_sesion_entre_rutas_del_mismo_archivo(
    rembg_falso, onnx_falso, monkeypatch
):
    monkeypatch.chdir(onnx_falso.parent.parent)
    relativa = Path("rembg") / "u2net.onnx"

    assert quitador_rembg(relativa) is quitador_rembg(onnx_falso)
    assert len(rembg_falso.sesiones) == 1


def test_quitador_rembg_no_reusa_una_ruta_relativa_de_otra_carpeta(
    rembg_falso, onnx_falso, tmp_path, monkeypatch
):
    # La misma ruta relativa en otra carpeta es otro archivo: otra sesión, o
    # ErrorModelo si allí no existe.
    relativa = Path("rembg") / "u2net.onnx"
    monkeypatch.chdir(onnx_falso.parent.parent)
    quitador_rembg(relativa)

    otra = tmp_path / "otra"
    otra.mkdir()
    monkeypatch.chdir(otra)
    with pytest.raises(ErrorModelo):
        quitador_rembg(relativa)


def test_quitador_rembg_importa_onnxruntime_antes_que_rembg(onnx_falso, monkeypatch):
    # Sin onnxruntime, rembg/bg.py llamaría a sys.exit(1); el adaptador falla antes
    # con un ImportError común, que las puertas convierten en "error interno".
    monkeypatch.setitem(sys.modules, "onnxruntime", None)
    monkeypatch.setitem(sys.modules, "rembg", _RembgFalso())
    quitador_rembg.cache_clear()

    with pytest.raises(ImportError):
        quitador_rembg(onnx_falso)


def test_preparar_imagen_rechaza_entradas_de_distinto_tamano():
    rgb, alfa_suave, mascara = _rectangulo(100, 80, 10, 10, 20, 20)

    with pytest.raises(ValueError, match="preparar_imagen espera"):
        preparar_imagen(rgb, alfa_suave[:-1], mascara)


def test_quitador_rembg_sin_el_modelo_falla_antes_de_importar_rembg(tmp_path, monkeypatch):
    # sys.modules["rembg"] = None hace fallar cualquier import de rembg.
    monkeypatch.setitem(sys.modules, "rembg", None)
    quitador_rembg.cache_clear()
    ruta = tmp_path / "rembg" / "u2net.onnx"

    with pytest.raises(ErrorModelo) as error:
        quitador_rembg(ruta)

    assert str(ruta) in str(error.value)
    assert "obtener_modelos.py" in str(error.value)


# --- La suite no importa rembg (RNF-05) -------------------------------------------


def test_segmentacion_no_importa_rembg():
    # En un proceso aparte, como test_humo: importa el módulo, aísla un objeto con
    # una quita de fondo de mentira, prepara la imagen y pide el adaptador sin el
    # modelo. Nada de eso debe cargar rembg ni sus dependencias.
    codigo = """
import sys
from pathlib import Path
import numpy as np
from conversor3d.errores import ErrorModelo
from conversor3d.segmentacion import mascara_objeto, preparar_imagen, quitador_rembg
from conversor3d.tipos import ImagenCargada

rgb = np.zeros((60, 80, 3), np.uint8)
img = ImagenCargada(rgb=rgb, alfa=None, nombre="foto", tamano_original=(80, 60))
cuadro = np.zeros((60, 80), np.uint8)
cuadro[20:40, 30:50] = 255
mascara, alfa, _ = mascara_objeto(img, lambda rgb: cuadro)
preparar_imagen(rgb, alfa, mascara)
try:
    quitador_rembg(Path("no-existe") / "u2net.onnx")
except ErrorModelo:
    pass
pesadas = ("rembg", "onnxruntime", "pymatting", "torch", "gradio", "mcp", "transformers")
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


def test_el_modulo_declara_su_api():
    assert set(segmentacion.__all__) == {"mascara_objeto", "preparar_imagen", "quitador_rembg"}
