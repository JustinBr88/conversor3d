# Licencias y ruedas

> Tarea 1.2, issue [#3](https://github.com/JustinBr88/conversor3d/issues/3) (comprobación del 2026-12-05, rol Explorador) y tarea 9.5, issue [#42](https://github.com/JustinBr88/conversor3d/issues/42) (versión final del 2026-12-12, rol QA) · Requisito RNF-06 (spec `calidad`)

**Criterio RNF-06** (decisión D6 del 2026-11-30): todo componente (código, dependencias directas y pesos) debe tener licencia Apache-2.0, MIT, BSD-3-Clause o MIT-CMU, y figurar con su licencia en `docs/`.

**Método.**

- 2026-12-05 (1.2): páginas oficiales, sin descargar ni instalar nada: la API JSON de PyPI de cada versión (`license_expression`, `license` y clasificadores), el archivo de licencia en GitHub y la ficha del modelo en Hugging Face.
- 2026-12-12 (9.5): versiones comparadas con el `uv.lock` de `8dce5ae`. Las licencias se contrastaron con la METADATA de los paquetes instalados con ese lock en Windows (sin red). Para los que solo se instalan en Linux, con la API JSON de PyPI.

**Estado**: *Cumple* (dentro del criterio), *Aceptado E1/E2* (dudoso, y aceptado por el Director el 2026-12-12, ver §5) o *Sin verificar*.

## 1. Dependencias directas (`pyproject.toml`)

| Paquete | Versión (lock) | Licencia | Fuente | Estado |
|---|---|---|---|---|
| torch | 2.15.0 | BSD-3-Clause, la del proyecto (`LICENSE` del repo). PyPI declara para la versión: `Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib` | [PyPI](https://pypi.org/project/torch/2.15.0/) · [repo](https://github.com/pytorch/pytorch/blob/main/LICENSE) | Aceptado E1 |
| transformers | 4.57.6 | Apache-2.0 | [PyPI](https://pypi.org/project/transformers/4.57.6/) · [repo](https://github.com/huggingface/transformers/blob/main/LICENSE) | Cumple |
| omegaconf | 2.3.1 | BSD-3-Clause. PyPI solo dice "BSD License"; el `LICENSE` del repo es BSD-3-Clause | [PyPI](https://pypi.org/project/omegaconf/2.3.1/) · [repo](https://github.com/hydra-ecosystem/omegaconf/blob/main/LICENSE) | Cumple |
| einops | 0.8.2 | MIT | [PyPI](https://pypi.org/project/einops/0.8.2/) · [repo](https://github.com/arogozhnikov/einops/blob/main/LICENSE) | Cumple |
| numpy | 2.5.5 | BSD-3-Clause, la del proyecto (`LICENSE.txt` del repo). PyPI declara para la versión: `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` | [PyPI](https://pypi.org/project/numpy/2.5.5/) · [repo](https://github.com/numpy/numpy/blob/main/LICENSE.txt) | Aceptado E1 |
| pillow | 12.3.0 | MIT-CMU | [PyPI](https://pypi.org/project/pillow/12.3.0/) · [repo](https://github.com/python-pillow/Pillow/blob/main/LICENSE) | Cumple |
| scipy | 1.18.1 | BSD-3-Clause, la del proyecto. El texto de licencia publicado en PyPI suma lo que traen las ruedas binarias: OpenBLAS (BSD-3-Clause), LAPACK (BSD-3-Clause-Open-MPI), runtime de GCC (`GPL-3.0-or-later WITH GCC-exception-3.1`) y libquadmath (LGPL-2.1-or-later) | [PyPI](https://pypi.org/project/scipy/1.18.1/) · [repo](https://github.com/scipy/scipy/blob/main/LICENSE.txt) | Aceptado E1 |
| scikit-image | 0.26.0 | BSD-3-Clause, la del proyecto. Su `LICENSE.txt` declara archivos con BSD-2-Clause (`skimage/filters/thresholding.py`, `skimage/graph/_mcp.pyx`, `skimage/graph/heap.pyx`) y otros con MIT | [PyPI](https://pypi.org/project/scikit-image/0.26.0/) · [repo](https://github.com/scikit-image/scikit-image/blob/main/LICENSE.txt) | Aceptado E1 |
| fast-simplification | 0.2.0 | MIT. Envuelve la biblioteca C++ Fast-Quadric-Mesh-Simplification, también MIT | [PyPI](https://pypi.org/project/fast-simplification/0.2.0/) · [repo](https://github.com/pyvista/fast-simplification/blob/main/LICENSE) · [C++](https://github.com/sp4cerat/Fast-Quadric-Mesh-Simplification/blob/master/LICENSE.md) | Cumple |
| xatlas | 0.0.11 | MIT, tanto los bindings de Python como la biblioteca C++ xatlas | [PyPI](https://pypi.org/project/xatlas/0.0.11/) · [repo](https://github.com/mworchel/xatlas-python/blob/main/LICENSE) · [C++](https://github.com/jpcy/xatlas/blob/master/LICENSE) | Cumple |
| trimesh | 5.2.2 | MIT | [PyPI](https://pypi.org/project/trimesh/5.2.2/) · [repo](https://github.com/mikedh/trimesh/blob/main/LICENSE.md) | Cumple |
| rembg | 2.0.89 | MIT | [PyPI](https://pypi.org/project/rembg/2.0.89/) · [repo](https://github.com/danielgatis/rembg/blob/main/LICENSE.txt) | Cumple |
| onnxruntime | 1.32.0 | MIT: PyPI y el `LICENSE` que trae la rueda (© Microsoft Corporation). La rueda suma `ThirdPartyNotices.txt` | [PyPI](https://pypi.org/project/onnxruntime/1.32.0/) | Cumple |
| safetensors | 0.8.0 | Apache-2.0 | [PyPI](https://pypi.org/project/safetensors/0.8.0/) · [repo](https://github.com/safetensors/safetensors/blob/main/LICENSE) | Cumple |
| gradio | 6.17.3 | Apache-2.0 | [PyPI](https://pypi.org/project/gradio/6.17.3/) · [repo](https://github.com/gradio-app/gradio/blob/main/LICENSE) | Cumple |
| pytest (grupo dev) | 9.2.0 | MIT | [PyPI](https://pypi.org/project/pytest/9.2.0/) | Cumple |
| psutil (grupo dev) | 7.2.2 | BSD-3-Clause | [PyPI](https://pypi.org/project/psutil/7.2.2/) · [repo](https://github.com/giampaolo/psutil/blob/master/LICENSE) | Cumple |
| hatchling (backend de build) | no figura en `uv.lock`; última en PyPI el 2026-12-05: 1.33.0 | MIT | [PyPI](https://pypi.org/project/hatchling/1.33.0/) | Cumple |

`mcp` y `pydantic` ya no son dependencias directas: salieron con el PR [#88](https://github.com/JustinBr88/conversor3d/pull/88), porque la fase 8 (MCP) quedó fuera (decisión 0.9 (a)). `mcp` no está en el lock; `pydantic` sigue como transitiva. `moderngl` (extra `horneado-gl`) no está en `pyproject.toml`: la tarea 4.4 quedó fuera (0.9 (b)).

### Transitivas relevantes

RNF-06 no las cubre porque no son directas. Se listan como información.

| Paquete | Versión (lock) | Licencia | Por qué importa |
|---|---|---|---|
| numba | 0.68.1 | BSD-2-Clause (`LICENSE` de la rueda; PyPI solo dice "BSD") | Llega por rembg → pymatting |
| llvmlite | 0.50.0 | `BSD-2-Clause AND Apache-2.0 WITH LLVM-exception` | Llega por numba |
| pymatting | 1.1.16 | MIT | Llega por rembg |
| huggingface-hub | 0.36.2 | Apache-2.0 | Llega por transformers, gradio y tokenizers. El `tsr` vendorizado ya no la importa; `conversor3d/modelos.py` la deja sin red ni telemetría |
| imageio | 2.38.2 | BSD-2-Clause | Llega por scikit-image |
| pydantic | 2.14.4 | MIT | Llega por gradio y fastapi |

Otras transitivas instaladas en Windows cuya licencia declarada no está en la lista de D6: certifi 2026.11.20 (MPL-2.0), tqdm 4.70.1 (`MPL-2.0 AND MIT`), orjson 3.13.0 (`MPL-2.0 AND (Apache-2.0 OR MIT)`), typing-extensions 4.16.0 (PSF-2.0), shellingham 1.5.4 (ISC), regex 2026.12.2 (`Apache-2.0 AND CNRI-Python`) y pygments 2.21.0 (BSD-2-Clause). La variante de los que solo dicen "BSD", salvo numba, está sin verificar.

### Solo en Linux (CI y Colab)

El lock trae 20 paquetes que Windows no instala; en Linux llegan con torch (bibliotecas CUDA) y huggingface-hub. El proyecto no los redistribuye: uv los baja de PyPI.

| Licencia que declara PyPI | Paquetes (versión del lock) |
|---|---|
| Apache-2.0 | cuda-bindings 13.5.0, cuda-pathfinder 1.9.1, hf-xet 1.8.0 |
| MIT | triton 3.9.0 |
| Propietaria de NVIDIA | nvidia-cuda-cccl 13.3.5.0.6, nvidia-nvjitlink 13.5.37, nvidia-cusparselt-cu13 0.8.1 |
| No la declara: **sin verificar** | cuda-toolkit 13.2.2, nvidia-cublas 13.4.1.3, nvidia-cuda-cupti 13.2.86, nvidia-cuda-nvrtc 13.2.86, nvidia-cuda-runtime 13.2.86, nvidia-cudnn-cu13 9.26.0.51, nvidia-cufft 12.2.0.57, nvidia-cufile 1.17.1.22, nvidia-cusolver 12.2.0.11, nvidia-cusparse 12.7.10.12, nvidia-nccl-cu13 2.30.7, nvidia-nvshmem-cu13 3.7.2, nvidia-nvtx 13.2.86 |

## 2. Código vendorizado

| Componente | Versión | Licencia | Fuente | Fecha | Estado |
|---|---|---|---|---|---|
| `tsr` (repo TripoSR de VAST-AI-Research) | commit `107cefdc244c39106fa830359024f6a2f1c78871` (`vendor/triposr/ORIGEN.md`) | MIT (`vendor/triposr/LICENSE`) | [repo](https://github.com/VAST-AI-Research/TripoSR/blob/main/LICENSE) | 2026-12-06 | Cumple |

`bake_texture.py` no se copia y `torchmcubes` no se instala (A3), así que sus licencias no entran.

## 3. Modelos y pesos

| Modelo | Archivos que usa el proyecto | Licencia | Fuente | Fecha | Estado |
|---|---|---|---|---|---|
| Pesos de TripoSR | `model.ckpt` (1 677 246 742 bytes) y `config.yaml` (987 bytes) | MIT: la ficha de Hugging Face declara `license: mit` | [stabilityai/TripoSR](https://huggingface.co/stabilityai/TripoSR), revisión `5b52193` | 2026-12-05 | Cumple |
| u2net (modelo de rembg) | `u2net.onnx` (175 997 641 bytes, md5 `60024c5c889badc19c04ad937298a77b` según `rembg/sessions/u2net.py` en v2.0.89) | Apache-2.0, la licencia del repo de origen U-2-Net. Ni el README de U-2-Net ni el release `v0.0.0` de rembg, de donde se descarga, declaran una licencia propia para los pesos | [descarga](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx) · [origen](https://github.com/xuebinqin/U-2-Net/blob/master/LICENSE) | 2026-12-05 | Aceptado E2 (que la licencia cubra los pesos: sin verificar) |
| dino-vitb16 (solo la configuración) | `config.json` (454 bytes) | Apache-2.0: la ficha de Hugging Face declara `license: apache-2.0`, y el repo DINO también | [facebook/dino-vitb16](https://huggingface.co/facebook/dino-vitb16), revisión `f205d5d` · [repo DINO](https://github.com/facebookresearch/dino/blob/main/LICENSE) | 2026-12-05 | Cumple |

TripoSR no usa los pesos de DINO: el `tsr` vendorizado arma `ViTModel` desde ese `config.json` local, y los pesos del encoder vienen en `model.ckpt`.

`scripts/ckpt_a_safetensors.py` puede escribir `model.safetensors` para el análisis con REA (3.8): son los mismos pesos, la app no lo lee y git lo ignora.

`models/depth-anything-v2-small/` es un resto de la v1: tiene un `README.md` y dos `.json`, sin pesos, y el código no lo usa. Su ficha declara `apache-2.0`.

## 4. Ruedas cp312

Se leyó `[[package]].wheels` de `uv.lock` (`24abe42`); las cuatro versiones siguen iguales en `8dce5ae`.

| Paquete | Versión | Windows x86_64 | Linux x86_64 | sdist |
|---|---|---|---|---|
| xatlas | 0.0.11 | `cp312-cp312-win_amd64` | `cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64` | sí |
| fast-simplification | 0.2.0 | `cp312-cp312-win_amd64` | `cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64` | sí |
| scikit-image | 0.26.0 | `cp312-cp312-win_amd64` | `cp312-cp312-manylinux_2_24_x86_64.manylinux_2_28_x86_64` | sí |
| onnxruntime | 1.32.0 | `cp312-cp312-win_amd64` | `cp312-cp312-manylinux_2_28_x86_64` | no (solo ruedas) |

**Resultado:** las cuatro tienen rueda cp312 para Windows x86_64 y para Linux x86_64. En Windows, `uv sync --locked` las instaló en la tarea 1.3 y en la 9.5 (2026-12-10). En Linux, el `uv sync --locked` del CI pasa. Queda resuelto el "sin verificar" de design §6.4 sobre xatlas: el lock fijó 0.0.11, no 0.0.9.

Las ruedas `manylinux_2_28` piden glibc 2.28 o mayor. La de Colab no se comprobó: sin verificar.

## 5. Contraste con RNF-06: escalado al Director

**Decisión del Director (2026-12-12, en la sesión del Orquestador):** la opción 1 en E1 y en E2. RNF-06 se aplica a la licencia principal de cada proyecto, y la Apache-2.0 de U-2-Net se acepta para los pesos `u2net.onnx`.

Están dentro del criterio el vendor `tsr`, los pesos de TripoSR, la configuración de dino-vitb16 y 14 de las 18 dependencias directas de §1 (contando el grupo dev y hatchling). Lo que sigue se escaló al Director, porque no lo decide un agente.

### E1. Componentes de terceros dentro de torch, numpy, scipy y scikit-image

- **Situación.** La licencia de cada uno de estos proyectos está en la lista (BSD-3-Clause), pero lo que se distribuye trae código de terceros con otras licencias. Según la metadata de PyPI y el `LICENSE.txt` del repo:
  - torch: BSD-2-Clause, BSL-1.0, ISC, Zlib y Apache-2.0 WITH LLVM-exception;
  - numpy: 0BSD, Zlib y CC0-1.0;
  - scipy: BSD-3-Clause-Open-MPI y, en las ruedas binarias, el runtime de GCC (`GPL-3.0-or-later WITH GCC-exception-3.1`) y libquadmath (LGPL-2.1-or-later);
  - scikit-image: tres archivos con BSD-2-Clause.
- **Por qué se escala.** Leído al pie de la letra, "todo componente MUST tener licencia Apache-2.0, MIT, BSD-3-Clause o MIT-CMU" deja afuera esas partes. torch y numpy se aceptaron el 2026-11-30 por su licencia principal, sin mirar lo que traen empaquetado.
- **Reemplazo según design §12.** Solo hay uno, para scikit-image: PyMCubes, con licencia sin verificar. Para torch, numpy y scipy no hay reemplazo: TripoSR necesita torch y todo el stack numérico depende de numpy.
- **Opciones para el Director:**
  1. **(elegida)** Aplicar RNF-06 a la licencia que declara cada proyecto (su licencia principal) y dejar listadas aquí, como información, las licencias de lo que trae empaquetado. Es la lectura con la que ya se aceptaron torch y numpy, y no cambia ni el código ni el lock.
  2. Ampliar la lista de D6 con esas licencias.
  3. Reemplazar las dependencias. Para torch, numpy y scipy no es viable.

### E2. Licencia de los pesos de u2net

- **Situación.** La única licencia publicada es la del repo U-2-Net: Apache-2.0, que está en la lista. Ningún documento dice de forma explícita que cubra el archivo de pesos, y rembg lo redistribuye desde su release `v0.0.0` sin declarar licencia.
- **Por qué se escala.** RNF-06 incluye los pesos, y la spec pide consultar al usuario si una licencia de "rembg y su modelo" queda en duda.
- **Reemplazo según design §12.** No hay ninguno.
- **Opciones para el Director:**
  1. **(elegida)** Aceptar la Apache-2.0 del repo de origen como licencia de los pesos, porque es la única que publican los autores.
  2. Usar otro modelo de rembg cuya licencia cubra los pesos de forma explícita. Cuál: sin verificar.

## 6. Sin verificar

- Que la Apache-2.0 de U-2-Net cubra los pesos `u2net.onnx`: ningún documento lo dice de forma explícita. El Director la aceptó (E2).
- Las licencias de los 13 paquetes de NVIDIA y CUDA que no la declaran en PyPI (§1, "Solo en Linux"). Haría falta abrir las ruedas.
- Qué ruedas de scipy y numpy traen exactamente qué binarios de terceros, por ejemplo si las de numpy también traen el runtime de GCC.
- La licencia de PyMCubes, el reemplazo de scikit-image que propone design §12.
- La glibc de Colab frente a `manylinux_2_28`.
- La versión de hatchling que se use al construir: no queda en `uv.lock`.
