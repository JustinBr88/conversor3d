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

Tarea 1.6, issue [#7](https://github.com/JustinBr88/conversor3d/issues/7). Fecha: **2026-12-05**.

**Veredicto: determinista.** Con las dos mallas que xatlas pudo desplegar, las 40 corridas de cada una (20 en un mismo proceso y 20 en procesos separados) dieron `vmapping`, caras y UV idénticos bit a bit. **La decisión 0.5 no se activa.** Sin embargo, la icoesfera regular de 81 920 caras que pedía la tarea **hace caer a xatlas** antes de dar un resultado (ver más abajo).

- **Entorno:** xatlas 0.0.11 (rueda `cp312-win_amd64` subida a PyPI el 2025-07-04, según `uv.lock`), numpy 2.5.5, trimesh 5.2.2, CPython 3.12.13 y Windows 11 Pro (10.0.26200), en un 11th Gen Intel Core i7-1165G7 @ 2,80 GHz con 8 hilos lógicos.
- **Script:** `uv run python scripts/determinismo_xatlas.py --malla <malla>`, con 20 corridas por escenario por defecto.
  - Cada escenario corre en procesos hijos: uno hace las 20 corridas seguidas y los otros 20 hacen una corrida cada uno.
  - Compara los bits de cada valor contra la primera corrida que terminó.
  - Sale con 0 si todo coincide, 1 si algo difiere y 2 si xatlas se cae o no termina.

### Resultados

| Malla (`--malla`) | Caras | Mismo proceso | Procesos separados | `parametrize`: mediana (mín.–máx.) | Proceso de una corrida: mediana | Salida |
|---|---|---|---|---|---|---|
| `icoesfera`: regular, subdivisión 6 (la de la tarea) | 81 920 | Se cae en la corrida 1 | Se caen los 20 | — | — | 2 |
| `perturbada`: la misma, con ruido gaussiano σ = 1e-4 (semilla 0) | 81 920 | 20/20 idénticas | 20/20 idénticas | 13,3 s (11,2–43,2) | 14,3 s | 0 |
| `decimada`: la icoesfera decimada a 20 000 caras con fast-simplification | 20 000 | 20/20 idénticas | 20/20 idénticas | 3,6 s (2,8–5,7) | 4,6 s | 0 |

- **Proceso de una corrida:** incluye el arranque de Python, la importación de numpy y xatlas y el despliegue.
- **Tiempos:** se midieron mientras otras sesiones usaban la PC, así que son orientativos. El máximo de 43 s es un pico aislado. Las mediciones de la tubería van en `docs/mediciones.md`.
- **Huellas:** primeros 16 dígitos del SHA-256 de la referencia, para comparar con otra máquina, como el CI de Linux.
  - `decimada`: `vmapping` `b8a885da044956b0`, caras `f4d01df80f36c5a2`, UV `3920b360f319cd37`.
  - `perturbada`: `vmapping` `ffcc8d5fe3c391fa`, caras `837c045b1dfdf8bd`, UV `3630e8f56cec1f19`.

### Hilos y opciones

- **Multihilo:** la rueda corre con varios hilos. `xatlas.Atlas()` crea 7 hilos de trabajo (8 hilos lógicos menos 1), y durante `parametrize` el proceso usó ≈ 2,1 s de CPU por segundo de reloj con la icoesfera de subdivisión 5. Aun así, todas las corridas dieron el mismo resultado.
- **Sin opción de un hilo ni de semilla:**
  - En el módulo instalado, `parametrize` solo recibe posiciones, índices, normales y UV, y `ChartOptions` y `PackOptions` no tienen campos de hilos ni de semilla (verificado).
  - En el código fuente de xatlas, el multihilo depende de la macro de compilación `XA_MULTITHREADED`, que vale 1 por defecto. Desactivarlo exigiría compilar los bindings, y no hizo falta.

### Caída con la icoesfera regular de 81 920 caras

- **Se cae siempre:** `xatlas.parametrize` termina el proceso con *access violation* (0xC0000005) en los 21 procesos que la intentaron, en menos de 2 s por proceso, importaciones incluidas.
  - También se cae con `Atlas.generate` y `PackOptions(resolution=1024, padding=4)`, la llamada de `desplegar_uv` (design §6.2).
  - Lo mismo pasa con la malla escalada × 100, rotada, con las caras barajadas, con ruido de 1e-6 y con el proceso fijado a un solo núcleo.
- **No se cae con:**
  - la icoesfera de subdivisión 5 (20 480 caras, 5,9 s);
  - la de subdivisión 6 con ruido de 1e-4 o 1e-3;
  - la de subdivisión 6 decimada a 20 000, 30 000, 40 000, 50 000, 60 000 o 70 000 caras;
  - esferas UV cerradas de 56 640, 101 120 y 158 400 caras;
  - una rejilla plana de 81 920 caras;
  - la icoesfera abierta, sin una cara.
- **Issue conocido:** coincide con el issue abierto [jpcy/xatlas#146](https://github.com/jpcy/xatlas/issues/146), "icosphere causes crash": una icoesfera de ≈ 40 000 vértices (la nuestra tiene 40 962) que se cae en `BoundingBox2D::convexHull`.
  - Según el issue, el autor publicó un arreglo en el commit `0f7275f` del 2026-02-02.
  - La rueda 0.0.11 es del 2025-07-04 y es la última versión en PyPI, así que no puede traerlo.
  - Que la causa sea la misma está **sin verificar**: no se depuró el binario.

### Consecuencias

- **Paridad (7.3 y 8.3):** con estas versiones, `desplegar_uv` da los mismos UV en la CLI y en la web. La paridad estricta (PNG idéntico) es posible si el resto del horneado también es determinista; la decisión 0.5 queda sin activar.
- **Pruebas:** ninguna prueba con xatlas real (`test_textura.py` y otras) debe usar la icoesfera regular de 81 920 caras (`icosfera(6)` de `conftest.py`), porque se cae el proceso de pytest entero. Sirven la icoesfera de subdivisión 5 o menos, o una malla decimada.
- **Tubería:** xatlas corre después de decimar (20 000 caras por defecto, hasta 100 000) sobre mallas irregulares de marching cubes. Las esferas cerradas irregulares de hasta 158 400 caras no lo hicieron caer, pero que una malla real tampoco lo haga está **sin verificar**; lo ve la 6.3. Si se cayera, hay tres opciones:
  - mover los vértices un ε antes de desplegar, que cambia la geometría muy poco;
  - compilar xatlas con el arreglo, que sale del lock y requiere aprobación;
  - correr xatlas en un proceso hijo, para dar un error legible en vez de cerrar la app.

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
