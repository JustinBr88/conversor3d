# Exploración y registro de decisiones: conversor-2d-3d (v2, objetos 3D utilizables)

> **Cambio de alcance (2026-12-01, decisión del usuario):** el objetivo deja de ser un relieve 2.5D. El programa debe convertir el objeto de una foto en un **modelo 3D completo y utilizable** (Blender, motores de juego, web/AR). **No** se apunta a impresión 3D: no se exige malla cerrada (watertight) ni formato STL.
> La versión anterior (relieve 2.5D con Depth Anything + modo 360° opcional) queda en el commit `2b1e5c2`.
> Los valores marcados **[por defecto]** los fijó el orquestador con su recomendación porque el usuario prefirió no responder preguntas; el usuario puede cambiarlos.

## 1. Decisiones

| # | Decisión | Valor | Motivo |
|---|----------|-------|--------|
| D1 | Motor de reconstrucción | **TripoSR** [por defecto] | Licencia MIT (cumple RNF-06); corre en CPU sin GPU; ya trae horneado de textura con UV |
| D2 | Alternativa documentada | SF3D (Stable Fast 3D) | Mejor resultado "listo para usar", pero licencia Stability AI Community (no permisiva) y acceso restringido en Hugging Face. Queda fuera del alcance; se menciona como mejora futura |
| D3 | Objetos por foto | **Uno** (el objeto principal) [por defecto] | Es el caso que TripoSR resuelve de fábrica. Varios objetos por foto (segmentación por instancias) queda como mejora futura |
| D4 | Dónde corre | **Local en CPU + Google Colab con GPU** [por defecto] | La PC no tiene GPU NVIDIA (Intel Iris Xe, i7-1165G7, 15,4 GB de RAM). TripoSR cae a CPU solo; Colab da velocidad para pruebas y demo |
| D5 | Qué es "utilizable" | Malla simplificada + UV + textura horneada + escala/orientación normalizadas + `.glb` válido | Ver §4 |
| D6 | Licencias (RNF-06) | Apache-2.0, MIT, BSD-3-Clause, MIT-CMU | Decisión del usuario del 2026-11-30, se mantiene |
| D7 | Depth Anything V2 Small | Sale del pipeline | Su análisis con REA queda como ejercicio preliminar documentado |
| D8 | Servidor MCP | **Opcional** (RF-11): transporte stdio, SDK oficial `mcp` (MIT) | Decisión del usuario del 2026-12-03: poder conectar el conversor a otras IA. Además aplica el tema MCP de la guía del curso |

## 2. Datos verificados (fuentes oficiales, leídas el 2026-12-01)

### TripoSR ([repo](https://github.com/VAST-AI-Research/TripoSR), [run.py](https://github.com/VAST-AI-Research/TripoSR/blob/main/run.py), [pesos](https://huggingface.co/stabilityai/TripoSR))

- Licencia MIT (código y pesos).
- `run.py`: `--device` por defecto `cuda:0`; "If no CUDA-compatible device is found, will fallback to 'cpu'" (`if not torch.cuda.is_available(): device = "cpu"`).
- Flags y valores por defecto: `--chunk-size 8192` (menor = menos VRAM, más lento), `--mc-resolution 256` (grilla de marching cubes), `--no-remove-bg`, `--foreground-ratio 0.85`, `--model-save-format obj|glb` (por defecto `obj`), `--bake-texture` (atlas de textura en vez de colores por vértice), `--texture-resolution 2048`, `--render`.
- Carga: `TSR.from_pretrained(path, config_name="config.yaml", weight_name="model.ckpt")`; acepta id de Hugging Face o ruta local.
- Pesos: `model.ckpt` de **1.677.246.742 bytes** (checkpoint de PyTorch, formato pickle) + `config.yaml`.
- Quitar fondo: `rembg.new_session()` + `remove_background` + `resize_foreground(ratio)`; después compone sobre fondo gris 0,5.
- Horneado: `extract_mesh(..., has_vertex_color=not bake)`, luego `bake_texture(mesh, model, scene_code, resolución)` devuelve `vmapping`, `indices`, `uvs`, `colors`; exporta con `xatlas.export` + `texture.png`.
- `requirements.txt`: `omegaconf==2.3.0`, `Pillow==10.1.0`, `einops==0.7.0`, `torchmcubes` (desde git), `transformers==4.35.0`, `trimesh==4.0.5`, `rembg`, `huggingface-hub`, `imageio[ffmpeg]`, `gradio`, `xatlas==0.0.9`, `moderngl==5.10.0`.
- README: ~6 GB de VRAM con opciones por defecto; < 0,5 s en una A100.

### Stable Fast 3D ([repo](https://github.com/Stability-AI/stable-fast-3d), [pesos](https://huggingface.co/stabilityai/stable-fast-3d))

- Basado en TripoSR; malla con UV, textura sin iluminación, parámetros de material, remallado `none|triangle|quad` con número objetivo de vértices; salida `.glb`.
- ~6 GB de VRAM; backend CPU automático si no hay GPU; Windows "experimental" (requiere Visual Studio 2022).
- Pesos `model.safetensors` de 4.024.289.892 bytes; acceso restringido (hay que aceptar términos y usar token).
- Licencia: STABILITY AI COMMUNITY LICENSE AGREEMENT (gratis para investigación, uso no comercial y organizaciones con ingresos anuales < USD 1.000.000). **No** entra en el criterio RNF-06.

### Descartados

- **TRELLIS** ([repo](https://github.com/microsoft/TRELLIS)): MIT, pero exige GPU NVIDIA de al menos 16 GB y está probado solo en Linux.
- **Hunyuan3D-2 / 2mini** ([repo](https://github.com/Tencent-Hunyuan/Hunyuan3D-2)): 6 GB de VRAM solo para la forma y 16 GB con textura; licencia sin verificar.

## 3. Pipeline

1. **Entrada**: JPG/PNG/WebP; lado largo > 4096 px se reduce a 4096 con aviso; otros formatos se rechazan.
2. **Aislar el objeto**: si la imagen ya trae alfa útil, se usa; si no, `rembg` quita el fondo. Se recorta y escala el objeto al 85 % del cuadro (`foreground_ratio`) y se compone sobre gris 0,5. La UI muestra este recorte antes de reconstruir.
3. **Reconstrucción**: TripoSR produce el código de escena (triplanos) → marching cubes a resolución 256 → malla densa.
4. **Post-proceso "utilizable"** (código propio, testeable sin el modelo):
   1. Limpieza: quitar componentes sueltos pequeños y caras degeneradas.
   2. Simplificación por decimación cuadrática a un **objetivo de triángulos** (por defecto 20.000; rango 1.000–100.000).
   3. UV con `xatlas` y **horneado de textura** desde los triplanos sobre la malla ya simplificada (por defecto 1024 px; rango 512–2048).
   4. Normalización: eje Y arriba, frente hacia +Z, centrado en X/Z, base apoyada en y = 0, dimensión mayor = 1,0 m (configurable). La rotación que hace falta sobre la salida de TripoSR está **sin verificar**.
5. **Exportación**: `.glb` (principal, textura embebida) y `.obj` + `.mtl` + `texture.png`. Escritura atómica (carpeta temporal + `os.replace`).
6. **Salida**: visor 3D interactivo (Gradio `Model3D`) + descargas; CLI equivalente.

## 4. Criterio de "utilizable"

- Malla triangular con UV y una textura PNG (no solo colores por vértice).
- Cantidad de triángulos acotada al objetivo (± 10 %).
- Escala y orientación normalizadas (§3.4), en metros (unidad de glTF).
- El `.glb` pasa el glTF Validator sin errores y se importa en Blender sin advertencias de geometría.
- Sin componentes flotantes pequeños ni caras degeneradas.
- No se exige malla cerrada ni STL (no es para imprimir).

## 5. Requisitos

### Funcionales

| ID | Requisito | Criterio de aceptación |
|----|-----------|------------------------|
| RF-01 | Cargar imagen | Acepta JPG, PNG y WebP; el resto se rechaza con mensaje claro; > 4096 px se reduce con aviso |
| RF-02 | Aislar el objeto principal | Quita el fondo (o usa el alfa existente) y muestra el recorte antes de reconstruir |
| RF-03 | Reconstruir el objeto completo | TripoSR genera una malla 3D de 360° del objeto |
| RF-04 | Simplificar la malla | El resultado tiene el número objetivo de triángulos ± 10 % |
| RF-05 | Texturizar con UV | El modelo lleva UV y una textura horneada de la resolución elegida |
| RF-06 | Normalizar escala y orientación | Y arriba, base en y = 0, centrado en X/Z, dimensión mayor = valor elegido |
| RF-07 | Exportar | `.glb` con textura embebida y `.obj` + `.mtl` + `.png` |
| RF-08 | Ver y descargar | La web muestra el modelo (rotar, zoom) y permite descargar los archivos |
| RF-09 | CLI | `conversor3d foto.jpg --salida out/` produce los mismos archivos que la web |
| RF-10 | Elegir dispositivo | Usa GPU CUDA si hay; si no, CPU con aviso de que tarda más |
| RF-11 | Servidor MCP (opcional, MAY) | Una IA conectada por MCP convierte una foto con la herramienta `convertir_imagen` y recibe las rutas de los archivos (spec `servidor-mcp`) |

### No funcionales

| ID | Requisito |
|----|-----------|
| RNF-01 | Funciona sin internet después de instalar: pesos de TripoSR y del modelo de `rembg` precargados en `models/` |
| RNF-02 | Tiempo por imagen: medir en CPU (i7-1165G7) y en GPU (Colab); metas iniciales < 5 min en CPU y < 30 s en GPU, a validar |
| RNF-03 | Memoria: ≤ 6 GB de VRAM en GPU; RAM en CPU a medir (la PC tiene 15,4 GB) |
| RNF-04 | Entorno reproducible con uv (`pyproject.toml` + `uv.lock`) |
| RNF-05 | Pruebas con pytest del post-proceso y la exportación usando mallas sintéticas, sin cargar el modelo |
| RNF-06 | Licencias permisivas: Apache-2.0, MIT, BSD-3-Clause o MIT-CMU |
| RNF-07 | Compatibilidad: el `.glb` pasa el glTF Validator sin errores y abre en Blender |

## 6. Stack

Python 3.12; uv; PyTorch (CPU local; CUDA en Colab); TripoSR (paquete `tsr` del repo oficial, commit fijado) con `omegaconf`, `einops`, `transformers`, `torchmcubes`; `rembg` (+ `onnxruntime`); `xatlas`; `moderngl` (horneado); `trimesh` (+ decimación cuadrática, p. ej. `fast-simplification`, a confirmar); NumPy; Pillow; Gradio (`Model3D`); pytest; REA para el análisis del modelo. Opcional: SDK `mcp` para el servidor MCP (MIT, v2.3.0, Python ≥ 3.10; verificado el 2026-12-03 en GitHub y PyPI).

Layout planificado:

```
conversor3d/
  entrada.py          # validar y cargar imagen
  segmentacion.py     # quitar fondo, recorte, foreground ratio
  reconstruccion.py   # adaptador de TripoSR (Protocol) + dispositivo
  postproceso.py      # limpieza, decimación, normalización (puro, testeable)
  textura.py          # UV + horneado
  exportacion.py      # glb / obj, escritura atómica
  pipeline.py         # orquesta todo; lo usan cli.py, app.py y mcp_server.py
  cli.py
  mcp_server.py       # opcional (extra [mcp]): servidor MCP por stdio
app.py                # Gradio
tests/  docs/  models/
```

## 7. REA

- Ejercicio preliminar hecho: arquitectura de Depth Anything V2 Small desde su `.safetensors` (documentado en el documento de entrega, sección «Análisis con REA»). Queda como antecedente de la metodología.
- Objetivo nuevo: estudiar la arquitectura de TripoSR. Su `model.ckpt` es pickle y REA solo lee GGUF/safetensors: se convierte el `state_dict` a `.safetensors` (cargando solo desde la fuente oficial, preferentemente con `weights_only=True`) y se inspecciona con REA.

## 8. Plan y estimaciones

| # | Etapa | Estimación |
|---|-------|-----------|
| 1 | Entorno: uv, TripoSR (`tsr`), `torchmcubes` en Windows/CPU, pesos locales | 0,5–1 día |
| 2 | Entrada y aislamiento del objeto | 1–2 h |
| 3 | Reconstrucción con TripoSR (CPU y Colab) | 2–4 h |
| 4 | Post-proceso utilizable: limpieza, decimación, UV, horneado, normalización, exportación | 1 día |
| 5 | Interfaz Gradio + CLI | 1–2 h |
| 6 | Pruebas y mediciones (tiempo, memoria, glTF Validator, Blender) | 0,5 día |
| 7 | Análisis con REA de TripoSR | 2–4 h |
| 8 | Notebook de Colab, documentación y demo | 0,5 día |
| 9 | Servidor MCP (opcional) | 1–2 h |
|   | **Total** | ≈ 4–6 días |

## 9. Riesgos

- `torchmcubes` se instala desde git y compila: en Windows necesita las herramientas de compilación de C++. Alternativa: marching cubes de `scikit-image` (BSD) o PyMCubes, adaptando la extracción.
- TripoSR fija versiones viejas (`transformers==4.35.0`, `trimesh==4.0.5`, `Pillow==10.1.0`): pueden chocar con versiones nuevas; hay que probar compatibilidad o fijarlas.
- `moderngl` necesita un contexto OpenGL para hornear: en la PC usa la Intel Iris Xe; en Colab puede requerir EGL (sin verificar).
- Tiempo en CPU desconocido: si es muy alto, bajar `mc-resolution` o la resolución de textura por defecto.
- Pesos pickle (`model.ckpt`): cargar solo desde la fuente oficial.
- `rembg` descarga su modelo la primera vez: precargarlo para cumplir RNF-01. Licencias de `rembg`, `xatlas`, `moderngl` y la librería de decimación: sin verificar.
- Calidad: la parte de atrás del objeto es inventada por el modelo; objetos finos o transparentes salen mal.

## 10. Mejoras futuras (fuera de alcance)

- Varios objetos por foto (segmentación por instancias, p. ej. SAM).
- Motor alternativo SF3D si se acepta su licencia.
- Exportar FBX o USDZ.
