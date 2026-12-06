# Origen de `tsr` (TripoSR vendorizado)

Copia vendorizada del paquete `tsr` de TripoSR, fijada a un commit (design A2, tarea 3.2, issue #13).

| Dato | Valor |
|---|---|
| Fuente | <https://github.com/VAST-AI-Research/TripoSR>, rama `main` |
| Commit fijado | `107cefdc244c39106fa830359024f6a2f1c78871` ("Update README.md"), fecha del commit 2026-06-04T15:11:09+08:00 |
| Árbol `tsr/` en ese commit | `f7d329a10a6f0aa92571727a7b8f6ab0b8fe317d` |
| Fecha de la vendorización | 2026-12-06 |
| Licencia | MIT. `LICENSE` es copia textual del `LICENSE` del commit (blob `6c440ca1ef32cedcc2257b99953add129199ed26`) |

## Qué se copió

- `tsr/`, salvo `tsr/bake_texture.py`. Ese archivo hornea la textura sobre la malla densa y necesita moderngl, y el proyecto hornea después de decimar, con NumPy (design A1 y A4).
- No se copian `run.py`, `gradio_app.py`, `requirements.txt`, `examples/` ni `figures/`.
- Cada archivo salió con `git cat-file blob <commit>:<ruta>`: son los bytes del repositorio, con fin de línea LF. Del clon no se ejecutó ni se instaló nada.
- El commit no trae `__init__.py`. `tsr` y sus subcarpetas son paquetes de espacio de nombres (PEP 420), y la copia los deja igual.
- `pyproject.toml` instala `tsr` como paquete de primer nivel: `packages` y `dev-mode-dirs` de hatchling (design §6.4). Además, `license-files` lleva este `LICENSE` al `.dist-info/licenses/` del wheel, como pide la licencia MIT.

| Archivo | Estado |
|---|---|
| `tsr/system.py` | parche P2 |
| `tsr/utils.py` | parche P3 |
| `tsr/models/isosurface.py` | parche P1 |
| `tsr/models/tokenizers/image.py` | parche P2 |
| `tsr/models/nerf_renderer.py`, `tsr/models/network_utils.py`, `tsr/models/tokenizers/triplane.py`, `tsr/models/transformer/{attention,basic_transformer_block,transformer_1d}.py` | idénticos al commit |

## Parches

Cada bloque parcheado lleva un comentario `P1`, `P2` o `P3`; algunas líneas sueltas (como `import os`) no, así que al rehacer un parche hay que seguir el diff. Los diffs van de la copia original (`a/`) a la parcheada (`b/`), con rutas relativas a `vendor/triposr/`.

### P1: `torchmcubes` opcional

`torchmcubes` se instala desde git y se compila con las Build Tools de C++. El proyecto extrae la isosuperficie con su propia grilla y `skimage.measure.marching_cubes` (design A3), así que no usa `MarchingCubeHelper`. El import pasa a ser opcional, y `MarchingCubeHelper` avisa con `ImportError` si se lo crea sin `torchmcubes`, encadenado al error original (por si está instalado pero roto).

```diff
diff --git a/tsr/models/isosurface.py b/tsr/models/isosurface.py
--- a/tsr/models/isosurface.py
+++ b/tsr/models/isosurface.py
@@ -3,7 +3,15 @@ from typing import Callable, Optional, Tuple
 import numpy as np
 import torch
 import torch.nn as nn
-from torchmcubes import marching_cubes
+
+# P1 (conversor3d): torchmcubes es opcional. Se compila desde git con las Build Tools de C++,
+# y conversor3d extrae la isosuperficie con scikit-image (design A3), sin MarchingCubeHelper.
+_error_torchmcubes: Optional[ImportError] = None
+try:
+    from torchmcubes import marching_cubes
+except ImportError as error:
+    marching_cubes = None
+    _error_torchmcubes = error
 
 
 class IsosurfaceHelper(nn.Module):
@@ -17,6 +25,11 @@ class IsosurfaceHelper(nn.Module):
 class MarchingCubeHelper(IsosurfaceHelper):
     def __init__(self, resolution: int) -> None:
         super().__init__()
+        if marching_cubes is None:  # P1
+            raise ImportError(
+                f"MarchingCubeHelper necesita torchmcubes, que no se pudo importar "
+                f"({_error_torchmcubes}; parche P1, vendor/triposr/ORIGEN.md)"
+            ) from _error_torchmcubes
         self.resolution = resolution
         self.mc_func: Callable = marching_cubes
         self._grid_vertices: Optional[torch.FloatTensor] = None
```

### P2: sin descargas de Hugging Face

Design §6.4 preveía una sola descarga: el `config.json` de `facebook/dino-vitb16` en el tokenizador DINO. El código del commit tiene **dos** llamadas a `hf_hub_download`:

1. `DINOSingleImageTokenizer.configure` (`tsr/models/tokenizers/image.py`) descarga `config.json` de `facebook/dino-vitb16`, que es el valor por defecto de `pretrained_model_name_or_path`.
2. `TSR.from_pretrained` (`tsr/system.py`) descarga `config.yaml` y los pesos cuando recibe un id de repositorio en lugar de una carpeta.

P2 quita las dos, para que la garantía de design §6.8 (sin red) sea estructural:

- el tokenizador lee el `config.json` de la carpeta local que diga `image_tokenizer.pretrained_model_name_or_path`, con `local_files_only=True`;
- si esa carpeta no tiene `config.json`, falla con `FileNotFoundError` en lugar de descargar;
- `from_pretrained` acepta solo carpetas locales y, si la carpeta trae `dino-vitb16/config.json` (el layout de `models/triposr/`, B12), apunta el tokenizador ahí. Sin esto, el `config.yaml` de los pesos, que nombra el id `facebook/dino-vitb16`, haría fallar siempre a `from_pretrained`.

`tsr` ya no importa `huggingface_hub`.

**Uso en conversor3d**: el adaptador carga `config.yaml` con OmegaConf y apunta `image_tokenizer.pretrained_model_name_or_path` a `models/triposr/dino-vitb16/` antes de crear `TSR(cfg)` (design §6.6). No usa `from_pretrained`. Esa ruta tiene que ser **absoluta**: una relativa se resuelve contra el directorio de trabajo del proceso, no contra `models/`.

```diff
diff --git a/tsr/models/tokenizers/image.py b/tsr/models/tokenizers/image.py
--- a/tsr/models/tokenizers/image.py
+++ b/tsr/models/tokenizers/image.py
@@ -1,9 +1,9 @@
+import os
 from dataclasses import dataclass
 
 import torch
 import torch.nn as nn
 from einops import rearrange
-from huggingface_hub import hf_hub_download
 from transformers.models.vit.modeling_vit import ViTModel
 
 from ...utils import BaseModule
@@ -18,13 +18,17 @@ class DINOSingleImageTokenizer(BaseModule):
     cfg: Config
 
     def configure(self) -> None:
-        self.model: ViTModel = ViTModel(
-            ViTModel.config_class.from_pretrained(
-                hf_hub_download(
-                    repo_id=self.cfg.pretrained_model_name_or_path,
-                    filename="config.json",
-                )
+        # P2 (conversor3d): la configuración de DINO se lee de una carpeta local
+        # (models/triposr/dino-vitb16/) y nunca se descarga de Hugging Face.
+        carpeta = self.cfg.pretrained_model_name_or_path
+        if not os.path.isfile(os.path.join(carpeta, "config.json")):
+            raise FileNotFoundError(
+                f"falta {os.path.join(carpeta, 'config.json')}: "
+                "image_tokenizer.pretrained_model_name_or_path tiene que ser la carpeta local "
+                "con el config.json de facebook/dino-vitb16 (parche P2, vendor/triposr/ORIGEN.md)"
             )
+        self.model: ViTModel = ViTModel(
+            ViTModel.config_class.from_pretrained(carpeta, local_files_only=True)
         )
 
         if self.cfg.enable_gradient_checkpointing:
diff --git a/tsr/system.py b/tsr/system.py
--- a/tsr/system.py
+++ b/tsr/system.py
@@ -9,7 +9,6 @@ import torch
 import torch.nn.functional as F
 import trimesh
 from einops import rearrange
-from huggingface_hub import hf_hub_download
 from omegaconf import OmegaConf
 from PIL import Image
 
@@ -52,19 +51,21 @@ class TSR(BaseModule):
     def from_pretrained(
         cls, pretrained_model_name_or_path: str, config_name: str, weight_name: str
     ):
-        if os.path.isdir(pretrained_model_name_or_path):
-            config_path = os.path.join(pretrained_model_name_or_path, config_name)
-            weight_path = os.path.join(pretrained_model_name_or_path, weight_name)
-        else:
-            config_path = hf_hub_download(
-                repo_id=pretrained_model_name_or_path, filename=config_name
-            )
-            weight_path = hf_hub_download(
-                repo_id=pretrained_model_name_or_path, filename=weight_name
+        # P2 (conversor3d): solo carpetas locales; nunca descarga de Hugging Face.
+        if not os.path.isdir(pretrained_model_name_or_path):
+            raise FileNotFoundError(
+                f"{pretrained_model_name_or_path} no es una carpeta local: tsr no descarga "
+                "modelos (parche P2, vendor/triposr/ORIGEN.md)"
             )
+        config_path = os.path.join(pretrained_model_name_or_path, config_name)
+        weight_path = os.path.join(pretrained_model_name_or_path, weight_name)
 
         cfg = OmegaConf.load(config_path)
         OmegaConf.resolve(cfg)
+        # P2: el tokenizador DINO usa <carpeta>/dino-vitb16/ si existe (models/triposr/, B12).
+        dino = os.path.join(os.path.abspath(pretrained_model_name_or_path), "dino-vitb16")
+        if os.path.isfile(os.path.join(dino, "config.json")):
+            cfg.image_tokenizer.pretrained_model_name_or_path = dino
         model = cls(cfg)
         ckpt = torch.load(weight_path, map_location="cpu")
         model.load_state_dict(ckpt)
```

### P3: sin `imageio` (ni `rembg`)

`imageio` solo lo usa `save_video`, y su licencia quedaría fuera de RNF-06 (design §6.4). Al vendorizar apareció otro import que el pipeline no usa: `rembg`, en `remove_background`. El proyecto quita el fondo en `conversor3d/segmentacion.py` (A14), y sin este import, `import tsr.system` ya no carga rembg ni onnxruntime. Se quitan los dos imports y las dos funciones. `resize_foreground` y `to_gradio_3d_orientation` quedan sin cambios.

```diff
diff --git a/tsr/utils.py b/tsr/utils.py
--- a/tsr/utils.py
+++ b/tsr/utils.py
@@ -4,10 +4,8 @@ from collections import defaultdict
 from dataclasses import dataclass
 from typing import Any, Callable, Dict, List, Optional, Tuple, Union
 
-import imageio
 import numpy as np
 import PIL.Image
-import rembg
 import torch
 import torch.nn as nn
 import torch.nn.functional as F
@@ -399,19 +397,8 @@ def get_spherical_cameras(
     return rays_o, rays_d
 
 
-def remove_background(
-    image: PIL.Image.Image,
-    rembg_session: Any = None,
-    force: bool = False,
-    **rembg_kwargs,
-) -> PIL.Image.Image:
-    do_remove = True
-    if image.mode == "RGBA" and image.getextrema()[3][0] < 255:
-        do_remove = False
-    do_remove = do_remove or force
-    if do_remove:
-        image = rembg.remove(image, session=rembg_session, **rembg_kwargs)
-    return image
+# P3 (conversor3d): sin remove_background (rembg) ni save_video (imageio). conversor3d quita
+# el fondo en conversor3d/segmentacion.py y no graba videos.
 
 
 def resize_foreground(
@@ -455,19 +442,6 @@ def resize_foreground(
     return new_image
 
 
-def save_video(
-    frames: List[PIL.Image.Image],
-    output_path: str,
-    fps: int = 30,
-):
-    # use imageio to save video
-    frames = [np.array(frame) for frame in frames]
-    writer = imageio.get_writer(output_path, fps=fps)
-    for frame in frames:
-        writer.append_data(frame)
-    writer.close()
-
-
 def to_gradio_3d_orientation(mesh):
     mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi/2, [1, 0, 0]))
     mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2, [0, 1, 0]))
```

## Lo que se confirmó en el código (design §12)

| Punto | Resultado |
|---|---|
| Umbral de densidad 25,0 | **Confirmado.** `TSR.extract_mesh(..., threshold: float = 25.0)`. La superficie es `density_act = 25,0`: `MarchingCubeHelper` corre marching cubes de `density_act − 25` en el nivel 0. |
| Radio 0,87 | **No está en el código:** `TriplaneNeRFRenderer.Config.radius` no tiene valor por defecto. **Confirmado en el `config.yaml` de los pesos** (`renderer.radius: 0.87`), el que descargó la 3.3 en `models/triposr/`. |
| Activación de la densidad | `density_activation` vale `"trunc_exp"` por defecto, y `get_activation("trunc_exp")` lanza `ValueError`, porque `torch.nn.functional` no la tiene (verificado con torch 2.15). El `config.yaml` de los pesos define `density_activation: exp` y `density_bias: -1.0`, así que funciona (confirmado). |
| Descarga de `facebook/dino-vitb16` | **Confirmada**, en `DINOSingleImageTokenizer.configure`. Además está la de `TSR.from_pretrained`. P2 quita las dos. |
| `get_spherical_cameras` | **Confirmado:** Z arriba, y la vista de azimut 0 está en +X, mira hacia −X y tiene la derecha en +Y (comentario "x back, y right, z up" y cálculo con la copia vendorizada). Que la foto de entrada corresponda al azimut 0 no lo dice el código: lo fija la calibración (design §6.3). |
| `to_gradio_3d_orientation` | **Confirmado:** rota −90° sobre X y luego +90° sobre Y, o sea `(x, y, z) → (−y, z, −x)`, con det = +1. Es la hipótesis de design §6.3 `(x, y, z) → (y, z, x)` seguida de un giro de 180° sobre Y. Con ella, el lado de la cámara queda mirando a −Z, no a +Z. |
| Orden de ejes de `MarchingCubeHelper` | La grilla usa `meshgrid(..., indexing="ij")` sobre (x, y, z), y la salida de torchmcubes se reordena con `[2, 1, 0]`. Con una grilla propia y scikit-image, los índices ya salen en (x, y, z) (design §6.6). |

Otros avisos para las tareas que usen `tsr`:

- `get_spherical_cameras` llama a `torch.cross` sin `dim`, y torch 2.15 emite un `UserWarning` de obsolescencia. Solo lo usa `TSR.render`, que el pipeline no llama.
- `TSR.from_pretrained` usa `torch.load` sin `weights_only`. El adaptador carga los pesos por su cuenta (design §6.6).

## Cómo actualizar la copia

1. Clonar la fuente en una carpeta vacía fuera del repo y elegir el commit nuevo de `main`.
2. Copiar `tsr/` (sin `bake_texture.py`) y `LICENSE` con `git cat-file blob <commit>:<ruta>`.
3. Desde la raíz del repo, aplicar los tres diffs de este archivo con `git apply --directory=vendor/triposr`. Si no aplican, rehacer cada parche a mano.
4. Actualizar la tabla de arriba (commit, fecha y árboles) y los diffs.
5. Correr `uv run pytest tests/test_vendor_triposr.py`.
