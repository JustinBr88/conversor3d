"""Pruebas del TripoSR vendorizado y sus parches P1 a P3 (tarea 3.2, design A2 y §6.4).

No cargan pesos (RNF-05): el tokenizador DINO se arma con una configuración ViT mínima
escrita en ``tmp_path``. Importan torch y transformers, pero no ``conversor3d``: que
``import conversor3d`` no cargue ``tsr`` ni torch lo cuida ``test_humo.py``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "triposr"


def test_importar_tsr_system_sin_torchmcubes_imageio_ni_rembg():
    # En un proceso aparte, con los tres módulos bloqueados: importarlos daría ImportError.
    codigo = (
        "import sys\n"
        "for m in ('torchmcubes', 'imageio', 'rembg'):\n"
        "    sys.modules[m] = None\n"
        "import tsr.system\n"
        "print(tsr.system.__file__)\n"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, timeout=300
    )
    assert salida.returncode == 0, salida.stderr
    assert Path(salida.stdout.strip()).resolve().is_relative_to(VENDOR / "tsr")


def test_el_vendor_no_trae_descargas_ni_bake_texture():
    fuentes = {p: p.read_text(encoding="utf-8") for p in (VENDOR / "tsr").rglob("*.py")}
    assert fuentes, "vendor/triposr/tsr está vacío"
    prohibido = re.compile(
        r"^\s*(import|from)\s+(imageio|rembg|huggingface_hub)\b|hf_hub_download", re.MULTILINE
    )
    for ruta, texto in fuentes.items():
        encontrado = prohibido.search(texto)
        assert encontrado is None, f"{ruta.name} contiene {encontrado.group(0)!r}"
    assert not (VENDOR / "tsr" / "bake_texture.py").exists()
    assert (VENDOR / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")


def test_p1_marching_cube_helper_sin_torchmcubes_avisa(monkeypatch):
    from tsr.models import isosurface

    monkeypatch.setattr(isosurface, "marching_cubes", None)
    with pytest.raises(ImportError, match="torchmcubes"):
        isosurface.MarchingCubeHelper(8)


def _config_vit_minima(carpeta: Path) -> Path:
    """config.json de un ViT diminuto: 1 capa, 32 canales y parches de 16 px."""
    carpeta.mkdir(parents=True, exist_ok=True)
    config = {
        "model_type": "vit",
        "hidden_size": 32,
        "num_hidden_layers": 1,
        "num_attention_heads": 2,
        "intermediate_size": 37,
        "image_size": 32,
        "patch_size": 16,
        "num_channels": 3,
    }
    (carpeta / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return carpeta


def test_p2_tokenizador_dino_lee_la_configuracion_local(tmp_path):
    import torch
    from tsr.models.tokenizers.image import DINOSingleImageTokenizer

    carpeta = _config_vit_minima(tmp_path / "dino-vitb16")
    tokenizador = DINOSingleImageTokenizer({"pretrained_model_name_or_path": str(carpeta)})
    assert tokenizador.model.config.hidden_size == 32

    # También comprueba que el ViTModel del transformers fijado acepta la llamada de tsr.
    with torch.no_grad():
        tokens = tokenizador(torch.rand(1, 3, 32, 32))
    assert tuple(tokens.shape) == (1, 32, (32 // 16) ** 2 + 1)  # (B, C, parches + CLS)


@pytest.mark.parametrize("ruta", ["facebook/dino-vitb16", "carpeta-sin-config"])
def test_p2_tokenizador_dino_sin_carpeta_local_no_descarga(tmp_path, monkeypatch, ruta):
    from tsr.models.tokenizers.image import DINOSingleImageTokenizer

    monkeypatch.chdir(tmp_path)
    (tmp_path / "carpeta-sin-config").mkdir()
    # sin_red haría fallar la prueba con ConexionBloqueada si intentara descargar.
    with pytest.raises(FileNotFoundError, match="config.json"):
        DINOSingleImageTokenizer({"pretrained_model_name_or_path": ruta})


def test_p2_from_pretrained_solo_acepta_carpetas_locales(tmp_path, monkeypatch):
    from tsr.system import TSR

    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="no es una carpeta local"):
        TSR.from_pretrained("stabilityai/TripoSR", "config.yaml", "model.ckpt")


def test_p2_from_pretrained_usa_el_dino_de_la_carpeta(tmp_path, monkeypatch):
    from tsr.system import TSR

    # El config.yaml de los pesos nombra el id de Hugging Face; la carpeta trae dino-vitb16/.
    _config_vit_minima(tmp_path / "dino-vitb16")
    (tmp_path / "config.yaml").write_text(
        "image_tokenizer:\n  pretrained_model_name_or_path: facebook/dino-vitb16\n",
        encoding="utf-8",
    )

    class Detener(Exception):
        pass

    recibidas = []

    def init_falso(self, cfg):  # corta antes de armar la red y de cargar pesos
        recibidas.append(cfg)
        raise Detener

    monkeypatch.setattr(TSR, "__init__", init_falso)
    with pytest.raises(Detener):
        TSR.from_pretrained(str(tmp_path), "config.yaml", "model.ckpt")
    ruta = recibidas[0].image_tokenizer.pretrained_model_name_or_path
    assert os.path.samefile(ruta, tmp_path / "dino-vitb16")
