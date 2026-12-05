# Compatibilidad

Registro de versiones, verificaciones y pruebas de compatibilidad del cambio `conversor-2d-3d` (design §6.4, §6.7 y §7; spec `calidad`).

- Cada tarea escribe **solo en su sección** (`tasks.md`, "Archivos compartidos"), así los PR en paralelo no chocan. Una sección que dice "Pendiente" corresponde a una tarea que todavía no se hizo.
- Cada registro lleva fecha y versiones. Lo externo que no se confirmó queda marcado "sin verificar".

| Sección | Tarea | Issue |
|---|---|---|
| [Versiones fijadas en `uv.lock`](#13--versiones-fijadas-en-uvlock) | 1.3 | [#4](https://github.com/JustinBr88/conversor3d/issues/4) |
| [Determinismo de xatlas (C2)](#16--determinismo-de-xatlas-c2) | 1.6 | [#7](https://github.com/JustinBr88/conversor3d/issues/7) |
| [Calibración de ejes](#36--calibración-de-ejes) | 3.6 | [#17](https://github.com/JustinBr88/conversor3d/issues/17) |
| [Primera conversión real: calidad](#63--primera-conversión-real-calidad) | 6.3 | [#29](https://github.com/JustinBr88/conversor3d/issues/29) |
| [Verificaciones de la web V1–V10](#75--verificaciones-de-la-web-v1v10) | 7.5 | [#34](https://github.com/JustinBr88/conversor3d/issues/34) |
| [Cliente MCP real](#83--cliente-mcp-real) | 8.3 | [#37](https://github.com/JustinBr88/conversor3d/issues/37) |
| [Compatibilidad del glb](#93--compatibilidad-del-glb) | 9.3 | [#40](https://github.com/JustinBr88/conversor3d/issues/40) |
| [Sin internet](#94--sin-internet) | 9.4 | [#41](https://github.com/JustinBr88/conversor3d/issues/41) |

---

## 1.3 · Versiones fijadas en `uv.lock`

Tarea 1.3, issue [#4](https://github.com/JustinBr88/conversor3d/issues/4). Fecha: **2026-12-05**.

- **Herramientas:** uv 0.11.32 y CPython 3.12.13 administrado por uv (`.python-version` = `3.12`), en Windows 11 Pro x86_64.
- **Lock:** `uv lock` resolvió 123 paquetes para todas las plataformas (`requires-python = "==3.12.*"`), con el extra `[mcp]` y el grupo `dev`.
- **Gradio y `mcp` 2.x resolvieron juntos**, así que no hizo falta el plan B (`mcp` 1.x con `FastMCP`).

### Dependencias directas

| Paquete | Cota en `pyproject.toml` | Fijada | Notas |
|---|---|---|---|
| Python | `>=3.12,<3.13` | 3.12.13 | Intérprete local administrado por uv |
| torch | `>=2.4` | 2.15.0 | En Windows, la rueda de PyPI es solo CPU: `2.15.0+cpu`, `torch.version.cuda = None` (verificado al importarla). En Linux arrastra CUDA 13 (ver más abajo) |
| transformers | `>=4.40,<5` | 4.57.6 | Compatibilidad con `tsr` sin verificar (la confirma 3.5) |
| omegaconf | `>=2.3,<2.4` | 2.3.1 | Depende de `antlr4-python3-runtime` 4.9.3, que solo publica sdist: uv lo construye al instalar |
| einops | `>=0.7` | 0.8.2 | |
| numpy | `>=1.26` | 2.5.5 | `tsr` con NumPy 2: sin verificar (design §12) |
| pillow | `>=10.1` | 12.3.0 | |
| scipy | `>=1.11` | 1.18.1 | |
| scikit-image | `>=0.22` | 0.26.0 | |
| fast-simplification | `>=0.1.7` | 0.2.0 | |
| xatlas | `>=0.0.9` | 0.0.11 | |
| trimesh | `>=4.4` | 5.2.2 | Versión mayor 5: compatibilidad con `tsr` sin verificar (3.2 y 3.5) |
| rembg | `>=2.0.50` | 2.0.89 | `new_session("u2net_custom", model_path=...)` sin verificar (2.4). En el lock, sin extras, no trae onnxruntime (por eso es una dependencia directa) ni OpenCV; sí trae `pooch` y `pymatting` |
| onnxruntime | `>=1.17` | 1.32.0 | |
| safetensors | `>=0.4` | 0.8.0 | |
| gradio | `>=5.0` | **6.17.3** | Resolvió **Gradio 6**. Dónde van `theme` y `css` (V8) lo confirma 7.4 |
| mcp (extra `[mcp]` y grupo `dev`) | `>=2.3,<3` | 2.3.0 | Al importarla: `MCPServer` en `mcp.server.mcpserver`, `ToolError` en `mcp.server.mcpserver.exceptions` y `Client` en `mcp`; `mcp.server.fastmcp` da `ModuleNotFoundError`, como dice design §6.11 |
| pydantic (extra `[mcp]`) | `>=2` | 2.14.4 | |
| pytest (grupo `dev`) | `>=8.0` | 9.2.0 | |
| psutil (grupo `dev`) | `>=5.9` | 7.2.2 | |

Las licencias las verifica la tarea 1.2 en `docs/licencias.md`.

### Transitivas relevantes

| Paquete | Fijada | Llega por |
|---|---|---|
| anyio | 4.16.0 | mcp y gradio; su plugin de pytest queda activo |
| huggingface-hub | 0.36.2 | transformers y gradio |
| tokenizers | 0.22.2 | transformers |
| fastapi · starlette · uvicorn | 0.165.1 · 1.10.0 · 0.55.0 | gradio y mcp |
| httpx · sse-starlette | 0.29.0 · 3.7.1 | gradio y mcp |
| pandas | 3.1.2 | gradio |
| pymatting · numba · llvmlite | 1.1.16 · 0.68.1 · 0.50.0 | rembg |

### Linux (CI, tarea 1.4)

En Linux, `torch` 2.15.0 de PyPI depende, con el marcador `sys_platform == 'linux'`, de `triton` y de las bibliotecas CUDA 13 (`nvidia-*-cu13`, `nvidia-cublas`, `cuda-bindings`, `cuda-toolkit` y otras). Según los tamaños que guarda `uv.lock`, las ruedas Linux x86_64 de torch y esos paquetes suman **≈ 2,8 GiB comprimidas**: torch 514 MiB, `nvidia-cudnn-cu13` 495 MiB, `nvidia-cublas` 386 MiB y `triton` 272 MiB, entre otras. Instaladas ocupan más (sin medir). En Windows no se instalan.

### Entorno local

- `uv lock`: ≈ 10 s.
- `uv sync --locked --extra mcp`: ≈ 33 s, con 102 paquetes instalados. Se descargaron 53 y el resto ya estaba en la caché de uv, así que en una PC sin caché tarda más.
- `.venv`: ≈ 1,2 GB, de los cuales torch ocupa ≈ 489 MB.
- `import gradio` tarda **≈ 31 s** en cada arranque en esta PC con `PYTHONDONTWRITEBYTECODE=1`, la variable que define el entorno del usuario, porque Python no guarda el bytecode. Con caché de bytecode baja a ≈ 18 s desde la segunda vez. Afecta el arranque de `app.py` (7.4) y la demo (10.8). La causa exacta del resto del tiempo, por ejemplo el antivirus, está sin verificar.

---

## 1.6 · Determinismo de xatlas (C2)

Tarea 1.6, issue [#7](https://github.com/JustinBr88/conversor3d/issues/7).

**Pendiente.** Resultado de `scripts/determinismo_xatlas.py`: 20 despliegues de la misma icoesfera de 81 920 caras, con `vmapping`, caras y UV comparados bit a bit. Registrar la versión de xatlas, la fecha, la conclusión ("determinista" o no) y, si no lo es, la opción de un hilo que se buscó. Si no es determinista, se abre la decisión 0.5.

---

## 3.6 · Calibración de ejes

Tarea 3.6, issue [#17](https://github.com/JustinBr88/conversor3d/issues/17).

**Pendiente.** Matriz elegida para `ROTACION_TRIPOSR` y puntajes de `scripts/calibrar_ejes.py` sobre las 24 rotaciones: (a) eje largo de la botella sobre Y y (b) IoU de la silueta frente a la máscara de la taza. Registrar las fotos usadas y la fecha.

---

## 6.3 · Primera conversión real: calidad

Tarea 6.3, issue [#29](https://github.com/JustinBr88/conversor3d/issues/29).

**Pendiente.** Observaciones de calidad de la corrida manual con las 3 fotos de referencia en el i7: forma, textura y orientación (la botella de pie, con Y arriba). Registrar la fecha. Los tiempos van en `docs/mediciones.md`.

---

## 7.5 · Verificaciones de la web V1–V10

Tarea 7.5, issue [#34](https://github.com/JustinBr88/conversor3d/issues/34).

**Pendiente.** Una fila por verificación de design §6.7, contra la versión de Gradio del lock.

| # | Verificación | Resultado | Versión de Gradio | Fecha | "Si falla" aplicado |
|---|---|---|---|---|---|
| V1 | `gr.File` conserva el nombre base y el SHA-256 | | | | |
| V2 | `camera_position` desde un evento | | | | |
| V3 | Variante de Convertir (`secondary` y de vuelta a `primary`) | | | | |
| V4 | `DownloadButton` con `variant="primary"` | | | | |
| V5 | `gr.Number` fuera de rango | | | | |
| V6 | Modo oscuro del sistema → página clara | | | | |
| V7 | Selectores de `Model3D` y `File` fijados en `app.css` | | | | |
| V8 | Dónde van `theme` y `css` (confirmado en 7.4) | | | | |
| V9 | `Model3D` sin red | | | | |
| V10 | Foco y `aria-live` | | | | |

---

## 8.3 · Cliente MCP real

Tarea 8.3, issue [#37](https://github.com/JustinBr88/conversor3d/issues/37). Solo si se hace la fase 8 (compuerta 0.8).

**Pendiente.** Prueba manual desde Claude Code o Claude Desktop: cliente, versión, fecha y resultado.

---

## 9.3 · Compatibilidad del glb

Tarea 9.3, issue [#40](https://github.com/JustinBr88/conversor3d/issues/40).

**Pendiente.** Para cada `.glb` de las 3 fotos:

- el informe del glTF Validator, con 0 errores y la versión del validador;
- la importación en Blender, con su versión: de pie sobre el suelo, texturizado, 1,0 m y la etiqueta hacia +Z;
- la fecha y una captura.

---

## 9.4 · Sin internet

Tarea 9.4, issue [#41](https://github.com/JustinBr88/conversor3d/issues/41).

**Pendiente.** "CLI sin red" y "Web sin red" con la red deshabilitada: conversión de punta a punta, sin enlace `*.gradio.live` y con `Model3D` operativo (V9). Registrar la fecha.
