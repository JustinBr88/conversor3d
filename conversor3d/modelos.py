"""Modelos locales: carpeta, estado de los archivos y modo sin conexión (design §2.6 y §6.8).

Solo usa la biblioteca estándar y los tipos de ``tipos.py``: no importa torch,
transformers, rembg, gradio ni mcp (RNF-05), porque ``activar_offline`` tiene que
correr *antes* de importarlos.

Variables de entorno de ``activar_offline``, verificadas el 2026-12-05 en el código
instalado por ``uv.lock`` (design §6.8 las daba "sin verificar"):

- ``HF_HUB_OFFLINE=1``: huggingface_hub 0.36.2, ``constants.py:165``:
  ``HF_HUB_OFFLINE = _is_true(os.environ.get("HF_HUB_OFFLINE") or
  os.environ.get("TRANSFORMERS_OFFLINE"))``. ``_is_true`` acepta "1", "ON", "YES" o
  "TRUE". Se lee **al importar** huggingface_hub: cambiarla después no tiene efecto.
- ``TRANSFORMERS_OFFLINE=1``: transformers 4.57.6 ya no la lee; ``utils/hub.py:81``
  copia ``huggingface_hub.constants.HF_HUB_OFFLINE``, que la acepta como alias. Por el
  ``or``, si ``HF_HUB_OFFLINE`` ya vale algo no vacío (p. ej. "0"), el alias no cuenta.
- ``HF_HUB_DISABLE_TELEMETRY=1``: huggingface_hub 0.36.2, ``constants.py:172``. La
  telemetría también se apaga sola con ``HF_HUB_OFFLINE`` (``utils/_telemetry.py:67``).
- ``GRADIO_ANALYTICS_ENABLED=False``: gradio 6.17.3, ``analytics.py:46``:
  ``os.getenv("GRADIO_ANALYTICS_ENABLED", "True") == "True"``; con ``False`` tampoco
  se consulta la última versión en PyPI (``blocks.py:1107``).
- ``U2NET_HOME=<dir_modelos()>/rembg``: rembg 2.0.89, ``sessions/base.py:156``. Además
  de evitar la carpeta ``~/.u2net``, es **obligatoria** para A14: ``u2net_custom``
  rechaza un ``model_path`` que no esté bajo ``U2NET_HOME`` (``validate_model_path``,
  ``base.py:200``). Por eso esta variable se fija siempre y las demás con ``setdefault``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Final

from conversor3d.tipos import ArchivoModelo, ComponenteModelo, EstadoModelos

VARIABLE_MODELOS: Final = "CONVERSOR3D_MODELOS"
"""Variable de entorno que cambia la carpeta de modelos (B13)."""

RAIZ_PROYECTO: Final = Path(__file__).resolve().parent.parent
"""Raíz del repositorio. Vale porque ``uv sync`` instala el paquete en modo editable:
``conversor3d/`` queda dentro del repo, junto a ``models/``."""

ARCHIVOS_OBLIGATORIOS: Final[tuple[tuple[ComponenteModelo, PurePosixPath], ...]] = (
    ("triposr", PurePosixPath("triposr/config.yaml")),
    ("triposr", PurePosixPath("triposr/model.ckpt")),
    ("triposr", PurePosixPath("triposr/dino-vitb16/config.json")),
    ("rembg", PurePosixPath("rembg/u2net.onnx")),
)
"""Los 4 archivos de modelo obligatorios (design §2.6, B12), relativos a ``dir_modelos()``."""

VARIABLES_OFFLINE: Final[Mapping[str, str]] = MappingProxyType(
    {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "GRADIO_ANALYTICS_ENABLED": "False",
    }
)
"""Variables que ``activar_offline`` define si el usuario no las definió (§6.8)."""

VARIABLE_REMBG: Final = "U2NET_HOME"
"""Carpeta de modelos de rembg; ``activar_offline`` la fija en ``<dir_modelos()>/rembg``."""


def dir_modelos() -> Path:
    """Carpeta de modelos: ``CONVERSOR3D_MODELOS`` o ``<raíz del proyecto>/models`` (B13).

    Una ruta relativa en la variable se resuelve contra el directorio de trabajo y
    ``~`` se expande. Una variable vacía (o solo con espacios) cuenta como no definida.
    Devuelve siempre una ruta absoluta; no comprueba que exista.
    """
    valor = os.environ.get(VARIABLE_MODELOS, "")
    if not valor.strip():
        return RAIZ_PROYECTO / "models"
    return Path(os.path.abspath(os.path.expanduser(valor)))


def estado_modelos(dir_modelos: Path) -> EstadoModelos:
    """Estado de los 4 archivos de ``ARCHIVOS_OBLIGATORIOS`` bajo ``dir_modelos``.

    Solo mira si existen (``Path.is_file``, un ``stat``): no abre ni lee ningún
    archivo, así que no carga pesos ni calcula SHA-256 (eso lo hacen
    ``scripts/obtener_modelos.py`` y el adaptador de TripoSR). Un directorio con el
    nombre de un archivo cuenta como faltante. Las rutas salen absolutas y en el
    orden de design §2.6; ``EstadoModelos.faltantes`` conserva ese orden.
    """
    base = Path(os.path.abspath(dir_modelos))
    archivos = []
    for componente, relativa in ARCHIVOS_OBLIGATORIOS:
        ruta = base.joinpath(*relativa.parts)
        archivos.append(ArchivoModelo(componente, ruta, ruta.is_file()))
    return EstadoModelos(base, tuple(archivos))


def activar_offline() -> None:
    """Prepara el proceso para funcionar sin internet (design §6.8, RNF-01).

    Hay que llamarla antes de importar transformers, rembg, gradio o el SDK ``mcp``:
    huggingface_hub (que importan transformers y gradio) lee ``HF_HUB_OFFLINE`` al
    importarse. La llaman ``app.py``, ``cli.main`` y ``mcp_server.main``.

    - ``VARIABLES_OFFLINE`` se definen con ``os.environ.setdefault``: si el usuario
      ya definió una, se respeta.
    - ``U2NET_HOME`` se fija siempre en ``<dir_modelos()>/rembg``, aunque ya
      estuviera definida: rembg solo acepta el ``model_path`` del adaptador si está
      bajo esa carpeta. Para mover los modelos se usa ``CONVERSOR3D_MODELOS``.

    Es idempotente. Son garantías de higiene: la garantía estructural es que los
    adaptadores cargan por rutas explícitas (§6.8).
    """
    for nombre, valor in VARIABLES_OFFLINE.items():
        os.environ.setdefault(nombre, valor)
    os.environ[VARIABLE_REMBG] = str(dir_modelos() / "rembg")
