# Exploración y registro de decisiones: conversor-2d-3d

> **Origen**: decisiones ya tomadas por el usuario y análisis REA hechos antes de esta fase. No se vuelven a preguntar.
> Este archivo existe para que spec, design y tasks tengan el detalle completo que no entra en `proposal.md` (límite de 400 palabras). Fecha de registro: 2026-11-30.

## 1. Contexto

- Proyecto semestral de la materia "Tópicos", aprobado por el profesor.
- Objetivo: conversor de imagen 2D → 3D con dos modos, más un estudio de ingeniería inversa (REA, herramienta MCP) del modelo de profundidad usado.
- Estado inicial: sin código. Existen `pyproject.toml` (borrador de dependencias) y `models/depth-anything-v2-small/{config.json, preprocessor_config.json, README.md, model.safetensors}`. No es repositorio git.

## 2. Modo A — Relieve 2.5D (CPU)

### Modelo

| Dato | Valor |
|------|-------|
| Modelo | Depth Anything V2 Small, formato transformers (`DepthAnythingForDepthEstimation`) |
| Licencia | Apache-2.0 (según la model card local) |
| Pesos | `models/depth-anything-v2-small/model.safetensors` |
| Tamaño | 99.173.660 bytes |
| Tensores / parámetros | 287 tensores F32 / 24.785.089 parámetros |
| SHA-256 | `3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70` |
| Salida | Disparidad relativa (mayor = más cerca), sin escala métrica |

### Flujo

1. Cargar imagen (JPG/PNG/WebP; el resto se rechaza con mensaje claro).
2. Preprocesamiento propio que replica `DPTImageProcessor` según `preprocessor_config.json`:
   - mantener relación de aspecto, tamaño objetivo 518, lados múltiplos de 14, remuestreo bicúbico (`resample: 3`);
   - reescalar ×1/255; normalizar con mean `[0.485, 0.456, 0.406]` y std `[0.229, 0.224, 0.225]`; sin padding.
3. Inferencia → disparidad relativa → interpolación al tamaño original.
4. PNG de profundidad en escala de grises, mismo tamaño que la entrada.
5. Malla:
   - normalizar disparidad a [0, 1]; `z = intensidad × disparidad`;
   - grilla de vértices submuestreada para que el lado largo ≤ `resolución` (por defecto 256);
   - 2 triángulos por celda;
   - descartar triángulos cuyo salto de profundidad (max − min de sus vértices) supere `umbral de corte`;
   - UV a partir de coordenadas de píxel; foto a resolución completa como textura (`trimesh` `TextureVisuals`).
6. Exportar `.glb` (texturizado), `.ply` y PNG de profundidad.

### Nota técnica a confirmar (test de paridad)

En la implementación de transformers, `keep_aspect_ratio` de DPT "escala lo mínimo posible": elige el factor de escala más cercano a 1 entre alto y ancho. Consecuencia esperada: al **reducir** una imagen grande, el **lado corto** queda en ≈518 (no el largo); al **ampliar** una imagen chica, el lado largo queda en ≈518. Luego cada lado se redondea al múltiplo de 14 más cercano. No se pudo verificar contra el código instalado (transformers no está instalado aún): DEBE confirmarse con un test de paridad contra `DPTImageProcessor` usando el `preprocessor_config.json` local (no requiere cargar el modelo, compatible con RNF-05).

## 3. Modo B — Objeto 360° (GPU)

- Modelo: TripoSR (código y pesos MIT; Stability AI + Tripo AI; feed-forward, basado en LRM).
- Según su README: ~6 GB de VRAM con opciones por defecto; < 0,5 s en una A100. Salida con colores por vértice por defecto, o textura horneada con `--bake-texture` / `--texture-resolution`.
- Pipeline: quitar fondo → reconstrucción → marching cubes (`torchmcubes`) → exportar `.glb` / `.obj`.
- `torchmcubes` en Windows: su build CUDA puede fallar; corrección indicada en el README: reinstalar desde `git+https://github.com/tatsy/torchmcubes.git`.
- Sin GPU CUDA: el modo se deshabilita con mensaje claro; respaldo: Google Colab con GPU.
- **Sin verificar** (GitHub devolvió 503): `requirements.txt` de TripoSR; flags de `run.py` (p. ej. `--mc-resolution`, `--foreground-ratio`); uso de `rembg`; soporte de CPU; nombre, tamaño y formato del archivo de pesos.

## 4. Interfaces

- **Web (Gradio)**: subir imagen, selector de modo, parámetros, visor `Model3D` (rotar, zoom), descargas.
- **CLI**: `conversor3d <imagen> --modo relieve|objeto --salida <dir>` con `--intensidad`, `--resolucion`, `--umbral-bordes`. Punto de entrada ya declarado en `pyproject.toml`: `conversor3d = "conversor3d.cli:main"`.

## 5. Requisitos

### Funcionales

| ID | Requisito | Criterio de aceptación |
|----|-----------|------------------------|
| RF-01 | Cargar imagen JPG/PNG/WebP | Otros formatos se rechazan con mensaje claro |
| RF-02 | Estimar mapa de profundidad | PNG en escala de grises del mismo tamaño que la entrada |
| RF-03 | Malla de relieve 2.5D con la foto como textura | El `.glb` abre en el visor y en Blender |
| RF-04 | Cortar bordes estirados con umbral ajustable | No quedan triángulos que unan fondo y primer plano por encima del umbral |
| RF-05 | Ajustar intensidad del relieve y resolución de la malla | Disponible en UI y CLI |
| RF-06 | Modo 360°: quitar fondo, reconstruir con TripoSR, exportar malla completa | Se obtiene `.glb`/`.obj` |
| RF-07 | Visor 3D interactivo en la web | Rotar y hacer zoom |
| RF-08 | Descargas | `.glb`, `.ply`/`.obj` y PNG de profundidad |
| RF-09 | CLI equivalente a la UI | Mismos modos y parámetros |
| RF-10 | Detectar GPU | Sin GPU CUDA el modo 360° se deshabilita con aviso |

### No funcionales

| ID | Requisito |
|----|-----------|
| RNF-01 | Funciona sin internet después de instalar (modelos locales) |
| RNF-02 | Modo relieve en CPU: meta < 10 s por imagen de 1024 px (a medir en pruebas) |
| RNF-03 | Modo 360°: ≤ 6 GB de VRAM con opciones por defecto |
| RNF-04 | Entorno reproducible con uv (`pyproject.toml` + `uv.lock`) |
| RNF-05 | Pruebas automáticas con pytest para preprocesamiento y geometría, sin cargar el modelo |
| RNF-06 | Solo componentes con licencia permisiva (Apache-2.0, MIT, BSD-3-Clause, MIT-CMU) |

## 6. Stack

Python 3.12 (el borrador permite `>=3.11,<3.13`); uv; PyTorch (CPU; CUDA para el modo B); transformers + safetensors; NumPy; Pillow; trimesh; Gradio (`Model3D`); pytest; repo oficial de TripoSR + torchmcubes; REA (plugin MCP) para inspeccionar el safetensors.

Layout planificado:

```
conversor3d/
  preprocesamiento.py   # resize/normalización tipo DPT (puro, NumPy/Pillow)
  profundidad.py        # carga local del modelo e inferencia
  malla.py              # grilla, corte de bordes, UV, exportación
  objeto360.py          # TripoSR + detección de GPU
  cli.py                # entrada de línea de comandos
app.py                  # interfaz Gradio
tests/  docs/  models/
```

## 7. Hallazgos REA (`inspect_model_artifact` sobre el safetensors)

- **Backbone DINOv2 ViT-S/14** (≈22,06 M parámetros, 89 %): patch embedding conv 384×3×14×14; position embeddings 1×1370×384 (1 CLS + 37×37 parches para 518 px); 12 capas de encoder (hidden 384, MLP 1536, LayerScale).
- **Neck DPT** (≈2,70 M): reassemble desde las capas 3/6/9/12 proyectando a 48/96/192/384 canales, con resize ×4 (ConvTranspose 4×4), ×2 (ConvTranspose 2×2), ×1, ×0,5 (conv 3×3); luego 4 etapas de fusión a 64 canales.
- **Head** (≈27,7 K): conv 64→32, 32→32, 32→1.
- Coincide con `config.json` local (`neck_hidden_sizes` 48/96/192/384, `reassemble_factors` 4/2/1/0,5, `fusion_hidden_size` 64, `head_hidden_size` 32, `out_indices` 3/6/9/12).
- **Límites de REA**: lee solo declaraciones (sin valores de pesos ni ejecución); soporta GGUF/safetensors, no `.ckpt` pickle.

## 8. Plan y estimaciones

| # | Etapa | Estimación |
|---|-------|-----------|
| 1 | Análisis REA | Hecho |
| 2 | Entorno uv | 0,5–1 h |
| 3 | Relieve: profundidad | 1–2 h |
| 4 | Relieve: malla y exportación | 2–3 h |
| 5 | Interfaz Gradio + CLI | 1–2 h |
| 6 | Modo 360° con TripoSR | 2–4 días |
| 7 | Pruebas y medición | 2–3 h |
| 8 | Documentación y demo | 2–4 h |
|   | **Total** | ≈ 4–6 días de trabajo |

## 9. Riesgos conocidos

- Sin GPU NVIDIA local → **CONFIRMADO en sdd-init** (2026-11-30): la máquina de desarrollo tiene solo Intel Iris Xe (sin `nvidia-smi`); CPU Intel Core i7-1165G7 (4 núcleos / 8 hilos), 15,4 GB de RAM. El modo 360° se desarrollará, probará y demostrará en Google Colab con GPU; localmente solo se verá deshabilitado (RF-10). RNF-02 se mide en esta CPU.
- Build CUDA de `torchmcubes` en Windows.
- Profundidad relativa (no métrica).
- Bordes estirados entre fondo y primer plano.
- Instalación pesada de PyTorch.
- Detalles de TripoSR sin verificar.

## 10. Observaciones detectadas durante sdd-init (para design/tasks)

- `pyproject.toml` declara `readme = "README.md"`, que todavía no existe en la raíz: hatchling falla al construir el paquete si falta, así que `uv sync` (que instala el proyecto en modo editable) fallaría. Crear `README.md` en la etapa de entorno.
- El borrador no incluye dependencias del modo 360° ni configuración de índice de PyTorch: en Windows, los wheels de `torch` en PyPI son solo CPU; para CUDA hace falta el índice de PyTorch (en uv: `[[tool.uv.index]]` + `[tool.uv.sources]`) y conviene aislar el modo 360° en un extra o grupo opcional para no forzar la instalación pesada en el modo relieve.
- RNF-06 nombra solo Apache-2.0 y MIT, pero componentes del stack usan otras licencias permisivas (PyTorch y NumPy: BSD-3-Clause; Pillow: MIT-CMU). Conviene redactar el criterio como "licencias permisivas (Apache-2.0, MIT, BSD, MIT-CMU)" — decisión del usuario. **Resuelto (2026-11-30): el usuario aceptó ampliarlo.**
- RNF-01 (offline) puede chocar con descargas en tiempo de ejecución del modo 360° (sin verificar): pesos de TripoSR si se cargan por id de Hugging Face, y pesos de U²-Net si se usa `rembg` (los descarga en el primer uso). Mitigación: precargarlos en `models/` y usar rutas locales.
- Si los pesos de TripoSR resultan ser `.ckpt` pickle, REA no puede inspeccionarlos y cargarlos implica deserializar pickle: usar solo la fuente oficial.
- El formato PLY no embebe la imagen de textura: definir en diseño si el `.ply` lleva colores por vértice.

## 11. Preguntas abiertas para spec/design

1. Valor por defecto del `umbral de corte` (en unidades de disparidad normalizada [0, 1]).
2. Escala XY de la malla (p. ej. lado largo = 1) y orientación de ejes (glTF es Y-up), para que `intensidad` sea comparable entre imágenes.
3. Profundidad PNG en 8 o 16 bits.
4. Tratamiento del canal alfa (PNG/WebP con transparencia) en el modo relieve.
5. Tamaño máximo de imagen de entrada.
6. Forma del respaldo en Colab (notebook en `docs/` u otro).
