"""Convierte ``model.ckpt`` de TripoSR a ``model.safetensors`` para estudiarlo con REA
(tarea 3.8; design §6.10).

REA lee GGUF y safetensors, no el pickle de ``torch.save`` (exploration §7). Este script
copia el ``state_dict`` de ``<dir_modelos()>/triposr/model.ckpt`` a
``<dir_modelos()>/triposr/model.safetensors``. ``dir_modelos()`` es la variable
``CONVERSOR3D_MODELOS`` o ``<raíz del proyecto>/models``. La app no lee ese archivo:
sigue cargando ``model.ckpt``, como dice la spec. git lo ignora y no se versiona.

Uso::

    uv run python scripts/ckpt_a_safetensors.py [--confiar-pickle]

Pasos (design §6.10):

1. **Hash.** Calcula el SHA-256 de ``model.ckpt`` y lo compara con el de
   ``models/triposr/SHA256SUMS`` **versionado en git** (``REGISTRO_SHA256_TRIPOSR``, el
   ancla de B12), no con el que esté junto a los pesos. Si no coincide, o si el registro
   no lo tiene, no carga nada.
2. **Carga segura.** ``torch.load(map_location="cpu", weights_only=True)``, con
   ``mmap=True`` si el archivo es un zip (el formato de ``torch.save``): el archivo se
   mapea en lugar de copiarse a la RAM. Si ``weights_only=True`` lo rechaza, aborta con
   una explicación. Solo con ``--confiar-pickle``, y con el hash del paso 1 ya
   verificado, lo vuelve a leer con ``weights_only=False``, que puede ejecutar código
   del pickle. Justo antes recalcula el hash: si el archivo cambió, no lo lee.
3. **Tensores.** Toma el ``state_dict`` (el objeto cargado o, si la trae, su clave
   ``"state_dict"``) y comprueba que todo sea un tensor denso con clave de texto. Aplica
   ``contiguous()`` y clona los tensores que comparten almacenamiento con otro, porque
   safetensors no los acepta. Los demás no se clonan: con ``mmap`` serían 1,7 GB más de
   RAM, y safetensors 0.8 escribe desde el puntero de cada tensor, sin copiarlo.
4. **Escritura atómica.** ``safetensors.torch.save_file`` a un temporal
   ``.ckpt_a_safetensors-*.part`` de la misma carpeta, con metadatos de origen, hash y
   fecha (``metadatos``).
5. **Relectura.** Relee el temporal y lo compara con el ``state_dict`` cargado: claves,
   formas, dtypes, valores (``torch.equal``; si hay NaN, bit a bit) y metadatos. Solo si
   todo coincide lo renombra a ``model.safetensors`` con ``os.replace``. Si algo falla,
   borra el temporal y deja como estaba el ``model.safetensors`` anterior, si había uno.

No modifica ``model.ckpt`` ni ningún ``SHA256SUMS``. Un corte de energía o un ``kill``
pueden dejar el temporal (git lo ignora y se borra a mano), pero nunca un
``model.safetensors`` a medias.

Código de salida: 0 si el archivo quedó escrito y verificado; 1 si algo falló, con un
mensaje que nombra la ruta.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import pickle
import re
import sys
import tempfile
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from conversor3d.errores import COMANDO_OBTENER_MODELOS
from conversor3d.modelos import RAIZ_PROYECTO, VARIABLE_MODELOS, dir_modelos
from conversor3d.reconstruccion import REGISTRO_SHA256_TRIPOSR

if TYPE_CHECKING:
    import torch

NOMBRE_CKPT: Final = "model.ckpt"
NOMBRE_SALIDA: Final = "model.safetensors"
PREFIJO_TEMPORAL: Final = ".ckpt_a_safetensors-"
SUFIJO_TEMPORAL: Final = ".part"
OPCION_CONFIAR: Final = "--confiar-pickle"

CARGA_SEGURA: Final = "weights_only=True"
CARGA_CONFIADA: Final = "weights_only=False"

_LINEA_SUMA: Final = re.compile(r"([0-9a-fA-F]{64}) [ *](.+)")
"""Línea de ``sha256sum``: el hash, un espacio y ``" "`` (texto) o ``"*"`` (binario)."""

Cargador = Callable[..., Any]
"""``torch.load``. Las pruebas inyectan el original, porque ``sin_pesos`` lo bloquea."""
Abridor = Callable[..., Any]
"""``safetensors.safe_open``, por el mismo motivo."""
Informador = Callable[[str], None]


class ErrorConversion(Exception):
    """La conversión no se hizo. El mensaje nombra la ruta y se muestra sin traza."""


@dataclass(frozen=True)
class Resultado:
    destino: Path
    tensores: int
    parametros: int
    """Elementos de todos los tensores, sumados."""
    bytes_destino: int
    sha256_origen: str
    sha256_destino: str
    carga: str
    """``CARGA_SEGURA`` o ``CARGA_CONFIADA``."""
    clonados: tuple[str, ...]
    """Claves de los tensores que compartían almacenamiento y se clonaron."""
    metadatos: dict[str, str]


def _imprimir(texto: str) -> None:
    print(texto, flush=True)


def _modo_archivo() -> int:
    """0o666 menos la umask: ``mkstemp`` crea el temporal con 0600 (como en obtener_modelos)."""
    mascara = os.umask(0)
    os.umask(mascara)
    return 0o666 & ~mascara


_MODO_ARCHIVO: Final = _modo_archivo()


def _cargadores() -> tuple[Cargador, Abridor]:
    """``torch.load`` y ``safetensors.safe_open``, importados recién cuando hacen falta."""
    import torch
    from safetensors import safe_open

    return torch.load, safe_open


# --- 1. Hash -------------------------------------------------------------------------


def sha256_archivo(ruta: Path) -> str:
    try:
        with ruta.open("rb") as archivo:
            return hashlib.file_digest(archivo, "sha256").hexdigest()
    except OSError as exc:
        raise ErrorConversion(f"no se puede leer {ruta}: {exc}") from exc


def sha256_registrado(registro: Path, nombre: str) -> str:
    """SHA-256 de ``nombre`` en ``registro`` (formato de ``sha256sum``), en minúsculas.

    Es estricto: falla si el registro no se puede leer, si una línea no tiene el formato,
    si ``nombre`` no aparece o si aparece con dos hashes distintos.
    """
    try:
        texto = registro.read_text(encoding="utf-8-sig")  # tolera el BOM de algunos editores
    except (OSError, UnicodeDecodeError) as exc:
        raise ErrorConversion(f"no se puede leer el registro {registro}: {exc}") from exc
    encontrados: set[str] = set()
    for numero, linea in enumerate(texto.splitlines(), start=1):
        if not linea.strip():
            continue
        coincidencia = _LINEA_SUMA.fullmatch(linea)
        if coincidencia is None:
            raise ErrorConversion(
                f"{registro}, línea {numero}: no tiene el formato '<sha256>  <archivo>'"
            )
        if coincidencia[2] == nombre:
            encontrados.add(coincidencia[1].lower())
    if not encontrados:
        raise ErrorConversion(f"{registro} no registra {nombre}: no hay contra qué verificarlo")
    if len(encontrados) > 1:
        raise ErrorConversion(f"{registro} registra {nombre} con SHA-256 distintos")
    return encontrados.pop()


# --- 2. Carga ------------------------------------------------------------------------


def _motivo_rechazo(exc: pickle.UnpicklingError) -> str:
    """La línea útil del rechazo de ``weights_only`` (p. ej. ``Unsupported global: ...``)."""
    for linea in str(exc).splitlines():
        if "WeightsUnpickler error" in linea:
            return f" ({linea.strip()})"
    return ""


def cargar_ckpt(
    ruta: Path, confiar_pickle: bool, cargar: Cargador, sha256_verificado: str
) -> tuple[Any, str]:
    """Lee ``ruta`` con ``weights_only=True`` y, solo con ``confiar_pickle``, con ``False``.

    ``sha256_verificado`` es el hash que ``convertir`` ya comparó con el registro. Antes de
    ``weights_only=False`` se vuelve a calcular: si el archivo cambió desde la verificación,
    no se ejecuta su pickle. Devuelve el objeto cargado y el modo de carga.
    """
    mmap = zipfile.is_zipfile(ruta)
    try:
        return cargar(ruta, map_location="cpu", weights_only=True, mmap=mmap), CARGA_SEGURA
    except pickle.UnpicklingError as exc:
        rechazo = exc
    except (OSError, RuntimeError, EOFError, ValueError) as exc:
        raise ErrorConversion(f"no se pudo leer {ruta}: {exc}") from exc
    if not confiar_pickle:
        raise ErrorConversion(
            f"{ruta}: torch.load(weights_only=True) lo rechaza{_motivo_rechazo(rechazo)}. "
            f"Su SHA-256 coincide con el registro: si confías en el archivo, vuelve a "
            f"ejecutar con {OPCION_CONFIAR}, que lo lee con weights_only=False y puede "
            "ejecutar código del pickle"
        ) from rechazo
    if sha256_archivo(ruta) != sha256_verificado:
        raise ErrorConversion(
            f"{ruta} cambió después de verificar su SHA-256; no se lee con {CARGA_CONFIADA}"
        )
    try:
        return cargar(ruta, map_location="cpu", weights_only=False, mmap=mmap), CARGA_CONFIADA
    except Exception as exc:  # un pickle arbitrario puede lanzar cualquier cosa
        raise ErrorConversion(f"no se pudo leer {ruta} con {CARGA_CONFIADA}: {exc}") from exc


# --- 3. Tensores ---------------------------------------------------------------------


def extraer_tensores(
    objeto: Any, ruta: Path, informar: Informador = _imprimir
) -> dict[str, torch.Tensor]:
    """El ``state_dict`` de ``objeto``: el propio objeto o su clave ``"state_dict"``.

    Si usa la clave ``"state_dict"``, informa qué otras claves de la raíz quedan afuera.
    Falla, nombrando las claves, si algún valor no es un tensor denso o alguna clave no es
    texto. safetensors solo guarda tensores densos con nombre.
    """
    import torch

    estado = objeto
    if isinstance(objeto, Mapping) and isinstance(objeto.get("state_dict"), Mapping):
        estado = objeto["state_dict"]
        ignoradas = [repr(clave) for clave in objeto if clave != "state_dict"]
        if ignoradas:
            informar(f"se convierte solo 'state_dict'; quedan afuera: {', '.join(ignoradas)}")
    if not isinstance(estado, Mapping):
        raise ErrorConversion(f"{ruta} no contiene un state_dict: contiene un {type(estado).__name__}")
    malas = [
        f"{clave!r} ({type(valor).__name__})"
        for clave, valor in estado.items()
        if not isinstance(clave, str) or not isinstance(valor, torch.Tensor)
    ]
    if malas:
        raise ErrorConversion(
            f"{ruta}: el state_dict tiene entradas que no son tensores con clave de texto: "
            + ", ".join(malas)
        )
    dispersos = [clave for clave, valor in estado.items() if valor.layout != torch.strided]
    if dispersos:
        raise ErrorConversion(f"{ruta}: safetensors no guarda tensores dispersos: {dispersos}")
    return dict(estado)


def preparar(tensores: Mapping[str, torch.Tensor]) -> tuple[dict[str, torch.Tensor], tuple[str, ...]]:
    """Tensores contiguos, con los que comparten almacenamiento ya clonados.

    Primero ``contiguous()``: una vista no contigua pasa a ser una copia propia y deja de
    compartir. Después se agrupan por la dirección de su almacenamiento, el mismo criterio
    de safetensors, y se clonan los de cada grupo con más de uno. Devuelve los tensores y
    las claves clonadas, en orden.
    """
    import torch

    contiguos = {clave: tensor.contiguous() for clave, tensor in tensores.items()}
    por_almacenamiento: dict[int, list[str]] = {}
    for clave, tensor in contiguos.items():
        if tensor.numel():  # sin elementos no hay datos que compartir
            por_almacenamiento.setdefault(tensor.untyped_storage().data_ptr(), []).append(clave)
    clonados = tuple(
        sorted(clave for claves in por_almacenamiento.values() if len(claves) > 1 for clave in claves)
    )
    for clave in clonados:
        contiguos[clave] = contiguos[clave].clone(memory_format=torch.contiguous_format)
    return contiguos, clonados


def metadatos(ckpt: Path, sha256: str, registro: Path, carga: str, ahora: datetime) -> dict[str, str]:
    """Metadatos de texto del ``.safetensors``: de dónde sale, con qué hash y cuándo.

    ``format: pt`` es la convención de safetensors y transformers para tensores de torch.
    El registro se nombra relativo al repo cuando está dentro (no deja rutas locales).
    """
    try:
        nombre_registro = registro.resolve().relative_to(RAIZ_PROYECTO).as_posix()
    except ValueError:
        nombre_registro = registro.name
    return {
        "format": "pt",
        "origen": ckpt.name,
        "sha256_origen": sha256,
        "registro_sha256": nombre_registro,
        "carga": carga,
        "fecha_utc": ahora.astimezone(UTC).isoformat(timespec="seconds"),
        "conversor": "scripts/ckpt_a_safetensors.py (conversor3d, tarea 3.8)",
    }


# --- 5. Relectura --------------------------------------------------------------------


def mismos_valores(a: torch.Tensor, b: torch.Tensor) -> bool:
    """``torch.equal``; si da False con tensores de coma flotante, compara los bits.

    ``torch.equal`` da False si hay NaN (NaN ≠ NaN). Con los bits, un NaN copiado tal cual
    cuenta como igual. Se usa con forma y dtype ya iguales.
    """
    import torch

    if torch.equal(a, b):
        return True
    if not (a.is_floating_point() or a.is_complex()):
        return False
    entero = {1: torch.uint8, 2: torch.int16, 4: torch.int32, 8: torch.int64}.get(a.element_size())
    if entero is None:
        return False
    bits_a = a.contiguous().reshape(-1).view(entero)
    bits_b = b.contiguous().reshape(-1).view(entero)
    return torch.equal(bits_a, bits_b)


def _diferencia(leido: torch.Tensor, original: torch.Tensor) -> str | None:
    if tuple(leido.shape) != tuple(original.shape):
        return f"forma {tuple(leido.shape)} en lugar de {tuple(original.shape)}"
    if leido.dtype != original.dtype:
        return f"dtype {leido.dtype} en lugar de {original.dtype}"
    if not mismos_valores(leido, original):
        return "valores distintos"
    return None


def verificar(
    ruta: Path,
    originales: Mapping[str, torch.Tensor],
    metadatos_esperados: Mapping[str, str],
    abrir: Abridor,
) -> None:
    """Relee ``ruta`` y la compara con ``originales``: claves, formas, dtypes y valores.

    Lee un tensor por vez, así que la memoria extra es la del tensor más grande. Falla
    con ``ErrorConversion`` y las primeras diferencias.
    """
    diferencias: list[str] = []
    try:
        with abrir(str(ruta), framework="pt", device="cpu") as archivo:
            if dict(archivo.metadata() or {}) != dict(metadatos_esperados):
                diferencias.append("metadatos distintos")
            claves = set(archivo.keys())
            diferencias += [f"{clave}: falta" for clave in sorted(originales.keys() - claves)]
            diferencias += [f"{clave}: sobra" for clave in sorted(claves - originales.keys())]
            for clave in sorted(claves & originales.keys()):
                diferencia = _diferencia(archivo.get_tensor(clave), originales[clave])
                if diferencia is not None:
                    diferencias.append(f"{clave}: {diferencia}")
    except Exception as exc:
        raise ErrorConversion(f"no se pudo releer {ruta}: {exc}") from exc
    if diferencias:
        muestra = "; ".join(diferencias[:5])
        if len(diferencias) > 5:
            muestra += f"; y {len(diferencias) - 5} más"
        raise ErrorConversion(f"la relectura de {ruta} no coincide con lo cargado: {muestra}")


# --- 4 y 5. Escritura atómica verificada ---------------------------------------------


def _escribir_verificado(
    tensores: Mapping[str, torch.Tensor],
    originales: Mapping[str, torch.Tensor],
    destino: Path,
    meta: Mapping[str, str],
    abrir: Abridor,
) -> None:
    """``save_file`` a un temporal, relectura y recién entonces ``os.replace`` a ``destino``."""
    from safetensors.torch import save_file

    try:
        descriptor, nombre = tempfile.mkstemp(
            prefix=PREFIJO_TEMPORAL, suffix=SUFIJO_TEMPORAL, dir=destino.parent
        )
        os.close(descriptor)
    except OSError as exc:
        raise ErrorConversion(f"no se puede escribir en {destino.parent}: {exc}") from exc
    temporal = Path(nombre)
    try:
        try:
            save_file(dict(tensores), temporal, metadata=dict(meta))
            with temporal.open("rb+") as archivo:
                os.fsync(archivo.fileno())
            os.chmod(temporal, _MODO_ARCHIVO)
        except Exception as exc:
            raise ErrorConversion(f"no se pudo escribir {temporal}: {exc}") from exc
        verificar(temporal, originales, meta, abrir)
        try:
            os.replace(temporal, destino)
        except OSError as exc:
            raise ErrorConversion(f"no se pudo renombrar {temporal} a {destino}: {exc}") from exc
    except BaseException:  # Ctrl+C incluido: no queda el temporal
        temporal.unlink(missing_ok=True)
        raise


# --- Conversión ----------------------------------------------------------------------


def convertir(
    ckpt: Path,
    destino: Path,
    *,
    registro: Path = REGISTRO_SHA256_TRIPOSR,
    confiar_pickle: bool = False,
    cargar: Cargador | None = None,
    abrir: Abridor | None = None,
    ahora: datetime | None = None,
    informar: Informador = _imprimir,
) -> Resultado:
    """Convierte ``ckpt`` en ``destino`` con los pasos 1 a 5 del docstring del módulo.

    ``cargar`` y ``abrir`` son ``torch.load`` y ``safetensors.safe_open`` (None: los
    reales); ``ahora`` fija la fecha de los metadatos. Falla con ``ErrorConversion``; si
    falla, ``destino`` queda como estaba.
    """
    ckpt, destino = Path(ckpt), Path(destino)
    if not ckpt.is_file():
        raise ErrorConversion(f"no existe {ckpt}: obténlo con {COMANDO_OBTENER_MODELOS}")
    if cargar is None or abrir is None:
        reales = _cargadores()
        cargar = cargar or reales[0]
        abrir = abrir or reales[1]

    informar(f"calculando el SHA-256 de {ckpt}")
    sha_origen = sha256_archivo(ckpt)
    esperado = sha256_registrado(registro, ckpt.name)
    if sha_origen != esperado:
        raise ErrorConversion(
            f"{ckpt}: su SHA-256 es {sha_origen} y {registro} registra {esperado}; no se convierte"
        )
    informar(f"SHA-256 verificado contra {registro}: {sha_origen}")

    objeto, carga = cargar_ckpt(ckpt, confiar_pickle, cargar, sha_origen)
    informar(f"cargado con {carga}")
    originales = extraer_tensores(objeto, ckpt, informar)
    del objeto
    tensores, clonados = preparar(originales)
    if clonados:
        informar(f"clonados por compartir almacenamiento: {', '.join(clonados)}")

    meta = metadatos(ckpt, sha_origen, registro, carga, ahora or datetime.now(UTC))
    informar(f"escribiendo y releyendo {len(tensores)} tensores")
    _escribir_verificado(tensores, originales, destino, meta, abrir)
    del tensores

    return Resultado(
        destino=destino,
        tensores=len(originales),
        parametros=sum(tensor.numel() for tensor in originales.values()),
        bytes_destino=destino.stat().st_size,
        sha256_origen=sha_origen,
        sha256_destino=sha256_archivo(destino),
        carga=carga,
        clonados=clonados,
        metadatos=dict(meta),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Convierte models/triposr/model.ckpt a model.safetensors para estudiarlo con "
            "REA (design §6.10). Verifica el SHA-256 contra el SHA256SUMS versionado y "
            "relee lo escrito antes de dejarlo en su lugar."
        ),
        epilog=f"Carpeta de modelos: la variable {VARIABLE_MODELOS} o <raíz del proyecto>/models.",
    )
    parser.add_argument(
        OPCION_CONFIAR,
        action="store_true",
        help=(
            "si torch.load(weights_only=True) rechaza el archivo, leerlo con "
            "weights_only=False, que puede ejecutar código del pickle. El SHA-256 se "
            "verifica igual: sin coincidencia no se carga nada"
        ),
    )
    argumentos = parser.parse_args(argv)
    carpeta = dir_modelos() / "triposr"
    try:
        resultado = convertir(
            carpeta / NOMBRE_CKPT,
            carpeta / NOMBRE_SALIDA,
            registro=REGISTRO_SHA256_TRIPOSR,
            confiar_pickle=argumentos.confiar_pickle,
        )
    except ErrorConversion as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"listo: {resultado.destino}\n"
        f"  {resultado.tensores} tensores, {resultado.parametros} parámetros, "
        f"{resultado.bytes_destino} bytes\n"
        f"  SHA-256: {resultado.sha256_destino}\n"
        f"  relectura: claves, formas, dtypes y valores iguales a {NOMBRE_CKPT} "
        f"({resultado.carga})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
