"""Obtiene los modelos de TripoSR y rembg (tarea 3.3; design §2.6, §6.8 y B12).

Es lo único del proyecto que usa la red, y solo cuando el usuario lo ejecuta al
instalar. Descarga los 4 archivos obligatorios de design §2.6 en ``dir_modelos()``,
que es la variable ``CONVERSOR3D_MODELOS`` o ``<raíz del proyecto>/models``::

    triposr/config.yaml              huggingface.co/stabilityai/TripoSR (revisión fijada)
    triposr/model.ckpt               huggingface.co/stabilityai/TripoSR (misma revisión)
    triposr/dino-vitb16/config.json  huggingface.co/facebook/dino-vitb16 (revisión fijada)
    rembg/u2net.onnx                 release v0.0.0 de rembg en GitHub

Uso::

    uv run python scripts/obtener_modelos.py

Garantías:

- **Fuentes fijas.** Las URL son https y las revisiones son las de ``docs/licencias.md``.
  Una redirección (Hugging Face y GitHub redirigen a su CDN) solo puede ir a https.
- **Descarga atómica.** Cada archivo se escribe en un temporal ``.obtener-*.part`` de su
  misma carpeta, se verifica y recién entonces se renombra con ``os.replace``. Un error
  o un Ctrl+C borra el temporal. Un corte de energía o un ``kill`` lo puede dejar (git
  lo ignora y se borra a mano), pero nunca queda un archivo a medias con el nombre final.
- **Verificación contra la fuente.** El tamaño exacto y, para u2net, el md5 que
  publica rembg.
- **Verificación contra el registro.** El SHA-256 de ``triposr/SHA256SUMS`` y
  ``rembg/SHA256SUMS``, que se versionan en ``models/`` del repo. Si la carpeta de
  destino no tiene su ``SHA256SUMS``, vale el del repo, y el script lo copia al
  destino. Si los dos existen, tienen que coincidir. Un archivo sin entrada en ninguno
  se registra la primera vez que se obtiene, después de verificarlo contra la fuente.
  Así se generaron los ``SHA256SUMS`` versionados, el 2026-12-06.
- **No pisa nada.** Solo escribe sus 4 archivos, sus ``SHA256SUMS`` y los temporales,
  dentro de ``triposr/`` y ``rembg/``: no entra a otras carpetas, como
  ``depth-anything-v2-small/``, y nunca reemplaza un archivo de modelo. Si un archivo
  no coincide, el script informa su ruta y lo deja como está. Un ``SHA256SUMS`` solo
  se reescribe para sumarle entradas: las que tenía se conservan.
- **Idempotente.** Si los archivos ya están y coinciden, no descarga nada.

No se protege contra dos ejecuciones simultáneas sobre la misma carpeta.

Código de salida: 0 si los 4 archivos quedaron presentes y verificados; 1 si algo
falló, con un mensaje que nombra la ruta.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Final, Protocol

from conversor3d.errores import COMANDO_OBTENER_MODELOS
from conversor3d.modelos import RAIZ_PROYECTO, VARIABLE_MODELOS, dir_modelos, estado_modelos

# --- Fuentes (docs/licencias.md §3, revisadas el 2026-12-05 y el 2026-12-06) -------

REVISION_TRIPOSR: Final = "5b521936b01fbe1890f6f9baed0254ab6351c04a"
"""Commit de ``huggingface.co/stabilityai/TripoSR`` (``5b52193`` en ``docs/licencias.md``)."""

REVISION_DINO: Final = "f205d5d8e640a89a2b8ef0369670dfc37cc07fc2"
"""Commit de ``huggingface.co/facebook/dino-vitb16`` (``f205d5d`` en ``docs/licencias.md``)."""

_HF: Final = "https://huggingface.co"


@dataclass(frozen=True)
class Fuente:
    """De dónde sale un archivo de modelo y cómo se reconoce."""

    relativa: PurePosixPath
    """Ruta bajo ``dir_modelos()``, como en ``ARCHIVOS_OBLIGATORIOS``: ``<componente>/...``."""
    url: str
    tamano: int
    """Tamaño exacto en bytes, según la fuente."""
    md5: str | None = None
    """md5 que publica la fuente, si publica uno."""

    @property
    def componente(self) -> str:
        return self.relativa.parts[0]

    @property
    def nombre(self) -> str:
        """Ruta relativa a la carpeta del componente: la que va en ``SHA256SUMS``."""
        return PurePosixPath(*self.relativa.parts[1:]).as_posix()


FUENTES: Final[tuple[Fuente, ...]] = (
    Fuente(
        PurePosixPath("triposr/config.yaml"),
        f"{_HF}/stabilityai/TripoSR/resolve/{REVISION_TRIPOSR}/config.yaml",
        987,
    ),
    Fuente(
        PurePosixPath("triposr/model.ckpt"),
        f"{_HF}/stabilityai/TripoSR/resolve/{REVISION_TRIPOSR}/model.ckpt",
        1_677_246_742,
    ),
    Fuente(
        PurePosixPath("triposr/dino-vitb16/config.json"),
        f"{_HF}/facebook/dino-vitb16/resolve/{REVISION_DINO}/config.json",
        454,
    ),
    Fuente(
        PurePosixPath("rembg/u2net.onnx"),
        "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx",
        175_997_641,
        md5="60024c5c889badc19c04ad937298a77b",  # rembg/sessions/u2net.py, v2.0.89
    ),
)
"""Los 4 archivos de design §2.6, en el orden de ``ARCHIVOS_OBLIGATORIOS``."""

NOMBRE_SUMAS: Final = "SHA256SUMS"
DIR_SUMAS_REPO: Final = RAIZ_PROYECTO / "models"
"""Carpeta de los ``SHA256SUMS`` versionados: ``models/<componente>/SHA256SUMS``."""

PREFIJO_TEMPORAL: Final = ".obtener-"
SUFIJO_TEMPORAL: Final = ".part"
BLOQUE: Final = 1 << 20  # 1 MiB por lectura
SEGUNDOS_SIN_RESPUESTA: Final = 60  # tiempo máximo de espera de cada operación de red
UMBRAL_PROGRESO: Final = 16 << 20  # se informa el avance de los archivos de más de 16 MiB
AGENTE_HTTP: Final = "conversor3d-obtener-modelos"

REMEDIO_EXISTENTE: Final = f"no se toca: bórralo y vuelve a ejecutar {COMANDO_OBTENER_MODELOS}"
REMEDIO_DESCARGA: Final = "no se guardó; si se repite, la fuente cambió: avisa antes de usarla"

_LINEA_SUMA: Final = re.compile(r"([0-9a-fA-F]{64}) [ *](.+)")
"""Línea de ``sha256sum``: el hash, un espacio y ``" "`` (texto) o ``"*"`` (binario)."""


class ErrorObtener(Exception):
    """Falló la obtención de un modelo. El mensaje nombra la ruta y se muestra sin traza.

    No es un ``ErrorConversor``: este script no es una puerta del conversor (CLI, web
    o MCP), sino un paso de la instalación.
    """


# --- Red ---------------------------------------------------------------------------


class _Cabeceras(Protocol):
    def get(self, nombre: str, /) -> str | None: ...


class Respuesta(Protocol):
    """Lo que el script usa de una respuesta de ``urllib``. Las pruebas la imitan."""

    headers: _Cabeceras

    def read(self, cantidad: int, /) -> bytes: ...


Abridor = Callable[[str], AbstractContextManager[Respuesta]]
Informador = Callable[[str], None]


def _es_https(url: str) -> bool:
    return urllib.parse.urlsplit(url).scheme.lower() == "https"


class _SoloHttps(urllib.request.HTTPRedirectHandler):
    """Sigue redirecciones solo hacia https. La biblioteca estándar acepta también http."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _es_https(newurl):
            raise urllib.error.HTTPError(
                newurl, code, f"{msg}: redirección a una URL que no es https", headers, fp
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def abrir_https(url: str) -> AbstractContextManager[Respuesta]:
    """Abre ``url``, que tiene que ser https, con ``urllib``. Es la única salida a la red."""
    if not _es_https(url):
        raise ValueError(f"solo se descarga por https: {url}")
    abridor = urllib.request.build_opener(_SoloHttps())
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE_HTTP})
    return abridor.open(pedido, timeout=SEGUNDOS_SIN_RESPUESTA)


def _modo_archivo() -> int:
    """0o666 menos la umask del proceso: el modo que tendría un ``open`` normal.

    ``mkstemp`` crea el temporal con 0600 y ``os.replace`` conserva ese modo; sin esto,
    en Linux o Colab los modelos quedarían legibles solo por su dueño. En Windows
    ``chmod`` solo mira el bit de escritura.
    """
    mascara = os.umask(0)
    os.umask(mascara)
    return 0o666 & ~mascara


_MODO_ARCHIVO: Final = _modo_archivo()


def _imprimir(texto: str) -> None:
    print(texto, flush=True)


def _mib(cantidad: int) -> str:
    return f"{cantidad / (1 << 20):.1f} MiB"


# --- SHA256SUMS ----------------------------------------------------------------------


def _leer_sumas(ruta: Path) -> dict[str, str] | None:
    """Entradas ``nombre -> sha256`` (en minúsculas) de un ``SHA256SUMS``; None si no existe.

    Acepta los dos formatos de ``sha256sum`` (``"  "`` y ``" *"``), fines de línea LF o
    CRLF y líneas vacías. Cualquier otra línea es un error con la ruta y el número.
    """
    try:
        texto = ruta.read_text(encoding="utf-8-sig")  # tolera el BOM de algunos editores
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise ErrorObtener(f"no se puede leer {ruta}: {exc}") from exc
    entradas: dict[str, str] = {}
    for numero, linea in enumerate(texto.splitlines(), start=1):
        if not linea.strip():
            continue
        coincidencia = _LINEA_SUMA.fullmatch(linea)
        if coincidencia is None:
            raise ErrorObtener(
                f"{ruta}, línea {numero}: no tiene el formato '<sha256>  <archivo>'"
            )
        sha, nombre = coincidencia[1].lower(), coincidencia[2]
        if entradas.setdefault(nombre, sha) != sha:
            raise ErrorObtener(f"{ruta}: {nombre} aparece dos veces con SHA-256 distintos")
    return entradas


def _referencia(
    ruta_destino: Path, ruta_repo: Path | None
) -> tuple[dict[str, str] | None, dict[str, tuple[str, Path]]]:
    """Lee el ``SHA256SUMS`` del destino y el del repo, y los combina.

    Devuelve las entradas del destino (None si no tiene) y, por nombre, el SHA-256
    esperado con el archivo del que sale. Si los dos archivos dan hashes distintos
    para un mismo nombre, falla nombrando los dos. Cuando el destino es la carpeta del
    repo se lee el mismo archivo dos veces, y no hay conflicto posible.
    """
    del_destino = _leer_sumas(ruta_destino)
    del_repo = None if ruta_repo is None else _leer_sumas(ruta_repo)
    esperados: dict[str, tuple[str, Path]] = {}
    for origen, entradas in ((ruta_destino, del_destino), (ruta_repo, del_repo)):
        for nombre, sha in (entradas or {}).items():
            previo = esperados.setdefault(nombre, (sha, origen))
            if previo[0] != sha:
                raise ErrorObtener(
                    f"{previo[1]} y {origen} dan SHA-256 distintos para {nombre}; "
                    "revisa cuál es el correcto antes de seguir"
                )
    return del_destino, esperados


def _texto_sumas(entradas: Sequence[tuple[str, str]]) -> bytes:
    """Formato de ``sha256sum`` en modo texto, con LF: ``sha256sum -c`` lo verifica."""
    return "".join(f"{sha}  {nombre}\n" for nombre, sha in entradas).encode("utf-8")


# --- Archivos ------------------------------------------------------------------------


@dataclass(frozen=True)
class _Resumen:
    tamano: int
    sha256: str
    md5: str | None


def _resumir(ruta: Path, con_md5: bool) -> _Resumen:
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False) if con_md5 else None
    tamano = 0
    try:
        with ruta.open("rb") as archivo:
            while bloque := archivo.read(BLOQUE):
                tamano += len(bloque)
                sha.update(bloque)
                if md5 is not None:
                    md5.update(bloque)
    except OSError as exc:
        raise ErrorObtener(f"no se puede leer {ruta}: {exc}") from exc
    return _Resumen(tamano, sha.hexdigest(), None if md5 is None else md5.hexdigest())


def _comprobar(
    ruta: Path,
    fuente: Fuente,
    resumen: _Resumen,
    esperado: tuple[str, Path] | None,
    remedio: str,
) -> None:
    """Compara ``resumen`` con la fuente (tamaño y md5) y con el registro (SHA-256)."""
    if resumen.tamano != fuente.tamano:
        raise ErrorObtener(
            f"{ruta}: mide {resumen.tamano} bytes y la fuente publica {fuente.tamano}; {remedio}"
        )
    if fuente.md5 is not None and resumen.md5 != fuente.md5:
        raise ErrorObtener(
            f"{ruta}: su md5 es {resumen.md5} y la fuente publica {fuente.md5}; {remedio}"
        )
    if esperado is not None and resumen.sha256 != esperado[0]:
        raise ErrorObtener(
            f"{ruta}: su SHA-256 es {resumen.sha256} y {esperado[1]} registra "
            f"{esperado[0]}; {remedio}"
        )


def _escribir_atomico(ruta: Path, contenido: bytes) -> None:
    """Escribe ``contenido`` en un temporal de la misma carpeta y lo renombra a ``ruta``."""
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        descriptor, nombre = tempfile.mkstemp(
            prefix=PREFIJO_TEMPORAL, suffix=SUFIJO_TEMPORAL, dir=ruta.parent
        )
    except OSError as exc:
        raise ErrorObtener(f"no se puede escribir en {ruta.parent}: {exc}") from exc
    temporal = Path(nombre)
    try:
        with os.fdopen(descriptor, "wb") as archivo:
            archivo.write(contenido)
            archivo.flush()
            os.fsync(archivo.fileno())
        os.chmod(temporal, _MODO_ARCHIVO)
        os.replace(temporal, ruta)
    except OSError as exc:
        temporal.unlink(missing_ok=True)
        raise ErrorObtener(f"no se puede escribir {ruta}: {exc}") from exc
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise


def _bajar(
    fuente: Fuente, archivo: BinaryIO, ruta: Path, abrir: Abridor, informar: Informador
) -> _Resumen:
    """Copia la respuesta de ``fuente.url`` a ``archivo`` y calcula sus hashes al pasar."""
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False) if fuente.md5 is not None else None
    recibidos = 0
    paso = max(fuente.tamano // 10, 1)
    proximo_aviso = paso
    with abrir(fuente.url) as respuesta:
        anunciado = respuesta.headers.get("Content-Length")
        if anunciado is not None and anunciado.strip().isdigit():
            if int(anunciado) != fuente.tamano:
                raise ErrorObtener(
                    f"{fuente.url} anuncia {anunciado.strip()} bytes y la fuente publica "
                    f"{fuente.tamano}; no se guardó {ruta}"
                )
        while bloque := respuesta.read(BLOQUE):
            recibidos += len(bloque)
            if recibidos > fuente.tamano:
                raise ErrorObtener(
                    f"{fuente.url} envía más de {fuente.tamano} bytes; no se guardó {ruta}"
                )
            archivo.write(bloque)
            sha.update(bloque)
            if md5 is not None:
                md5.update(bloque)
            if fuente.tamano >= UMBRAL_PROGRESO and recibidos >= proximo_aviso:
                informar(
                    f"  {recibidos * 100 // fuente.tamano} % "
                    f"({_mib(recibidos)} de {_mib(fuente.tamano)})"
                )
                proximo_aviso += paso
    return _Resumen(recibidos, sha.hexdigest(), None if md5 is None else md5.hexdigest())


def _descargar(
    ruta: Path,
    fuente: Fuente,
    esperado: tuple[str, Path] | None,
    abrir: Abridor,
    informar: Informador,
) -> str:
    """Descarga ``fuente`` a ``ruta`` en forma atómica y devuelve su SHA-256."""
    informar(f"descargando {fuente.url}\n  a {ruta} ({_mib(fuente.tamano)})")
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        descriptor, nombre = tempfile.mkstemp(
            prefix=PREFIJO_TEMPORAL, suffix=SUFIJO_TEMPORAL, dir=ruta.parent
        )
    except OSError as exc:
        raise ErrorObtener(f"no se puede escribir en {ruta.parent}: {exc}") from exc
    temporal = Path(nombre)
    try:
        with os.fdopen(descriptor, "wb") as archivo:
            resumen = _bajar(fuente, archivo, ruta, abrir, informar)
            archivo.flush()
            os.fsync(archivo.fileno())
        _comprobar(ruta, fuente, resumen, esperado, REMEDIO_DESCARGA)
        os.chmod(temporal, _MODO_ARCHIVO)  # mkstemp lo crea con 0600
        if os.path.lexists(ruta):
            raise ErrorObtener(f"{ruta} apareció durante la descarga; no se reemplaza")
        os.replace(temporal, ruta)
    except ErrorObtener:
        temporal.unlink(missing_ok=True)
        raise
    except (OSError, http.client.HTTPException) as exc:  # red (URLError, timeout) o disco
        temporal.unlink(missing_ok=True)
        raise ErrorObtener(f"no se pudo descargar {fuente.url} a {ruta}: {exc}") from exc
    except BaseException:  # Ctrl+C incluido: no queda el temporal
        temporal.unlink(missing_ok=True)
        raise
    return resumen.sha256


# --- Obtención -----------------------------------------------------------------------


@dataclass(frozen=True)
class Resultado:
    dir_modelos: Path
    descargados: tuple[Path, ...]
    verificados: tuple[Path, ...]
    """Los que ya estaban y coinciden: no se descargaron."""
    sumas_escritas: tuple[Path, ...]


def obtener_modelos(
    destino: Path | None = None,
    *,
    fuentes: Sequence[Fuente] = FUENTES,
    dir_sumas_repo: Path | None = DIR_SUMAS_REPO,
    abrir: Abridor = abrir_https,
    informar: Informador = _imprimir,
) -> Resultado:
    """Deja los archivos de ``fuentes`` en ``destino`` (por defecto ``dir_modelos()``).

    Por componente (``triposr``, ``rembg``): verifica los archivos que ya están,
    descarga los que faltan y, si el ``SHA256SUMS`` del destino no existe o le falta
    alguna entrada, lo escribe completo. ``dir_sumas_repo`` es la carpeta de los
    ``SHA256SUMS`` versionados (None para no usarlos). Falla con ``ErrorObtener`` en el
    primer problema; lo ya verificado queda en su lugar.
    """
    base = Path(os.path.abspath(dir_modelos() if destino is None else destino))
    descargados: list[Path] = []
    verificados: list[Path] = []
    sumas_escritas: list[Path] = []
    for componente in dict.fromkeys(fuente.componente for fuente in fuentes):
        grupo = [fuente for fuente in fuentes if fuente.componente == componente]
        ruta_sumas = base / componente / NOMBRE_SUMAS
        ruta_repo = (
            None
            if dir_sumas_repo is None
            else Path(os.path.abspath(dir_sumas_repo)) / componente / NOMBRE_SUMAS
        )
        del_destino, esperados = _referencia(ruta_sumas, ruta_repo)
        obtenidos: dict[str, str] = {}
        for fuente in grupo:
            ruta = base.joinpath(*fuente.relativa.parts)
            esperado = esperados.get(fuente.nombre)
            if ruta.is_file():
                resumen = _resumir(ruta, con_md5=fuente.md5 is not None)
                _comprobar(ruta, fuente, resumen, esperado, REMEDIO_EXISTENTE)
                obtenidos[fuente.nombre] = resumen.sha256
                verificados.append(ruta)
                informar(f"ya estaba y coincide: {ruta}")
            elif os.path.lexists(ruta):
                raise ErrorObtener(f"{ruta} existe pero no es un archivo; no se toca")
            else:
                obtenidos[fuente.nombre] = _descargar(ruta, fuente, esperado, abrir, informar)
                descargados.append(ruta)
            if esperado is None:
                informar(
                    f"aviso: {fuente.nombre} no estaba en ningún {NOMBRE_SUMAS}; se registra "
                    "verificado solo contra la fuente (tamaño"
                    + (" y md5)" if fuente.md5 is not None else ")")
                )
        if del_destino is None or any(nombre not in del_destino for nombre in obtenidos):
            ajenas = [(n, s) for n, s in (del_destino or {}).items() if n not in obtenidos]
            _escribir_atomico(ruta_sumas, _texto_sumas([*obtenidos.items(), *ajenas]))
            sumas_escritas.append(ruta_sumas)
            informar(f"registrado: {ruta_sumas}")
    return Resultado(base, tuple(descargados), tuple(verificados), tuple(sumas_escritas))


def main(argv: Sequence[str] | None = None) -> int:
    argparse.ArgumentParser(
        description=(
            "Descarga los modelos de TripoSR y rembg (design §2.6) y verifica su "
            "SHA-256 contra SHA256SUMS. Es lo único del proyecto que usa la red."
        ),
        epilog=f"Carpeta de destino: la variable {VARIABLE_MODELOS} o <raíz del proyecto>/models.",
    ).parse_args(argv)
    try:
        resultado = obtener_modelos()
    except ErrorObtener as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    estado = estado_modelos(resultado.dir_modelos)
    if estado.faltantes:  # no debería pasar: obtener_modelos falla antes
        faltan = ", ".join(str(archivo.ruta) for archivo in estado.faltantes)
        print(f"error: siguen faltando {faltan}", file=sys.stderr)
        return 1
    print(
        f"listo: {len(resultado.descargados)} descargados y {len(resultado.verificados)} "
        f"que ya estaban; los {len(estado.archivos)} archivos de modelo están en "
        f"{estado.dir_modelos}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
