"""Forma del AI Development Log (tarea 10.5).

Cada entrada de `docs/ai-log.md` tiene su encabezado, sus campos y una sola línea
"Corrección humana", que va al final. Detecta el fallo que ya ocurrió al unir
entradas escritas en paralelo: una pierde su cierre y la siguiente queda pegada
(ver la entrada del Orquestador del 2026-12-06 sobre la ola 2). También comprueba
que la tabla de PR del resumen apunte a entradas que existen. No usa la red ni los
pesos.
"""

import re
from pathlib import Path

import pytest

from test_indice_entregables import anclas, sin_codigo

RAIZ = Path(__file__).resolve().parents[1]
LOG = RAIZ / "docs" / "ai-log.md"
CAMPOS_OBLIGATORIOS = ("Herramienta y modelo", "Pedido", "Producido")
CIERRE = "Corrección humana"

ENTRADA = re.compile(r"\d{4}-\d{2}-\d{2} · (.+)")
CAMPO = re.compile(r"^- \*\*([^*]+)\*\*", re.MULTILINE)
FILA_DE_PR = re.compile(r"^\| \[#(\d+)\]\([^)]*/pull/\1\) \|(.*)\|$", re.MULTILINE)
ANCLA_PROPIA = re.compile(r"\]\(#([^)]+)\)")


def apartados(markdown: str) -> list[tuple[str, str, bool]]:
    """(título, cuerpo, hay línea en blanco antes) de cada apartado `## `."""
    markdown = sin_codigo(markdown)
    cortes = list(re.finditer(r"^## (.+?)[ \t]*$", markdown, re.MULTILINE))
    finales = [c.start() for c in cortes[1:]] + [len(markdown)]
    return [
        (c[1], markdown[c.end() : final], markdown[: c.start()].endswith("\n\n"))
        for c, final in zip(cortes, finales)
    ]


def roles_del_repo(claude_md: str) -> set[str]:
    """Primera columna de la tabla "## Roles" del `CLAUDE.md`."""
    tabla = claude_md.split("\n## Roles\n", 1)[1].split("\n## ", 1)[0]
    filas = [linea for linea in tabla.splitlines() if linea.startswith("|")]
    return {fila.split("|")[1].strip() for fila in filas[2:]}


def roles_de(titulo: str) -> list[str]:
    """Roles que nombra el encabezado de una entrada, sin lo que va entre paréntesis."""
    nombres, quitados = ENTRADA.fullmatch(titulo)[1], 1
    while quitados:  # de adentro hacia afuera, por los paréntesis anidados
        nombres, quitados = re.subn(r"\([^()]*\)", "", nombres)
    return [rol.strip() for rol in re.split(r",| y ", nombres) if rol.strip()]


def problemas(markdown: str, roles: set[str]) -> list[str]:
    fallos = []
    for titulo, cuerpo, separado in apartados(markdown):
        if not separado:
            fallos.append(f"{titulo}: falta la línea en blanco antes del encabezado")
        if titulo.startswith("Resumen"):
            continue
        if not ENTRADA.fullmatch(titulo):
            fallos.append(f"{titulo}: el encabezado no es 'AAAA-MM-DD · Rol'")
            continue
        fallos += [f"{titulo}: rol desconocido '{r}'" for r in roles_de(titulo) if r not in roles]
        campos = CAMPO.findall(cuerpo)
        fallos += [f"{titulo}: falta '{c}'" for c in CAMPOS_OBLIGATORIOS if c not in campos]
        if campos.count(CIERRE) != 1:
            fallos.append(f"{titulo}: {campos.count(CIERRE)} líneas '{CIERRE}' en vez de 1")
        elif campos[-1] != CIERRE:
            fallos.append(f"{titulo}: '{CIERRE}' no es el último campo")
    return fallos


def problemas_de_la_tabla(markdown: str) -> list[str]:
    """Fallos de la tabla de PR: números repetidos o filas sin una entrada real."""
    entradas = anclas(
        "".join(f"## {t}\n" for t, _, _ in apartados(markdown) if ENTRADA.fullmatch(t))
    )
    fallos, vistos = [], set()
    for numero, resto in FILA_DE_PR.findall(markdown):
        if numero in vistos:
            fallos.append(f"#{numero}: está dos veces")
        vistos.add(numero)
        enlazadas = ANCLA_PROPIA.findall(resto)
        if not enlazadas:
            fallos.append(f"#{numero}: no enlaza ninguna entrada")
        fallos += [f"#{numero}: no existe la entrada #{a}" for a in enlazadas if a not in entradas]
    return fallos


def entrada(titulo: str, *campos: str) -> str:
    campos = campos or (*CAMPOS_OBLIGATORIOS, CIERRE)
    return f"## {titulo}\n\n" + "".join(f"- **{campo}**: algo.\n" for campo in campos)


ROLES = {"Desarrollador", "Revisor"}
UNA = entrada("2026-12-06 · Desarrollador (tarea 1.1, algo y algo más)")
OTRA = entrada("2026-12-07 · Desarrollador y Revisor")


def test_ignora_los_parentesis_anidados_y_el_codigo():
    cita = "algo.\n\n```markdown\n## no es un encabezado\n```\n\n"
    markdown = entrada("2026-12-07 · Revisor (tarea 3.8, REA (MCP))").replace("algo.\n", cita, 1)

    assert problemas(f"# Log\n\n{markdown}", ROLES) == []


def test_un_log_bien_formado_no_tiene_fallos():
    assert problemas(f"# Log\n\n{UNA}\n{OTRA}\n## Resumen (borrador)\n", ROLES) == []


@pytest.mark.parametrize(
    ("markdown", "esperado"),
    [
        (
            entrada("2026-12-06 · Desarrollador", *CAMPOS_OBLIGATORIOS) + OTRA,
            ["0 líneas 'Corrección humana'", "falta la línea en blanco"],
        ),
        (
            entrada("2026-12-06 · Desarrollador", *CAMPOS_OBLIGATORIOS, CIERRE, CIERRE),
            ["2 líneas 'Corrección humana'"],
        ),
        (
            entrada("2026-12-06 · Desarrollador", *CAMPOS_OBLIGATORIOS, CIERRE, "Hallazgos"),
            ["no es el último campo"],
        ),
        (entrada("2026-12-06 · Desarrollador", "Pedido", "Producido", CIERRE), ["falta 'Herramienta"]),
        (entrada("2026-12-06 · Becario"), ["rol desconocido 'Becario'"]),
        (entrada("6 de diciembre"), ["el encabezado no es"]),
    ],
)
def test_detecta_una_entrada_mal_formada(markdown, esperado):
    fallos = problemas(f"# Log\n\n{markdown}", ROLES)

    assert len(fallos) == len(esperado), fallos
    assert all(parte in fallo for parte, fallo in zip(esperado, sorted(fallos, key=str.casefold)))


@pytest.mark.parametrize(
    ("filas", "esperado"),
    [
        ("| [#1](https://x/pull/1) | [a](#2026-12-07--desarrollador-y-revisor) |", []),
        ("| [#1](https://x/pull/1) | [a](#no-existe) |", ["#1: no existe la entrada #no-existe"]),
        ("| [#1](https://x/pull/1) | sin enlace |", ["#1: no enlaza ninguna entrada"]),
        (
            "| [#1](https://x/pull/1) | [a](#2026-12-07--desarrollador-y-revisor) |\n" * 2,
            ["#1: está dos veces"],
        ),
    ],
)
def test_comprueba_la_tabla_de_prs(filas, esperado):
    assert problemas_de_la_tabla(f"{OTRA}\n## Resumen\n\n{filas}\n") == esperado


def test_el_log_del_repo_esta_bien_formado():
    roles = roles_del_repo((RAIZ / "CLAUDE.md").read_text(encoding="utf-8"))

    assert {"Director", "Documentador", "Ingeniería inversa"} <= roles
    assert problemas(LOG.read_text(encoding="utf-8"), roles) == []


def test_la_tabla_de_prs_del_repo_apunta_a_entradas_reales():
    markdown = LOG.read_text(encoding="utf-8")

    assert FILA_DE_PR.findall(markdown), "el resumen no tiene la tabla de PR"
    assert problemas_de_la_tabla(markdown) == []
