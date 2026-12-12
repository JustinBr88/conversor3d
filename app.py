"""Interfaz web local de conversor3d (tarea 7.4; design §3.5 y §6.7; spec interfaz-web).

::

    uv run python app.py          # http://127.0.0.1:7860, sin enlace público

Es una puerta delgada sobre ``web.convertir_web`` (A21): arma la pared de losas de la
maqueta (``docs/diseno/interfaz/``) con componentes de Gradio, traduce cada evento de la
conversión en cambios de esos componentes y no repite nada del pipeline (RF-09). El HTML
de las regiones sale de ``web.py``; colores, tipos y medidas, de ``tokens.css``
(``tema.py`` y ``app.css``).

Arranque, en el orden de design §6.7:

1. ``activar_offline()`` antes de importar gradio: huggingface_hub, que gradio importa,
   lee ``HF_HUB_OFFLINE`` al importarse (§6.8).
2. ``cargar_estilo``: el tema de ``tema.construir_tema`` y ``css = tokens.css + app.css``.
   Si falta ``tokens.css`` o tiene un defecto, ``gr.themes.Base()`` y un aviso en la consola.
3. ``gr.Blocks(analytics_enabled=False)``.
4. ``queue(default_concurrency_limit=1)`` y Convertir con ``concurrency_limit=1``.
5. ``launch(server_name="127.0.0.1", share=False, allowed_paths=[salida])``. El tema y el
   CSS van en ``launch``: en Gradio 6.17.3 (el del lock) ``gr.Blocks`` ya no los recibe
   (V8, ``docs/compatibilidad.md``). Por eso ``construir_interfaz`` no recibe
   ``ruta_tokens`` como en design §3.5: la recibe ``cargar_estilo``.

Las funciones que deciden qué cambia en la página (``traducir``, ``al_cargar``,
``al_subir``…) devuelven diccionarios con el **nombre** de cada región
(``REGIONES``): se prueban sin navegador y sin ``launch``. ``construir_interfaz`` los
pasa a componentes.

**Cancelar.** Si la persona cierra o recarga la pestaña en plena conversión, Gradio
cierra el generador con ``close()`` desde el hilo de su bucle de eventos
(``SyncToAsyncIterator.aclose`` en 6.17.3). ``convertir_web`` espera ahí a que termine
``completar`` (hasta un minuto en CPU), y eso congelaría toda la interfaz. Por eso
``Conversiones`` cierra ``convertir_web`` en un hilo propio, y un candado mantiene las
conversiones de a una (design §3.3): la siguiente espera a que termine la abandonada.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any, Final, Literal

from conversor3d import tema, web
from conversor3d.cli import SALIDA_POR_DEFECTO
from conversor3d.errores import ErrorModelo
from conversor3d.modelos import activar_offline
from conversor3d.pipeline import Dependencias, dependencias_reales
from conversor3d.tipos import RANGOS, Archivos, Intervalo, Parametros, Resultado

activar_offline()  # paso 1: antes de importar gradio (design §6.7 y §6.8)

import gradio as gr  # noqa: E402 — después de activar_offline, a propósito

__all__ = [
    "REGIONES",
    "RUTA_CSS",
    "RUTA_TOKENS",
    "Cambios",
    "Conversion",
    "Conversiones",
    "Estilo",
    "advertir",
    "al_cambiar_ajuste",
    "al_cambiar_dimension",
    "al_cargar",
    "al_subir",
    "al_vaciar",
    "cargar_estilo",
    "construir_interfaz",
    "elegir_otra_foto",
    "main",
    "mover_camara",
    "traducir",
]

RAIZ: Final = Path(__file__).resolve().parent
RUTA_TOKENS: Final = RAIZ / "docs" / "diseno" / "interfaz" / "tokens.css"
RUTA_CSS: Final = RAIZ / "app.css"
SERVIDOR: Final = "127.0.0.1"
"""Solo esta máquina: la app no se publica en la red ni con un enlace ``*.gradio.live``."""

_REGISTRO: Final = logging.getLogger("conversor3d.app")

Fase = Literal["inicio", "foto", "convirtiendo", "listo", "error"]
"""Los cinco estados de la guía §7."""

REGIONES: Final = (
    "fase",
    "camara",
    "entorno",
    "cuenco",
    "copia",
    "ficha",
    "convertir",
    "nota",
    "error_dimension",
    "titular",
    "otra_foto",
    "aviso",
    "medallon",
    "visor",
    "controles",
    "etapas",
    "resumen",
    "glb",
    "obj",
    "mtl",
    "png",
    "anuncio",
)
"""Nombre de cada región que cambia; ``construir_interfaz`` le asigna su componente."""

_SALIDAS_CONVERSION: Final = tuple(n for n in REGIONES if n not in ("entorno", "copia", "ficha"))

# --- Estilo (pasos 2 y 5 de design §6.7) ------------------------------------------


@dataclass(frozen=True)
class Estilo:
    """El tema de Gradio y el CSS de la página, para ``launch`` (V8)."""

    tema: gr.themes.Base
    css: str


def cargar_estilo(ruta_tokens: Path = RUTA_TOKENS, ruta_css: Path = RUTA_CSS) -> Estilo:
    """Arma el tema desde ``tokens.css`` y el CSS ``tokens.css + app.css`` (A20).

    Sin ``tokens.css``, o con un defecto que ``tema`` rechaza, la app arranca igual con
    ``gr.themes.Base()`` y lo dice en la consola (design §6.7). Sin ``app.css``, la página
    sale sin el CSS propio, también con un aviso en la consola.
    """
    try:
        tokens_css = ruta_tokens.read_text(encoding="utf-8")
    except OSError as error:
        _REGISTRO.warning("no se pudo leer %s (%s): se usa el tema por defecto", ruta_tokens, error)
        tokens_css = ""
        tema_gradio = gr.themes.Base()
    else:
        try:
            tema_gradio = tema.construir_tema(tema.leer_tokens(tokens_css))
        except ValueError as error:
            _REGISTRO.warning(
                "%s tiene un defecto (%s): se usa el tema por defecto", ruta_tokens, error
            )
            tema_gradio = gr.themes.Base()
    try:
        propio = ruta_css.read_text(encoding="utf-8")
    except OSError as error:
        _REGISTRO.warning("no se pudo leer %s (%s): la página sale sin su CSS", ruta_css, error)
        propio = ""
    return Estilo(tema_gradio, f"{tokens_css}\n{propio}")


# --- Piezas de las regiones -------------------------------------------------------

_HTML_MARCA: Final = (
    '<h1 class="marca-nombre">conversor3d</h1>'
    '<p class="marca-lema">De una foto a un modelo 3D listo para Blender, motores de juego '
    "y la web.</p>"
)
_HTML_CONSEJO: Final = (
    '<p class="consejo">Un objeto por foto, entero y que se distinga del fondo.</p>'
)
_HTML_PISTA: Final = '<p class="pista">Arrastra para girar. La rueda acerca.</p>'
_NOTA_FOTO: Final = "Puede tardar varios minutos"
_NOTA_AJUSTES: Final = "Con los ajustes nuevos"

_AZULEJOS: Final = (("glb", ".glb"), ("obj", ".obj"), ("mtl", ".mtl"), ("png", ".png"))
_CLASES_AZULEJO: Final = ["azulejo"]
_CLASES_AZULEJO_VACIO: Final = ["azulejo", "azulejo--vacio"]
_CLASES_AZULEJO_PRINCIPAL: Final = ["azulejo", "azulejo--principal"]


def _titulo(texto: str, nota: str = "") -> str:
    nota_html = f'<p class="nota">{escape(nota)}</p>' if nota else ""
    return f'<div class="titulo-fila"><h2 class="titulo">{escape(texto)}</h2>{nota_html}</div>'


def _html_nota(texto: str) -> str:
    """La nota bajo Convertir ("Primero elige una foto", "2 de 5"…); sin texto, nada."""
    return f'<p class="nota nota-convertir">{escape(texto)}</p>' if texto else ""


def _html_error_campo(texto: str) -> str:
    """El error de un campo de Ajustes, bajo el campo; sin texto, nada."""
    return f'<p class="error-campo" role="alert">{escape(texto)}</p>' if texto else ""


def mensaje_dimension(valor: float | None) -> str:
    """El error del campo Dimensión mayor, o "" si el valor sirve (V5).

    El ``gr.Number`` va sin ``minimum``/``maximum``: con ellos, Gradio 6.17.3 rechaza el valor
    antes de llegar a la app, con un aviso en inglés.
    """
    rango = RANGOS["dimension_max"]
    assert isinstance(rango, Intervalo)
    if valor is not None and rango.minimo <= valor <= rango.maximo:  # NaN no cumple
        return ""
    return f"Escribe un valor entre {_numero(rango.minimo)} y {_numero(rango.maximo)}."


def _numero(valor: float) -> str:
    """1000 → "1 000"; 0.01 → "0,01"; 100.0 → "100" (B18, como la maqueta)."""
    if float(valor).is_integer():
        return f"{int(valor):,}".replace(",", " ")
    return f"{valor:g}".replace(".", ",")


def _ruta_visible(salida: Path) -> str:
    """"salida/" si la carpeta está bajo el directorio de trabajo; si no, la ruta entera."""
    try:
        return f"{salida.relative_to(Path.cwd()).as_posix()}/"
    except ValueError:
        return str(salida)


def _boton(fase: Fase, *, con_foto: bool = True, paso: str = "", nota: str = "") -> dict[str, Any]:
    """Convertir y su nota en cada estado de la guía §7.

    Siempre interactivo (B17): sin foto lleva la clase ``bizcocho`` y la nota "Primero
    elige una foto". Mientras convierte, los clics de más no se encolan: el evento usa el
    ``trigger_mode="once"`` de Gradio. En ``listo`` pasa a secundario (V3).
    """
    if fase == "convirtiendo":
        texto, variante, clases, nota = "Convirtiendo", "primary", [], paso
    elif fase == "listo":
        texto, variante, clases = "Convertir de nuevo", "secondary", []
    elif not con_foto:
        texto, variante, clases, nota = "Convertir", "primary", ["bizcocho"], web.MENSAJE_SIN_FOTO
    else:
        texto, variante, clases = "Convertir", "primary", []
        nota = nota or (_NOTA_FOTO if fase == "foto" else "")
    return {
        "convertir": gr.update(value=texto, variant=variante, elem_classes=clases),
        "nota": _html_nota(nota),
    }


def _azulejos(archivos: Archivos | None) -> dict[str, Any]:
    """Los cuatro ``gr.DownloadButton``: bizcocho sin modelo; con modelo, el ``.glb`` esmaltado.

    El esmalte del ``.glb`` es ``variant="primary"`` (V4).
    """
    if archivos is None:
        vacio = gr.update(
            value=None, interactive=False, variant="secondary", elem_classes=_CLASES_AZULEJO_VACIO
        )
        return {clave: vacio for clave, _ in _AZULEJOS}
    rutas = {"glb": archivos.glb, "obj": archivos.obj, "mtl": archivos.mtl, "png": archivos.textura}
    return {
        clave: gr.update(
            value=str(rutas[clave]),
            interactive=True,
            variant="primary" if clave == "glb" else "secondary",
            elem_classes=_CLASES_AZULEJO_PRINCIPAL if clave == "glb" else _CLASES_AZULEJO,
        )
        for clave, _ in _AZULEJOS
    }


# --- Cámara del visor (controles de la vista, WCAG 2.5.7; V2) ---------------------

Camara = tuple[float, float, float]
"""``camera_position`` de ``gr.Model3D``: (alfa, beta) en grados y el radio en metros."""

_ALFA_INICIAL: Final = 90.0  # de frente: el +Z de glTF mira a la cámara
_BETA_INICIAL: Final = 75.0  # un poco desde arriba
_RADIO_POR_DIMENSION: Final = 2.2  # el radio inicial, en dimensiones mayores
_PASO_GIRO: Final = 30.0  # grados por clic
_FACTOR_ACERCAR: Final = 0.8
_RADIO_MINIMO: Final = 0.1  # el lowerRadiusLimit que fija el visor de Gradio 6.17.3
_EMPUJE_RADIO: Final = 0.0001  # invisible; hace que "Vista inicial" siempre difiera (V2)

AccionCamara = Literal["izquierda", "derecha", "acercar", "alejar", "inicial"]


def _camara_inicial(r: Resultado) -> Camara:
    return (_ALFA_INICIAL, _BETA_INICIAL, round(_RADIO_POR_DIMENSION * max(r.dimensiones), 4))


def mover_camara(
    camara: Mapping[str, Sequence[float]] | None, accion: AccionCamara
) -> dict[str, Any]:
    """Un botón de la vista: gira 30° a cada lado, acerca o aleja un 20 %, o vuelve al inicio.

    ``camara`` es el estado ``{"inicial": …, "actual": …}`` que deja ``EventoListo``; sin
    modelo no hay nada que mover. Cambia ``camera_position`` sin volver a mandar el
    ``.glb`` (V2). Lo que la persona gire con el puntero no vuelve al estado: el botón
    sigue desde su última posición. El visor de Gradio 6.17.3 solo aplica una posición que
    difiera de la última que recibió; por eso, si "Vista inicial" repite la anterior, se
    le suma al radio un empuje invisible.
    """
    if not camara:
        return {}
    alfa, beta, radio = camara["actual"]
    if accion == "izquierda":
        alfa -= _PASO_GIRO
    elif accion == "derecha":
        alfa += _PASO_GIRO
    elif accion == "acercar":
        radio = max(_RADIO_MINIMO, radio * _FACTOR_ACERCAR)
    elif accion == "alejar":
        radio /= _FACTOR_ACERCAR
    else:
        alfa, beta, radio = camara["inicial"]
    nueva: Camara = (alfa % 360.0, beta, round(radio, 4))
    if accion == "inicial" and nueva == tuple(camara["actual"]):
        nueva = (nueva[0], nueva[1], round(nueva[2] + _EMPUJE_RADIO, 4))
    return {
        "camara": {"inicial": tuple(camara["inicial"]), "actual": nueva},
        "visor": gr.update(camera_position=nueva),
    }


# --- Traducción de los eventos de convertir_web -----------------------------------


@dataclass
class Conversion:
    """Lo que ``traducir`` recuerda de una conversión: si había foto y si ya empezó."""

    con_foto: bool
    iniciada: bool = False


@dataclass(frozen=True)
class Cambios:
    """Lo que cambia en la página por un evento.

    ``regiones`` va de nombre de región (``REGIONES``) a valor o ``gr.update``.
    ``advertencia`` es el texto de un aviso emergente (``gr.Warning``), o ``None``.
    """

    regiones: dict[str, Any]
    advertencia: str | None = None


def _reinicio() -> dict[str, Any]:
    """Lo que borra una conversión nueva: el modelo, el recorte, las cifras y los archivos."""
    return {
        "aviso": "",
        "otra_foto": gr.update(visible=False),
        "medallon": None,  # siempre montado: app.css lo oculta sin imagen (ver construir_interfaz)
        "visor": gr.update(value=None, visible=False),
        "controles": gr.update(visible=False),
        "camara": None,
        "resumen": web.html_resumen(None),
        **_azulejos(None),
    }


def traducir(evento: web.EventoWeb, conversion: Conversion) -> Cambios:
    """Un evento de ``convertir_web`` → los cambios de la página (design §6.7, guía §7).

    - ``EventoEtapa``: la veta y la lista de etapas, el nombre de la etapa en grande y
      "k de 5" bajo Convertir. La primera borra la conversión anterior y deshabilita el
      cuenco mientras dura.
    - ``EventoAviso``: el de CPU, en la cinta de la losa del modelo (RF-10); los demás,
      en un aviso emergente (``advertir``; también quedan en el resumen al terminar).
    - ``EventoRecorte``: el medallón, antes que el modelo (RF-02).
    - ``EventoListo``: el visor con el ``.glb``, el resumen, los cuatro archivos y las
      cinco etapas completas; Convertir pasa a "Convertir de nuevo".
    - ``EventoFallo``: el mensaje en el lugar del título, el nodo de la etapa en rojo y
      "Elegir otra foto" (salvo un parámetro fuera de rango, que no es culpa de la foto).
    """
    if isinstance(evento, web.EventoEtapa):
        regiones: dict[str, Any] = {}
        if not conversion.iniciada:
            regiones.update(_reinicio(), cuenco=gr.update(interactive=False))
            conversion.iniciada = True
        paso = web.texto_paso(evento.etapa)
        regiones.update(
            _boton("convirtiendo", paso=paso.removeprefix("Etapa ")),
            fase="convirtiendo",
            titular=web.html_en_curso(evento.etapa),
            etapas=web.html_etapas(evento.etapa),
            anuncio=web.html_anuncio(f"{paso}: {web.NOMBRES_ETAPA[evento.etapa]}."),
        )
        return Cambios(regiones)

    if isinstance(evento, web.EventoAviso):
        if evento.aviso.codigo == "cpu":
            return Cambios({"aviso": web.html_cinta("aviso", evento.aviso.texto)})
        return Cambios({}, advertencia=web.texto_para_persona(evento.aviso.texto))

    if isinstance(evento, web.EventoRecorte):
        return Cambios({"medallon": evento.imagen})

    if isinstance(evento, web.EventoListo):
        r = evento.resultado
        camara = _camara_inicial(r)
        return Cambios(
            {
                "fase": "listo",
                "camara": {"inicial": camara, "actual": camara},
                "visor": gr.update(value=str(r.archivos.glb), visible=True, camera_position=camara),
                "controles": gr.update(visible=True),
                "titular": "",
                "aviso": "",
                "etapas": web.html_etapas(None, completa=True),
                "resumen": web.html_resumen(r),
                **_azulejos(r.archivos),
                **_boton("listo"),
                "cuenco": gr.update(interactive=True),
                "anuncio": web.html_anuncio(web.texto_listo(r)),
            }
        )

    # EventoFallo: siempre el último de una conversión fallida.
    regiones = {} if conversion.iniciada else _reinicio()
    culpa_de_la_foto = evento.etapa is not None or not conversion.con_foto
    regiones.update(
        _boton("error", con_foto=conversion.con_foto),
        fase="error",
        titular=web.html_cinta("error", evento.mensaje),
        otra_foto=gr.update(visible=culpa_de_la_foto),
        etapas=web.html_etapas(None, fallida=evento.etapa),
        cuenco=gr.update(interactive=True),
        anuncio=web.html_anuncio(web.texto_para_persona(evento.mensaje)),
    )
    return Cambios(regiones)


def advertir(texto: str) -> None:
    """Un aviso emergente (``gr.Warning``), con su título en español.

    Gradio muestra el mensaje como HTML: se escapa, como todo texto que llega a la página.
    """
    gr.Warning(escape(texto), title="Aviso")


class Conversiones:
    """Corre las conversiones de la web de a una, sin congelar a Gradio al cancelar.

    ``convertir`` es el generador de Convertir: traduce cada evento de ``convertir_web``
    con ``traducir`` y pasa cada advertencia a ``advertir`` (la función ``advertir`` en la app).
    Si lo cierran antes del final (la persona cerró o recargó la pestaña), cierra
    ``convertir_web`` en un hilo propio: ese cierre espera a que termine ``completar``, y
    hacerlo en el hilo de Gradio congelaría la interfaz. La conversión abandonada llega
    al final y publica sus archivos; la siguiente la espera (design §3.3).
    """

    def __init__(
        self, deps: Dependencias, salida: Path, advertir: Callable[[str], object]
    ) -> None:
        self._deps = deps
        self._salida = salida
        self._advertir = advertir
        self._libre = threading.Lock()
        self._cierres: list[threading.Thread] = []

    def convertir(
        self, ruta: str | None, triangulos: float, textura: float, dimension_max: float
    ) -> Iterator[dict[str, Any]]:
        error = mensaje_dimension(dimension_max)
        if error:  # V5: el aviso va junto al campo y el modelo en vista se queda
            yield {
                "error_dimension": _html_error_campo(error),
                "anuncio": web.html_anuncio(f"Dimensión mayor: {error}"),
            }
            return
        if not self._libre.acquire(blocking=False):
            espera = "Esperando a que termine la conversión anterior"
            yield {"nota": _html_nota(espera), "anuncio": web.html_anuncio(f"{espera}.")}
            self._libre.acquire()  # corre en un hilo de trabajo de Gradio: puede esperar
        eventos = web.convertir_web(
            ruta, triangulos, textura, dimension_max, deps=self._deps, salida=self._salida
        )
        conversion = Conversion(con_foto=bool(ruta))
        terminada = False
        try:
            for evento in eventos:
                cambios = traducir(evento, conversion)
                if cambios.advertencia:
                    self._advertir(cambios.advertencia)
                yield cambios.regiones
            terminada = True
        finally:
            if terminada:
                self._libre.release()
            else:
                cierre = threading.Thread(
                    target=self._cerrar, args=(eventos,), name="conversor3d-cierre", daemon=True
                )
                self._cierres.append(cierre)
                cierre.start()

    def _cerrar(self, eventos: Iterator[web.EventoWeb]) -> None:
        try:
            eventos.close()  # type: ignore[attr-defined] — un generador; espera a completar
        finally:
            self._libre.release()

    def esperar(self, tiempo: float | None = None) -> bool:
        """Espera a que terminen los cierres en curso; ``True`` si no queda ninguno (pruebas)."""
        for cierre in list(self._cierres):
            cierre.join(tiempo)
        self._cierres = [c for c in self._cierres if c.is_alive()]
        return not self._cierres


# --- Eventos de la página ---------------------------------------------------------


def al_cargar(deps: Dependencias) -> dict[str, Any]:
    """``demo.load``: el dispositivo y el estado de los modelos, sin cargar nada (RF-10).

    Si faltan archivos de modelo, la app sigue en pie y el lugar del título dice cuál
    falta y cómo obtenerlo, sin traza (spec interfaz-web, "Pesos faltantes al arrancar").
    """
    estado = deps.estado_modelos()
    dispositivo, _ = deps.dispositivo()  # el aviso de CPU llega como evento al convertir
    regiones: dict[str, Any] = {"entorno": web.html_entorno(dispositivo, estado)}
    if estado.faltantes:
        mensaje = str(ErrorModelo.faltante(estado.faltantes[0].ruta))
        regiones["titular"] = web.html_cinta("error", mensaje)
    return regiones


def al_subir(ruta: str | None) -> dict[str, Any]:
    """El cuenco recibió una foto: la copia, su ficha y Convertir esmaltado (estado ``foto``).

    La ficha solo mira la cabecera; si el archivo no se puede leer no hay copia, y el
    error lo da la conversión con el mensaje de ``entrada``.
    """
    ficha = web.ficha_foto(ruta)
    anuncio = f"Foto cargada: {ficha.nombre}." if ficha else "Archivo cargado."
    return {
        "fase": "foto",
        "copia": gr.update(value=ruta if ficha else None, visible=ficha is not None),
        "ficha": web.html_ficha(ficha),
        **_boton("foto"),
        "anuncio": web.html_anuncio(anuncio),
    }


def al_vaciar() -> dict[str, Any]:
    """Se quitó la foto del cuenco: vuelve el estado ``inicio`` (el modelo en vista no cambia)."""
    return {
        "fase": "inicio",
        "copia": gr.update(value=None, visible=False),
        "ficha": "",
        **_boton("inicio", con_foto=False),
        "anuncio": web.html_anuncio("Se quitó la foto."),
    }


def elegir_otra_foto() -> dict[str, Any]:
    """"Elegir otra foto", después de un error: vacía el cuenco y vuelve a ``inicio``."""
    return {
        **al_vaciar(),
        "cuenco": None,
        "titular": web.HTML_VACIO,
        "otra_foto": gr.update(visible=False),
        "medallon": None,  # el recorte de la conversión que falló
        "etapas": web.html_etapas(None),
    }


def al_cambiar_ajuste(fase: Fase) -> dict[str, Any]:
    """En ``listo``, cambiar un ajuste vuelve a esmaltar Convertir; el modelo en vista no cambia."""
    if fase != "listo":
        return {}
    return _boton("foto", nota=_NOTA_AJUSTES)  # "Convertir", primario, con la nota


def al_cambiar_dimension(valor: float | None) -> dict[str, Any]:
    """Muestra o quita el error bajo Dimensión mayor, sin corregir lo que se escribió (V5)."""
    return {"error_dimension": _html_error_campo(mensaje_dimension(valor))}


# --- La página --------------------------------------------------------------------

_JS_FOCO_CUENCO: Final = (
    "() => { const c = document.querySelector('#cuenco button');"
    " if (c) c.focus({preventScroll: true}); }"
)


def construir_interfaz(deps: Dependencias, salida: Path) -> gr.Blocks:
    """La página de la maqueta con componentes de Gradio, ya conectada y con su cola.

    No carga ningún modelo: ``demo.load`` solo pregunta el dispositivo y mira si están
    los archivos (``al_cargar``), y el reconstructor se carga en la primera conversión.
    El tema y el CSS los recibe ``launch`` (``cargar_estilo``, V8).
    """
    p = Parametros()
    tri = RANGOS["triangulos"]
    dim = RANGOS["dimension_max"]
    assert isinstance(tri, Intervalo) and isinstance(dim, Intervalo)
    texturas = RANGOS["textura"]
    conversiones = Conversiones(deps, salida, advertir=advertir)
    c: dict[str, Any] = {}

    with gr.Blocks(title="conversor3d", analytics_enabled=False) as demo:
        c["fase"] = gr.State("inicio")
        c["camara"] = gr.State(None)
        with gr.Column(elem_id="pared"):
            with gr.Row(equal_height=True):
                with gr.Column(scale=2, elem_classes=["losa", "losa--marca"]):
                    gr.HTML(_HTML_MARCA)
                with gr.Column(scale=1, elem_classes=["losa", "losa--entorno"]):
                    c["entorno"] = gr.HTML("")

            with gr.Row():
                with gr.Column(scale=1, min_width=300):
                    with gr.Column(elem_classes=["losa", "losa--foto"]):
                        gr.HTML(_titulo("Foto"))
                        c["cuenco"] = gr.File(
                            label="Foto",
                            show_label=False,
                            file_count="single",
                            file_types=["image"],
                            elem_id="cuenco",
                        )  # A13: gr.File conserva nombre, bytes y alfa (decisión 0.3)
                        c["copia"] = gr.Image(
                            label="Foto cargada",
                            show_label=False,
                            interactive=False,
                            visible=False,
                            buttons=[],
                            height=200,
                            elem_classes="copia",
                        )
                        c["ficha"] = gr.HTML("")
                        gr.HTML(_HTML_CONSEJO)
                    with gr.Column(elem_classes=["losa", "losa--ajustes"]):
                        gr.HTML(_titulo("Ajustes"))
                        triangulos = gr.Slider(
                            tri.minimo,
                            tri.maximo,
                            value=p.triangulos,
                            step=1000,
                            label="Triángulos",
                            info=f"De {_numero(tri.minimo)} a {_numero(tri.maximo)}. "
                            "Menos triángulos, archivo más liviano.",
                            elem_id="triangulos",
                        )
                        textura = gr.Radio(
                            [(f"{v} px", v) for v in texturas],
                            value=p.textura,
                            label="Textura",
                            elem_id="textura",
                        )
                        dimension = gr.Number(
                            value=p.dimension_max,
                            step=0.01,
                            label="Dimensión mayor (m)",
                            info=f"Medida real del lado más largo, de {_numero(dim.minimo)} "
                            f"a {_numero(dim.maximo)} m.",
                            elem_id="dimension",
                        )  # sin minimum/maximum: los revisa mensaje_dimension (V5)
                        c["error_dimension"] = gr.HTML("", elem_classes="error-dimension")
                        c["convertir"] = gr.Button(
                            "Convertir",
                            variant="primary",
                            elem_id="convertir",
                            elem_classes=["bizcocho"],
                        )
                        c["nota"] = gr.HTML(_html_nota(web.MENSAJE_SIN_FOTO))

                with gr.Column(scale=2, elem_classes=["losa", "losa--modelo"]):
                    gr.HTML('<div class="modelo-cabeza"><h2 class="titulo">Modelo</h2></div>')
                    with gr.Column(elem_classes="titular"):
                        c["titular"] = gr.HTML(web.HTML_VACIO)
                        c["otra_foto"] = gr.Button(
                            "Elegir otra foto", visible=False, size="sm", elem_classes="otra-foto"
                        )
                    c["aviso"] = gr.HTML("")
                    # Siempre montado; solo cambia su valor y app.css lo oculta sin imagen. Con
                    # visible=False → value=None → visible=True y un arreglo, Gradio 6.17.3 no
                    # llegaba a mostrarlo (corrida real de la 7.4; el visor, con una ruta, sí).
                    c["medallon"] = gr.Image(
                        label="Recorte: el objeto sobre gris, al 85 %",
                        show_label=False,
                        interactive=False,
                        format="png",  # el gris #808080 exacto (guía §9)
                        buttons=[],
                        elem_classes="medallon",
                    )
                    c["visor"] = gr.Model3D(
                        label="Vista 3D del modelo",
                        show_label=False,
                        clear_color=(0.0, 0.0, 0.0, 0.0),  # transparente: se ven las vetas
                        height=440,
                        interactive=False,
                        visible=False,
                        elem_id="visor",
                    )
                    with gr.Row(visible=False, elem_classes="controles-visor") as controles:
                        botones_vista = {
                            accion: gr.Button(texto, size="sm", elem_classes="control-visor")
                            for accion, texto in (
                                ("izquierda", "Girar a la izquierda"),
                                ("derecha", "Girar a la derecha"),
                                ("acercar", "Acercar"),
                                ("alejar", "Alejar"),
                                ("inicial", "Vista inicial"),
                            )
                        }
                        gr.HTML(_HTML_PISTA)
                    c["controles"] = controles
                    c["etapas"] = gr.HTML(web.html_etapas(None))

            with gr.Row():
                with gr.Column(scale=1, min_width=300, elem_classes=["losa", "losa--resumen"]):
                    gr.HTML(_titulo("Resumen"))
                    c["resumen"] = gr.HTML(web.html_resumen(None))
                with gr.Column(scale=2, elem_classes=["losa", "losa--archivos"]):
                    gr.HTML(_titulo("Archivos", f"Se guardan en {_ruta_visible(salida)}"))
                    with gr.Row(elem_classes="azulejos"):
                        for clave, etiqueta in _AZULEJOS:
                            c[clave] = gr.DownloadButton(
                                etiqueta,
                                interactive=False,
                                elem_classes=_CLASES_AZULEJO_VACIO,
                                elem_id=f"archivo-{clave}",
                            )
        c["anuncio"] = gr.HTML(web.html_anuncio(""))

        def a_componentes(regiones: Mapping[str, Any]) -> Any:
            # Gradio 6.17.3 no reparte un {} entre varias salidas (blocks.py:1960): sin
            # cambios (un aviso que va a gr.Warning) se devuelve skip(), que sí reparte.
            if not regiones:
                return gr.skip()
            return {c[nombre]: valor for nombre, valor in regiones.items()}

        def convertir(
            ruta: str | None, triangulos: float, textura: float, dimension_max: float
        ) -> Iterator[dict[Any, Any]]:
            pasos = conversiones.convertir(ruta, triangulos, textura, dimension_max)
            try:
                for regiones in pasos:
                    yield a_componentes(regiones)
            finally:
                pasos.close()  # cierra sin esperar: Conversiones lo pasa a otro hilo

        silencioso = {"show_progress": "hidden", "queue": False}
        demo.load(
            lambda: a_componentes(al_cargar(deps)),
            outputs=[c["entorno"], c["titular"]],
            show_progress="hidden",
        )
        c["convertir"].click(
            convertir,
            inputs=[c["cuenco"], triangulos, textura, dimension],
            outputs=[c[n] for n in _SALIDAS_CONVERSION],
            concurrency_limit=1,
            show_progress="hidden",
        )
        salidas_foto = [c[n] for n in ("fase", "copia", "ficha", "convertir", "nota", "anuncio")]
        c["cuenco"].upload(
            lambda ruta: a_componentes(al_subir(ruta)),
            inputs=c["cuenco"],
            outputs=salidas_foto,
            **silencioso,
        )
        c["cuenco"].clear(lambda: a_componentes(al_vaciar()), outputs=salidas_foto, **silencioso)
        c["otra_foto"].click(
            lambda: a_componentes(elegir_otra_foto()),
            outputs=[
                *salidas_foto,
                *(c[n] for n in ("cuenco", "titular", "otra_foto", "medallon", "etapas")),
            ],
            **silencioso,
        ).then(None, js=_JS_FOCO_CUENCO)
        for ajuste in (triangulos, textura, dimension):
            ajuste.change(
                lambda fase: a_componentes(al_cambiar_ajuste(fase)),
                inputs=c["fase"],
                outputs=[c["convertir"], c["nota"]],
                **silencioso,
            )
        dimension.change(
            lambda valor: a_componentes(al_cambiar_dimension(valor)),
            inputs=dimension,
            outputs=c["error_dimension"],
            **silencioso,
        )
        for accion, boton in botones_vista.items():
            boton.click(
                lambda camara, accion=accion: a_componentes(mover_camara(camara, accion)),
                inputs=c["camara"],
                outputs=[c["camara"], c["visor"]],
                **silencioso,
            )

    demo.queue(default_concurrency_limit=1)  # de a una conversión (design §6.7, paso 4)
    demo.conversiones = conversiones  # type: ignore[attr-defined] — para las pruebas
    return demo


def main() -> None:
    """``uv run python app.py``: la web en http://127.0.0.1:7860, sin enlace público.

    La salida va a ``salida/`` en el directorio de trabajo, como la CLI. Sin los pesos
    la app arranca igual y dice cuál falta (``al_cargar``).
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    salida = Path(SALIDA_POR_DEFECTO).resolve()
    estilo = cargar_estilo()
    demo = construir_interfaz(dependencias_reales(), salida)
    demo.launch(
        server_name=SERVIDOR,
        share=False,
        allowed_paths=[str(salida)],
        theme=estilo.tema,
        css=estilo.css,
        footer_links=[],
    )


if __name__ == "__main__":
    main()
