"""Parte pura de la interfaz web: conversión, eventos y regiones HTML (design §3.5).

Este módulo **no importa gradio** (RNF-05): cada región es una función de datos a un
fragmento de HTML, así la web se prueba sin navegador. ``app.py`` (tarea 7.4) mete
esos fragmentos en ``gr.HTML`` y traduce cada evento de ``convertir_web`` (tarea 7.3,
A21) en actualizaciones de componentes. ``convertir_web`` usa ``pipeline``, que no
carga torch ni rembg al importarse: los cargan las fábricas de ``Dependencias``.

El marcado y los nombres de clase salen de la maqueta (``docs/diseno/interfaz/index.html``,
guía §7 y §8): el CSS de ``app.css`` ya los conoce. Todo el HTML es XML bien formado.

**Escape.** Todo texto que no escribió este módulo (mensajes de error, avisos, nombres
de archivo) pasa por ``html.escape`` al entrar en un fragmento. ``FichaFoto`` y los
eventos son datos sin escapar: quien los muestre tiene que escaparlos.

**Números (B18).** La web usa coma decimal y un espacio común para los miles, como la
maqueta: "20 000", "0,84". La CLI y el servidor MCP usan punto y nada para los miles.
"""

from __future__ import annotations

import logging
import math
import os
import queue
import re
import threading
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from html import escape
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final, Literal, NamedTuple

import numpy as np
import numpy.typing as npt
from PIL import Image

from conversor3d.errores import ErrorConversor, ErrorParametro, mensaje_error_inesperado
from conversor3d.modelos import activar_offline
from conversor3d.pipeline import Dependencias, completar, preparar, validar_parametros
from conversor3d.tipos import (
    ETAPAS,
    Aviso,
    Dispositivo,
    EstadoModelos,
    Etapa,
    Parametros,
    Preparacion,
    Resultado,
)

# --- Eventos de una conversión (design §3.5) --------------------------------------


@dataclass(frozen=True, eq=False)  # lleva un array: se compara por identidad (tipos.py)
class EventoRecorte:
    """La imagen preparada, antes de reconstruir (RF-02)."""

    imagen: npt.NDArray[np.uint8]  # (512, 512, 3)


@dataclass(frozen=True)
class EventoEtapa:
    """El pipeline empieza una etapa."""

    etapa: Etapa


@dataclass(frozen=True)
class EventoAviso:
    """Un aviso no fatal, en el momento en que ocurre (RF-10)."""

    aviso: Aviso


@dataclass(frozen=True)
class EventoListo:
    """La conversión terminó: es el último evento de una conversión exitosa."""

    resultado: Resultado


@dataclass(frozen=True)
class EventoFallo:
    """La conversión falló: es el último evento de una conversión fallida.

    ``mensaje`` es el texto del error, sin escapar y con su minúscula inicial
    (``html_cinta`` lo presenta). ``etapa`` es la que estaba en curso, o ``None`` si
    falló antes de empezar (sin foto, parámetro fuera de rango).
    """

    mensaje: str
    etapa: Etapa | None = None


EventoWeb = EventoRecorte | EventoEtapa | EventoAviso | EventoListo | EventoFallo

MENSAJE_SIN_FOTO: Final = "Primero elige una foto"
"""Texto de Convertir sin foto (B17); ``convertir_web`` lo emite como ``EventoFallo``."""

NOMBRES_ETAPA: Final[Mapping[Etapa, str]] = MappingProxyType(
    {
        "recorte": "Recorte",
        "reconstruccion": "Reconstrucción",
        "simplificacion": "Simplificación",
        "horneado": "Horneado de textura",
        "exportacion": "Exportación",
    }
)
"""Nombre de cada etapa para la persona, en el orden de ``ETAPAS`` (como la maqueta)."""

# --- Conversión (design §3.5 y §6.7, A21) -----------------------------------------

_REGISTRO: Final = logging.getLogger(__name__)
"""La traza de un error imprevisto va a la consola de ``app.py``, nunca a la página."""


class ObservadorCola:
    """``Observador`` de la web: pone cada etapa y cada aviso en una cola, como eventos (A21).

    ``preparar`` corre en el hilo del generador y ``completar`` en otro; los dos usan este
    observador y el generador saca los eventos de ``cola`` en el orden en que llegaron.
    ``queue.SimpleQueue.put`` es segura entre hilos y nunca bloquea ni lanza: cumple el
    contrato de ``Observador``.

    Una etapa se anuncia una sola vez: si llega la que ya está en curso, no se repite.
    Así ``convertir_web`` anuncia ``recorte`` antes de llamar a ``preparar`` (que también
    la anuncia) y la veta la muestra en curso mientras dura. ``etapa_actual`` es la última
    anunciada: la que nombra un ``EventoFallo``.
    """

    def __init__(self) -> None:
        self.cola: queue.SimpleQueue[EventoWeb] = queue.SimpleQueue()
        self.etapa_actual: Etapa | None = None

    def aviso(self, aviso: Aviso) -> None:
        self.cola.put(EventoAviso(aviso))

    def etapa(self, etapa: Etapa) -> None:
        if etapa != self.etapa_actual:
            self.etapa_actual = etapa
            self.cola.put(EventoEtapa(etapa))

    def pendientes(self) -> Iterator[EventoWeb]:
        """Los eventos que ya están en la cola, sin esperar a los que faltan."""
        while True:
            try:
                evento = self.cola.get_nowait()
            except queue.Empty:
                return
            yield evento


def _entero(valor: object) -> Any:
    """``1000.0`` → ``1000``: un ``gr.Slider`` sin ``precision=0`` entrega ``float`` (6.1).

    Un número con decimales, un ``bool`` u otro valor queda igual, para que
    ``validar_parametros`` lo rechace con su mensaje: la web no corrige a escondidas
    (guía §8).
    """
    if isinstance(valor, float) and valor.is_integer():
        return int(valor)
    return valor


def _real(valor: object) -> Any:
    """``2`` → ``2.0``, como la CLI; un ``bool`` u otro valor queda igual."""
    if isinstance(valor, int) and not isinstance(valor, bool):
        return float(valor)
    return valor


def _fallo(error: BaseException, etapa: Etapa | None) -> EventoFallo:
    """El mensaje de un ``ErrorConversor``; si no, "error interno (Tipo)" y la traza al registro."""
    if isinstance(error, ErrorConversor):
        return EventoFallo(str(error), etapa)
    _REGISTRO.error("error interno en la etapa %s", etapa, exc_info=error)
    return EventoFallo(mensaje_error_inesperado(error), etapa)


def _completar(
    prep: Preparacion, p: Parametros, salida: Path, deps: Dependencias, obs: ObservadorCola
) -> None:
    """Cuerpo del hilo: ``completar`` y, pase lo que pase, un evento final en la cola."""
    try:
        final: EventoListo | EventoFallo = EventoListo(completar(prep, p, salida, deps, obs))
    except BaseException as error:  # noqa: BLE001 — el generador espera un evento final
        final = _fallo(error, obs.etapa_actual)
    obs.cola.put(final)


def convertir_web(
    ruta: str | os.PathLike[str] | None,
    triangulos: float,
    textura: float,
    dimension_max: float,
    *,
    deps: Dependencias,
    salida: Path,
) -> Iterator[EventoWeb]:
    """El generador de "Convertir": la conversión como eventos (A21, B17; spec interfaz-web).

    1. Sin foto (``None`` o ``""``): solo ``EventoFallo(MENSAJE_SIN_FOTO)``.
    2. ``validar_parametros`` antes de anunciar etapas: un rango inválido es un
       ``EventoFallo`` sin etapa. Los enteros que llegan como ``1000.0`` se convierten.
    3. ``activar_offline`` y la etapa ``recorte``, antes de ``preparar``, que corre en
       este hilo; después, sus avisos y ``EventoRecorte`` (RF-02).
    4. ``completar`` corre en un ``threading.Thread`` con el mismo ``ObservadorCola``; cada
       etapa y cada aviso salen con ``yield`` en el momento, hasta ``EventoListo`` o
       ``EventoFallo``.

    Termina siempre en ``EventoListo`` o ``EventoFallo`` y nunca lanza: un
    ``ErrorConversor`` da su mensaje y la etapa en curso; otra excepción, "error interno
    (Tipo)" con la traza solo en el registro. Si se cierra el generador antes del final,
    espera a que termine el hilo (de a una conversión, design §3.3); la conversión
    abandonada llega al final y publica sus archivos.
    """
    if not ruta:
        yield EventoFallo(MENSAJE_SIN_FOTO)
        return
    p = Parametros(
        triangulos=_entero(triangulos), textura=_entero(textura), dimension_max=_real(dimension_max)
    )
    try:
        validar_parametros(p)  # preparar anuncia "recorte" antes de validar: aquí, primero
    except ErrorParametro as error:
        yield EventoFallo(str(error))
        return

    activar_offline()  # antes de las fábricas de deps (rembg, transformers); idempotente
    obs = ObservadorCola()
    obs.etapa("recorte")
    yield from obs.pendientes()
    try:
        prep = preparar(Path(ruta), p, deps, obs)
    except Exception as error:  # noqa: BLE001 — la web no lanza: todo error es un EventoFallo
        yield from obs.pendientes()
        yield _fallo(error, obs.etapa_actual)
        return
    yield from obs.pendientes()
    yield EventoRecorte(prep.imagen)

    hilo = threading.Thread(
        target=_completar,
        args=(prep, p, salida, deps, obs),
        name="conversor3d-completar",
        daemon=True,
    )
    hilo.start()
    try:
        while True:
            evento = obs.cola.get()
            yield evento
            if isinstance(evento, (EventoListo, EventoFallo)):
                return
    finally:
        hilo.join()

# --- Ficha de la foto -------------------------------------------------------------

_EXIF_ORIENTACION: Final = 0x0112
_ORIENTACIONES_QUE_GIRAN: Final = frozenset({5, 6, 7, 8})  # intercambian ancho y alto
_NOMBRES_FORMATO: Final[Mapping[str, str]] = MappingProxyType(
    {"JPEG": "JPG", "MPO": "JPG", "PNG": "PNG", "WEBP": "WebP"}
)  # MPO: las fotos de varios cuadros de los teléfonos son JPEG con ese nombre en Pillow


@dataclass(frozen=True)
class FichaFoto:
    """Lo que el cuenco muestra de la foto cargada (guía §7, estado ``foto``).

    ``formato`` es el nombre para la persona ("JPG", "PNG", "WebP"; otro formato, el de
    Pillow en mayúsculas). ``ancho`` y ``alto`` ya tienen la orientación EXIF aplicada.
    ``nombre`` es un dato sin escapar.
    """

    nombre: str
    ancho: int
    alto: int
    formato: str


def ficha_foto(ruta: Path | str | None) -> FichaFoto | None:
    """Describe la foto ``ruta`` para la copia del cuenco, o ``None`` si no se puede leer.

    Sin foto (``None``, lo que Gradio entrega al vaciar el cuenco) también devuelve
    ``None``. No valida: rechazar un formato, un tamaño o un archivo dañado es trabajo
    de ``entrada.cargar_imagen``, que lo dice al convertir. Solo lee la cabecera.
    """
    if ruta is None:
        return None
    ruta = Path(ruta)
    try:
        with Image.open(ruta) as imagen:
            ancho, alto = imagen.size
            formato = imagen.format or ""
            orientacion = _orientacion_exif(imagen)
    except (OSError, ValueError, Image.DecompressionBombError):
        # Pillow informa un archivo inexistente, una carpeta, un archivo vacío y un
        # formato desconocido con OSError (UnidentifiedImageError lo es).
        return None
    if orientacion in _ORIENTACIONES_QUE_GIRAN:
        ancho, alto = alto, ancho  # el tamaño que ve la persona (B2)
    return FichaFoto(
        nombre=ruta.name,
        ancho=ancho,
        alto=alto,
        formato=_NOMBRES_FORMATO.get(formato, formato.upper()),
    )


def _orientacion_exif(imagen: Image.Image) -> int | None:
    try:
        orientacion = imagen.getexif().get(_EXIF_ORIENTACION)
    except Exception:  # noqa: BLE001 — metadato opcional, como en entrada._decodificar
        return None  # un EXIF ilegible no impide mostrar la ficha
    return orientacion if isinstance(orientacion, int) else None


# --- Formato de números y textos (B18) --------------------------------------------


def _miles(numero: int) -> str:
    """20000 → "20 000" (espacio común, como la maqueta y las specs)."""
    return f"{numero:,}".replace(",", " ")


def _decimal(valor: float, decimales: int = 2) -> str:
    """0.84 → "0,84" (coma decimal)."""
    return f"{valor:.{decimales}f}".replace(".", ",")


def _tiempo(segundos: float) -> str:
    """42.3 → "42,3 s"; desde los 60 s, minutos y segundos enteros: "3 min 12 s"."""
    if round(segundos, 1) < 60:
        return f"{_decimal(segundos, 1)} s"
    minutos, resto = divmod(round(segundos), 60)
    return f"{minutos} min {resto} s"


# Un mensaje de ErrorEntrada empieza con el nombre de la foto ("foto.bmp: formato no
# admitido…"), un dato del usuario que no se puede cambiar de mayúsculas. Los demás
# mensajes que traen una ruta ("falta el archivo de modelo C:\…") no empiezan con ella.
_EMPIEZA_CON_NOMBRE: Final = re.compile(r"[^:/\\]*\.[A-Za-z0-9]{1,5}: ")  # el nombre base: sin ruta


def _con_mayuscula(texto: str) -> str:
    """La web pone mayúscula inicial a los mensajes al mostrarlos (design §2.5)."""
    if _EMPIEZA_CON_NOMBRE.match(texto):
        return texto
    return texto[:1].upper() + texto[1:]


# --- Entorno ----------------------------------------------------------------------


def html_entorno(dispositivo: Dispositivo, estado: EstadoModelos) -> str:
    """La ficha de entorno de la marca: dispositivo, conexión y motor (RF-10, RNF-01).

    Sin CUDA el dispositivo dice "CPU, sin GPU CUDA" y lleva ``es-aviso``; con archivos
    de modelo faltantes, el motor lo dice con palabras. La cinta con la ruta que falta
    es de ``html_cinta`` (el estado de los modelos solo se mira, no se carga nada).
    """
    if dispositivo == "cuda":
        celda_dispositivo = "<dd>GPU CUDA</dd>"
    else:
        celda_dispositivo = '<dd class="es-aviso">CPU, sin GPU CUDA</dd>'
    faltan = len(estado.faltantes)
    if faltan == 0:
        celda_motor = "<dd>TripoSR, licencia MIT</dd>"
    else:
        frase = "falta 1 archivo" if faltan == 1 else f"faltan {faltan} archivos"
        celda_motor = f'<dd class="es-aviso">TripoSR: {frase} de modelo</dd>'
    return (
        '<section aria-label="Entorno de ejecución"><dl class="ficha">'
        f"<div><dt>Dispositivo</dt>{celda_dispositivo}</div>"
        "<div><dt>Conexión</dt><dd>No hace falta</dd></div>"
        f"<div><dt>Motor</dt>{celda_motor}</div>"
        "</dl></section>"
    )


# --- Etapas y veta de oro ---------------------------------------------------------

_Estado = Literal["hecha", "actual", "pendiente", "error"]
_TEXTO_ESTADO: Final[Mapping[_Estado, str]] = MappingProxyType(
    {"hecha": "completada", "actual": "en curso", "pendiente": "pendiente", "error": "falló"}
)  # el estado también en texto, no solo en color (guía §8)

# La veta es una curva en un viewBox de 1000 × 120 que se estira a lo ancho de la losa
# (``preserveAspectRatio="none"``). 120 es ``--banda-veta`` de tokens.css, así 1 unidad
# de alto es 1 px. Los nodos van en otro ``svg`` sin viewBox y se ubican con porcentajes,
# para que sigan siendo círculos cuando la losa cambia de ancho.
_ANCHO_VETA: Final = 1000.0
_ALTO_VETA: Final = 120.0
_MARGEN_VETA: Final = 20.0
_ALTURAS_VETA: Final = (44.0, 36.0, 50.0, 41.0, 52.0, 38.0, 47.0, 55.0, 40.0, 49.0, 35.0, 51.0, 44.0)
_POSICION_NODOS: Final = tuple(5.0 + 90.0 * i / (len(ETAPAS) - 1) for i in range(len(ETAPAS)))
"""Dónde cae cada etapa a lo ancho, en %: 5, 27,5, 50, 72,5 y 95."""
_FRACCIONES_RAMA: Final = (0.38, 0.62, 0.86)  # largo de la veta donde nace cada rama
_PASOS_RAMA: Final = ((12.0, 6.0), (17.0, 9.0), (13.0, 5.0), (19.0, 8.0))  # (dx, dy)
_MUESTRAS_POR_TRAMO: Final = 40
_Punto = tuple[float, float]


class _Veta(NamedTuple):
    camino: str  # la curva, en el viewBox
    nodos: tuple[tuple[float, float, float], ...]  # (x %, y %, fracción del largo)
    ramas: tuple[str, ...]  # grietas cortas que se llenan al terminar


def _tramos(puntos: list[_Punto]) -> Iterator[tuple[_Punto, _Punto, _Punto, _Punto]]:
    """Los tramos Bézier cúbicos de la curva Catmull-Rom por ``puntos`` (como la maqueta)."""
    ultimo = len(puntos) - 1
    for i in range(ultimo):
        p0, p1, p2, p3 = puntos[max(i - 1, 0)], puntos[i], puntos[i + 1], puntos[min(i + 2, ultimo)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        yield p1, c1, c2, p2


def _trazo(puntos: list[_Punto]) -> str:
    """El atributo ``d`` de una curva por ``puntos``."""
    d = f"M{puntos[0][0]:.1f} {puntos[0][1]:.1f}"
    for _, c1, c2, fin in _tramos(puntos):
        d += f" C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {fin[0]:.1f} {fin[1]:.1f}"
    return d


def _muestrear(puntos: list[_Punto]) -> list[tuple[float, float, float]]:
    """Puntos de la curva como (x, y, largo acumulado)."""
    muestras = [(puntos[0][0], puntos[0][1], 0.0)]
    for p1, c1, c2, p2 in _tramos(puntos):
        for k in range(1, _MUESTRAS_POR_TRAMO + 1):
            t = k / _MUESTRAS_POR_TRAMO
            u = 1 - t
            x = u**3 * p1[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * p2[0]
            y = u**3 * p1[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * p2[1]
            xa, ya, largo = muestras[-1]
            muestras.append((x, y, largo + math.hypot(x - xa, y - ya)))
    return muestras


def _interpolar(
    muestras: list[tuple[float, float, float]], eje: int, valor: float
) -> tuple[float, ...]:
    """La muestra de la curva con ``muestras[i][eje] == valor``, interpolada."""
    for anterior, siguiente in zip(muestras, muestras[1:], strict=False):
        if siguiente[eje] >= valor:
            tramo = siguiente[eje] - anterior[eje]
            t = (valor - anterior[eje]) / tramo if tramo else 0.0
            return tuple(a + (s - a) * t for a, s in zip(anterior, siguiente, strict=True))
    return muestras[-1]


def _construir_veta() -> _Veta:
    paso = (_ANCHO_VETA - 2 * _MARGEN_VETA) / (len(_ALTURAS_VETA) - 1)
    puntos = [(_MARGEN_VETA + i * paso, y) for i, y in enumerate(_ALTURAS_VETA)]
    muestras = _muestrear(puntos)
    total = muestras[-1][2]
    nodos = []
    for porcentaje in _POSICION_NODOS:
        _, y, largo = _interpolar(muestras, 0, porcentaje * _ANCHO_VETA / 100)
        nodos.append((porcentaje, y / _ALTO_VETA * 100, largo / total))
    ramas = []
    for k, fraccion in enumerate(_FRACCIONES_RAMA):
        x, y, _ = _interpolar(muestras, 2, fraccion * total)
        sentido = 1.0 if k % 2 else -1.0  # alternan hacia arriba y hacia abajo
        rama = [(x, y)]
        for dx, dy in _PASOS_RAMA:
            x, y = x + dx, y + sentido * dy
            rama.append((x, y))
        ramas.append(_trazo(rama))
    return _Veta(_trazo(puntos), tuple(nodos), tuple(ramas))


_VETA: Final = _construir_veta()


def _estados_etapas(
    actual: Etapa | None, fallida: Etapa | None, completa: bool
) -> tuple[tuple[_Estado, ...], float]:
    """El estado de cada etapa y cuánto de la veta se llenó de oro (de 0 a 1)."""
    cantidad = len(ETAPAS)
    if fallida is not None:
        k = ETAPAS.index(fallida)
        estados: tuple[_Estado, ...] = ("hecha",) * k + ("error",) + ("pendiente",) * (cantidad - k - 1)
        return estados, _VETA.nodos[k - 1][2] if k else 0.0  # el oro llega hasta la última hecha
    if completa:
        return ("hecha",) * cantidad, 1.0
    if actual is not None:
        k = ETAPAS.index(actual)
        estados = ("hecha",) * k + ("actual",) + ("pendiente",) * (cantidad - k - 1)
        return estados, _VETA.nodos[k][2]
    return ("pendiente",) * cantidad, 0.0


def html_etapas(actual: Etapa | None, fallida: Etapa | None = None, *, completa: bool = False) -> str:
    """La veta de oro y la lista de etapas, cada una con su estado en texto (RF-08).

    Cada etapa dice "completada", "en curso", "pendiente" o "falló" en texto oculto, no
    solo con el color del nodo (guía §8), y la que está en curso lleva
    ``aria-current="step"``. La veta es decorativa (``aria-hidden``).

    - ``actual``: la etapa en curso; las anteriores quedan completadas y las siguientes
      pendientes. ``None`` sin conversión en marcha.
    - ``fallida``: la etapa que falló; las anteriores quedan completadas, las siguientes
      pendientes y el nodo se marca en rojo. Manda sobre ``actual``: el generador llega
      a ``EventoFallo`` con la última etapa anunciada como actual.
    - ``completa``: las cinco completadas y las ramas de oro llenas (estado ``listo``).
      Es una ampliación de la firma de design §3.5, solo por nombre: ``actual`` no puede
      decir "todas hechas". Manda sobre ``actual`` y cede ante ``fallida``.
    """
    estados, oro = _estados_etapas(actual, fallida, completa)
    terminada = all(estado == "hecha" for estado in estados)
    veta = [
        '<div class="veta" aria-hidden="true"><svg focusable="false">',
        f'<svg viewBox="0 0 {_ANCHO_VETA:g} {_ALTO_VETA:g}" preserveAspectRatio="none" '
        'width="100%" height="100%" overflow="visible">',
        f'<path class="grieta" d="{_VETA.camino}"/>',
        f'<path class="oro" d="{_VETA.camino}" pathLength="1" stroke-dasharray="1" '
        f'stroke-dashoffset="{1 - oro:.4f}"/>',
    ]
    for rama in _VETA.ramas:
        veta.append(f'<path class="rama-grieta" d="{rama}"/>')
        veta.append(
            f'<path class="rama" d="{rama}" pathLength="1" stroke-dasharray="1" '
            f'stroke-dashoffset="{0 if terminada else 1}"/>'
        )
    veta.append("</svg>")
    for (x, y, _), estado in zip(_VETA.nodos, estados, strict=True):
        posicion = f'cx="{x:g}%" cy="{y:.2f}%"'
        veta.append(
            f'<g class="nodo-g" data-e="{estado}">'
            f'<circle class="nodo-halo" {posicion} r="10"/><circle class="nodo" {posicion} r="4"/></g>'
        )
    veta.append("</svg></div>")

    lista = ['<ol class="etapas" aria-label="Etapas de la conversión">']
    for (x, _, _), etapa, estado in zip(_VETA.nodos, ETAPAS, estados, strict=True):
        # La etiqueta se acota a 70 px de cada borde, como en la maqueta, para no salirse de la losa.
        lista.append(
            f'<li data-e="{estado}" style="--x:{x:g};left:clamp(70px,{x:g}%,calc(100% - 70px))"'
            + (' aria-current="step"' if estado == "actual" else "")
            + f'>{NOMBRES_ETAPA[etapa]}<span class="visually-hidden">: {_TEXTO_ESTADO[estado]}</span></li>'
        )
    lista.append("</ol>")
    return "".join(veta + lista)


# --- Resumen ----------------------------------------------------------------------

_SIN_DATO: Final = '<dd data-vacio=""><span class="visually-hidden">Sin dato</span></dd>'
_NOMBRES_DISPOSITIVO: Final[Mapping[Dispositivo, str]] = MappingProxyType(
    {"cpu": "CPU", "cuda": "GPU CUDA"}
)


def html_resumen(r: Resultado | None) -> str:
    """Las cuatro cifras del resultado: triángulos, dimensiones, dispositivo y tiempo.

    Con coma decimal y espacio de miles, como la maqueta (B18). Sin resultado, cada
    cifra queda vacía (la raya fina de la guía §7). Si la conversión dio avisos, los
    deja a la vista debajo, porque el aviso emergente de Gradio desaparece (§6.7).
    """
    if r is None:
        celdas = [_SIN_DATO] * 4
    else:
        dimensiones = " × ".join(_decimal(d) for d in r.dimensiones)
        celdas = [
            f"<dd>{_miles(r.triangulos)}</dd>",
            f"<dd>{dimensiones}<small>m</small></dd>",
            f"<dd>{_NOMBRES_DISPOSITIVO[r.dispositivo]}</dd>",
            f"<dd>{_tiempo(r.tiempos.total)}</dd>",
        ]
    titulos = ("Triángulos", "Dimensiones", "Dispositivo", "Tiempo")
    cifras = "".join(f"<div><dt>{t}</dt>{c}</div>" for t, c in zip(titulos, celdas, strict=True))
    html = f'<dl class="cifras">{cifras}</dl>'
    if r is not None and r.avisos:
        avisos = "".join(f"<li>{escape(_con_mayuscula(a.texto))}</li>" for a in r.avisos)
        html += f'<ul class="nota" aria-label="Avisos de la conversión">{avisos}</ul>'
    return html


# --- Cinta ------------------------------------------------------------------------

_ROL_CINTA: Final[Mapping[str, str]] = MappingProxyType({"aviso": "status", "error": "alert"})


def html_cinta(tipo: Literal["aviso", "error"], texto: str) -> str:
    """Una cinta de aviso (CPU) o de error en la losa del modelo (RF-08, RF-10).

    El aviso es un ``role="status"`` y el error un ``role="alert"``, así el lector de
    pantalla los anuncia. El texto se escapa y recibe su mayúscula inicial. En el aviso,
    el encabezado antes de los dos puntos va en negrita ("**Sin GPU CUDA:** se usa
    CPU…"); en el error, todo el mensaje ocupa el lugar del título. Sin texto no hay
    cinta: devuelve ``""``. El botón "Elegir otra foto" no va aquí: es un ``gr.Button``
    de ``app.py``, porque un ``<button>`` suelto en ``gr.HTML`` no tiene evento.
    """
    if tipo not in _ROL_CINTA:
        raise ValueError(f"tipo de cinta desconocido: {tipo!r}; usa 'aviso' o 'error'")
    texto = texto.strip()
    if not texto:
        return ""
    texto = _con_mayuscula(texto)
    if tipo == "error":
        cuerpo = f"<strong>{escape(texto)}</strong>"
    else:
        encabezado, separador, resto = texto.partition(": ")
        cuerpo = f"<strong>{escape(encabezado)}:</strong> {escape(resto)}" if separador else escape(texto)
    return f'<div class="cinta cinta--{tipo}" role="{_ROL_CINTA[tipo]}"><p>{cuerpo}</p></div>'


# --- Losa del modelo, ficha de la foto y anuncio (tarea 7.4) ----------------------

HTML_VACIO: Final = (
    '<div class="vacio"><p class="vacio-titulo">Tu foto,<span>hecha pieza.</span></p>'
    "<p>El modelo aparece aquí, de pie y a escala, listo para Blender, un motor de juego "
    "o la web.</p></div>"
)
"""El lugar del título en la losa del modelo, sin conversión (estados ``inicio`` y ``foto``)."""


def html_en_curso(etapa: Etapa) -> str:
    """El nombre de la etapa en grande y "Etapa k de 5", mientras convierte (guía §7).

    Es ``aria-hidden``: el anuncio de ``app.py`` y la lista de ``html_etapas`` ya lo dicen.
    """
    return (
        '<div class="en-curso" aria-hidden="true">'
        f'<p class="en-curso-nombre">{NOMBRES_ETAPA[etapa]}</p>'
        f'<p class="en-curso-paso">{texto_paso(etapa)}</p></div>'
    )


def texto_paso(etapa: Etapa) -> str:
    """El paso de ``etapa`` en el orden de ``ETAPAS``: "Etapa 2 de 5"."""
    return f"Etapa {ETAPAS.index(etapa) + 1} de {len(ETAPAS)}"


def html_ficha(ficha: FichaFoto | None) -> str:
    """La ficha de la foto cargada, debajo de la copia del cuenco: nombre, tamaño y formato.

    Con espacio de miles (B18): "6 000 × 4 000 px". Sin ficha (cuenco vacío o un archivo
    que no se pudo leer) devuelve ``""``.
    """
    if ficha is None:
        return ""
    return (
        f'<p class="ficha-foto"><b>{escape(ficha.nombre)}</b> '
        f'<span class="medida">{_miles(ficha.ancho)} × {_miles(ficha.alto)} px</span> '
        f'<span class="medida">{escape(ficha.formato)}</span></p>'
    )


def html_anuncio(texto: str) -> str:
    """El anuncio para el lector de pantalla (guía §8): texto oculto en un ``aria-live``."""
    return f'<p class="visually-hidden" aria-live="polite">{escape(texto)}</p>'


def texto_para_persona(texto: str) -> str:
    """Un mensaje del núcleo listo para mostrar: sin espacios de más y con mayúscula inicial.

    Es lo que hacen ``html_cinta`` y ``html_resumen`` con su texto; ``app.py`` lo usa en
    los avisos emergentes (``gr.Warning``) y en el anuncio. No escapa.
    """
    return _con_mayuscula(texto.strip())


def texto_listo(r: Resultado) -> str:
    """El anuncio del final de una conversión, como en la maqueta (B18)."""
    return (
        f"Modelo listo: {_miles(r.triangulos)} triángulos. "
        "Los cuatro archivos se pueden descargar."
    )
