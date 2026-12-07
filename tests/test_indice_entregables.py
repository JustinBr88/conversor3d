"""Enlaces del índice de entregables (tarea 10.1).

Comprueba que cada enlace relativo de `docs/entregables/00-indice.md` apunte a un
archivo del repo y que cada ancla exista, y que cada nombre del profesor tenga su
apartado con al menos un archivo. No usa la red ni los pesos.
"""

import re
from pathlib import Path
from urllib.parse import unquote

import pytest

RAIZ = Path(__file__).resolve().parents[1]
INDICE = RAIZ / "docs" / "entregables" / "00-indice.md"
NOMBRES_DEL_PROFESOR = (
    "outcome",
    "architecture",
    "business-rules",
    "api",
    "acceptance criteria",
    "ai-log",
    "extras",
)

BLOQUE_DE_CODIGO = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)
ENLACE = re.compile(r"\]\(([^()\s]+)\)")
TITULO = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*$", re.MULTILINE)


def sin_codigo(texto: str) -> str:
    return BLOQUE_DE_CODIGO.sub("", texto)


def ancla(titulo: str) -> str:
    """Ancla que genera GitHub para un título sin formato complejo."""
    texto = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titulo)
    return re.sub(r"[^\w\- ]", "", texto.lower()).replace(" ", "-")


def anclas(markdown: str) -> set[str]:
    vistas: dict[str, int] = {}
    resultado = set()
    for titulo in TITULO.findall(sin_codigo(markdown)):
        base = ancla(titulo)
        repetidas = vistas.get(base, 0)
        vistas[base] = repetidas + 1
        resultado.add(f"{base}-{repetidas}" if repetidas else base)
    return resultado


def enlaces_locales(markdown: str) -> list[str]:
    return [
        destino
        for destino in ENLACE.findall(sin_codigo(markdown))
        if not destino.startswith(("http://", "https://", "mailto:"))
    ]


def problema(destino: str, origen: Path, raiz: Path) -> str | None:
    """Por qué un enlace local de `origen` no sirve en GitHub, o None si sirve."""
    ruta, _, fragmento = unquote(destino).partition("#")
    if ruta.startswith("/") or "\\" in ruta:
        return "no es una ruta relativa con '/'"
    archivo = (origen.parent / ruta).resolve() if ruta else origen
    if not archivo.is_relative_to(raiz.resolve()):
        return "sale del repositorio"
    if not archivo.exists():
        return "el archivo no existe"
    if not fragmento:
        return None
    if archivo.suffix != ".md":
        return "ancla sobre un archivo que no es Markdown"
    if fragmento not in anclas(archivo.read_text(encoding="utf-8")):
        return "el ancla no existe"
    return None


def sin_comprobar(markdown: str) -> int:
    """Enlaces que `ENLACE` no sabe leer (con espacios, paréntesis o título)."""
    texto = sin_codigo(markdown)
    return texto.count("](") - len(ENLACE.findall(texto))


def archivos_enlazados(markdown: str, origen: Path, raiz: Path) -> list[str]:
    """Enlaces que llevan a un archivo; una carpeta o un ancla propia no cuentan."""
    return [
        destino
        for destino in enlaces_locales(markdown)
        if not destino.startswith("#")
        and not problema(destino, origen, raiz)
        and (origen.parent / unquote(destino).partition("#")[0]).is_file()
    ]


def apartados(markdown: str) -> dict[str, str]:
    """Texto de cada apartado `## Título`, indexado por el título."""
    partes = re.split(r"^## (.+?)[ \t]*$", sin_codigo(markdown), flags=re.MULTILINE)
    return dict(zip(partes[1::2], partes[2::2]))


@pytest.mark.parametrize(
    ("titulo", "esperada"),
    [
        ("3.5 · Primera corrida de TripoSR (preliminar)", "35--primera-corrida-de-triposr-preliminar"),
        ("Requisito: Tamaño máximo (RF-01)", "requisito-tamaño-máximo-rf-01"),
        ("1. Dependencias directas (`pyproject.toml`)", "1-dependencias-directas-pyprojecttoml"),
    ],
)
def test_ancla_como_la_de_github(titulo, esperada):
    assert ancla(titulo) == esperada


def test_anclas_ignora_el_codigo_y_numera_las_repetidas():
    markdown = "## Uno\n```python\n# no es un título\n```\n## Uno\n"

    assert anclas(markdown) == {"uno", "uno-1"}


@pytest.mark.parametrize(
    ("destino", "motivo"),
    [
        ("falta.md", "el archivo no existe"),
        ("existe.md#otra-cosa", "el ancla no existe"),
        ("../fuera.md", "sale del repositorio"),
        ("/existe.md", "no es una ruta relativa con '/'"),
    ],
)
def test_detecta_un_enlace_roto(tmp_path, destino, motivo):
    (tmp_path / "existe.md").write_text("## Algo\n", encoding="utf-8")

    assert problema(destino, tmp_path / "indice.md", tmp_path) == motivo


@pytest.mark.parametrize(
    "markdown", ["[x](mi archivo.md)", '[x](a.md "título")', "[x](a(1).md)"]
)
def test_avisa_de_los_enlaces_que_no_sabe_leer(markdown):
    assert sin_comprobar(markdown) == 1


def test_una_carpeta_no_cuenta_como_archivo(tmp_path):
    (tmp_path / "carpeta").mkdir()
    (tmp_path / "archivo.md").write_text("", encoding="utf-8")
    markdown = "[a](carpeta/) [b](archivo.md)"

    assert archivos_enlazados(markdown, tmp_path / "indice.md", tmp_path) == ["archivo.md"]


def test_los_enlaces_del_indice_funcionan():
    markdown = INDICE.read_text(encoding="utf-8")
    destinos = enlaces_locales(markdown)
    rotos = {d: p for d in destinos if (p := problema(d, INDICE, RAIZ))}

    assert destinos, "el índice no tiene enlaces locales"
    assert sin_comprobar(markdown) == 0, "hay enlaces que esta prueba no sabe leer"
    assert rotos == {}


@pytest.mark.parametrize("nombre", NOMBRES_DEL_PROFESOR)
def test_cada_nombre_del_profesor_enlaza_un_archivo(nombre):
    texto = apartados(INDICE.read_text(encoding="utf-8")).get(nombre)
    assert texto is not None, f"falta el apartado '## {nombre}'"

    assert archivos_enlazados(texto, INDICE, RAIZ), (
        f"'{nombre}' no enlaza ningún archivo del repo"
    )
