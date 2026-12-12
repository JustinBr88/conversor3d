"""La app web (tarea 7.4, ``app.py``; spec interfaz-web, design §3.5 y §6.7).

Sin navegador y sin ``launch``: ``construir_interfaz`` arma la página con los dobles de
``conftest.py`` (``deps_falsas``), sin pesos ni red (RNF-05), y las funciones que deciden
qué cambia en la página (``traducir``, ``al_cargar``…) devuelven diccionarios con el
nombre de cada región, que se miran directo. Lo que solo se ve en el navegador (V1–V10
de ``docs/compatibilidad.md``) es de la tarea 7.5.

Importar ``app`` importa gradio (17 a 31 s la primera vez) y llama a
``activar_offline``, que escribe ``os.environ``: la fixture ``app`` lo importa una vez
por módulo y deja el entorno como estaba. El orden "``activar_offline`` antes de
gradio" se prueba en un proceso aparte, donde gradio todavía no está importado.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import pytest

from conversor3d import web
from conversor3d.errores import aviso_cpu, aviso_reduccion
from conversor3d.modelos import VARIABLE_REMBG, VARIABLES_OFFLINE
from conversor3d.tipos import Archivos, Resultado, Tiempos
from conversor3d.web import EventoAviso, EventoEtapa, EventoFallo, EventoListo, EventoRecorte

RAIZ: Final = Path(__file__).resolve().parents[1]
_VARIABLES: Final = (*VARIABLES_OFFLINE, VARIABLE_REMBG)

RAPIDO: Final = {"triangulos": 1000, "textura": 512, "dimension_max": 1.0}
"""Con la icoesfera de 1 280 caras del doble: decima a ≈ 1 000 y hornea a 512 px."""

AZULEJOS: Final = ("glb", "obj", "mtl", "png")


@pytest.fixture(scope="module")
def app() -> Iterator[ModuleType]:
    """El módulo ``app``, importado una vez; al terminar el módulo, ``os.environ`` como antes."""
    antes = {nombre: os.environ.get(nombre) for nombre in _VARIABLES}
    try:
        yield import_module("app")
    finally:
        for nombre, valor in antes.items():
            if valor is None:
                os.environ.pop(nombre, None)
            else:
                os.environ[nombre] = valor


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch: pytest.MonkeyPatch) -> None:
    """``convertir_web`` llama a ``activar_offline``: como en ``test_web.py``, cada variable
    queda anotada en ``monkeypatch`` (``setenv`` y después ``delenv``) y se restituye."""
    for nombre in _VARIABLES:
        monkeypatch.setenv(nombre, "temporal")
        monkeypatch.delenv(nombre)


@pytest.fixture
def foto(archivo_imagen, imagen_sintetica) -> Path:
    """``foto.jpg``: RGB de 800 × 600 con un círculo, sin alfa (usa la quita de fondo)."""
    return archivo_imagen(imagen_sintetica(), "foto.jpg")


# --- Ayudas -----------------------------------------------------------------------


def _por_id(demo: Any, elem_id: str) -> Any:
    (bloque,) = [b for b in demo.blocks.values() if getattr(b, "elem_id", None) == elem_id]
    return bloque


def _funcion(demo: Any, nombre: str) -> Any:
    (funcion,) = [f for f in demo.fns.values() if f.name == nombre]
    return funcion


def _resultado(dimension_mayor: float = 1.0) -> Resultado:
    return Resultado(
        nombre="taza",
        archivos=Archivos(
            glb=Path("/salida/taza.glb"),
            obj=Path("/salida/taza.obj"),
            mtl=Path("/salida/taza.mtl"),
            textura=Path("/salida/taza_textura.png"),
        ),
        triangulos=19_991,
        dimensiones=(0.94, dimension_mayor, 0.88),
        dispositivo="cpu",
        tiempos=Tiempos(
            recorte=1.0,
            carga_modelo=5.0,
            reconstruccion=60.0,
            simplificacion=2.0,
            horneado=8.0,
            exportacion=2.0,
            total=78.0,
        ),
        avisos=(aviso_cpu(),),
    )


def _actualizacion(**valores: object) -> dict[str, object]:
    """Lo que devuelve ``gr.update(**valores)`` en Gradio 6.17.3."""
    return {"__type__": "update", **valores}


# --- Arranque (design §6.7) -------------------------------------------------------


def test_activa_el_modo_sin_red_antes_de_importar_gradio():
    """Paso 1 de design §6.7: huggingface_hub lee ``HF_HUB_OFFLINE`` al importarse (§6.8).

    En un proceso aparte, un buscador de módulos mira el entorno en el momento en que
    ``app`` pide gradio, y corta ahí: no hace falta importarlo de verdad.
    """
    codigo = (
        "import os, sys\n"
        "class Vigia:\n"
        "    def find_spec(self, nombre, ruta=None, objetivo=None):\n"
        "        if nombre == 'gradio':\n"
        "            print(os.environ.get('HF_HUB_OFFLINE'), 'huggingface_hub' in sys.modules)\n"
        "            sys.stdout.flush()\n"
        "            os._exit(0)\n"
        "sys.meta_path.insert(0, Vigia())\n"
        "import app\n"
        "print('gradio no se importó')\n"
    )
    entorno = {k: v for k, v in os.environ.items() if k not in VARIABLES_OFFLINE}

    salida = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )

    assert salida.stdout.split() == ["1", "False"]


def test_estilo_con_los_tokens_y_el_css_del_repo(app):
    estilo = app.cargar_estilo()

    tokens = app.RUTA_TOKENS.read_text(encoding="utf-8")
    assert estilo.css.startswith(tokens)
    assert app.RUTA_CSS.read_text(encoding="utf-8") in estilo.css
    assert estilo.tema.to_dict() != app.gr.themes.Base().to_dict()


@pytest.mark.parametrize(
    ("tokens", "en_la_consola"),
    [
        (None, "no se pudo leer"),
        (":root { --a: var(--no-existe); }", "tiene un defecto"),
    ],
)
def test_sin_tokens_validos_arranca_con_el_tema_por_defecto_y_lo_dice(
    app, tmp_path, caplog, tokens: str | None, en_la_consola: str
):
    """Design §6.7: sin ``tokens.css``, o con un defecto, ``gr.themes.Base()`` y un aviso."""
    ruta_tokens = tmp_path / "tokens.css"
    if tokens is not None:
        ruta_tokens.write_text(tokens, encoding="utf-8")
    ruta_css = tmp_path / "app.css"
    ruta_css.write_text(".propio { color: var(--a); }", encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="conversor3d.app"):
        estilo = app.cargar_estilo(ruta_tokens, ruta_css)

    assert estilo.tema.to_dict() == app.gr.themes.Base().to_dict()
    assert ".propio { color: var(--a); }" in estilo.css
    assert en_la_consola in caplog.text and str(ruta_tokens) in caplog.text


def test_sin_app_css_la_pagina_sale_sin_su_css_y_lo_dice(app, tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="conversor3d.app"):
        estilo = app.cargar_estilo(app.RUTA_TOKENS, tmp_path / "no-esta.css")

    assert estilo.css.strip() == app.RUTA_TOKENS.read_text(encoding="utf-8").strip()
    assert "no-esta.css" in caplog.text


def test_main_escucha_solo_en_esta_maquina_sin_enlace_publico(app, monkeypatch, tmp_path):
    llamadas: dict[str, Any] = {}

    class DemoFalsa:
        def launch(self, **opciones: Any) -> None:
            llamadas.update(opciones)

    def construir(deps: object, salida: Path) -> DemoFalsa:
        llamadas.update(deps=deps, salida=salida)
        return DemoFalsa()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(app, "dependencias_reales", lambda: "deps reales")
    monkeypatch.setattr(app, "construir_interfaz", construir)
    monkeypatch.setattr(app.logging, "basicConfig", lambda **opciones: None)

    app.main()

    assert llamadas["deps"] == "deps reales"
    assert llamadas["salida"] == (tmp_path / "salida").resolve()  # como la CLI
    assert llamadas["server_name"] == "127.0.0.1"
    assert llamadas["share"] is False
    assert llamadas["allowed_paths"] == [str(llamadas["salida"])]
    assert llamadas["theme"] is not None and llamadas["css"]  # V8: van en launch
    assert llamadas["footer_links"] == []


# --- La página (escenario "Valores por defecto") ----------------------------------


@pytest.fixture
def demo(app, deps_falsas, tmp_path) -> Any:
    return app.construir_interfaz(deps_falsas().deps, tmp_path / "salida")


def test_valores_por_defecto(demo):
    """Escenario "Valores por defecto": 20 000 triángulos, 1024 px y 1,0 m."""
    triangulos = _por_id(demo, "triangulos")
    textura = _por_id(demo, "textura")
    dimension = _por_id(demo, "dimension")

    assert (triangulos.value, textura.value, dimension.value) == (20_000, 1024, 1.0)
    assert (triangulos.minimum, triangulos.maximum) == (1_000, 100_000)
    assert [valor for _, valor in textura.choices] == [512, 1024, 2048]
    # V5: sin límites en el componente; Gradio los rechazaría con un aviso en inglés
    assert (dimension.minimum, dimension.maximum) == (None, None)


def test_no_expone_la_resolucion_de_marching_cubes_ni_foreground_ratio(app, demo):
    gr = app.gr
    tipos = (gr.Slider, gr.Radio, gr.Number, gr.Textbox, gr.Dropdown, gr.Checkbox)

    ajustes = [b for b in demo.blocks.values() if isinstance(b, tipos)]

    assert sorted(b.elem_id for b in ajustes) == ["dimension", "textura", "triangulos"]


def test_la_foto_entra_por_un_gr_file_de_imagenes(app, demo):
    """A13 (decisión 0.3): ``gr.File`` conserva el nombre, los bytes y el alfa."""
    cuenco = _por_id(demo, "cuenco")

    assert isinstance(cuenco, app.gr.File)
    assert cuenco.file_types == ["image"] and cuenco.file_count == "single"


def test_convertir_recibe_la_foto_y_los_tres_ajustes(demo):
    convertir = _funcion(demo, "convertir")

    assert [c.elem_id for c in convertir.inputs] == ["cuenco", "triangulos", "textura", "dimension"]


def test_las_conversiones_van_de_a_una(demo):
    """Design §6.7, paso 4: la cola procesa de a una y los clics de más no se encolan."""
    convertir = _funcion(demo, "convertir")

    assert demo._queue.default_concurrency_limit == 1
    assert convertir.concurrency_limit == 1
    assert convertir.trigger_mode == "once"


def test_la_pagina_lleva_cada_cambio_a_su_componente(app, foto, deps_falsas, tmp_path):
    """El generador de Convertir, tal como lo llama Gradio: diccionarios por componente."""
    demo = app.construir_interfaz(deps_falsas().deps, tmp_path / "salida")
    convertir = _funcion(demo, "convertir")
    salidas = set(convertir.outputs)

    pasos = list(convertir.fn(str(foto), *RAPIDO.values()))

    assert pasos and all(set(paso) <= salidas for paso in pasos)
    final = {componente.elem_id: valor for componente, valor in pasos[-1].items()}
    assert final["visor"]["visible"] is True
    assert final["archivo-glb"]["value"].endswith("foto.glb")


# --- Pesos faltantes al arrancar --------------------------------------------------


def test_pesos_faltantes_al_arrancar(app, deps_falsas):
    """Escenario "Pesos faltantes al arrancar": la página carga y dice qué falta y dónde."""
    falsas = deps_falsas(faltantes=("triposr/model.ckpt",))

    regiones = app.al_cargar(falsas.deps)

    (faltante,) = falsas.estado.faltantes
    assert 'role="alert"' in regiones["titular"]
    assert str(faltante.ruta) in regiones["titular"]
    assert "Traceback" not in regiones["titular"]
    assert "CPU" in regiones["entorno"]
    assert falsas.cargas == 0 and falsas.cargas_quitador == 0  # no carga ningún modelo


def test_con_los_pesos_la_pagina_abre_sin_error(app, deps_falsas):
    regiones = app.al_cargar(deps_falsas().deps)

    assert set(regiones) == {"entorno"}


# --- Traducción de cada evento ----------------------------------------------------


def test_la_primera_etapa_borra_la_conversion_anterior_y_bloquea_el_cuenco(app):
    conversion = app.Conversion(con_foto=True)

    primera = app.traducir(EventoEtapa("recorte"), conversion).regiones
    segunda = app.traducir(EventoEtapa("reconstruccion"), conversion).regiones

    assert primera["medallon"] is None
    assert primera["visor"] == _actualizacion(value=None, visible=False)
    assert primera["controles"] == _actualizacion(visible=False)
    assert primera["cuenco"] == _actualizacion(interactive=False)
    assert all(primera[clave]["interactive"] is False for clave in AZULEJOS)
    assert not {"medallon", "visor", "cuenco"} & set(segunda)  # solo la primera borra


def test_cada_etapa_la_dice_en_grande_bajo_convertir_y_al_lector(app):
    conversion = app.Conversion(con_foto=True)
    app.traducir(EventoEtapa("recorte"), conversion)

    regiones = app.traducir(EventoEtapa("reconstruccion"), conversion).regiones

    assert regiones["fase"] == "convirtiendo"
    assert regiones["convertir"]["value"] == "Convirtiendo"
    assert ">2 de 5<" in regiones["nota"]
    assert regiones["titular"] == web.html_en_curso("reconstruccion")
    assert regiones["etapas"] == web.html_etapas("reconstruccion")
    assert regiones["anuncio"] == web.html_anuncio("Etapa 2 de 5: Reconstrucción.")


def test_pc_sin_gpu_el_aviso_de_cpu_va_a_la_cinta(app):
    """Escenario "PC sin GPU" (RF-10): el aviso queda a la vista, en la losa del modelo."""
    cambios = app.traducir(EventoAviso(aviso_cpu()), app.Conversion(con_foto=True))

    assert cambios.advertencia is None
    assert cambios.regiones == {"aviso": web.html_cinta("aviso", aviso_cpu().texto)}


def test_imagen_muy_grande_el_aviso_sale_en_un_aviso_emergente(app):
    """Escenario "Imagen muy grande": "6000×4000 → 4096×2731" en un ``gr.Warning``."""
    aviso = aviso_reduccion((6000, 4000), (4096, 2731))

    cambios = app.traducir(EventoAviso(aviso), app.Conversion(con_foto=True))

    assert cambios.regiones == {}
    assert cambios.advertencia == web.texto_para_persona(aviso.texto)
    assert "6000×4000 → 4096×2731" in cambios.advertencia


def test_el_aviso_emergente_lleva_titulo_en_espanol_y_el_texto_escapado(app, monkeypatch, demo):
    """``gr.Warning`` muestra su mensaje como HTML y su título por defecto es "Warning"."""
    llamadas: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(app.gr, "Warning", lambda mensaje, **o: llamadas.append((mensaje, o)))

    app.advertir('a <img src=x onerror=alert(1)> & "b"')

    escapado = "a &lt;img src=x onerror=alert(1)&gt; &amp; &quot;b&quot;"
    assert llamadas == [(escapado, {"title": "Aviso"})]
    assert demo.conversiones._advertir is app.advertir  # el que usa la página


def test_el_recorte_va_al_medallon(app):
    imagen = np.full((512, 512, 3), 128, np.uint8)

    regiones = app.traducir(EventoRecorte(imagen), app.Conversion(con_foto=True)).regiones

    assert set(regiones) == {"medallon"} and regiones["medallon"] is imagen


def test_resultado_muestra_el_modelo_el_resumen_y_los_cuatro_archivos(app):
    """Escenario "Resultado": el ``.glb`` en el visor y los cuatro archivos para descargar."""
    r = _resultado(dimension_mayor=2.0)

    regiones = app.traducir(EventoListo(r), app.Conversion(con_foto=True)).regiones

    camara = (90.0, 75.0, 4.4)  # de frente, un poco desde arriba, a 2,2 dimensiones
    assert regiones["fase"] == "listo"
    assert regiones["visor"] == _actualizacion(
        value=str(r.archivos.glb), visible=True, camera_position=camara
    )
    assert regiones["camara"] == {"inicial": camara, "actual": camara}
    assert regiones["controles"] == _actualizacion(visible=True)
    rutas = (r.archivos.glb, r.archivos.obj, r.archivos.mtl, r.archivos.textura)
    assert [regiones[clave]["value"] for clave in AZULEJOS] == [str(ruta) for ruta in rutas]
    assert all(regiones[clave]["interactive"] is True for clave in AZULEJOS)
    assert [regiones[clave]["variant"] for clave in AZULEJOS] == ["primary", *["secondary"] * 3]
    assert regiones["resumen"] == web.html_resumen(r)
    assert regiones["etapas"] == web.html_etapas(None, completa=True)
    assert regiones["convertir"] == _actualizacion(
        value="Convertir de nuevo", variant="secondary", elem_classes=[]
    )  # V3: el único esmalte cobalto pasa al .glb
    assert regiones["cuenco"] == _actualizacion(interactive=True)
    assert regiones["titular"] == "" and regiones["aviso"] == ""
    assert regiones["anuncio"] == web.html_anuncio(web.texto_listo(r))


@pytest.mark.parametrize(
    ("etapa", "con_foto", "otra_foto"),
    [
        ("recorte", True, True),  # sin objeto: culpa de la foto
        (None, False, True),  # sin foto
        (None, True, False),  # parámetro fuera de rango: la foto está bien
    ],
)
def test_un_fallo_ocupa_el_titulo_y_ofrece_otra_foto_si_es_culpa_de_la_foto(
    app, etapa: str | None, con_foto: bool, otra_foto: bool
):
    conversion = app.Conversion(con_foto=con_foto)
    if etapa is not None:
        app.traducir(EventoEtapa(etapa), conversion)  # type: ignore[arg-type]
    mensaje = "no se encontró un objeto en la foto"

    regiones = app.traducir(EventoFallo(mensaje, etapa), conversion).regiones  # type: ignore[arg-type]

    assert regiones["fase"] == "error"
    assert regiones["titular"] == web.html_cinta("error", mensaje)
    assert regiones["otra_foto"] == _actualizacion(visible=otra_foto)
    assert regiones["etapas"] == web.html_etapas(None, fallida=etapa)  # type: ignore[arg-type]
    assert regiones["cuenco"] == _actualizacion(interactive=True)
    assert regiones["anuncio"] == web.html_anuncio("No se encontró un objeto en la foto")
    assert ("medallon" in regiones) is (etapa is None)  # sin etapas, borra la anterior


def test_un_fallo_sin_foto_deja_convertir_en_bizcocho(app):
    conversion = app.Conversion(con_foto=False)

    regiones = app.traducir(EventoFallo(web.MENSAJE_SIN_FOTO), conversion).regiones

    assert regiones["convertir"]["elem_classes"] == ["bizcocho"]
    assert web.MENSAJE_SIN_FOTO in regiones["nota"]


# --- Conversiones: de a una y sin congelar al cancelar ----------------------------


def test_vista_del_recorte_antes_que_el_modelo(app, foto, deps_falsas, tmp_path):
    """Escenario "Vista del recorte" en la página: el medallón antes que el visor."""
    avisos: list[str] = []
    conversiones = app.Conversiones(deps_falsas().deps, tmp_path / "salida", avisos.append)

    pasos = list(conversiones.convertir(str(foto), **RAPIDO))

    medallon = next(i for i, p in enumerate(pasos) if isinstance(p.get("medallon"), np.ndarray))
    visor = next(i for i, p in enumerate(pasos) if p.get("visor", {}).get("visible"))
    assert medallon < visor == len(pasos) - 1
    assert pasos[-1]["fase"] == "listo"
    assert any(web.html_cinta("aviso", aviso_cpu().texto) == p.get("aviso") for p in pasos)
    assert avisos == []  # el de CPU va a la cinta, no a un aviso emergente
    assert conversiones.esperar(0)


def test_los_avisos_que_no_son_de_cpu_van_a_advertir(app, foto, deps_falsas, tmp_path):
    avisos: list[str] = []
    conversiones = app.Conversiones(deps_falsas().deps, tmp_path / "salida", avisos.append)

    # 20 000 contra la icoesfera de 1 280 caras del doble: el aviso de pocos triángulos.
    list(conversiones.convertir(str(foto), 20_000, 512, 1.0))

    (aviso,) = avisos
    assert aviso.startswith("La malla tiene ") and "menos que el objetivo (20000)" in aviso


def test_cancelar_no_congela_y_la_siguiente_conversion_espera_a_la_abandonada(
    app, foto, deps_falsas, reconstructor_falso, tmp_path
):
    """Cerrar o recargar la pestaña: Gradio cierra el generador desde su bucle de eventos.

    ``close()`` vuelve enseguida aunque el motor siga en ``codificar``; la conversión
    abandonada termina en su hilo, y la siguiente espera a que termine (design §3.3).
    """
    seguir = threading.Event()

    class EnPausa(reconstructor_falso):
        def codificar(self, imagen):
            seguir.wait(timeout=30)
            return super().codificar(imagen)

    falsas = deps_falsas(EnPausa())
    conversiones = app.Conversiones(falsas.deps, tmp_path / "salida", lambda texto: None)
    primera = conversiones.convertir(str(foto), **RAPIDO)
    for regiones in primera:
        if regiones.get("aviso"):  # el aviso de CPU: el motor ya está en codificar, en pausa
            break

    inicio = time.perf_counter()
    primera.close()
    cierre = time.perf_counter() - inicio

    segunda = conversiones.convertir(str(foto), **RAPIDO)
    espera = next(segunda)
    seguir.set()
    pasos = list(segunda)

    assert cierre < 1.0
    assert set(espera) == {"nota", "anuncio"}
    assert "Esperando a que termine la conversión anterior" in espera["nota"]
    assert pasos[-1]["fase"] == "listo"
    assert conversiones.esperar(10)
    assert falsas.reconstructor.metodos().count("codificar") == 2  # la abandonada terminó
    assert falsas.reconstructor.vivas() == 0


def test_un_fallo_libera_la_cola(app, deps_falsas, tmp_path):
    conversiones = app.Conversiones(deps_falsas().deps, tmp_path / "salida", lambda texto: None)

    for _ in range(2):  # la segunda no queda esperando a la primera
        pasos = list(conversiones.convertir(None, **RAPIDO))
        assert [p["fase"] for p in pasos] == ["error"]


# --- Eventos de la página ---------------------------------------------------------


def test_al_subir_una_foto_muestra_la_copia_su_ficha_y_esmalta_convertir(app, foto):
    regiones = app.al_subir(str(foto))

    assert regiones["fase"] == "foto"
    assert regiones["copia"] == _actualizacion(value=str(foto), visible=True)
    assert regiones["ficha"] == web.html_ficha(web.ficha_foto(str(foto)))
    assert regiones["convertir"] == _actualizacion(
        value="Convertir", variant="primary", elem_classes=[]
    )
    assert "Puede tardar varios minutos" in regiones["nota"]
    assert regiones["anuncio"] == web.html_anuncio("Foto cargada: foto.jpg.")


def test_al_subir_un_archivo_que_no_es_imagen_no_hay_copia_ni_ficha(app, tmp_path):
    ruta = tmp_path / "rota.jpg"
    ruta.write_bytes(b"no es una imagen")

    regiones = app.al_subir(str(ruta))

    assert regiones["copia"] == _actualizacion(value=None, visible=False)
    assert regiones["ficha"] == ""
    assert regiones["anuncio"] == web.html_anuncio("Archivo cargado.")


def test_al_quitar_la_foto_vuelve_el_inicio(app):
    regiones = app.al_vaciar()

    assert regiones["fase"] == "inicio"
    assert regiones["copia"] == _actualizacion(value=None, visible=False)
    assert regiones["ficha"] == ""
    assert regiones["convertir"]["elem_classes"] == ["bizcocho"]  # B17: no se deshabilita
    assert web.MENSAJE_SIN_FOTO in regiones["nota"]


def test_elegir_otra_foto_vacia_el_cuenco_y_vuelve_al_titulo(app):
    regiones = app.elegir_otra_foto()

    assert regiones["cuenco"] is None
    assert regiones["titular"] == web.HTML_VACIO
    assert regiones["otra_foto"] == _actualizacion(visible=False)
    assert regiones["medallon"] is None  # sin el recorte de la conversión que falló
    assert regiones["etapas"] == web.html_etapas(None)
    assert regiones["fase"] == "inicio"


def test_cambiar_un_ajuste_con_el_modelo_listo_vuelve_a_esmaltar_convertir(app):
    for fase in ("inicio", "foto", "convirtiendo", "error"):
        assert app.al_cambiar_ajuste(fase) == {}

    regiones = app.al_cambiar_ajuste("listo")

    assert regiones["convertir"] == _actualizacion(
        value="Convertir", variant="primary", elem_classes=[]
    )
    assert "Con los ajustes nuevos" in regiones["nota"]


# --- Dimensión fuera de rango (V5) ------------------------------------------------

_ERROR_DIMENSION: Final = "Escribe un valor entre 0,01 y 100."


@pytest.mark.parametrize("valor", [500.0, 0.0, -1.0, None, float("nan")])
def test_una_dimension_fuera_de_rango_se_avisa_junto_al_campo(app, valor):
    regiones = app.al_cambiar_dimension(valor)

    assert _ERROR_DIMENSION in regiones["error_dimension"]


@pytest.mark.parametrize("valor", [0.01, 1.0, 100.0])
def test_una_dimension_valida_no_avisa(app, valor):
    assert app.al_cambiar_dimension(valor) == {"error_dimension": ""}


def test_convertir_con_la_dimension_fuera_de_rango_no_reconstruye_ni_borra_el_modelo(
    app, foto, deps_falsas, tmp_path
):
    conversiones = app.Conversiones(deps_falsas().deps, tmp_path / "salida", lambda texto: None)

    (regiones,) = list(conversiones.convertir(str(foto), 20_000, 512, 500.0))

    assert set(regiones) == {"error_dimension", "anuncio"}  # ni visor, ni archivos, ni etapas
    assert _ERROR_DIMENSION in regiones["error_dimension"]
    assert not (tmp_path / "salida").exists()


# --- Controles de la vista (WCAG 2.5.7, V2) ---------------------------------------

INICIAL: Final = (90.0, 75.0, 2.2)


@pytest.mark.parametrize(
    ("actual", "accion", "nueva"),
    [
        (INICIAL, "izquierda", (60.0, 75.0, 2.2)),
        (INICIAL, "derecha", (120.0, 75.0, 2.2)),
        ((0.0, 75.0, 2.2), "izquierda", (330.0, 75.0, 2.2)),  # el giro da la vuelta
        (INICIAL, "acercar", (90.0, 75.0, 1.76)),
        (INICIAL, "alejar", (90.0, 75.0, 2.75)),
        ((90.0, 75.0, 0.11), "acercar", (90.0, 75.0, 0.1)),  # no pasa el límite del visor
        ((210.0, 75.0, 0.5), "inicial", INICIAL),
    ],
)
def test_cada_control_mueve_la_camara_sin_volver_a_mandar_el_modelo(
    app, actual: tuple[float, ...], accion: str, nueva: tuple[float, ...]
):
    regiones = app.mover_camara({"inicial": INICIAL, "actual": actual}, accion)

    assert regiones["camara"] == {"inicial": INICIAL, "actual": pytest.approx(nueva)}
    assert regiones["visor"] == _actualizacion(camera_position=pytest.approx(nueva))  # sin value


def test_vista_inicial_manda_siempre_una_posicion_distinta_de_la_ultima(app):
    """V2: el visor de Gradio solo aplica ``camera_position`` si difiere de la última.

    Tras girar con el puntero (que no vuelve al estado), "Vista inicial" mandaba los mismos
    números y el visor no hacía nada.
    """
    primera = app.mover_camara({"inicial": INICIAL, "actual": INICIAL}, "inicial")["camara"]
    segunda = app.mover_camara(primera, "inicial")["camara"]

    assert primera["actual"] != INICIAL and segunda["actual"] != primera["actual"]
    assert primera["actual"] == pytest.approx(INICIAL, abs=0.01)
    assert segunda["actual"] == pytest.approx(INICIAL, abs=0.01)


def test_sin_modelo_los_controles_no_hacen_nada(app):
    assert app.mover_camara(None, "acercar") == {}


def test_las_regiones_tienen_nombres_unicos(app):
    assert len(set(app.REGIONES)) == len(app.REGIONES)
