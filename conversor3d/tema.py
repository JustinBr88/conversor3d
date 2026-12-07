"""Tema de la web: lee ``tokens.css`` y arma el tema de Gradio (tarea 7.1, design A20 y §6.7).

Spec interfaz-web (RF-08) y guía de estilo §2 a §5 y §10. ``tokens.css`` es la fuente
única de colores, tipos y medidas: este módulo no copia ningún valor, solo dice qué
token alimenta cada variable de Gradio (``MAPA_VARIABLES``). El resto del aspecto (losas,
junta, vetas, veta de oro, bizcocho, azulejos y cintas) está en ``app.css``, que usa
solo ``var(--…)``.

Núcleo puro: ``re``, sin E/S y sin gradio a nivel de módulo (RNF-05). ``construir_tema``
lo importa adentro: importarlo tarda 17 a 31 s y ``test_humo`` exige que importar el
paquete no lo cargue.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    import gradio as gr

__all__ = [
    "MAPA_VARIABLES",
    "SIN_VERSION_OSCURA",
    "construir_tema",
    "familias",
    "leer_tokens",
    "variables_tema",
]

# --- De qué token sale cada variable de Gradio (design §6.7) -----------------------

# Variable de Gradio → token de ``tokens.css`` (empieza con "--") o valor literal
# (lo que no empieza con "--"). Los nombres de la tabla de §6.7 y el resto están
# verificados contra Gradio 6.17.3 (``docs/compatibilidad.md``, sección 7.1).
MAPA_VARIABLES: Final[Mapping[str, str]] = MappingProxyType(
    {
        # Pared y losas: porcelana honda de fondo, porcelana en cada bloque, sin borde.
        "body_background_fill": "--porcelana-honda",
        "block_background_fill": "--porcelana",
        "block_border_width": "0px",
        "block_radius": "--radius-card",
        "layout_gap": "--junta-ancho",  # la junta es el gap entre losas
        # Botón primario: esmalte de cobalto; el texto siempre de porcelana.
        "button_primary_background_fill": "--esmalte-cobalto",
        "button_primary_background_fill_hover": "--esmalte-cobalto-vivo",
        "button_primary_text_color": "--porcelana",
        "button_primary_text_color_hover": "--porcelana",
        "button_primary_shadow": "--sombra-boton",
        # Acentos, tinta y campos.
        "slider_color": "--cobalto",
        "color_accent": "--cobalto",
        "body_text_color": "--grafito",
        "body_text_color_subdued": "--grafito-3",
        "input_background_fill": "--porcelana-honda",
        "input_border_color": "--borde-campo",
        "input_radius": "--radius-campo",
    }
)

# Variables que Gradio 6.17.3 define sin versión ``_dark`` (radios, medidas): no hay
# nada que repetir. Una prueba lo compara con la firma de ``Base.set``, así que si una
# versión nueva suma un ``_dark`` a alguna, la prueba avisa.
SIN_VERSION_OSCURA: Final = frozenset({"block_radius", "color_accent", "input_radius", "layout_gap"})

_SUFIJO_OSCURO: Final = "_dark"
_IMPORTANTE: Final = re.compile(r"\s*!\s*important\s*$", re.I)
# Gradio lee "*nombre" dentro de un valor como referencia a otra variable del tema.
_REFERENCIA_GRADIO: Final = re.compile(r"\*\w")


# --- Lectura de tokens.css ---------------------------------------------------------


def leer_tokens(css: str) -> dict[str, str]:
    """Lee las custom properties de ``css`` y devuelve ``{"--nombre": valor}`` ya resuelto.

    Cada ``var(--otro)`` (también encadenados, o dentro de ``color-mix()`` y
    ``linear-gradient()``) se reemplaza por el valor del token que nombra; si el token
    no existe, por el respaldo de ``var(--otro, respaldo)``. Los valores salen con los
    espacios normalizados.

    No evalúa selectores ni ``@media``: aplana todas las declaraciones ``--x: …`` del
    texto, y si un token se repite gana la última, como en la cascada de un solo
    selector. Los comentarios se ignoran.

    Raises:
        ValueError: ``var()`` sin cerrar, un token que no existe y no tiene respaldo, o
            una referencia circular. Son defectos de ``tokens.css``: la app los
            registra y arranca con el tema por defecto de Gradio.
    """
    crudos: dict[str, str] = {}
    for sentencia in _sentencias(_sin_comentarios(css)):
        nombre, dos_puntos, valor = sentencia.partition(":")
        nombre = nombre.strip()
        if dos_puntos and nombre.startswith("--") and len(nombre) > 2:
            crudos[nombre] = " ".join(_IMPORTANTE.sub("", valor).split())
    resueltos: dict[str, str] = {}
    for nombre in crudos:
        _resolver_token(nombre, crudos, resueltos, ())
    return {nombre: resueltos[nombre] for nombre in crudos}


def familias(valor: str) -> list[str]:
    """Separa un token ``--font-*`` en sus familias, sin comillas: ``'"A B", serif'`` → ``['A B', 'serif']``.

    Son nombres de texto: Gradio los trata como fuentes del sistema, y ``GoogleFont``
    las bajaría de internet (guía §10, RNF-01). Las comas dentro de comillas no separan.
    """
    partes: list[str] = []
    actual: list[str] = []
    comilla = ""
    for c in valor:
        if comilla:
            comilla = "" if c == comilla else comilla
        elif c in "\"'":
            comilla = c
        elif c == ",":
            partes.append("".join(actual))
            actual = []
            continue
        actual.append(c)
    partes.append("".join(actual))
    nombres = (p.strip().strip("\"'").strip() for p in partes)
    return [n for n in nombres if n]


def variables_tema(t: dict[str, str]) -> dict[str, str]:
    """Variable de Gradio → valor, con los tokens de ``t`` ya resueltos y cada una repetida en ``_dark``.

    ``t`` es lo que devuelve ``leer_tokens``. Cada variable de ``MAPA_VARIABLES`` lleva
    su par ``<variable>_dark`` con el mismo valor, salvo las de ``SIN_VERSION_OSCURA``,
    que Gradio no tiene en oscuro. Con el mismo valor en claro y en oscuro, la página no
    cambia con el modo del sistema (A20; ``app.css`` fija además ``color-scheme: light``).

    Raises:
        ValueError: ``t`` no tiene un token que el mapa necesita (nombra el token y la
            variable).
    """
    variables: dict[str, str] = {}
    for variable, origen in MAPA_VARIABLES.items():
        valor = _token(t, origen, variable) if origen.startswith("--") else origen
        if _REFERENCIA_GRADIO.search(valor):
            raise ValueError(
                f"el valor de {origen} para la variable de Gradio {variable} tiene un "
                f"'*' pegado a una palabra, que Gradio lee como referencia a otra variable: {valor!r}"
            )
        variables[variable] = valor
        if variable not in SIN_VERSION_OSCURA:
            variables[variable + _SUFIJO_OSCURO] = valor
    return variables


def construir_tema(t: dict[str, str]) -> gr.themes.Base:
    """Arma ``gr.themes.Base(...).set(...)`` con las fuentes y las variables de ``t``.

    Importa gradio acá adentro (A20, RNF-05). ``font`` y ``font_mono`` salen de
    ``--font-body`` y ``--font-outlier``, y las demás variables de ``variables_tema``.
    Además repite en oscuro las variables de Gradio que el mapa no toca: el tema base
    trae 84 con valores oscuros propios, y sin esto los componentes que ``app.css`` no
    re-estila se verían oscuros con el sistema en modo oscuro.

    Raises:
        ValueError: faltan en ``t`` los tokens de fuente o los que pide el mapa, un token
            de fuente no nombra ninguna familia, o un valor tiene un ``*`` pegado a una palabra.
    """
    import gradio as gr  # adentro a propósito: ver el docstring del módulo

    tema = gr.themes.Base(
        font=_familias_de(t, "--font-body", "font"),
        font_mono=_familias_de(t, "--font-outlier", "font_mono"),
    ).set(**variables_tema(t))
    return tema.set(**_iguales_en_oscuro(tema))


# --- Internos ----------------------------------------------------------------------


def _token(t: Mapping[str, str], nombre: str, variable: str) -> str:
    try:
        return t[nombre]
    except KeyError:
        raise ValueError(
            f"falta el token {nombre} en tokens.css (lo pide la variable de Gradio {variable})"
        ) from None


def _familias_de(t: Mapping[str, str], nombre: str, variable: str) -> list[str]:
    lista = familias(_token(t, nombre, variable))
    if not lista:
        raise ValueError(f"el token {nombre} no nombra ninguna familia de fuente")
    return lista


def _iguales_en_oscuro(tema: gr.themes.Base) -> dict[str, str]:
    """``<variable>_dark`` → el valor de ``<variable>``, para cada par que el tema ya tiene."""
    propias = vars(tema)
    return {
        nombre: propias[nombre[: -len(_SUFIJO_OSCURO)]]
        for nombre in propias
        if not nombre.startswith("_")
        and nombre.endswith(_SUFIJO_OSCURO)
        and propias.get(nombre[: -len(_SUFIJO_OSCURO)]) is not None
    }


def _sin_comentarios(css: str) -> str:
    salida: list[str] = []
    i = 0
    while i < len(css):
        if css.startswith("/*", i):
            fin = css.find("*/", i + 2)
            if fin == -1:
                break  # comentario sin cerrar: lo que sigue es comentario
            i = fin + 2
        else:
            salida.append(css[i])
            i += 1
    return "".join(salida)


def _sentencias(css: str) -> Iterator[str]:
    """Parte el CSS en ``;``, ``{`` y ``}`` que estén fuera de paréntesis y de comillas."""
    actual: list[str] = []
    profundidad = 0
    comilla = ""
    for c in css:
        if comilla:
            comilla = "" if c == comilla else comilla
        elif c in "\"'":
            comilla = c
        elif c == "(":
            profundidad += 1
        elif c == ")":
            profundidad = max(0, profundidad - 1)
        elif profundidad == 0 and c in ";{}":
            yield "".join(actual).strip()
            actual = []
            continue
        actual.append(c)
    yield "".join(actual).strip()


def _resolver_token(
    nombre: str, crudos: Mapping[str, str], resueltos: dict[str, str], pila: tuple[str, ...]
) -> str:
    if nombre in resueltos:
        return resueltos[nombre]
    if nombre in pila:
        ciclo = " → ".join((*pila[pila.index(nombre) :], nombre))
        raise ValueError(f"referencia circular entre tokens: {ciclo}")
    resueltos[nombre] = _resolver_valor(crudos[nombre], crudos, resueltos, (*pila, nombre), nombre)
    return resueltos[nombre]


def _resolver_valor(
    valor: str,
    crudos: Mapping[str, str],
    resueltos: dict[str, str],
    pila: tuple[str, ...],
    token: str,
) -> str:
    """Reemplaza cada ``var(--x[, respaldo])`` de ``valor`` por su valor resuelto."""
    salida: list[str] = []
    i = 0
    while (j := valor.find("var(", i)) != -1:
        if j and (valor[j - 1].isalnum() or valor[j - 1] in "-_"):  # p. ej. "invar(": no es var()
            salida.append(valor[i : j + 4])
            i = j + 4
            continue
        fin = _cierre(valor, j + 3, token)
        nombre, _, respaldo = valor[j + 4 : fin].partition(",")
        nombre = nombre.strip()
        salida.append(valor[i:j])
        if nombre in crudos:
            salida.append(_resolver_token(nombre, crudos, resueltos, pila))
        elif respaldo.strip():
            salida.append(_resolver_valor(respaldo.strip(), crudos, resueltos, pila, token))
        else:
            raise ValueError(f"el token {token} usa {nombre}, que no está en tokens.css")
        i = fin + 1
    salida.append(valor[i:])
    return "".join(salida)


def _cierre(texto: str, abre: int, token: str) -> int:
    """Índice del ``)`` que cierra el ``(`` de ``texto[abre]``."""
    profundidad = 0
    for i in range(abre, len(texto)):
        if texto[i] == "(":
            profundidad += 1
        elif texto[i] == ")":
            profundidad -= 1
            if profundidad == 0:
                return i
    raise ValueError(f"el token {token} tiene un var() sin cerrar: {texto!r}")
