"""La skill `combinar-ai-log`: une `docs/ai-log.md` cuando dos ramas agregan entradas.

No usa la red ni los pesos. La prueba de punta a punta arma un repositorio git
temporal con un conflicto real.
"""

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / ".claude" / "skills" / "combinar-ai-log"
SCRIPT = SKILL / "scripts" / "combinar_ai_log.py"
MARCADOR = "<!-- Las entradas nuevas van antes de este resumen. -->"


def cargar():
    spec = importlib.util.spec_from_file_location("combinar_ai_log", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def log(*titulos: str, resumen: str = "cierre") -> bytes:
    entradas = "".join(
        f"## {t}\n\n- **Pedido**: {t}.\n- **Corrección humana**: ninguna.\n\n" for t in titulos
    )
    return f"# AI log\n\n{entradas}{MARCADOR}\n\n## Resumen\n\n{resumen}\n".encode()


def titulos(contenido: bytes) -> list[str]:
    return re.findall(r"^## (.+)$", contenido.decode(), re.MULTILINE)


def test_una_entrada_por_lado_conserva_las_dos_y_la_de_la_rama_va_ultima():
    unido = cargar().unir(log("uno"), nuestro=log("uno", "rama"), ellos=log("uno", "main"))
    assert unido == log("uno", "main", "rama")


def test_main_con_varias_entradas_y_el_resumen_cambiado():
    unido = cargar().unir(
        log("uno"),
        nuestro=log("uno", "rama"),
        ellos=log("uno", "main a", "main b", resumen="otro cierre"),
    )
    assert unido == log("uno", "main a", "main b", "rama", resumen="otro cierre")


def test_si_la_entrada_unica_es_la_de_ellos_tambien_se_une():
    unido = cargar().unir(
        log("uno"), nuestro=log("uno", "a", "b", resumen="otro"), ellos=log("uno", "main")
    )
    assert titulos(unido) == ["uno", "a", "b", "main", "Resumen"]


def test_si_los_dos_lados_cambian_mas_que_una_entrada_se_niega():
    modulo = cargar()
    with pytest.raises(modulo.NoSePuedeUnir):
        modulo.unir(
            log("uno"),
            nuestro=log("uno editado", "rama", resumen="x"),
            ellos=log("uno", "main", resumen="y"),
        )


@pytest.mark.parametrize(
    ("nuestro", "ellos"),
    [
        pytest.param(log("uno", "dos", "x"), log("uno", "dos", "x"), id="misma entrada"),
        pytest.param(log("uno"), log("uno", "dos", "y"), id="la rama borra una entrada"),
        pytest.param(log("uno", "dos", "y"), log("uno"), id="main borra una entrada"),
    ],
)
def test_no_duplica_ni_pierde_entradas_en_silencio(nuestro: bytes, ellos: bytes):
    modulo = cargar()
    with pytest.raises(modulo.NoSePuedeUnir):
        modulo.unir(log("uno", "dos"), nuestro=nuestro, ellos=ellos)


def test_el_marcador_citado_en_la_entrada_nueva_se_rechaza():
    modulo = cargar()
    citado = log("uno", f"cita {MARCADOR}")
    with pytest.raises(modulo.NoSePuedeUnir):
        modulo.unir(log("uno"), nuestro=citado, ellos=log("uno", "main"))


def git(repo: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess:
    identidad = ["-c", "user.name=Prueba", "-c", "user.email=prueba@example.invalid"]
    return subprocess.run(
        ["git", *identidad, "-c", "core.autocrlf=false", *args],
        cwd=repo, check=ok, capture_output=True, text=True, encoding="utf-8",
    )


@pytest.fixture
def repo_en_conflicto(tmp_path: Path) -> Path:
    archivo = tmp_path / "docs" / "ai-log.md"
    archivo.parent.mkdir()
    git(tmp_path, "init", "-q", "-b", "main")

    def confirmar(contenido: bytes, mensaje: str) -> None:
        archivo.write_bytes(contenido)
        git(tmp_path, "add", "docs/ai-log.md")
        git(tmp_path, "commit", "-q", "-m", mensaje)

    confirmar(log("uno"), "base")
    git(tmp_path, "switch", "-q", "-c", "rama")
    confirmar(log("uno", "rama"), "rama")
    git(tmp_path, "switch", "-q", "main")
    confirmar(log("uno", "main"), "main")
    git(tmp_path, "switch", "-q", "rama")
    assert git(tmp_path, "merge", "main", ok=False).returncode != 0, "tenía que chocar"
    return tmp_path


def correr(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo, capture_output=True, text=True, encoding="utf-8",
    )


def test_resuelve_un_conflicto_real_de_git(repo_en_conflicto: Path):
    salida = correr(repo_en_conflicto)
    assert salida.returncode == 0, salida.stderr
    assert (repo_en_conflicto / "docs/ai-log.md").read_bytes() == log("uno", "main", "rama")
    git(repo_en_conflicto, "add", "docs/ai-log.md")
    assert git(repo_en_conflicto, "diff", "--name-only", "--diff-filter=U").stdout == ""


def test_revisar_no_escribe(repo_en_conflicto: Path):
    archivo = repo_en_conflicto / "docs/ai-log.md"
    antes = archivo.read_bytes()
    salida = correr(repo_en_conflicto, "--revisar")
    assert salida.returncode == 0, salida.stderr
    assert archivo.read_bytes() == antes


def test_sin_conflicto_avisa_y_no_toca_el_archivo(repo_en_conflicto: Path):
    git(repo_en_conflicto, "merge", "--abort")
    antes = (repo_en_conflicto / "docs/ai-log.md").read_bytes()
    salida = correr(repo_en_conflicto)
    assert salida.returncode == 1
    assert "no está en conflicto" in salida.stderr
    assert (repo_en_conflicto / "docs/ai-log.md").read_bytes() == antes


def test_el_encabezado_de_la_skill_cumple_el_formato():
    texto = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    encabezado = re.match(r"---\n(.+?)\n---\n", texto, re.DOTALL).group(1)
    assert re.search(rf"^name: {SKILL.name}$", encabezado, re.MULTILINE)
    assert "Trigger:" in encabezado
    assert len(encabezado) < 1024
    assert "scripts/combinar_ai_log.py" in texto
