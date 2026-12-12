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
| [Tema de Gradio](#71--tema-de-gradio) | 7.1 | [#30](https://github.com/JustinBr88/conversor3d/issues/30) |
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

**Veredicto (2026-12-07): `ROTACION_TRIPOSR` es `(x, y, z) → (y, z, x)`, la hipótesis de design §6.3. La confirma el criterio (b), con la taza. El criterio (a) queda pendiente porque falta la foto de la botella (tarea 3.1).**

```python
ROTACION_TRIPOSR = np.array(
    [
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
        [1.0, 0.0, 0.0],
    ]
)
```

- **Qué dice la matriz:** `p' = R · p`, con det = +1. La notación `(y, z, x)` significa x' = y, y' = z y z' = x:
  - el +Z nativo (arriba) va a +Y de glTF;
  - el +X nativo (donde está la cámara) va a +Z, el frente;
  - el +Y nativo (la derecha de la foto) va a +X.
- **Fotos:**
  - `tests/datos/taza.jpg`, de 1004×1599 px. Es la foto del Director (tarea 3.1), copiada sin commitear desde su worktree.
  - `tests/datos/botella.jpg` no existe ni en `main` ni en el worktree de la 3.1. No se usó ninguna otra foto.
- **Cómo se midió:** con `scripts/calibrar_ejes.py` y sus valores por defecto.
  - TripoSR reconstruye la foto una sola vez, a 256³, y la malla queda en una caché. Las 24 rotaciones se puntúan sobre esa malla, después de `limpiar`: 87 998 vértices y 175 990 caras (la 3.5 dio 88 016 y 176 028 antes de limpiar).
  - **(b) silueta:** IoU entre la silueta ortográfica de la malla rotada vista desde +Z y la máscara de rembg (α ≥ 128). Las dos se recortan a su caja y se llevan a un cuadrado de 256 px, centradas y sin deformar. La silueta de la malla la rasteriza `textura.rasterizar_uv`.
  - **(a) eje largo** (sin datos): `|cos|` entre +Y y el primer eje de PCA de la malla rotada.
  - El total es el producto de los criterios disponibles. Hoy es solo (b).
- **Equipo y versiones:**
  - i7-1165G7, CPU, Windows 11 Pro 10.0.26200;
  - CPython 3.12.13, torch 2.15.0 (CPU), transformers 4.57.6, numpy 2.5.5, scikit-image 0.26.0, Pillow 12.3.0, rembg 2.0.89 y onnxruntime 1.32.0;
  - TripoSR vendorizado en el commit `107cefd`.

### Puntajes de las 24 rotaciones

El número es el orden de `rotaciones_propias()`. La tabla va de mejor a peor.

| N.º | Rotación `(x', y', z')` | (a) eje largo | (b) IoU | Total |
|---|---|---|---|---|
| **13** | **`(y, z, x)`** | pendiente | **0,8429** | **0,8429** |
| 14 | `(y, −z, −x)` | pendiente | 0,7825 | 0,7825 |
| 10 | `(y, −x, z)` | pendiente | 0,7215 | 0,7215 |
| 9 | `(y, x, −z)` | pendiente | 0,7123 | 0,7123 |
| 4 | `(−x, −y, z)` | pendiente | 0,6205 | 0,6205 |
| 22 | `(z, −y, x)` | pendiente | 0,6203 | 0,6203 |
| 24 | `(−z, −y, −x)` | pendiente | 0,6188 | 0,6188 |
| 6 | `(x, −z, y)` | pendiente | 0,5895 | 0,5895 |
| 2 | `(x, −y, −z)` | pendiente | 0,5864 | 0,5864 |
| 5 | `(x, z, −y)` | pendiente | 0,5780 | 0,5780 |
| 8 | `(−x, −z, −y)` | pendiente | 0,5720 | 0,5720 |
| 3 | `(−x, y, −z)` | pendiente | 0,5648 | 0,5648 |
| 7 | `(−x, z, y)` | pendiente | 0,5540 | 0,5540 |
| 1 | `(x, y, z)` | pendiente | 0,5501 | 0,5501 |
| 23 | `(−z, y, x)` | pendiente | 0,5476 | 0,5476 |
| 17 | `(z, x, y)` | pendiente | 0,5403 | 0,5403 |
| 21 | `(z, y, −x)` | pendiente | 0,5283 | 0,5283 |
| 20 | `(−z, −x, y)` | pendiente | 0,5272 | 0,5272 |
| 18 | `(z, −x, −y)` | pendiente | 0,5117 | 0,5117 |
| 19 | `(−z, x, −y)` | pendiente | 0,4998 | 0,4998 |
| 15 | `(−y, z, −x)` | pendiente | 0,4993 | 0,4993 |
| 16 | `(−y, −z, x)` | pendiente | 0,4965 | 0,4965 |
| 11 | `(−y, x, z)` | pendiente | 0,4765 | 0,4765 |
| 12 | `(−y, −x, −z)` | pendiente | 0,4734 | 0,4734 |

### Lectura

- **No hay empate.** La 13 le saca 0,060 a la 14. El script avisa de un empate por debajo de 0,01.
  - La 14 es la misma rotación girada 180° sobre X: la taza dada vuelta y vista desde atrás. Su silueta es la de la 13 espejada de arriba abajo.
  - La diferencia la pone el asa, que está por encima del centro. Mirando los PNG de `--siluetas`, la foto y la 13 tienen el asa arriba a la derecha, y la 14 abajo a la derecha.
- **Las cuatro primeras tienen x' = y:** el +Y nativo sale a la derecha de la foto, como dice `get_spherical_cameras`. Las que espejan el asa (x' = −y) quedan últimas.
  - Ahí está `to_gradio_3d_orientation` de TripoSR, `(−y, z, −x)` (n.º 15, IoU 0,4993): deja el frente hacia −Z y no sirve para glTF.
- **El IoU no llega a 1.** La foto tiene perspectiva y la silueta de la malla es ortográfica: en la máscara, la taza se ensancha hacia arriba y en la malla mucho menos.
- **La inclinación de 23°** que encontró la 3.5 (la taza se inclina hacia la cámara) viene de la cámara: la foto se tomó desde arriba. Ninguna de las 24 rotaciones la corrige, y la 3.6 no la toca.

### Pendiente

- **Criterio (a), eje largo de la botella sobre Y.** Cuando la 3.1 suba `tests/datos/botella.jpg`, hay que correr dos cosas:
  - `scripts/calibrar_ejes.py`, que puntúa los dos criterios y multiplica sus puntajes;
  - `uv run pytest -m integracion -k orientacion`, cuya prueba de la botella hoy se salta con un mensaje que lo dice.

  El criterio (a) no distingue arriba de abajo (`|cos|`): eso lo resuelve (b), gracias al asa.
- **Escenario de la spec "la etiqueta mira hacia +Z":** se revisa a mano en Blender (design §6.3), con la botella.

### Prueba de integración

`tests/integracion/test_orientacion.py` (marcador `integracion`) reconstruye la taza desde cero, sin la caché del script. Exige dos cosas:
- que `ROTACION_TRIPOSR` sea la mejor de las 24, con un margen de al menos 0,01 sobre la segunda;
- que su IoU sea ≥ 0,8 (umbral provisional).

La prueba de la botella se salta mientras falte la foto.

---

## 6.3 · Primera conversión real: calidad

Tarea 6.3, issue [#29](https://github.com/JustinBr88/conversor3d/issues/29).

**Veredicto (2026-12-09): con la taza, el modelo es reconocible y los cuatro archivos se recargan, pero queda inclinado hacia la cámara y con la boca tapada.** La botella y la tercera foto están **pendientes** (3.1): el escenario "la botella queda de pie" todavía no se probó. Los tiempos están en `docs/mediciones.md`.

**Cómo se miró:** la salida de `conversor3d taza.jpg` con los valores por defecto, en el i7. Cuatro vistas dibujadas con un script propio (no versionado, no es un visor real) y medidas con trimesh. Blender es la 9.3.

| Aspecto | Observación |
|---|---|
| Forma | Se reconocen el cuerpo cilíndrico, el asa con su hueco y el escalón del borde. La superficie queda granulada y el acanalado del borde se pierde |
| Boca | **Tapada.** Es un disco plano del color del interior, sin cavidad: en el centro, la superficie está a 1,6 cm o menos del plano de la boca (el modelo mide 1 m) |
| Dorso | Liso y coherente con el frente. La foto no lo muestra: lo completa TripoSR |
| Textura | El azul queda cerca del de la foto, algo más claro (mediana RGB 48, 81, 104 contra 35, 62, 88). El ícono está en su lugar, pero "Esc" no se lee. El atlas sale partido en muchas cartas |
| Orientación | Y arriba, el asa a la derecha y el ícono hacia +Z, como en la foto. La caja apoya en y = 0 y mide 0,944 × 1,000 × 0,877 m |
| Inclinación | **La taza se inclina hacia +Z:** la base, unos 20°, y la boca, unos 25°. La base no apoya plana: un borde toca y = 0 y el opuesto queda a unos 0,20 m |
| Topología | 19 991 triángulos en una sola pieza, con 6 aristas abiertas y 3 que no son variedad. La malla densa de la 3.5 era estanca. Las specs no lo exigen; conviene mirarlo en la 9.3 |

- **La inclinación ya se conocía** (3.5 y 3.6): la foto se tomó desde arriba y ninguna rotación alineada a los ejes la corrige. "Base en y = 0" vale para la caja del modelo, no significa que la taza quede derecha sobre un piso.
- **Decisión del Director (2026-12-09):** las fotos de referencia de la 3.1 (taza y botella) se toman con la cámara a la altura del objeto, sin tocar código, y la inclinación queda documentada como límite conocido. Que alcance para que el modelo apoye plano está **sin verificar** hasta convertir las fotos nuevas. Se descartaron un paso que nivele la base (cambio de alcance a horas del congelamiento) y dejarlo sin más.

---

## 7.1 · Tema de Gradio

Tarea 7.1, issue [#30](https://github.com/JustinBr88/conversor3d/issues/30). Verificado el 2026-12-06 contra **Gradio 6.17.3** (el del lock): leyendo `gradio.themes.Base` en `.venv` y con una app de prueba (no se commitea) abierta en el navegador del editor, que estaba en modo oscuro. Lo de V6 y V8 queda adelantado acá; la tarea 7.5 completa sus filas con `app.py` real.

### Variables de tema

Los 17 nombres de `MAPA_VARIABLES` existen en `Base.set` (firma leída con `inspect`). Trece son los de la tabla de design §6.7; 7.1 suma `layout_gap` y tres del botón primario (fondo en `hover`, texto en `hover` y sombra).

| Variable de Gradio | Sale de | `_dark` en 6.17.3 |
|---|---|---|
| `body_background_fill` · `input_background_fill` | `--porcelana-honda` | sí |
| `block_background_fill` | `--porcelana` | sí |
| `block_border_width` | `0px` (literal) | sí |
| `block_radius` | `--radius-card` | **no** |
| `layout_gap` | `--junta-ancho` | **no** |
| `button_primary_background_fill` · `…_hover` | `--esmalte-cobalto` · `--esmalte-cobalto-vivo` | sí |
| `button_primary_text_color` · `…_hover` | `--porcelana` | sí |
| `button_primary_shadow` | `--sombra-boton` | sí |
| `slider_color` | `--cobalto` | sí |
| `color_accent` | `--cobalto` | **no** |
| `body_text_color` · `body_text_color_subdued` | `--grafito` · `--grafito-3` | sí |
| `input_border_color` | `--borde-campo` | sí |
| `input_radius` | `--radius-campo` | **no** |

- **Cambia respecto de design §6.7.** El texto dice "cada variable se repite en su `_dark`", pero Gradio no define `_dark` para los radios, las medidas ni `color_accent` (59 variables en total, `SIN_VERSION_OSCURA` lista las cuatro que usamos). Se repite en las que lo tienen. Una prueba compara el mapa con la firma de `Base.set`, así que una versión nueva que sume un `_dark` la avisa.
- **Se repite también lo que el mapa no toca.** `Base()` trae 104 variables `_dark`, 84 con valores oscuros propios, y 39 variables CSS distintas entre claro y oscuro (p. ej. `background_fill_primary_dark` es `neutral_950`). Con solo las del mapa, los componentes que `app.css` no re-estila (el `gr.Radio`, las etiquetas) saldrían oscuros con el sistema en oscuro. `construir_tema` copia entonces el valor claro a todas las `_dark`, y una prueba verifica que no queda ninguna distinta.
- **Fuentes.** En 6.17.3 un `str` en `font` pasa tal cual al CSS: no se envuelve en `fonts.Font`, que entrecomillaría `ui-sans-serif` y `system-ui` y los dejaría de ser palabras clave. `--font-body` llega como `Segoe UI Variable Text, Segoe UI, ui-sans-serif, system-ui, -apple-system, Helvetica Neue, Arial, sans-serif`. Con Gradio 5 (la cota `>=5.0` de `pyproject.toml`) podría entrecomillarlos: sin verificar, porque el lock no lo instala. Sería inofensivo, solo pierden su sentido de palabra clave.

### V8 · dónde van `theme` y `css`

En 6.17.3 van en `launch(theme=…, css=…, css_paths=…, js=…, head=…)`. `Blocks.__init__` no tiene esos parámetros: su firma es `analytics_enabled`, `mode`, `title`, `fill_height`, `fill_width`, `delete_cache` y `**kwargs`. Qué hace con un `theme=` que le llegue por ahí no se verificó. Verificado con la firma y con un `launch(theme=tema, css=tokens.css + app.css)` real: las variables llegan resueltas al navegador (`--button-primary-text-color: #F6F8FB`, `--layout-gap: 6px`).

### V6 · modo oscuro del sistema (adelanto)

El panel del editor estaba en oscuro (Gradio puso la clase `dark` en `<body>`) y la página se vio clara, con `color-scheme: light` en `app.css` y las `_dark` iguales a las claras. Falta confirmarlo en la app completa (7.5) y en un navegador fuera del editor.

### Cómo trata Gradio el CSS propio (para 7.4)

- **Lo inyecta dos veces**: tal cual y con el prefijo `.gradio-container.gradio-container-6-17-3 .contain `. La copia prefijada sube la especificidad, así que las reglas de `app.css` ganan a las de los componentes sin `!important`. Un selector `:root` solo vale en la copia cruda.
- **Lo reserializa** con `CSSStyleSheet` antes de insertarlo. Por eso no hay que escribir los alias `-webkit-mask-*`: los valores antiguos (`-webkit-mask-composite: source-in`) se escriben después como `mask-composite`, donde no valen, y la declaración se pierde en silencio. `app.css` usa solo `mask-*` sin prefijo (probado en Chromium; en Firefox y Safari, sin verificar).
- **No usar CSS anidado**: el prefijado lo reescribe regla por regla.
- `gr.HTML(elem_classes=[…])` pone la clase en el `.block` y otra vez en el `.prose` interior; `app.css` neutraliza `.losa .losa`, pero conviene `gr.Column(elem_classes="losa")` con los `gr.HTML` adentro.
- `launch()` tiene `footer_links` para quitar "Usar vía API · Construido con Gradio · Configuración" del pie.

### DOM de Gradio 6.17.3 (adelanto de V7)

| Componente | Estructura | Para `app.css` |
|---|---|---|
| `gr.Column(elem_classes=…)` | `div.column.<clases>` | `.losa` |
| `gr.Row(elem_classes=…)` | `div.row.<clases>` | `.azulejos`; el `gr.Row` se achica al contenido: hay que darle ancho explícito |
| `gr.Button(elem_id=…, variant=…)` | `button#id.lg.primary` o `.secondary` | `#convertir.secondary` |
| `gr.DownloadButton(variant="primary")` | `button.lg.primary.<clases>` | V4: la clase `primary` aparece; falta probar el evento |
| `gr.File(elem_id="cuenco")` | `div#cuenco.block > button` (zona de soltar) | `#cuenco`, `#cuenco button` |
| `gr.Model3D` | `div.block > label + button.center.boundedheight.flex` | sin tocar: sus selectores internos son de 7.4 y 7.5 (V7) |
| `gr.Slider`, `gr.Radio`, `gr.Number` | dentro de `div.form` | `.losa .form` sin fondo; el aspecto sale del tema |

`layout_gap` fija el `gap` de `gr.Row` y `gr.Column`: con `--junta-ancho` la junta de 6 px sale del tema, y `#pared` solo pone su fondo.

### Sin verificar

- Los estados con la app real: el cuenco al arrastrar una foto encima, el `Model3D` con un `.glb` cargado y sus selectores internos, `gr.Number` fuera de rango, el foco y el `aria-live` (V2, V3, V5, V7, V10; tarea 7.5).
- El aspecto del `gr.Radio` y del `gr.Slider` frente a los segmentos y la perilla de la maqueta: el tema los deja en cobalto y porcelana, pero la forma de la maqueta no se porta.
- Firefox y Safari: las máscaras de las vetas y `color-mix()` se probaron solo en Chromium.

### Hallazgos de la 7.4 (corrida real, para 7.5)

- **Un `display` propio le gana a `.hidden`.** Gradio oculta un componente con `visible=False` poniéndole la clase `hidden`, y la copia prefijada de `app.css` la pisa. Una regla de `app.css` que fije `display` en un componente que se oculta necesita su `.<clase>.hidden { display: none; }`. Pasó con "Elegir otra foto".
- **Volver a mostrar un `gr.Image` oculto.** Un `gr.update(visible=True)` con un arreglo, después de `visible=False`, no llegó a verse. Con una ruta, en el `Model3D`, sí. El medallón queda siempre montado, solo cambia su valor, y `app.css` lo oculta sin imagen.

---

## 7.5 · Verificaciones de la web V1–V10

Tarea 7.5, issue [#34](https://github.com/JustinBr88/conversor3d/issues/34). Fecha: **2026-12-12**.

**Veredicto:** 9 de las 10 cumplen; V2 y V5 fallaban y quedaron corregidas. V10 cumple en parte: al fallar, el foco no pasa a "Elegir otra foto" (decisión pendiente, abajo).

- **Alcance:** el Director lo recortó el 2026-12-12 (en la sesión del Orquestador): solo 1440×900. Los anchos de 820 y 375 px quedan **sin verificar**.
- **Entorno:** Gradio 6.17.3; el navegador integrado de Claude (Chromium) a 1440×900, y Microsoft Edge sin ventana (`--headless=new`, render por software) a 1920×1080 para V2, para V5 con un modelo en vista y para la captura de las diapositivas. i7-1165G7 en CPU, con los pesos de `models/`. Firefox y Safari, **sin verificar**.
- **Conversiones reales:** dos, con `taza.jpg` (la foto de la 3.1, sin versionar). La primera, en frío, tardó ≈ 2 min.

| # | Verificación | Resultado | Versión de Gradio | Fecha | "Si falla" aplicado |
|---|---|---|---|---|---|
| V1 | `gr.File` conserva el nombre base y el SHA-256 | **Cumple.** Gradio deja el archivo como `taza.jpg`, con el mismo SHA-256 que el original (`14e8518b…`) | 6.17.3 | 2026-12-12 | No hizo falta |
| V2 | `camera_position` desde un evento | **Falló y se corrigió.** Los botones mueven la cámara sin volver a pedir el `.glb`, pero tras arrastrar con el puntero "Vista inicial" no hacía nada | 6.17.3 | 2026-12-12 | No el previsto (`js=`): un cambio en `mover_camara` (ver abajo) |
| V3 | Variante de Convertir (`secondary` y de vuelta a `primary`) | **Cumple.** Con el modelo listo, "Convertir de nuevo" en `secondary`; al cambiar la textura, "Convertir" en `primary` con "Con los ajustes nuevos" | 6.17.3 | 2026-12-12 | No hizo falta |
| V4 | `DownloadButton` con `variant="primary"` | **Cumple.** El `.glb` sale `primary`; `.obj`, `.mtl` y `.png`, `secondary`; los cuatro habilitados | 6.17.3 | 2026-12-12 | No hizo falta |
| V5 | `gr.Number` fuera de rango | **Falló y se corrigió.** Gradio rechazaba 500 con "Value 500 is greater than maximum value 100.0.", en inglés, y marcaba "Error" en las losas | 6.17.3 | 2026-12-12 | Sí: sin `minimum`/`maximum`, se valida en la app y "Escribe un valor entre 0,01 y 100." sale junto al campo |
| V6 | Modo oscuro del sistema → página clara | **Cumple.** Con `prefers-color-scheme: dark`, Gradio pone la clase `dark`, pero la página se ve clara (`color-scheme: light`) | 6.17.3 | 2026-12-12 | No hizo falta |
| V7 | Selectores de `Model3D` y `File` fijados en `app.css` | **Cumple, a la vista.** El cuenco se ve como la maqueta y el visor es transparente sobre las vetas. Hallazgo corregido en la losa del modelo (ver abajo) | 6.17.3 | 2026-12-12 | No hizo falta |
| V8 | Dónde van `theme` y `css` (confirmado en 7.4) | **Cumple.** `app.py` los pasa a `launch(theme=…, css=…)` y la página sale con el tema y `app.css` | 6.17.3 | 2026-12-09 | No hizo falta |
| V9 | `Model3D` sin red | **Cumple por evidencia.** Con el modelo cargado, todo lo que pide la página sale de `127.0.0.1` y no hay scripts ni hojas externas. La prueba con la red cortada es la 9.4 | 6.17.3 | 2026-12-12 | No hizo falta |
| V10 | Foco y `aria-live` | **Cumple en parte.** El foco queda en Convertir y el anuncio dice la foto cargada, las 5 etapas, el resultado y los errores, sobre el mismo nodo. Al fallar, el foco **no** pasa a "Elegir otra foto". Con un lector de pantalla real, sin verificar | 6.17.3 | 2026-12-12 | No (decisión pendiente) |

### Lo que se corrigió

- **"Vista inicial" tras arrastrar (V2).** El visor de Gradio solo aplica `camera_position` si difiere de la última posición que recibió, y lo que se gira con el puntero no vuelve al servidor. `mover_camara` suma 0,0001 m al radio cuando "Vista inicial" repetiría la posición anterior. Verificado en la conversión 2, dos veces: arrastrado, la zona del modelo difiere de la vista inicial en 55 (de 255, media por píxel); con "Vista inicial" baja a 9 y la taza vuelve de frente. Lo que queda es probablemente la inercia del giro con render por software (sin verificar con GPU).
- **Dimensión fuera de rango (V5).** El mensaje sale junto al campo, el valor escrito no se corrige y el modelo en vista se queda. El slider de triángulos es distinto: Gradio corrige el valor a la vista al salir del campo (500 → 1000), y se deja así.
- **La losa del modelo se podía desplazar (V7).** Sus hijos miden el 100 % y además tienen margen, así que había 48 px de desplazamiento oculto. Con el aviso de Gradio de V5 la losa quedó corrida y cortada. `overflow: clip` en vez de `hidden` lo impide.

### Comportamiento conocido

- **Cancelar.** Si se cierra o recarga la pestaña a mitad de una conversión, la interfaz no se congela, pero la conversión abandonada **sigue hasta el final y publica sus archivos** en `salida/`; la siguiente la espera. Lo cubre `test_cancelar_no_congela_y_la_siguiente_conversion_espera_a_la_abandonada` y se vio en la corrida manual de la 7.4; la 7.5 no gastó otra conversión.
- **Un archivo que no es una imagen.**
  - Un `.jpg` roto: "roto.jpg: formato no admitido o archivo dañado; usa JPG, PNG o WebP", con el nodo del recorte en rojo y "Elegir otra foto". En una de tres corridas el botón no apareció, justo después del aviso de V5 en inglés, que ya no existe; que no vuelva a pasar está sin verificar.
  - Un `.txt` elegido con "Todos los archivos": aviso emergente en inglés, "Invalid file type only image allowed."; el texto está fijo en el frontend de Gradio.
  - Un `.txt` arrastrado al cuenco: no pasa nada.
  - El selector de archivos solo ofrece imágenes por defecto.
- **Sin aceleración gráfica, la página le quita CPU a la conversión.** En Edge sin ventana (render por software), la animación de la veta obliga a redibujar las máscaras de la losa: la segunda conversión tardó 242 s contra ≈ 118 s de la primera, y la app volvió a usar tres núcleos al apagar las animaciones. En un navegador con GPU no se midió. Si pasara en la demo, apagar los efectos de animación de Windows las detiene (`prefers-reduced-motion`).
- **Girar, acercar o alejar después de arrastrar** parte de la última posición puesta con los botones, no de lo que se ve.
- **`:has()`.** `app.css` lo usa para ocultar el medallón sin recorte y el error de la dimensión sin texto. Firefox lo soporta desde la 121; con uno anterior el medallón vacío quedaría a la vista.

### Diferencias con la maqueta a 1440×900

Ninguna impide la demo:

- La maqueta entra entera en la ventana; en la app hay que desplazarse para llegar a Convertir, al resumen y a las descargas. La cabecera y el cuenco son más altos.
- El cuenco dice el texto de Gradio ("Coloque el archivo aquí") y no lista formatos; muestra además el nombre, el peso y "Limpiar".
- Los azulejos no llevan descripción, los controles de la vista van con texto (7.4) y el visor no dibuja las cotas.
- El visor suma dos botones propios de Gradio (restablecer y descargar) arriba a la derecha.

### Decisiones pendientes (Director)

1. **V10:** mover el foco a "Elegir otra foto" al fallar es el "Si falla" del diseño (`js=`). No se aplicó porque no se nota en la demo.
2. **Aviso en inglés por un archivo que no es imagen:** quitarlo pide sacar `file_types=["image"]` del `gr.File` (decisión 0.3) y validar en la app.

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
