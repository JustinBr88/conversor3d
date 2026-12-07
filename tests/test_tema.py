"""Pruebas del tema de la web (tarea 7.1, spec interfaz-web · RF-08, design A20 y §6.7).

Leen el ``tokens.css`` real del repo (``docs/diseno/interfaz/tokens.css``): es la
fuente única del tema, así que lo que se prueba es que ``tema.py`` y ``app.css`` la
sigan y no la copien. Los casos mínimos de ``leer_tokens`` usan un CSS escrito en la
prueba.

Solo una prueba importa gradio (``test_construir_tema_con_gradio``): importarlo tarda
17 a 31 s. Las demás corren sin él (RNF-05); otra prueba verifica, en un proceso
aparte, que importar ``conversor3d.tema`` no lo carga.
"""

from __future__ import annotations

import inspect
import re
import subprocess
import sys
from pathlib import Path

import pytest

from conversor3d.tema import (
    MAPA_VARIABLES,
    SIN_VERSION_OSCURA,
    familias,
    leer_tokens,
    variables_tema,
)

RAIZ = Path(__file__).resolve().parents[1]
RUTA_TOKENS = RAIZ / "docs" / "diseno" / "interfaz" / "tokens.css"
RUTA_APP_CSS = RAIZ / "app.css"


@pytest.fixture(scope="module")
def tokens() -> dict[str, str]:
    return leer_tokens(RUTA_TOKENS.read_text(encoding="utf-8"))


# --- leer_tokens: casos mínimos --------------------------------------------------


def test_leer_tokens_toma_nombre_y_valor_y_ordena_los_espacios():
    css = ":root {\n  --a:   1px;\n  --b : 2px   solid\n   red ;\n}"
    assert leer_tokens(css) == {"--a": "1px", "--b": "2px solid red"}


def test_leer_tokens_ignora_los_comentarios_y_lo_que_no_es_un_token():
    css = """
    /* --falso: 9px; */
    @import url("./otro.css");
    .caja { color: red; --propio: 3px; }
    :root { --real: 4px; /* --otro: 5px; */ }
    """
    assert leer_tokens(css) == {"--propio": "3px", "--real": "4px"}


def test_leer_tokens_resuelve_var_encadenadas():
    css = ":root { --c: var(--b); --b: var(--a); --a: #123456; }"
    assert leer_tokens(css) == {"--a": "#123456", "--b": "#123456", "--c": "#123456"}


def test_leer_tokens_resuelve_var_dentro_de_funciones_anidadas():
    css = """:root {
      --a: #111111; --b: #222222;
      --g: linear-gradient(180deg, color-mix(in srgb, var(--a) 65%, transparent) 0%, var(--b) 100%);
    }"""
    assert leer_tokens(css)["--g"] == (
        "linear-gradient(180deg, color-mix(in srgb, #111111 65%, transparent) 0%, #222222 100%)"
    )


def test_leer_tokens_usa_el_respaldo_solo_si_el_token_no_existe():
    css = ":root { --a: 1px; --x: var(--a, 9px); --y: var(--falta, rgb(1 2 3)); }"
    assert leer_tokens(css) == {"--a": "1px", "--x": "1px", "--y": "rgb(1 2 3)"}


def test_leer_tokens_gana_la_ultima_declaracion_repetida():
    assert leer_tokens(":root { --a: 1px; } .x { --a: 2px; }") == {"--a": "2px"}


def test_leer_tokens_acepta_la_ultima_declaracion_sin_punto_y_coma():
    assert leer_tokens(":root { --a: 1px; --b: var(--a) }") == {"--a": "1px", "--b": "1px"}


def test_leer_tokens_no_corta_en_punto_y_coma_dentro_de_comillas_ni_parentesis():
    css = ':root { --u: url("data:image/svg+xml;utf8,<svg/>"); --f: "A;B", serif; --z: 1px; }'
    assert leer_tokens(css) == {
        "--u": 'url("data:image/svg+xml;utf8,<svg/>")',
        "--f": '"A;B", serif',
        "--z": "1px",
    }


@pytest.mark.parametrize("sufijo", ["!important", " ! important", " !IMPORTANT "])
def test_leer_tokens_quita_el_important(sufijo):
    assert leer_tokens(f":root {{ --a: 1px {sufijo}; --b: 2px; }}") == {"--a": "1px", "--b": "2px"}


def test_leer_tokens_nombra_el_token_que_no_existe():
    with pytest.raises(ValueError, match=r"--falta"):
        leer_tokens(":root { --a: var(--falta); }")


def test_leer_tokens_detecta_las_referencias_circulares():
    with pytest.raises(ValueError, match="circular"):
        leer_tokens(":root { --a: var(--b); --b: var(--a); }")


def test_leer_tokens_rechaza_un_var_sin_cerrar():
    with pytest.raises(ValueError, match="--a"):
        leer_tokens(":root { --a: var(--b; }")


# --- leer_tokens: el tokens.css real ---------------------------------------------


def test_los_tokens_reales_vienen_todos_resueltos(tokens):
    assert "--porcelana" in tokens
    assert [n for n, v in tokens.items() if "var(" in v] == []


def test_los_tokens_reales_son_todos_los_declarados(tokens):
    css = re.sub(r"/\*.*?\*/", "", RUTA_TOKENS.read_text(encoding="utf-8"), flags=re.S)
    declarados = set(re.findall(r"(--[\w-]+)\s*:", css))
    assert set(tokens) == declarados
    assert len(tokens) > 100  # la lectura no se quedó en el primer bloque


def test_los_alias_de_hallmark_resuelven_al_color_de_marca(tokens):
    assert tokens["--porcelana"] == "#F6F8FB"  # guía §2: único valor fijo que se ancla acá
    assert tokens["--color-accent-ink"] == tokens["--porcelana"]
    assert tokens["--color-accent"] == tokens["--cobalto"]
    assert tokens["--color-paper-3"] == tokens["--cuarzo"]


def test_el_esmalte_de_cobalto_resuelve_los_tres_tonos(tokens):
    # Es el mismo degradado del boceto de la guía §10, ya sin var().
    assert tokens["--esmalte-cobalto"] == (
        f"linear-gradient(180deg, {tokens['--cobalto-luz']} 0%, "
        f"{tokens['--cobalto']} 55%, {tokens['--cobalto-hondo']} 100%)"
    )


# --- familias --------------------------------------------------------------------


def test_familias_separa_por_comas_y_quita_las_comillas():
    valor = '"Segoe UI Variable Text", "Segoe UI", ui-sans-serif, system-ui, sans-serif'
    assert familias(valor) == [
        "Segoe UI Variable Text",
        "Segoe UI",
        "ui-sans-serif",
        "system-ui",
        "sans-serif",
    ]


def test_familias_respeta_la_coma_dentro_de_comillas_y_los_espacios_sobrantes():
    assert familias("  'A, B' ,  Arial,, serif ") == ["A, B", "Arial", "serif"]


def test_familias_de_los_tokens_reales(tokens):
    cuerpo = familias(tokens["--font-body"])
    assert cuerpo[0] == "Segoe UI Variable Text"
    assert cuerpo[-1] == "sans-serif"
    assert familias(tokens["--font-outlier"])[0] == "Bahnschrift"
    assert all("var(" not in f and '"' not in f for f in cuerpo)


# --- variables_tema --------------------------------------------------------------

# Tabla de design §6.7 (variable de Gradio → token). Se repite acá a propósito: fija
# lo que el diseño aprobó, aunque MAPA_VARIABLES cambie.
TABLA_DISENO = {
    "body_background_fill": "--porcelana-honda",
    "block_background_fill": "--porcelana",
    "block_radius": "--radius-card",
    "button_primary_background_fill": "--esmalte-cobalto",
    "button_primary_text_color": "--porcelana",
    "slider_color": "--cobalto",
    "color_accent": "--cobalto",
    "body_text_color": "--grafito",
    "body_text_color_subdued": "--grafito-3",
    "input_background_fill": "--porcelana-honda",
    "input_border_color": "--borde-campo",
    "input_radius": "--radius-campo",
}


@pytest.mark.parametrize(("variable", "token"), sorted(TABLA_DISENO.items()))
def test_variables_tema_sigue_la_tabla_del_diseno(tokens, variable, token):
    assert variables_tema(tokens)[variable] == tokens[token]


def test_el_texto_del_boton_primario_sale_de_porcelana(tokens):
    variables = variables_tema(tokens)
    assert variables["button_primary_text_color"] == tokens["--porcelana"]
    assert variables["button_primary_text_color_dark"] == tokens["--porcelana"]
    assert variables["button_primary_text_color_hover"] == tokens["--porcelana"]


def test_el_borde_de_los_bloques_es_cero(tokens):
    variables = variables_tema(tokens)
    assert variables["block_border_width"] == "0px"
    assert variables["block_border_width_dark"] == "0px"


def test_la_junta_de_la_pared_sale_del_ancho_de_junta(tokens):
    assert variables_tema(tokens)["layout_gap"] == tokens["--junta-ancho"]


def test_cada_variable_tiene_su_par_oscuro_con_el_mismo_valor(tokens):
    variables = variables_tema(tokens)
    claras = [n for n in variables if not n.endswith("_dark")]
    assert set(claras) == set(MAPA_VARIABLES)
    for nombre in claras:
        if nombre in SIN_VERSION_OSCURA:
            assert f"{nombre}_dark" not in variables
        else:
            assert variables[f"{nombre}_dark"] == variables[nombre]
    assert all(n[: -len("_dark")] in variables for n in variables if n.endswith("_dark"))


def test_variables_tema_no_deja_ningun_var_sin_resolver(tokens):
    assert [n for n, v in variables_tema(tokens).items() if "var(" in v] == []


def _tokens_del_mapa() -> set[str]:
    return {origen for origen in MAPA_VARIABLES.values() if origen.startswith("--")}


def test_variables_tema_cambia_con_los_tokens_y_no_con_valores_propios():
    alternos = {token: f"valor{i}" for i, token in enumerate(sorted(_tokens_del_mapa()))}
    variables = variables_tema(alternos)
    for variable, origen in MAPA_VARIABLES.items():
        esperado = alternos[origen] if origen.startswith("--") else origen
        assert variables[variable] == esperado


def test_variables_tema_rechaza_un_asterisco_pegado_a_una_palabra(tokens):
    # Gradio lee "*12px" como referencia a una variable y lo reescribe en silencio.
    peligroso = dict(tokens, **{"--porcelana": "calc(2*12px)"})
    with pytest.raises(ValueError, match=r"block_background_fill.*\*"):
        variables_tema(peligroso)
    assert variables_tema(dict(tokens, **{"--porcelana": "calc(2 * 12px)"}))["block_background_fill"]


def test_variables_tema_nombra_el_token_y_la_variable_que_faltan(tokens):
    sin_porcelana = {n: v for n, v in tokens.items() if n != "--porcelana"}
    with pytest.raises(ValueError, match=r"--porcelana.*block_background_fill"):
        variables_tema(sin_porcelana)


# --- app.css ---------------------------------------------------------------------

_COLORES_CSS = frozenset(
    """aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue
    blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk
    crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki
    darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen
    darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue
    dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite
    gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki
    lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan
    lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen
    lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime limegreen linen
    magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen
    mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream
    mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
    palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum
    powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown
    seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen
    steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow
    yellowgreen""".split()
)
_HEX = re.compile(r"#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{4}|[0-9a-f]{3})(?![\w-])", re.I)
_FUNCION_COLOR = re.compile(r"(?<![\w-])(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\s*\(", re.I)
_PALABRA = re.compile(r"(?<![\w.#-])[a-z]+(?![\w-])", re.I)


def _sin_comentarios(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _colores_literales(css: str) -> list[str]:
    """Colores escritos a mano: hex, rgb()/hsl()/oklch()… y nombres como ``white``.

    ``transparent`` y ``currentColor`` no son un color de la paleta: se aceptan.
    """
    css = _sin_comentarios(css)
    nombres = [p for p in _PALABRA.findall(css) if p.lower() in _COLORES_CSS]
    return _HEX.findall(css) + _FUNCION_COLOR.findall(css) + nombres


def test_el_detector_de_colores_literales_ve_los_que_debe_y_deja_pasar_los_tokens():
    sucio = """
    a { color: #fff; }  b { color: #AABBCC11; }  c { color: rgb(0 0 0 / .2); }
    d { color: oklch(99% 0.005 250); }  e { background: white; }  f { fill: Red; }
    g { background: linear-gradient(red, var(--x)); }  h { border-color: hsl(10 20% 30%); }
    i { stroke: color(srgb 1 0 0); }
    """
    assert _colores_literales(sucio) == [
        "#fff", "#AABBCC11",  # hex
        "rgb(", "oklch(", "hsl(", "color(",  # funciones
        "white", "Red", "red",  # nombres
    ]  # fmt: skip
    limpio = """
    /* color: #fff; rgb(0 0 0); white */
    #cuenco, .cinta--error, .losa--modelo { color: var(--grafito); background: transparent; }
    .x { box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--cobalto) 22%, transparent); }
    .y { border-color: currentColor; background-color: var(--porcelana); content: ""; }
    .z { --tan-x: 1px; background: var(--tan-x); }
    """
    assert _colores_literales(limpio) == []


def test_app_css_existe_y_no_tiene_colores_literales():
    css = RUTA_APP_CSS.read_text(encoding="utf-8")
    assert css.strip(), "app.css está vacío"
    assert _colores_literales(css) == []


def test_app_css_fija_el_esquema_claro():
    css = _sin_comentarios(RUTA_APP_CSS.read_text(encoding="utf-8"))
    assert re.search(r"color-scheme\s*:\s*light\b", css)
    assert not re.search(r"color-scheme\s*:[^;}]*dark", css)


def test_app_css_solo_usa_tokens_que_existen(tokens):
    css = _sin_comentarios(RUTA_APP_CSS.read_text(encoding="utf-8"))
    propios = set(re.findall(r"(--[\w-]+)\s*:", css))  # custom properties de app.css
    usados = set(re.findall(r"var\(\s*(--[\w-]+)", css))
    assert usados, "app.css no usa ningún token"
    assert sorted(usados - set(tokens) - propios) == []


@pytest.mark.parametrize(
    "selector",
    [
        ".losa",  # losas
        "#pared",  # pared y junta
        ".losa--modelo",  # cuarzo con vetas
        ".losa--modelo::after",  # vetas del cuarzo (máscara de líneas con ruido)
        ".oro",  # veta de oro
        "#convertir.bizcocho",  # botón sin foto
        ".azulejo",  # archivos
        ".cinta--aviso",  # cintas
        ".cinta--error",
    ],
)
def test_app_css_trae_las_piezas_de_la_maqueta(selector):
    css = _sin_comentarios(RUTA_APP_CSS.read_text(encoding="utf-8"))
    # Entero: ".azulejo" no se cumple con ".azulejos" ni ".losa" con ".losa--modelo".
    assert re.search(rf"(?<![\w-]){re.escape(selector)}(?![\w-])", css)


def test_app_css_no_nombra_ninguna_familia_de_fuente():
    # Las familias viven en tokens.css (--font-*); app.css solo las usa con var().
    css = _sin_comentarios(RUTA_APP_CSS.read_text(encoding="utf-8"))
    assert "Segoe" not in css and "Bahnschrift" not in css and "Sitka" not in css


# --- importar el módulo no carga gradio ------------------------------------------


def test_importar_tema_no_carga_gradio():
    # En un proceso aparte, para que no influyan los módulos que ya cargó pytest.
    codigo = "import sys, conversor3d.tema; print('gradio' in sys.modules)"
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == "False"


# --- construir_tema: la única prueba que importa gradio ---------------------------


def test_construir_tema_con_gradio(tokens, monkeypatch):
    monkeypatch.setenv("GRADIO_ANALYTICS_ENABLED", "False")
    import gradio as gr

    from conversor3d.tema import construir_tema

    tema = construir_tema(tokens)
    assert isinstance(tema, gr.themes.Base)

    # Fuentes: los nombres de tokens.css, como texto del sistema (sin GoogleFont).
    assert tema.font.startswith(familias(tokens["--font-body"])[0])
    assert tema.font_mono.startswith(familias(tokens["--font-outlier"])[0])
    assert not tema._stylesheets  # nada que bajar de internet (RNF-01)

    # Cada variable de variables_tema llegó al tema con su valor.
    for nombre, valor in variables_tema(tokens).items():
        assert getattr(tema, nombre) == valor, nombre
    assert tema.button_primary_text_color == tokens["--porcelana"]

    # Los nombres existen en esta versión de Gradio, y SIN_VERSION_OSCURA es justo
    # lo que ella no define con `_dark` (design §6.7: "cada variable en su _dark").
    parametros = inspect.signature(gr.themes.Base.set).parameters
    for nombre in MAPA_VARIABLES:
        assert nombre in parametros, nombre
        assert (f"{nombre}_dark" in parametros) == (nombre not in SIN_VERSION_OSCURA), nombre

    # Ni una variable del tema cambia con el modo oscuro: la página queda clara
    # aunque el sistema esté en oscuro (A20).
    propias = vars(tema)
    desiguales = [
        n
        for n in propias
        if n.endswith("_dark") and n[: -len("_dark")] in propias and propias[n] != propias[n[:-5]]
    ]
    assert desiguales == []

    # El tema se serializa a CSS sin error (es lo que hace launch()).
    css = tema._get_theme_css()
    assert tokens["--cobalto"] in css

    # Un token de fuente vacío no deja el texto sin familia en silencio.
    with pytest.raises(ValueError, match="--font-body"):
        construir_tema(dict(tokens, **{"--font-body": " "}))
