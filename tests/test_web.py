"""La parte pura de ``web.py``: regiones HTML (tarea 7.2) y conversión (tarea 7.3).

Cubre RF-02, RF-08 y RF-10 (spec interfaz-web), la guía §7 (estados) y §8
(accesibilidad) y B18 (números). Todo se prueba sin Gradio y sin navegador:

- cada región es un fragmento de HTML que se parsea como XML (el HTML que escribe
  ``web.py`` es XML bien formado), así las pruebas miran elementos y atributos y no
  cadenas sueltas. Las convenciones de números y de marcado salen de la maqueta
  (``docs/diseno/interfaz/index.html``);
- ``convertir_web`` (A21) corre con los dobles de ``conftest.py`` (``deps_falsas`` y
  ``reconstructor_falso``), sin pesos ni red (RNF-05); las conversiones completas usan
  xatlas de verdad, en su proceso hijo. La paridad con la CLI está en ``test_cli.py``.
"""

import dataclasses
import os
import re
import subprocess
import sys
import threading
import typing
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conversor3d import web
from conversor3d.errores import (
    ErrorEntrada,
    ErrorGeometriaVacia,
    ErrorMemoria,
    ErrorModelo,
    ErrorParametro,
    ErrorSinObjeto,
    aviso_cpu,
    aviso_reduccion,
)
from conversor3d.modelos import VARIABLE_REMBG, VARIABLES_OFFLINE
from conversor3d.pipeline import preparar
from conversor3d.tipos import (
    ETAPAS,
    ArchivoModelo,
    Archivos,
    Aviso,
    EstadoModelos,
    Malla,
    Parametros,
    Resultado,
    Tiempos,
)
from conversor3d.web import (
    MENSAJE_SIN_FOTO,
    NOMBRES_ETAPA,
    EventoAviso,
    EventoEtapa,
    EventoFallo,
    EventoListo,
    EventoRecorte,
    EventoWeb,
    FichaFoto,
    ObservadorCola,
    convertir_web,
    ficha_foto,
    html_cinta,
    html_entorno,
    html_etapas,
    html_resumen,
)

PESADAS = ("torch", "gradio", "mcp", "rembg", "transformers")
ORIENTACION = 0x0112  # etiqueta EXIF Orientation
CARGA_HOSTIL = '<img src=x onerror=alert(1)><script>alert("x")</script>&"\''

RAPIDO: typing.Final = {"triangulos": 1000, "textura": 512, "dimension_max": 1.0}
"""Con la icoesfera de 1 280 caras del doble: decima a ≈ 1 000 y hornea a 512 px."""

ARCHIVOS_DE_FOTO = ("foto.glb", "foto.obj", "foto.mtl", "foto_textura.png")


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch: pytest.MonkeyPatch) -> None:
    """``convertir_web`` llama a ``activar_offline``, que escribe ``os.environ``.

    Como en ``test_cli.py``: ``setenv`` antes de ``delenv`` hace que ``monkeypatch``
    anote cada variable aunque no exista, y al terminar la borra o la restituye.
    """
    for nombre in (*VARIABLES_OFFLINE, VARIABLE_REMBG):
        monkeypatch.setenv(nombre, "temporal")
        monkeypatch.delenv(nombre)


# --- Ayudas -----------------------------------------------------------------------


def _arbol(fragmento: str) -> ET.Element:
    """Parsea un fragmento de HTML como XML; si no está bien formado, la prueba falla."""
    return ET.fromstring(f"<raiz>{fragmento}</raiz>")


def _con_clase(raiz: ET.Element, clase: str) -> list[ET.Element]:
    return [e for e in raiz.iter() if clase in e.get("class", "").split()]


def _texto(elemento: ET.Element) -> str:
    return "".join(elemento.itertext())


def _celdas(raiz: ET.Element) -> dict[str, ET.Element]:
    """``{dt: dd}`` de una lista de definiciones."""
    return {
        grupo.find("dt").text: grupo.find("dd")  # type: ignore[union-attr]
        for grupo in raiz.iter("div")
        if grupo.find("dt") is not None
    }


def _estado_en_texto(li: ET.Element) -> str:
    """El estado que una etapa dice con palabras, en su ``visually-hidden``."""
    (oculto,) = _con_clase(li, "visually-hidden")
    assert oculto.text is not None
    return oculto.text


def _etapas(html: str) -> list[ET.Element]:
    return list(_arbol(html).find("ol"))  # type: ignore[arg-type]


def _resultado(**cambios: object) -> Resultado:
    base = Resultado(
        nombre="jarron",
        archivos=Archivos(
            glb=Path("/salida/jarron.glb"),
            obj=Path("/salida/jarron.obj"),
            mtl=Path("/salida/jarron.mtl"),
            textura=Path("/salida/jarron_textura.png"),
        ),
        triangulos=20_000,
        dimensiones=(0.84, 1.0, 0.84),
        dispositivo="cpu",
        tiempos=Tiempos(
            recorte=1.0,
            carga_modelo=5.0,
            reconstruccion=30.0,
            simplificacion=2.0,
            horneado=3.0,
            exportacion=1.3,
            total=42.3,
        ),
        avisos=(),
    )
    return dataclasses.replace(base, **cambios)


def _estado_modelos(faltan: int, tmp_path: Path) -> EstadoModelos:
    """Cuatro archivos de modelo, de los cuales ``faltan`` no están."""
    archivos = tuple(
        ArchivoModelo(
            componente="triposr" if i < 3 else "rembg",
            ruta=tmp_path / f"archivo{i}",
            presente=i >= faltan,
        )
        for i in range(4)
    )
    return EstadoModelos(dir_modelos=tmp_path, archivos=archivos)


def _puntos_de_la_veta(d: str, por_tramo: int = 200) -> list[tuple[float, float]]:
    """Muestrea la curva ``M x y C …`` de la veta: lector independiente de ``web.py``."""
    numeros = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", d)]
    inicio, resto = numeros[:2], numeros[2:]
    puntos = [(inicio[0], inicio[1])]
    previo = (inicio[0], inicio[1])
    for i in range(0, len(resto), 6):
        c1x, c1y, c2x, c2y, x, y = resto[i : i + 6]
        for k in range(1, por_tramo + 1):
            t = k / por_tramo
            u = 1 - t
            puntos.append(
                (
                    u**3 * previo[0] + 3 * u**2 * t * c1x + 3 * u * t**2 * c2x + t**3 * x,
                    u**3 * previo[1] + 3 * u**2 * t * c1y + 3 * u * t**2 * c2y + t**3 * y,
                )
            )
        previo = (x, y)
    return puntos


def _longitudes(puntos: list[tuple[float, float]]) -> list[float]:
    acumulado = [0.0]
    for (x0, y0), (x1, y1) in zip(puntos, puntos[1:], strict=False):
        acumulado.append(acumulado[-1] + ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5)
    return acumulado


def _veta(html: str) -> tuple[ET.Element, list[ET.Element], list[ET.Element]]:
    """Devuelve (camino de oro, nodos ``nodo-g``, ramas de oro) de ``html_etapas``."""
    raiz = _arbol(html)
    (oro,) = _con_clase(raiz, "oro")
    return oro, _con_clase(raiz, "nodo-g"), _con_clase(raiz, "rama")


# --- Eventos ----------------------------------------------------------------------


def test_los_cinco_eventos_forman_el_tipo_evento_web():
    assert set(typing.get_args(EventoWeb)) == {
        EventoRecorte,
        EventoEtapa,
        EventoAviso,
        EventoListo,
        EventoFallo,
    }


def test_los_eventos_llevan_su_carga():
    recorte = np.zeros((512, 512, 3), dtype=np.uint8)
    resultado = _resultado()
    aviso = aviso_cpu()

    assert EventoRecorte(recorte).imagen is recorte
    assert EventoEtapa("horneado").etapa == "horneado"
    assert EventoAviso(aviso).aviso is aviso
    assert EventoListo(resultado).resultado is resultado
    assert EventoFallo("no se encontró un objeto en la foto", "recorte").etapa == "recorte"


def test_un_fallo_sin_etapa_es_valido():
    # "Primero elige una foto" y los parámetros inválidos fallan antes de cualquier etapa.
    evento = EventoFallo(MENSAJE_SIN_FOTO)

    assert evento.mensaje == "Primero elige una foto"
    assert evento.etapa is None


@pytest.mark.parametrize(
    "evento",
    [
        EventoEtapa("recorte"),
        EventoAviso(Aviso("cpu", "x")),
        EventoFallo("x"),
        EventoRecorte(np.zeros((2, 2, 3), dtype=np.uint8)),
    ],
)
def test_los_eventos_son_inmutables(evento: object):
    campo = dataclasses.fields(evento)[0].name  # type: ignore[arg-type]

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(evento, campo, None)


def test_comparar_eventos_con_arrays_no_falla():
    # Como los demás tipos con arrays (tipos.py): se comparan por identidad.
    imagen = np.zeros((2, 2, 3), dtype=np.uint8)

    assert (EventoRecorte(imagen) == EventoRecorte(imagen)) is False


def test_el_mensaje_sin_foto_es_el_de_la_spec():
    assert MENSAJE_SIN_FOTO == "Primero elige una foto"


def test_cada_etapa_tiene_su_nombre_en_el_orden_de_la_maqueta():
    assert tuple(NOMBRES_ETAPA) == ETAPAS
    assert tuple(NOMBRES_ETAPA.values()) == (
        "Recorte",
        "Reconstrucción",
        "Simplificación",
        "Horneado de textura",
        "Exportación",
    )


# --- ficha_foto -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("nombre", "formato"),
    [("jarron.jpg", "JPG"), ("jarron.png", "PNG"), ("jarron.webp", "WebP")],
)
def test_ficha_con_nombre_tamano_y_formato(
    archivo_imagen: Callable[..., Path], nombre: str, formato: str
):
    pixeles = np.zeros((800, 600, 3), dtype=np.uint8)  # 600 de ancho por 800 de alto

    ficha = ficha_foto(archivo_imagen(pixeles, nombre))

    assert ficha == FichaFoto(nombre=nombre, ancho=600, alto=800, formato=formato)


def test_ficha_acepta_la_ruta_como_texto(archivo_imagen: Callable[..., Path]):
    ruta = archivo_imagen(np.zeros((10, 20, 3), dtype=np.uint8), "a.png")

    assert ficha_foto(str(ruta)) == ficha_foto(ruta)


@pytest.mark.parametrize("orientacion", [5, 6, 7, 8])
def test_ficha_da_el_tamano_con_la_orientacion_exif_aplicada(
    tmp_path: Path, orientacion: int
):
    # Es el tamaño que ve el usuario y el de ImagenCargada.tamano_original (B2).
    exif = Image.Exif()
    exif[ORIENTACION] = orientacion
    ruta = tmp_path / "girada.jpg"
    Image.new("RGB", (600, 400)).save(ruta, exif=exif)

    ficha = ficha_foto(ruta)

    assert ficha is not None
    assert (ficha.ancho, ficha.alto) == (400, 600)


@pytest.mark.parametrize("orientacion", [1, 2, 3, 4])
def test_ficha_no_gira_el_tamano_con_orientaciones_que_conservan_los_ejes(
    tmp_path: Path, orientacion: int
):
    exif = Image.Exif()
    exif[ORIENTACION] = orientacion
    ruta = tmp_path / "normal.jpg"
    Image.new("RGB", (600, 400)).save(ruta, exif=exif)

    ficha = ficha_foto(ruta)

    assert ficha is not None
    assert (ficha.ancho, ficha.alto) == (600, 400)


def test_ficha_no_valida_el_formato(tmp_path: Path):
    # Rechazar un BMP es trabajo de entrada.cargar_imagen; la ficha solo describe.
    ruta = tmp_path / "foto.bmp"
    Image.new("RGB", (30, 20)).save(ruta)

    assert ficha_foto(ruta) == FichaFoto("foto.bmp", 30, 20, "BMP")


def test_ficha_conserva_el_nombre_tal_cual_sin_escapar(archivo_imagen: Callable[..., Path]):
    # Es un dato, no HTML: escapar es cosa de quien lo muestre (html.escape).
    ruta = archivo_imagen(np.zeros((4, 4, 3), dtype=np.uint8), "a&b.png")

    ficha = ficha_foto(ruta)

    assert ficha is not None
    assert ficha.nombre == "a&b.png"


def test_ficha_sin_foto_es_none():
    # Gradio entrega None cuando el cuenco se vacía (.clear): no es un error.
    assert ficha_foto(None) is None


def test_ficha_de_una_foto_de_telefono_mpo_dice_jpg(tmp_path: Path):
    # Pillow nombra MPO a los JPEG de varios cuadros que guardan los teléfonos.
    ruta = tmp_path / "telefono.jpg"
    cuadros = [Image.new("RGB", (30, 20), color) for color in ("red", "blue")]
    cuadros[0].save(ruta, format="MPO", save_all=True, append_images=cuadros[1:])
    with Image.open(ruta) as abierta:
        assert abierta.format == "MPO"  # con un solo cuadro Pillow lo guarda como JPEG

    assert ficha_foto(ruta) == FichaFoto("telefono.jpg", 30, 20, "JPG")


def test_ficha_de_una_bomba_de_descompresion_es_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    ruta = tmp_path / "enorme.png"
    Image.new("RGB", (100, 100)).save(ruta)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)  # 10 000 px > 2 × 10: Pillow lo rechaza

    assert ficha_foto(ruta) is None


def test_ficha_sin_archivo_legible_es_none(tmp_path: Path):
    (tmp_path / "texto.png").write_text("no es una imagen", encoding="utf-8")
    (tmp_path / "vacia.png").write_bytes(b"")

    assert ficha_foto(tmp_path / "no_existe.png") is None
    assert ficha_foto(tmp_path / "texto.png") is None
    assert ficha_foto(tmp_path / "vacia.png") is None
    assert ficha_foto(tmp_path) is None  # una carpeta


# --- html_entorno -----------------------------------------------------------------


def test_entorno_en_cpu_dice_sin_gpu_y_lo_marca_como_aviso(tmp_path: Path):
    html = html_entorno("cpu", _estado_modelos(0, tmp_path))

    celdas = _celdas(_arbol(html))

    assert tuple(celdas) == ("Dispositivo", "Conexión", "Motor")
    assert _texto(celdas["Dispositivo"]) == "CPU, sin GPU CUDA"
    assert "es-aviso" in celdas["Dispositivo"].get("class", "").split()
    assert _texto(celdas["Conexión"]) == "No hace falta"
    assert _texto(celdas["Motor"]) == "TripoSR, licencia MIT"


def test_entorno_con_cuda_no_lo_marca_como_aviso(tmp_path: Path):
    html = html_entorno("cuda", _estado_modelos(0, tmp_path))

    celdas = _celdas(_arbol(html))

    assert _texto(celdas["Dispositivo"]) == "GPU CUDA"
    assert "es-aviso" not in celdas["Dispositivo"].get("class", "").split()


def test_entorno_es_una_region_con_nombre(tmp_path: Path):
    raiz = _arbol(html_entorno("cpu", _estado_modelos(0, tmp_path)))

    (region,) = list(raiz)

    assert region.tag == "section"
    assert region.get("aria-label") == "Entorno de ejecución"


@pytest.mark.parametrize(
    ("faltan", "texto"),
    [
        (1, "TripoSR: falta 1 archivo de modelo"),
        (2, "TripoSR: faltan 2 archivos de modelo"),
        (4, "TripoSR: faltan 4 archivos de modelo"),
    ],
)
def test_entorno_avisa_en_texto_cuando_faltan_pesos(tmp_path: Path, faltan: int, texto: str):
    html = html_entorno("cpu", _estado_modelos(faltan, tmp_path))

    motor = _celdas(_arbol(html))["Motor"]

    assert _texto(motor) == texto
    assert "es-aviso" in motor.get("class", "").split()


# --- html_etapas: el estado de cada etapa en texto (guía §8) ----------------------


def test_etapas_lista_las_cinco_en_orden_con_sus_nombres():
    etapas = _etapas(html_etapas(None))

    assert [li.text for li in etapas] == list(NOMBRES_ETAPA.values())


def test_etapas_es_una_lista_con_nombre():
    lista = _arbol(html_etapas(None)).find("ol")

    assert lista is not None
    assert lista.get("aria-label") == "Etapas de la conversión"


def test_etapas_sin_empezar_dicen_pendiente_y_ninguna_es_la_actual():
    etapas = _etapas(html_etapas(None))

    assert [_estado_en_texto(li) for li in etapas] == [": pendiente"] * 5
    assert [li.get("data-e") for li in etapas] == ["pendiente"] * 5
    assert all(li.get("aria-current") is None for li in etapas)


@pytest.mark.parametrize("indice", range(5))
def test_etapas_en_curso_dice_completada_en_curso_y_pendiente(indice: int):
    etapas = _etapas(html_etapas(ETAPAS[indice]))

    textos = [_estado_en_texto(li) for li in etapas]

    assert textos == (
        [": completada"] * indice + [": en curso"] + [": pendiente"] * (4 - indice)
    )
    assert [li.get("aria-current") for li in etapas] == (
        [None] * indice + ["step"] + [None] * (4 - indice)
    )


@pytest.mark.parametrize("indice", range(5))
def test_etapas_marca_la_fallida_y_no_deja_ninguna_en_curso(indice: int):
    etapas = _etapas(html_etapas(ETAPAS[indice], fallida=ETAPAS[indice]))

    assert [_estado_en_texto(li) for li in etapas] == (
        [": completada"] * indice + [": falló"] + [": pendiente"] * (4 - indice)
    )
    assert [li.get("data-e") for li in etapas].count("error") == 1
    assert etapas[indice].get("data-e") == "error"
    assert all(li.get("aria-current") is None for li in etapas)


def test_etapas_la_fallida_manda_sobre_la_etapa_en_curso():
    # El generador llega a EventoFallo con la última etapa anunciada como "actual".
    solo_fallida = html_etapas(None, fallida="horneado")

    assert html_etapas("simplificacion", fallida="horneado") == solo_fallida
    assert html_etapas("exportacion", fallida="horneado") == solo_fallida


def test_etapas_completas_dicen_completada_las_cinco():
    etapas = _etapas(html_etapas(None, completa=True))

    assert [_estado_en_texto(li) for li in etapas] == [": completada"] * 5
    assert all(li.get("aria-current") is None for li in etapas)


def test_etapas_completa_manda_sobre_la_en_curso_y_la_fallida_sobre_completa():
    assert html_etapas("recorte", completa=True) == html_etapas(None, completa=True)
    assert html_etapas(None, fallida="recorte", completa=True) == html_etapas(
        None, fallida="recorte"
    )


def test_etapas_el_estado_no_depende_solo_del_color():
    # Cada etapa lleva el estado como texto, además del atributo que usa el CSS (§8).
    for html in (
        html_etapas(None),
        html_etapas("reconstruccion"),
        html_etapas(None, fallida="horneado"),
        html_etapas(None, completa=True),
    ):
        for li in _etapas(html):
            assert _estado_en_texto(li).startswith(": ")
            assert _estado_en_texto(li)[2:] in {"completada", "en curso", "pendiente", "falló"}


def test_etapas_cada_nodo_de_la_veta_repite_el_estado_de_su_etapa():
    for html in (html_etapas("reconstruccion"), html_etapas(None, fallida="horneado")):
        _, nodos, _ = _veta(html)

        assert [n.get("data-e") for n in nodos] == [li.get("data-e") for li in _etapas(html)]


def test_etapas_los_nombres_siguen_el_orden_de_la_veta():
    # Las etiquetas se ubican a lo ancho con --x, en el mismo orden que los nodos.
    posiciones = [
        float(re.search(r"--x:([\d.]+)", li.get("style", "")).group(1))  # type: ignore[union-attr]
        for li in _etapas(html_etapas(None))
    ]

    assert posiciones == sorted(posiciones)
    assert len(set(posiciones)) == 5
    assert 0 < posiciones[0] and posiciones[-1] < 100


def test_etapas_las_etiquetas_del_borde_no_se_salen_de_la_losa():
    # Como la maqueta: la etiqueta se acota a 70 px de cada borde (nunca recorta el texto).
    primera, *_, ultima = _etapas(html_etapas(None))

    assert "clamp(70px," in primera.get("style", "")
    assert "calc(100% - 70px))" in ultima.get("style", "")


def test_etapas_la_veta_es_decorativa_para_el_lector_de_pantalla():
    raiz = _arbol(html_etapas("recorte"))

    (veta,) = _con_clase(raiz, "veta")

    assert veta.get("aria-hidden") == "true"
    assert veta.find("svg").get("focusable") == "false"  # type: ignore[union-attr]


def test_etapas_el_oro_avanza_con_cada_etapa_y_no_retrocede():
    avance = []
    for etapa in ETAPAS:
        oro, _, _ = _veta(html_etapas(etapa))
        avance.append(1 - float(oro.get("stroke-dashoffset", "nan")))
    inicial, _, _ = _veta(html_etapas(None))
    final, _, _ = _veta(html_etapas(None, completa=True))

    assert 1 - float(inicial.get("stroke-dashoffset", "nan")) == 0
    assert avance == sorted(avance)
    assert len(set(avance)) == 5
    assert 0 < avance[0] and avance[-1] < 1
    assert float(final.get("stroke-dashoffset", "nan")) == 0


def test_etapas_el_oro_llega_hasta_el_nodo_de_la_etapa_en_curso():
    # El oro se mide sobre la curva (pathLength=1): su avance es el largo hasta el nodo.
    oro, nodos, _ = _veta(html_etapas("simplificacion"))
    puntos = _puntos_de_la_veta(oro.get("d", ""))
    largos = _longitudes(puntos)
    nodo = nodos[ETAPAS.index("simplificacion")].find("circle[@class='nodo']")
    assert nodo is not None
    x = float(nodo.get("cx", "").rstrip("%")) * 10  # el viewBox mide 1000 de ancho
    y = float(nodo.get("cy", "").rstrip("%")) * 1.2  # y 120 de alto

    cercano = min(range(len(puntos)), key=lambda i: (puntos[i][0] - x) ** 2 + (puntos[i][1] - y) ** 2)

    assert 1 - float(oro.get("stroke-dashoffset", "nan")) == pytest.approx(
        largos[cercano] / largos[-1], abs=0.01
    )


def test_etapas_el_oro_tras_una_falla_llega_al_nodo_anterior():
    # Hasta ahí se completó; el nodo que falló queda en rojo, sin oro.
    oro_falla, _, _ = _veta(html_etapas(None, fallida="horneado"))
    oro_previa, _, _ = _veta(html_etapas("simplificacion"))
    oro_inicio, _, _ = _veta(html_etapas(None, fallida="recorte"))

    assert oro_falla.get("stroke-dashoffset") == oro_previa.get("stroke-dashoffset")
    assert float(oro_inicio.get("stroke-dashoffset", "nan")) == 1


def test_etapas_los_nodos_estan_sobre_la_veta():
    oro, nodos, _ = _veta(html_etapas(None))
    puntos = _puntos_de_la_veta(oro.get("d", ""))

    assert len(nodos) == 5
    for nodo in nodos:
        circulo = nodo.find("circle[@class='nodo']")
        assert circulo is not None
        x = float(circulo.get("cx", "").rstrip("%")) * 10
        y = float(circulo.get("cy", "").rstrip("%")) * 1.2
        distancia = min(((px - x) ** 2 + (py - y) ** 2) ** 0.5 for px, py in puntos)
        assert distancia < 1.0


def test_etapas_las_ramas_de_oro_se_llenan_solo_al_terminar():
    _, _, ramas_en_curso = _veta(html_etapas("exportacion"))
    _, _, ramas_completas = _veta(html_etapas(None, completa=True))
    _, _, ramas_con_falla = _veta(html_etapas(None, fallida="exportacion"))

    assert len(ramas_completas) == 3
    assert {r.get("stroke-dashoffset") for r in ramas_en_curso} == {"1"}
    assert {r.get("stroke-dashoffset") for r in ramas_con_falla} == {"1"}
    assert {r.get("stroke-dashoffset") for r in ramas_completas} == {"0"}


def test_etapas_no_lleva_script_ni_manejadores_de_eventos():
    for elemento in _arbol(html_etapas("reconstruccion")).iter():
        assert elemento.tag not in {"script", "style", "iframe", "object"}
        assert not [a for a in elemento.attrib if a.lower().startswith("on")]


def test_etapas_es_determinista():
    assert html_etapas("horneado") == html_etapas("horneado")


# --- html_resumen: coma decimal y espacio de miles (B18) --------------------------


def test_resumen_vacio_muestra_cuatro_cifras_sin_dato():
    celdas = _celdas(_arbol(html_resumen(None)))

    assert tuple(celdas) == ("Triángulos", "Dimensiones", "Dispositivo", "Tiempo")
    for dd in celdas.values():
        assert dd.get("data-vacio") is not None  # la raya fina de la maqueta
        assert _texto(dd) == "Sin dato"
        (oculto,) = _con_clase(dd, "visually-hidden")  # solo para el lector de pantalla
        assert oculto.text == "Sin dato"


def test_resumen_formatea_como_la_maqueta():
    # 20 000 con espacio, dimensiones con coma y la unidad aparte, como en la maqueta.
    celdas = _celdas(_arbol(html_resumen(_resultado())))

    assert _texto(celdas["Triángulos"]) == "20 000"
    assert _texto(celdas["Dimensiones"]) == "0,84 × 1,00 × 0,84m"
    assert [s.text for s in celdas["Dimensiones"].iter("small")] == ["m"]
    assert _texto(celdas["Dispositivo"]) == "CPU"
    assert _texto(celdas["Tiempo"]) == "42,3 s"
    assert all(dd.get("data-vacio") is None for dd in celdas.values())


@pytest.mark.parametrize(
    ("triangulos", "texto"),
    [(1_000, "1 000"), (999, "999"), (20_000, "20 000"), (100_000, "100 000"), (1_234_567, "1 234 567")],
)
def test_resumen_separa_los_miles_con_un_espacio(triangulos: int, texto: str):
    celdas = _celdas(_arbol(html_resumen(_resultado(triangulos=triangulos))))

    assert _texto(celdas["Triángulos"]) == texto


def test_resumen_usa_espacio_ascii_para_los_miles_y_no_la_coma():
    html = html_resumen(_resultado(triangulos=100_000))

    assert "100 000" in html
    assert "100,000" not in html
    assert "\u202f" not in html and "\u00a0" not in html  # la maqueta usa el espacio común


@pytest.mark.parametrize(
    ("dimensiones", "texto"),
    [
        ((0.5, 1.0, 0.25), "0,50 × 1,00 × 0,25"),  # la caja 2×4×1 de postproceso
        ((1.0, 1.0, 1.0), "1,00 × 1,00 × 1,00"),
        ((12.345, 100.0, 0.004), "12,35 × 100,00 × 0,00"),
        ((0.01, 0.0099, 0.5), "0,01 × 0,01 × 0,50"),
    ],
)
def test_resumen_dimensiones_con_dos_decimales_y_coma(
    dimensiones: tuple[float, float, float], texto: str
):
    celdas = _celdas(_arbol(html_resumen(_resultado(dimensiones=dimensiones))))

    assert _texto(celdas["Dimensiones"]) == f"{texto}m"


@pytest.mark.parametrize(
    ("dispositivo", "texto"), [("cpu", "CPU"), ("cuda", "GPU CUDA")]
)
def test_resumen_nombra_el_dispositivo(dispositivo: str, texto: str):
    celdas = _celdas(_arbol(html_resumen(_resultado(dispositivo=dispositivo))))

    assert _texto(celdas["Dispositivo"]) == texto


@pytest.mark.parametrize(
    ("total", "texto"),
    [
        (0.04, "0,0 s"),
        (7.25, "7,2 s"),
        (42.3, "42,3 s"),
        (59.94, "59,9 s"),
        (59.96, "1 min 0 s"),  # no se muestra "60,0 s"
        (60.0, "1 min 0 s"),
        (192.4, "3 min 12 s"),
        (3_600.0, "60 min 0 s"),
    ],
)
def test_resumen_tiempo_con_coma_y_en_minutos_desde_los_sesenta_segundos(
    total: float, texto: str
):
    tiempos = dataclasses.replace(_resultado().tiempos, total=total)

    celdas = _celdas(_arbol(html_resumen(_resultado(tiempos=tiempos))))

    assert _texto(celdas["Tiempo"]) == texto


def test_resumen_sin_avisos_no_agrega_lista():
    raiz = _arbol(html_resumen(_resultado()))

    assert raiz.find(".//ul") is None


def test_resumen_conserva_los_avisos_en_orden():
    # El toast de gr.Warning desaparece; el resumen deja el aviso a la vista (design §6.7).
    avisos = (aviso_cpu(), aviso_reduccion((6000, 4000), (4096, 2731)))

    raiz = _arbol(html_resumen(_resultado(avisos=avisos)))

    (lista,) = raiz.iter("ul")
    assert lista.get("aria-label") == "Avisos de la conversión"
    assert [_texto(li) for li in lista] == [
        "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos",
        "Imagen reducida: 6000×4000 → 4096×2731",
    ]


# --- html_cinta -------------------------------------------------------------------


def test_cinta_de_aviso_es_un_estado_y_la_de_error_una_alerta():
    aviso = _arbol(html_cinta("aviso", "x"))[0]
    error = _arbol(html_cinta("error", "x"))[0]

    assert (aviso.get("class"), aviso.get("role")) == ("cinta cinta--aviso", "status")
    assert (error.get("class"), error.get("role")) == ("cinta cinta--error", "alert")


def test_cinta_de_aviso_resalta_el_encabezado_antes_de_los_dos_puntos():
    # Como la maqueta: "<strong>Sin GPU CUDA:</strong> se usa CPU; …".
    cinta = _arbol(html_cinta("aviso", "Sin GPU CUDA: se usa CPU; la conversión puede tardar"))[0]

    (fuerte,) = cinta.iter("strong")

    assert fuerte.text == "Sin GPU CUDA:"
    assert _texto(cinta) == "Sin GPU CUDA: se usa CPU; la conversión puede tardar"


def test_cinta_de_aviso_sin_dos_puntos_no_resalta_nada():
    cinta = _arbol(html_cinta("aviso", "la malla tiene 5120 triángulos; no se simplifica"))[0]

    assert list(cinta.iter("strong")) == []


def test_cinta_de_error_pone_todo_el_mensaje_en_lugar_del_titulo():
    cinta = _arbol(html_cinta("error", "no se encontró un objeto en la foto"))[0]

    (fuerte,) = cinta.iter("strong")

    assert fuerte.text == "No se encontró un objeto en la foto"


def test_cinta_de_error_no_lleva_boton_propio():
    # "Elegir otra foto" es un gr.Button (7.4): un <button> crudo en gr.HTML no hace nada.
    assert list(_arbol(html_cinta("error", "x")).iter("button")) == []


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("no existe la imagen: C:\\fotos\\a.jpg", "No existe la imagen: C:\\fotos\\a.jpg"),
        ("triangulos fuera de rango: 500", "Triangulos fuera de rango: 500"),
        ("memoria insuficiente en cpu", "Memoria insuficiente en cpu"),
        ("Sin GPU CUDA: se usa CPU", "Sin GPU CUDA: se usa CPU"),
        ("6000×4000 → 4096×2731", "6000×4000 → 4096×2731"),
        # Con una ruta con punto en el medio, la plantilla sigue siendo una frase.
        (
            "falta el archivo de modelo C:\\m\\model.ckpt; descárgalo con: uv run x.py",
            "Falta el archivo de modelo C:\\m\\model.ckpt; descárgalo con: uv run x.py",
        ),
        (
            "no se puede escribir en C:\\salida.v2: Permiso denegado",
            "No se puede escribir en C:\\salida.v2: Permiso denegado",
        ),
        (
            "no se puede escribir en /home/u/salida.v2: Permiso denegado",
            "No se puede escribir en /home/u/salida.v2: Permiso denegado",
        ),
    ],
)
def test_cinta_pone_mayuscula_inicial_al_mostrar(texto: str, esperado: str):
    # design §2.5: los mensajes nacen en minúscula; la web les pone mayúscula al mostrarlos.
    assert _texto(_arbol(html_cinta("error", texto))) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "foto.bmp: formato no admitido o archivo dañado; usa JPG, PNG o WebP",
        "mi foto.jpg: imagen demasiado grande para abrirla de forma segura",
        "a&b.png: formato no admitido o archivo dañado; usa JPG, PNG o WebP",
        "img 001.jpeg: formato no admitido o archivo dañado; usa JPG, PNG o WebP",
    ],
)
def test_cinta_no_cambia_las_mayusculas_de_un_nombre_de_archivo(texto: str):
    # Las plantillas de ErrorEntrada empiezan con el nombre de la foto, un dato del
    # usuario: "foto.bmp" no puede mostrarse como "Foto.bmp".
    assert _texto(_arbol(html_cinta("error", texto))) == texto


@pytest.mark.parametrize("tipo", ["aviso", "error"])
@pytest.mark.parametrize("texto", ["", "   ", "\n"])
def test_cinta_sin_texto_no_dibuja_nada(tipo: str, texto: str):
    assert html_cinta(tipo, texto) == ""  # type: ignore[arg-type]


def test_cinta_con_un_tipo_desconocido_falla_en_voz_alta():
    with pytest.raises(ValueError, match="tipo"):
        html_cinta("exito", "x")  # type: ignore[arg-type]


# --- Escape de HTML: nada del usuario se interpreta como marcado ------------------


def _sin_marcado_inyectado(html: str) -> None:
    """Falla si ``html`` tiene un elemento o un manejador que no escribió ``web.py``."""
    for elemento in _arbol(html).iter():
        assert elemento.tag not in {"img", "script", "style", "iframe", "a", "object"}
        assert not [a for a in elemento.attrib if a.lower().startswith("on")]


@pytest.mark.parametrize("tipo", ["aviso", "error"])
def test_cinta_escapa_el_texto_del_usuario(tipo: str):
    html = html_cinta(tipo, f"{CARGA_HOSTIL}.jpg: formato no admitido")  # type: ignore[arg-type]

    _sin_marcado_inyectado(html)
    assert "<img" not in html and "<script" not in html
    assert CARGA_HOSTIL in _texto(_arbol(html))  # se ve como texto, tal cual


def test_cinta_escapa_las_comillas_y_el_ampersand():
    html = html_cinta("error", 'a "b" & \'c\'')

    assert "&amp;" in html and "&quot;" in html
    assert _texto(_arbol(html)) == 'A "b" & \'c\''


def test_resumen_escapa_el_texto_de_los_avisos():
    resultado = _resultado(avisos=(Aviso("varios_objetos", CARGA_HOSTIL),))

    html = html_resumen(resultado)

    _sin_marcado_inyectado(html)
    assert CARGA_HOSTIL in _texto(_arbol(html))


def test_el_escape_no_depende_de_que_el_texto_sea_un_aviso_conocido():
    # El código del aviso no se usa para decidir qué se escapa: todo texto se escapa.
    for codigo in ("cpu", "reduccion", "varios_objetos", "pocos_triangulos"):
        _sin_marcado_inyectado(html_resumen(_resultado(avisos=(Aviso(codigo, CARGA_HOSTIL),))))  # type: ignore[arg-type]


# --- Losa del modelo, ficha y anuncio (tarea 7.4) ---------------------------------


def test_vacio_es_el_titulo_de_la_maqueta():
    raiz = _arbol(web.HTML_VACIO)

    (vacio,) = _con_clase(raiz, "vacio")
    (titulo,) = _con_clase(vacio, "vacio-titulo")
    assert _texto(titulo) == "Tu foto,hecha pieza."  # "hecha pieza." va en su propia línea
    assert "Blender" in _texto(vacio)


@pytest.mark.parametrize(("indice", "etapa"), list(enumerate(ETAPAS)))
def test_paso_cuenta_las_etapas_en_el_orden_de_etapas(indice: int, etapa: str):
    assert web.texto_paso(etapa) == f"Etapa {indice + 1} de 5"  # type: ignore[arg-type]


def test_en_curso_muestra_el_nombre_y_el_paso_y_lo_oculta_al_lector():
    raiz = _arbol(web.html_en_curso("horneado"))

    (bloque,) = _con_clase(raiz, "en-curso")
    assert bloque.get("aria-hidden") == "true"  # lo dicen el anuncio y la lista de etapas
    assert _texto(_con_clase(bloque, "en-curso-nombre")[0]) == "Horneado de textura"
    assert _texto(_con_clase(bloque, "en-curso-paso")[0]) == "Etapa 4 de 5"


def test_ficha_html_con_nombre_tamano_con_miles_y_formato():
    html = web.html_ficha(FichaFoto("taza.jpg", 6000, 4000, "JPG"))

    (ficha,) = _con_clase(_arbol(html), "ficha-foto")
    assert ficha.find("b").text == "taza.jpg"  # type: ignore[union-attr]
    assert [_texto(m) for m in _con_clase(ficha, "medida")] == ["6 000 × 4 000 px", "JPG"]


def test_ficha_html_sin_ficha_no_dibuja_nada():
    assert web.html_ficha(None) == ""


def test_ficha_html_escapa_el_nombre_del_archivo():
    html = web.html_ficha(FichaFoto(f"{CARGA_HOSTIL}.png", 10, 10, "PNG"))

    _sin_marcado_inyectado(html)
    assert _texto(_arbol(html)).startswith(f"{CARGA_HOSTIL}.png")


def test_anuncio_es_una_region_viva_oculta_y_escapa_el_texto():
    html = web.html_anuncio(f"Foto cargada: {CARGA_HOSTIL}.")

    _sin_marcado_inyectado(html)
    (anuncio,) = _arbol(html)
    assert anuncio.get("aria-live") == "polite"
    assert "visually-hidden" in anuncio.get("class", "").split()
    assert _texto(anuncio) == f"Foto cargada: {CARGA_HOSTIL}."


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("  sin GPU CUDA: se usa CPU ", "Sin GPU CUDA: se usa CPU"),
        ("Ya empieza con mayúscula", "Ya empieza con mayúscula"),
        ("<b>no se escapa</b>", "<b>no se escapa</b>"),
    ],
)
def test_texto_para_persona_recorta_y_pone_mayuscula_sin_escapar(texto: str, esperado: str):
    assert web.texto_para_persona(texto) == esperado


def test_texto_listo_da_los_triangulos_con_espacio_de_miles():
    assert web.texto_listo(_resultado(triangulos=19_991)) == (
        "Modelo listo: 19 991 triángulos. Los cuatro archivos se pueden descargar."
    )


# --- convertir_web (tarea 7.3, A21) -----------------------------------------------


@pytest.fixture
def foto(archivo_imagen, imagen_sintetica) -> Path:
    """``foto.jpg``: RGB de 800 × 600 con un círculo, sin alfa (usa la quita de fondo)."""
    return archivo_imagen(imagen_sintetica(), "foto.jpg")


def _convertir(ruta: object, deps: object, salida: Path, **parametros: object) -> list[EventoWeb]:
    """Todos los eventos de ``convertir_web``, con ``RAPIDO`` salvo lo que cambie ``parametros``.

    También comprueba que la conversión no deja hilos vivos: cuando el generador termina,
    el hilo de ``completar`` ya terminó (de a una conversión, design §3.3).
    """
    valores = {**RAPIDO, **parametros}
    antes = set(threading.enumerate())
    eventos = list(
        convertir_web(
            None if ruta is None else str(ruta),
            valores["triangulos"],
            valores["textura"],
            valores["dimension_max"],
            deps=deps,
            salida=salida,
        )
    )
    assert set(threading.enumerate()) <= antes
    return eventos


def _etapas_emitidas(eventos: list[EventoWeb]) -> list[str]:
    return [e.etapa for e in eventos if isinstance(e, EventoEtapa)]


def _indice(eventos: list[EventoWeb], tipo: type) -> int:
    (indice,) = [i for i, e in enumerate(eventos) if isinstance(e, tipo)]  # exactamente uno
    return indice


def _sin_cargas(falsas) -> bool:
    """No se cargó ningún modelo: ni la quita de fondo ni el reconstructor."""
    return falsas.cargas == 0 and falsas.cargas_quitador == 0 and not falsas.reconstructor.registro


def _fallo_final(eventos: list[EventoWeb], falsas) -> EventoFallo:
    """Lo común a toda conversión fallida; devuelve su ``EventoFallo``.

    Un solo evento final, al final; las etapas anunciadas, en el orden de ``ETAPAS``; el
    fallo nombra la última anunciada (``None`` si no se anunció ninguna); y ninguna
    escena queda viva.
    """
    *antes, final = eventos
    assert isinstance(final, EventoFallo)
    assert not any(isinstance(e, (EventoListo, EventoFallo)) for e in antes)
    etapas = _etapas_emitidas(eventos)
    assert etapas == list(ETAPAS[: len(etapas)])
    assert final.etapa == (etapas[-1] if etapas else None)
    assert falsas.reconstructor.vivas() == 0
    return final


# Escenario "Vista del recorte" (RF-02) y orden de los eventos


def test_vista_del_recorte_antes_de_reconstruir(foto, deps_falsas, tmp_path):
    """Escenario "Vista del recorte": el recorte aparece antes que el modelo 3D.

    Cuando llega ``EventoRecorte``, el reconstructor todavía no se cargó ni se usó: la
    imagen preparada se muestra antes de que empiece la reconstrucción.
    """
    falsas = deps_falsas()
    al_recibir_el_recorte = []
    eventos = []
    for evento in convertir_web(str(foto), **RAPIDO, deps=falsas.deps, salida=tmp_path / "out"):
        if isinstance(evento, EventoRecorte):
            al_recibir_el_recorte.append((falsas.cargas, falsas.reconstructor.metodos()))
        eventos.append(evento)

    recorte = _indice(eventos, EventoRecorte)
    assert recorte < eventos.index(EventoEtapa("reconstruccion")) < _indice(eventos, EventoListo)
    assert al_recibir_el_recorte == [(0, [])]
    imagen = eventos[recorte].imagen
    assert imagen.shape == (512, 512, 3) and imagen.dtype == np.uint8
    esperada = preparar(foto, Parametros(**RAPIDO), deps_falsas().deps).imagen
    np.testing.assert_array_equal(imagen, esperada)  # la imagen preparada, tal cual


def test_las_etapas_salen_en_el_orden_de_etapas(foto, deps_falsas, tmp_path):
    eventos = _convertir(foto, deps_falsas().deps, tmp_path / "out")

    assert _etapas_emitidas(eventos) == list(ETAPAS)
    assert isinstance(eventos[-1], EventoListo)


def test_secuencia_completa_de_una_conversion_sin_avisos(foto, deps_falsas, tmp_path):
    """Con CUDA y sin reducir ni simplificar de menos, no hay avisos: solo etapas."""
    eventos = _convertir(foto, deps_falsas(dispositivo="cuda").deps, tmp_path / "out")

    assert eventos[0] == EventoEtapa("recorte")
    assert isinstance(eventos[1], EventoRecorte)
    assert eventos[2:-1] == [EventoEtapa(etapa) for etapa in ETAPAS[1:]]
    assert isinstance(eventos[-1], EventoListo)


def test_listo_trae_el_resultado_con_los_cuatro_archivos(foto, deps_falsas, tmp_path):
    salida = tmp_path / "out"

    eventos = _convertir(foto, deps_falsas().deps, salida, dimension_max=2.5)

    resultado = eventos[-1].resultado
    assert resultado.nombre == "foto"
    assert sorted(p.name for p in salida.iterdir()) == sorted(ARCHIVOS_DE_FOTO)
    archivos = (resultado.archivos.glb, resultado.archivos.obj, resultado.archivos.mtl)
    for ruta, nombre in zip((*archivos, resultado.archivos.textura), ARCHIVOS_DE_FOTO, strict=True):
        assert ruta.is_absolute() and ruta.samefile(salida / nombre)
    assert max(resultado.dimensiones) == pytest.approx(2.5)
    assert resultado.dispositivo == "cpu"


def test_cada_evento_llega_en_el_momento_y_no_al_terminar(
    foto, deps_falsas, reconstructor_falso, tmp_path
):
    """``completar`` corre en otro hilo (A21): la etapa ``reconstruccion`` y el aviso de CPU
    llegan mientras el motor todavía está en ``codificar``, no al final de la conversión."""
    seguir = threading.Event()
    esperas = []

    class EnPausa(reconstructor_falso):
        def codificar(self, imagen):
            esperas.append(seguir.wait(timeout=10))
            return super().codificar(imagen)

    falsas = deps_falsas(EnPausa())
    vistos = []
    for evento in convertir_web(str(foto), **RAPIDO, deps=falsas.deps, salida=tmp_path / "out"):
        vistos.append(evento)
        if evento == EventoAviso(aviso_cpu()):
            assert EventoEtapa("reconstruccion") in vistos
            assert falsas.reconstructor.metodos() == []  # codificar sigue en pausa
            seguir.set()

    assert esperas == [True]  # la pausa terminó por el evento, no por el tiempo
    assert isinstance(vistos[-1], EventoListo)


# Avisos (RF-10)


def test_los_avisos_llegan_en_su_etapa_y_son_los_del_resultado(foto, deps_falsas, tmp_path):
    # 20 000 contra la icoesfera de 1 280 caras: el aviso de pocos triángulos.
    eventos = _convertir(foto, deps_falsas().deps, tmp_path / "out", triangulos=20_000)

    avisos = [e.aviso for e in eventos if isinstance(e, EventoAviso)]
    assert avisos == list(eventos[-1].resultado.avisos)
    assert [a.codigo for a in avisos] == ["cpu", "pocos_triangulos"]
    cpu = eventos.index(EventoAviso(aviso_cpu()))
    assert eventos[cpu - 1] == EventoEtapa("reconstruccion")  # al empezar la reconstrucción
    (pocos,) = [i for i, e in enumerate(eventos) if e == EventoAviso(avisos[1])]
    simplificacion = eventos.index(EventoEtapa("simplificacion"))
    assert simplificacion < pocos < eventos.index(EventoEtapa("horneado"))


def test_un_aviso_de_preparar_llega_antes_que_el_recorte(
    archivo_imagen, imagen_sintetica, deps_falsas, tmp_path
):
    grande = archivo_imagen(imagen_sintetica(4200, 600), "grande.png")

    eventos = _convertir(grande, deps_falsas(dispositivo="cuda").deps, tmp_path / "out")

    assert eventos[0] == EventoEtapa("recorte")
    assert isinstance(eventos[1], EventoAviso) and eventos[1].aviso.codigo == "reduccion"
    assert "4200×600 → 4096×" in eventos[1].aviso.texto
    assert isinstance(eventos[2], EventoRecorte)
    assert eventos[-1].resultado.avisos == (eventos[1].aviso,)


# Sin foto y parámetros (B17; hallazgos de la 6.1)


@pytest.mark.parametrize("ruta", [None, ""])
def test_sin_foto_pide_elegir_una(ruta, deps_falsas, tmp_path):
    falsas = deps_falsas()

    salida = tmp_path / "out"

    eventos = list(convertir_web(ruta, 20_000, 1024, 1.0, deps=falsas.deps, salida=salida))

    assert eventos == [EventoFallo("Primero elige una foto", None)]
    assert _sin_cargas(falsas)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("triangulos", 500),
        ("triangulos", 1500.5),  # con decimales: no se redondea a escondidas (guía §8)
        ("triangulos", True),
        ("textura", 1000),
        ("dimension_max", 0.0),
        ("dimension_max", float("nan")),
    ],
)
def test_un_parametro_fuera_de_rango_falla_sin_anunciar_etapas(
    campo, valor, foto, deps_falsas, tmp_path
):
    falsas = deps_falsas()

    eventos = _convertir(foto, falsas.deps, tmp_path / "out", **{campo: valor})

    assert eventos == [EventoFallo(str(ErrorParametro.fuera_de_rango(campo, valor)), None)]
    assert _sin_cargas(falsas)
    assert not (tmp_path / "out").exists()


def test_los_enteros_que_llegan_como_float_se_convierten(foto, deps_falsas, monkeypatch, tmp_path):
    """Un ``gr.Slider`` sin ``precision=0`` entrega ``1000.0`` (hallazgo de la 6.1), y los
    enteros de ``Parametros`` no aceptan ``float``: la web los convierte si no tienen
    decimales. ``dimension_max`` queda en ``float``, como en la CLI."""
    recibidos = []

    def espia(origen, p, deps, obs):
        recibidos.append((origen, p))
        return preparar(origen, p, deps, obs)

    monkeypatch.setattr(web, "preparar", espia)

    eventos = _convertir(
        foto,
        deps_falsas().deps,
        tmp_path / "out",
        triangulos=1000.0,
        textura=512.0,
        dimension_max=2,
    )

    assert isinstance(eventos[-1], EventoListo)
    [(origen, p)] = recibidos
    assert origen == foto
    assert p == Parametros(triangulos=1000, textura=512, dimension_max=2.0)
    assert [type(getattr(p, c.name)) for c in dataclasses.fields(p)] == [int, int, float, int]


def test_activa_el_modo_sin_red_antes_de_preparar(foto, deps_falsas, monkeypatch, tmp_path):
    """``activar_offline`` va antes de las fábricas de ``deps`` (hallazgo de la 6.1)."""
    vistos = []

    def espia(origen, p, deps, obs):
        vistos.append(os.environ.get("HF_HUB_OFFLINE"))
        return preparar(origen, p, deps, obs)

    monkeypatch.setattr(web, "preparar", espia)

    _convertir(foto, deps_falsas().deps, tmp_path / "out")

    assert vistos == ["1"]


# Errores: siempre un EventoFallo con mensaje y etapa, nunca una excepción


def test_imagen_inexistente(deps_falsas, tmp_path):
    ruta = tmp_path / "no_existe.jpg"
    falsas = deps_falsas()

    final = _fallo_final(_convertir(ruta, falsas.deps, tmp_path / "out"), falsas)

    assert final == EventoFallo(str(ErrorEntrada.no_existe(ruta)), "recorte")
    assert _sin_cargas(falsas)
    assert not (tmp_path / "out").exists()


def test_sin_objeto_en_la_foto(foto, deps_falsas, quitador_fondo_falso, tmp_path):
    falsas = deps_falsas(quitador=quitador_fondo_falso(vacia=True))

    eventos = _convertir(foto, falsas.deps, tmp_path / "out")

    assert _fallo_final(eventos, falsas) == EventoFallo(str(ErrorSinObjeto()), "recorte")
    assert not any(isinstance(e, EventoRecorte) for e in eventos)
    assert falsas.cargas == 0  # el reconstructor no se cargó
    assert not (tmp_path / "out").exists()


def test_pesos_faltantes(foto, deps_falsas, tmp_path):
    falsas = deps_falsas(faltantes=("triposr/model.ckpt",))

    final = _fallo_final(_convertir(foto, falsas.deps, tmp_path / "out"), falsas)

    ruta = falsas.estado.dir_modelos / "triposr" / "model.ckpt"
    assert final == EventoFallo(str(ErrorModelo.faltante(ruta)), "recorte")
    assert _sin_cargas(falsas)


def test_malla_vacia(foto, deps_falsas, reconstructor_falso, tmp_path):
    vacia = Malla(np.zeros((0, 3)), np.zeros((0, 3), np.int64))
    falsas = deps_falsas(reconstructor_falso(vacia))

    eventos = _convertir(foto, falsas.deps, tmp_path / "out")

    final = _fallo_final(eventos, falsas)
    assert final == EventoFallo(str(ErrorGeometriaVacia()), "reconstruccion")
    assert _indice(eventos, EventoRecorte) < len(eventos) - 1  # el recorte ya se había mostrado
    assert not (tmp_path / "out").exists()


def test_memoria_insuficiente(foto, deps_falsas, reconstructor_falso, tmp_path):
    falsas = deps_falsas(reconstructor_falso(error=MemoryError(), falla_en="extraer_malla"))

    final = _fallo_final(_convertir(foto, falsas.deps, tmp_path / "out"), falsas)

    assert final == EventoFallo(str(ErrorMemoria.en("cpu")), "reconstruccion")
    assert not (tmp_path / "out").exists()


def test_salida_no_escribible(foto, deps_falsas, tmp_path):
    ocupado = tmp_path / "ocupado"
    ocupado.write_bytes(b"un archivo, no una carpeta")
    falsas = deps_falsas()

    final = _fallo_final(_convertir(foto, falsas.deps, ocupado / "out"), falsas)

    assert final.etapa == "exportacion"
    assert final.mensaje.startswith(f"no se puede escribir en {ocupado / 'out'}: ")
    assert ocupado.read_bytes() == b"un archivo, no una carpeta"


@pytest.mark.parametrize("donde", ["preparar", "completar"])
def test_un_error_imprevisto_es_error_interno_con_la_traza_solo_en_la_consola(
    donde, foto, deps_falsas, reconstructor_falso, caplog, tmp_path
):
    falla = RuntimeError("falla del motor")
    if donde == "preparar":

        def quitador_roto(rgb):
            raise falla

        falsas = deps_falsas(quitador=quitador_roto)
    else:
        falsas = deps_falsas(reconstructor_falso(error=falla))

    final = _fallo_final(_convertir(foto, falsas.deps, tmp_path / "out"), falsas)

    etapa = "recorte" if donde == "preparar" else "reconstruccion"
    assert final == EventoFallo("error interno (RuntimeError)", etapa)  # sin el texto interno
    [registro] = [r for r in caplog.records if r.exc_info]
    assert registro.exc_info[1] is falla  # la traza, en el registro de la consola
    assert not (tmp_path / "out").exists()


def test_cerrar_el_generador_espera_a_que_termine_la_conversion(
    foto, deps_falsas, reconstructor_falso, tmp_path
):
    """Si Gradio abandona el generador a mitad de camino, el generador no termina hasta que
    termina el hilo de ``completar``: la conversión siguiente no se cruza con esta
    (de a una, design §3.3). La conversión abandonada llega al final y publica."""
    antes = set(threading.enumerate())
    falsas = deps_falsas(reconstructor_falso(demora=0.2))
    eventos = convertir_web(str(foto), **RAPIDO, deps=falsas.deps, salida=tmp_path / "out")
    for evento in eventos:
        if evento == EventoEtapa("reconstruccion"):
            break

    eventos.close()

    assert set(threading.enumerate()) <= antes
    assert falsas.reconstructor.metodos()[-1] == "liberar"
    assert falsas.reconstructor.vivas() == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(ARCHIVOS_DE_FOTO)


# ObservadorCola


def test_observador_cola_pone_cada_etapa_y_cada_aviso_en_orden():
    obs = ObservadorCola()

    obs.etapa("recorte")
    obs.aviso(aviso_cpu())
    obs.etapa("reconstruccion")

    assert list(obs.pendientes()) == [
        EventoEtapa("recorte"),
        EventoAviso(aviso_cpu()),
        EventoEtapa("reconstruccion"),
    ]
    assert list(obs.pendientes()) == []  # ya se sacaron
    assert obs.etapa_actual == "reconstruccion"


def test_observador_cola_no_repite_la_etapa_en_curso():
    """``convertir_web`` anuncia ``recorte`` antes de llamar a ``preparar``, que también la
    anuncia: la etapa sale una sola vez."""
    obs = ObservadorCola()

    obs.etapa("recorte")
    obs.etapa("recorte")

    assert list(obs.pendientes()) == [EventoEtapa("recorte")]


def test_observador_cola_empieza_sin_etapa():
    obs = ObservadorCola()
    assert obs.etapa_actual is None
    assert list(obs.pendientes()) == []


# --- Importaciones ----------------------------------------------------------------


def test_importar_web_no_carga_gradio_ni_otras_dependencias_pesadas():
    # En un proceso aparte, como tests/test_humo.py (RNF-05): la parte pura se prueba
    # sin navegador y sin Gradio.
    codigo = (
        "import sys, conversor3d.web; "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == ""
