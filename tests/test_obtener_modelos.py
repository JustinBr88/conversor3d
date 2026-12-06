"""Obtención de modelos (tarea 3.3): ``scripts/obtener_modelos.py`` con descargas simuladas.

Ninguna prueba sale a la red: las descargas pasan por un abridor falso que sirve bytes
en memoria, y ``sin_red`` haría fallar cualquier conexión real. Specs: reconstruccion-3d
(RF-03, "Pesos locales") y calidad (RNF-01); design §2.6, §6.8 y B12.
"""

import dataclasses
import functools
import hashlib
import importlib.util
import io
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath

import pytest

from conversor3d.modelos import ARCHIVOS_OBLIGATORIOS, VARIABLE_MODELOS, estado_modelos

RAIZ_REPO = Path(__file__).resolve().parents[1]


def _cargar_script():
    ruta = RAIZ_REPO / "scripts" / "obtener_modelos.py"
    spec = importlib.util.spec_from_file_location("obtener_modelos", ruta)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo  # dataclasses busca el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


om = _cargar_script()

CONTENIDOS = {
    "triposr/config.yaml": b"model_cls: tsr.system.TSR\n",
    "triposr/model.ckpt": bytes(range(256)) * 40,
    "triposr/dino-vitb16/config.json": b'{"model_type": "vit"}\n',
    "rembg/u2net.onnx": b"\x08\x07onnx falso" * 300,
}


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _fuentes(contenidos: dict[str, bytes] = CONTENIDOS) -> tuple:
    """Las ``FUENTES`` reales con URL, tamaño y md5 de los contenidos falsos."""
    return tuple(
        dataclasses.replace(
            real,
            url=f"https://modelos.invalid/{real.relativa}",
            tamano=len(contenidos[str(real.relativa)]),
            md5=None if real.md5 is None else hashlib.md5(contenidos[str(real.relativa)]).hexdigest(),
        )
        for real in om.FUENTES
    )


class _RespuestaFalsa(io.BytesIO):
    def __init__(self, datos: bytes, cabeceras: dict[str, str], cortar_en: int | None) -> None:
        super().__init__(datos)
        self.headers = cabeceras
        self.cortar_en = cortar_en

    def read(self, cantidad: int = -1) -> bytes:
        if self.cortar_en is not None and self.tell() >= self.cortar_en:
            raise TimeoutError("se cortó la conexión")
        return super().read(cantidad)


class ServidorFalso:
    """Abridor falso: sirve ``contenidos`` en las URL de ``_fuentes`` y anota cada pedido."""

    def __init__(self, contenidos: dict[str, bytes] = CONTENIDOS) -> None:
        self.por_url = {f"https://modelos.invalid/{r}": d for r, d in contenidos.items()}
        self.pedidos: list[str] = []
        self.cabeceras: dict[str, dict[str, str]] = {}
        self.cortar_en: dict[str, int] = {}

    def __call__(self, url: str) -> _RespuestaFalsa:
        self.pedidos.append(url)
        datos = self.por_url[url]
        cabeceras = self.cabeceras.get(url, {"Content-Length": str(len(datos))})
        return _RespuestaFalsa(datos, cabeceras, self.cortar_en.get(url))


@pytest.fixture
def servidor() -> ServidorFalso:
    return ServidorFalso()


@pytest.fixture
def base(tmp_path: Path) -> Path:
    return tmp_path / "models"


def _obtener(base: Path, servidor: ServidorFalso, **opciones):
    opciones.setdefault("fuentes", _fuentes())
    opciones.setdefault("dir_sumas_repo", None)
    opciones.setdefault("informar", lambda texto: None)
    return om.obtener_modelos(base, abrir=servidor, **opciones)


def _url(relativa: str) -> str:
    return f"https://modelos.invalid/{relativa}"


def _temporales(base: Path) -> list[Path]:
    return sorted(base.rglob(f"{om.PREFIJO_TEMPORAL}*"))


def _sumas_esperadas(*relativas: str) -> str:
    return "".join(f"{_sha(CONTENIDOS[r])}  {r.split('/', 1)[1]}\n" for r in relativas)


SUMAS_TRIPOSR = _sumas_esperadas(
    "triposr/config.yaml", "triposr/model.ckpt", "triposr/dino-vitb16/config.json"
)
SUMAS_REMBG = _sumas_esperadas("rembg/u2net.onnx")


# --- Fuentes reales --------------------------------------------------------------------


def test_fuentes_son_los_cuatro_archivos_obligatorios():
    assert [f.relativa for f in om.FUENTES] == [r for _, r in ARCHIVOS_OBLIGATORIOS]
    assert [f.componente for f in om.FUENTES] == [c for c, _ in ARCHIVOS_OBLIGATORIOS]


def test_fuentes_fijan_url_https_revision_y_tamano():
    """Tamaños y md5 de docs/licencias.md §3; revisiones completas, nunca ``main``."""
    por_ruta = {str(f.relativa): f for f in om.FUENTES}
    assert {r: f.tamano for r, f in por_ruta.items()} == {
        "triposr/config.yaml": 987,
        "triposr/model.ckpt": 1_677_246_742,
        "triposr/dino-vitb16/config.json": 454,
        "rembg/u2net.onnx": 175_997_641,
    }
    assert por_ruta["rembg/u2net.onnx"].md5 == "60024c5c889badc19c04ad937298a77b"
    assert por_ruta["rembg/u2net.onnx"].url == (
        "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx"
    )
    for relativa in ("triposr/config.yaml", "triposr/model.ckpt"):
        assert f"/stabilityai/TripoSR/resolve/{om.REVISION_TRIPOSR}/" in por_ruta[relativa].url
    assert f"/facebook/dino-vitb16/resolve/{om.REVISION_DINO}/config.json" in (
        por_ruta["triposr/dino-vitb16/config.json"].url
    )
    assert om.REVISION_TRIPOSR.startswith("5b52193") and len(om.REVISION_TRIPOSR) == 40
    assert om.REVISION_DINO.startswith("f205d5d") and len(om.REVISION_DINO) == 40
    assert all(f.url.startswith("https://") for f in om.FUENTES)


def test_nombre_en_sumas_es_relativo_al_componente():
    assert [f.nombre for f in om.FUENTES] == [
        "config.yaml", "model.ckpt", "dino-vitb16/config.json", "u2net.onnx"
    ]  # fmt: skip


# --- Primera y segunda ejecución ---------------------------------------------------------


def test_primera_ejecucion_descarga_todo_y_registra_sha256(base, servidor):
    resultado = _obtener(base, servidor)

    assert servidor.pedidos == [_url(r) for r in CONTENIDOS]
    assert resultado.dir_modelos == base
    assert resultado.descargados == tuple(base.joinpath(*PurePosixPath(r).parts) for r in CONTENIDOS)
    assert resultado.verificados == ()
    for relativa, datos in CONTENIDOS.items():
        assert base.joinpath(*PurePosixPath(relativa).parts).read_bytes() == datos
    assert resultado.sumas_escritas == (base / "triposr/SHA256SUMS", base / "rembg/SHA256SUMS")
    assert (base / "triposr/SHA256SUMS").read_bytes() == SUMAS_TRIPOSR.encode()
    assert (base / "rembg/SHA256SUMS").read_bytes() == SUMAS_REMBG.encode()
    assert _temporales(base) == []
    assert estado_modelos(base).faltantes == ()


def test_segunda_ejecucion_no_descarga_nada(base, servidor):
    _obtener(base, servidor)
    antes = {r: os.stat(r).st_mtime_ns for r in base.rglob("*") if r.is_file()}
    servidor.pedidos.clear()

    resultado = _obtener(base, servidor)

    assert servidor.pedidos == []
    assert resultado.descargados == ()
    assert len(resultado.verificados) == 4
    assert resultado.sumas_escritas == ()
    assert {r: os.stat(r).st_mtime_ns for r in base.rglob("*") if r.is_file()} == antes


def test_usa_dir_modelos_si_no_se_pasa_destino(tmp_path, monkeypatch, servidor):
    carpeta = tmp_path / "otra" / "models"
    monkeypatch.setenv(VARIABLE_MODELOS, str(carpeta))

    resultado = om.obtener_modelos(
        fuentes=_fuentes(), dir_sumas_repo=None, abrir=servidor, informar=lambda t: None
    )

    assert resultado.dir_modelos == carpeta
    assert estado_modelos(carpeta).faltantes == ()


def test_no_toca_otras_carpetas(base, servidor):
    """design §6.8: ``depth-anything-v2-small/`` y lo demás quedan intactos."""
    existente = base / "depth-anything-v2-small"
    existente.mkdir(parents=True)
    (existente / "model.safetensors").write_bytes(b"pesos v1")
    (existente / "config.json").write_text("{}")
    foto = {p: (p.read_bytes(), os.stat(p).st_mtime_ns) for p in existente.iterdir()}

    _obtener(base, servidor)

    assert {p: (p.read_bytes(), os.stat(p).st_mtime_ns) for p in existente.iterdir()} == foto
    assert sorted(p.name for p in base.iterdir()) == ["depth-anything-v2-small", "rembg", "triposr"]
    assert sorted(p.name for p in (base / "triposr").iterdir()) == [
        "SHA256SUMS", "config.yaml", "dino-vitb16", "model.ckpt"
    ]  # fmt: skip
    assert sorted(p.name for p in (base / "rembg").iterdir()) == ["SHA256SUMS", "u2net.onnx"]


# --- SHA-256 distinto: falla con la ruta -------------------------------------------------


def test_sha256_distinto_en_un_archivo_existente_falla_con_la_ruta(base, servidor):
    _obtener(base, servidor)
    ckpt = base / "triposr" / "model.ckpt"
    alterado = bytes(reversed(CONTENIDOS["triposr/model.ckpt"]))  # mismo tamaño
    ckpt.write_bytes(alterado)
    servidor.pedidos.clear()

    with pytest.raises(om.ErrorObtener) as error:
        _obtener(base, servidor)

    mensaje = str(error.value)
    assert str(ckpt) in mensaje
    assert "SHA-256" in mensaje and _sha(alterado) in mensaje
    assert str(base / "triposr" / "SHA256SUMS") in mensaje
    assert ckpt.read_bytes() == alterado  # no se toca
    assert servidor.pedidos == []


def test_descarga_con_sha256_distinto_al_registro_no_se_guarda(base, servidor):
    otro = "0" * 64
    (base / "triposr").mkdir(parents=True)
    (base / "triposr" / "SHA256SUMS").write_text(f"{otro}  config.yaml\n")

    with pytest.raises(om.ErrorObtener) as error:
        _obtener(base, servidor)

    config = base / "triposr" / "config.yaml"
    assert str(config) in str(error.value) and otro in str(error.value)
    assert not config.exists()
    assert _temporales(base) == []


def test_sumas_del_repo_valen_si_el_destino_no_tiene(tmp_path, base, servidor):
    repo = tmp_path / "repo" / "models"
    (repo / "triposr").mkdir(parents=True)
    (repo / "triposr" / "SHA256SUMS").write_text(SUMAS_TRIPOSR)

    _obtener(base, servidor, dir_sumas_repo=repo)

    assert (base / "triposr" / "SHA256SUMS").read_text() == SUMAS_TRIPOSR  # copia al destino


def test_sumas_del_repo_rechazan_una_descarga_distinta(tmp_path, base, servidor):
    repo = tmp_path / "repo" / "models"
    (repo / "rembg").mkdir(parents=True)
    (repo / "rembg" / "SHA256SUMS").write_text(f"{'a' * 64}  u2net.onnx\n")

    with pytest.raises(om.ErrorObtener) as error:
        _obtener(base, servidor, dir_sumas_repo=repo)

    assert str(base / "rembg" / "u2net.onnx") in str(error.value)
    assert str(repo / "rembg" / "SHA256SUMS") in str(error.value)
    assert not (base / "rembg" / "u2net.onnx").exists()


def test_sumas_en_conflicto_entre_destino_y_repo_fallan(tmp_path, base, servidor):
    repo = tmp_path / "repo" / "models"
    for carpeta, sha in ((base, "b" * 64), (repo, "c" * 64)):
        (carpeta / "rembg").mkdir(parents=True)
        (carpeta / "rembg" / "SHA256SUMS").write_text(f"{sha}  u2net.onnx\n")

    with pytest.raises(om.ErrorObtener) as error:
        _obtener(base, servidor, dir_sumas_repo=repo)

    assert str(base / "rembg" / "SHA256SUMS") in str(error.value)
    assert str(repo / "rembg" / "SHA256SUMS") in str(error.value)


@pytest.mark.parametrize(
    "linea",
    ["no es una suma  config.yaml", f"{'a' * 63}  config.yaml", f"{'a' * 64}config.yaml"],
)
def test_sumas_mal_formadas_fallan_con_la_ruta(base, servidor, linea):
    (base / "triposr").mkdir(parents=True)
    (base / "triposr" / "SHA256SUMS").write_text(f"\n{linea}\n")

    with pytest.raises(om.ErrorObtener, match="línea 2") as error:
        _obtener(base, servidor)

    assert str(base / "triposr" / "SHA256SUMS") in str(error.value)


def test_sumas_aceptan_crlf_mayusculas_y_modo_binario(base, servidor):
    """Un SHA256SUMS con CRLF (git con autocrlf) o de ``sha256sum -b`` sigue valiendo."""
    _obtener(base, servidor)
    sumas = base / "triposr" / "SHA256SUMS"
    lineas = SUMAS_TRIPOSR.splitlines()
    sha, nombre = lineas[0].split("  ", 1)
    lineas[0] = f"{sha.upper()} *{nombre}"
    sumas.write_bytes(("\r\n".join(lineas) + "\r\n").encode())
    antes = sumas.read_bytes()

    resultado = _obtener(base, servidor)

    assert resultado.descargados == () and resultado.sumas_escritas == ()
    assert sumas.read_bytes() == antes


def test_completa_las_sumas_y_conserva_entradas_ajenas(base, servidor):
    ajena = f"{'d' * 64}  model.safetensors\n"
    (base / "triposr").mkdir(parents=True)
    (base / "triposr" / "SHA256SUMS").write_text(_sumas_esperadas("triposr/model.ckpt") + ajena)

    _obtener(base, servidor)

    assert (base / "triposr" / "SHA256SUMS").read_text() == SUMAS_TRIPOSR + ajena


# --- Verificación contra la fuente ------------------------------------------------------


def test_existente_sin_registro_se_registra_si_coincide_el_tamano(base, servidor):
    config = base / "triposr" / "config.yaml"
    config.parent.mkdir(parents=True)
    config.write_bytes(CONTENIDOS["triposr/config.yaml"])

    resultado = _obtener(base, servidor)

    assert resultado.verificados == (config,)
    assert _url("triposr/config.yaml") not in servidor.pedidos
    assert (base / "triposr" / "SHA256SUMS").read_text() == SUMAS_TRIPOSR


def test_existente_con_otro_tamano_falla_con_la_ruta(base, servidor):
    config = base / "triposr" / "config.yaml"
    config.parent.mkdir(parents=True)
    config.write_bytes(b"corto")

    with pytest.raises(om.ErrorObtener, match="mide 5 bytes") as error:
        _obtener(base, servidor)

    assert str(config) in str(error.value)
    assert config.read_bytes() == b"corto"


def test_md5_distinto_al_de_la_fuente_falla(base, servidor):
    fuentes = tuple(
        dataclasses.replace(f, md5="f" * 32) if f.md5 is not None else f for f in _fuentes()
    )

    with pytest.raises(om.ErrorObtener, match="md5") as error:
        _obtener(base, servidor, fuentes=fuentes)

    assert str(base / "rembg" / "u2net.onnx") in str(error.value)
    assert not (base / "rembg" / "u2net.onnx").exists()
    assert _temporales(base) == []


@pytest.mark.parametrize("sobra", [-1, 1])
def test_descarga_de_otro_tamano_no_se_guarda(base, servidor, sobra):
    url = _url("triposr/config.yaml")
    datos = CONTENIDOS["triposr/config.yaml"]
    servidor.por_url[url] = datos[:-1] if sobra < 0 else datos + b"x"
    servidor.cabeceras[url] = {}  # sin Content-Length: se detecta al leer

    with pytest.raises(om.ErrorObtener) as error:
        _obtener(base, servidor)

    assert str(base / "triposr" / "config.yaml") in str(error.value)
    assert not (base / "triposr" / "config.yaml").exists()
    assert _temporales(base) == []


def test_content_length_distinto_falla_antes_de_bajar(base, servidor):
    url = _url("triposr/model.ckpt")
    servidor.cabeceras[url] = {"Content-Length": "999"}

    with pytest.raises(om.ErrorObtener, match="anuncia 999 bytes") as error:
        _obtener(base, servidor)

    assert str(base / "triposr" / "model.ckpt") in str(error.value)
    assert not (base / "triposr" / "model.ckpt").exists()
    assert _temporales(base) == []


# --- Atomicidad ---------------------------------------------------------------------------


def test_corte_a_mitad_no_deja_archivo_ni_temporal(base, servidor, monkeypatch):
    monkeypatch.setattr(om, "BLOQUE", 1024)
    url = _url("triposr/model.ckpt")
    servidor.cortar_en[url] = 4096

    with pytest.raises(om.ErrorObtener, match="no se pudo descargar") as error:
        _obtener(base, servidor)

    assert url in str(error.value)
    assert str(base / "triposr" / "model.ckpt") in str(error.value)
    assert not (base / "triposr" / "model.ckpt").exists()
    assert (base / "triposr" / "config.yaml").is_file()  # lo anterior queda
    assert not (base / "triposr" / "SHA256SUMS").exists()
    assert _temporales(base) == []


def test_ctrl_c_a_mitad_borra_el_temporal(base, servidor, monkeypatch):
    """El Ctrl+C llega en medio del bucle de lectura, con bytes ya escritos al temporal."""
    monkeypatch.setattr(om, "BLOQUE", 1024)
    temporales_vistos = []

    def interrumpir(self, cantidad=-1):
        if self.tell() >= 2048:
            temporales_vistos.extend(_temporales(base))
            raise KeyboardInterrupt
        return io.BytesIO.read(self, cantidad)

    monkeypatch.setattr(_RespuestaFalsa, "read", interrumpir)

    with pytest.raises(KeyboardInterrupt):
        _obtener(base, servidor)

    assert len(temporales_vistos) == 1, "el temporal tenía que existir al interrumpir"
    assert _temporales(base) == []
    assert not (base / "triposr" / "model.ckpt").exists()


def test_sumas_con_bom_se_aceptan(base, servidor):
    _obtener(base, servidor)
    sumas = base / "triposr" / "SHA256SUMS"
    sumas.write_bytes(b"\xef\xbb\xbf" + SUMAS_TRIPOSR.encode())

    resultado = _obtener(base, servidor)

    assert resultado.descargados == () and resultado.sumas_escritas == ()


def test_avisa_cuando_registra_sin_registro_previo(base, servidor):
    lineas = []

    _obtener(base, servidor, informar=lineas.append)
    assert sum("no estaba en ningún SHA256SUMS" in linea for linea in lineas) == 4

    lineas.clear()
    _obtener(base, servidor, informar=lineas.append)
    assert not any("no estaba" in linea for linea in lineas)


@pytest.mark.skipif(os.name == "nt", reason="en Windows chmod solo mira el bit de escritura")
def test_descargados_respetan_la_umask(base, servidor):
    _obtener(base, servidor)

    for ruta in (base / "triposr" / "model.ckpt", base / "triposr" / "SHA256SUMS"):
        assert ruta.stat().st_mode & 0o777 == om._MODO_ARCHIVO


def test_no_reemplaza_algo_que_no_es_un_archivo(base, servidor):
    (base / "triposr" / "model.ckpt").mkdir(parents=True)

    with pytest.raises(om.ErrorObtener, match="no es un archivo") as error:
        _obtener(base, servidor)

    assert str(base / "triposr" / "model.ckpt") in str(error.value)
    assert (base / "triposr" / "model.ckpt").is_dir()


def test_no_reemplaza_un_archivo_que_aparece_durante_la_descarga(base, servidor):
    config = base / "triposr" / "config.yaml"

    def abrir_y_crear(url):
        if url == _url("triposr/config.yaml"):
            config.write_bytes(b"de otro proceso")
        return servidor(url)

    with pytest.raises(om.ErrorObtener, match="apareció durante la descarga"):
        _obtener(base, abrir_y_crear)

    assert config.read_bytes() == b"de otro proceso"
    assert _temporales(base) == []


# --- Red ---------------------------------------------------------------------------------


def test_abrir_https_rechaza_otras_urls_sin_conectarse():
    with pytest.raises(ValueError, match="https"):
        om.abrir_https("http://huggingface.co/stabilityai/TripoSR")


def test_redirecciones_solo_a_https():
    manejador = om._SoloHttps()
    pedido = urllib.request.Request("https://huggingface.co/a/resolve/x/model.ckpt")

    with pytest.raises(urllib.error.HTTPError, match="no es https"):
        manejador.redirect_request(pedido, None, 302, "Found", {}, "http://cdn.invalid/m")

    nuevo = manejador.redirect_request(pedido, None, 302, "Found", {}, "https://cdn.invalid/m")
    assert nuevo.full_url == "https://cdn.invalid/m"


# --- main ---------------------------------------------------------------------------------


@pytest.fixture
def main_simulado(monkeypatch, servidor):
    """``main`` con las fuentes falsas y el servidor falso."""
    monkeypatch.setattr(
        om,
        "obtener_modelos",
        functools.partial(
            om.obtener_modelos, fuentes=_fuentes(), dir_sumas_repo=None, abrir=servidor
        ),
    )
    return om.main


def test_main_deja_todo_presente_y_sale_con_0(tmp_path, monkeypatch, capsys, main_simulado):
    monkeypatch.setenv(VARIABLE_MODELOS, str(tmp_path / "models"))

    assert main_simulado([]) == 0

    salida = capsys.readouterr().out
    assert "4 descargados" in salida and str(tmp_path / "models") in salida
    assert main_simulado([]) == 0
    assert "0 descargados y 4 que ya estaban" in capsys.readouterr().out


def test_main_informa_el_error_con_la_ruta_y_sale_con_1(
    tmp_path, monkeypatch, capsys, main_simulado
):
    base = tmp_path / "models"
    monkeypatch.setenv(VARIABLE_MODELOS, str(base))
    (base / "rembg").mkdir(parents=True)
    (base / "rembg" / "SHA256SUMS").write_text(f"{'e' * 64}  u2net.onnx\n")

    assert main_simulado([]) == 1

    error = capsys.readouterr().err
    assert error.startswith("error: ") and str(base / "rembg" / "u2net.onnx") in error
    assert "Traceback" not in error
