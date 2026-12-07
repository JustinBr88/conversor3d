"""Regiones HTML de la web: la parte pura de ``web.py`` (tarea 7.2, spec interfaz-web).

Cubre RF-08 y RF-10, la guía §7 (estados) y §8 (accesibilidad) y B18 (números). Todo
se prueba sin Gradio y sin navegador: cada región es un fragmento de HTML que se
parsea como XML (el HTML que escribe ``web.py`` es XML bien formado), así las
pruebas miran elementos y atributos y no cadenas sueltas. Las convenciones de números
y de marcado salen de la maqueta (``docs/diseno/interfaz/index.html``).
"""

import dataclasses
import re
import subprocess
import sys
import typing
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conversor3d.errores import aviso_cpu, aviso_reduccion
from conversor3d.tipos import (
    ETAPAS,
    ArchivoModelo,
    Archivos,
    Aviso,
    EstadoModelos,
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
    ficha_foto,
    html_cinta,
    html_entorno,
    html_etapas,
    html_resumen,
)

PESADAS = ("torch", "gradio", "mcp", "rembg", "transformers")
ORIENTACION = 0x0112  # etiqueta EXIF Orientation
CARGA_HOSTIL = '<img src=x onerror=alert(1)><script>alert("x")</script>&"\''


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
