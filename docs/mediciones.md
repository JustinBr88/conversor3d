# Mediciones

Tiempos y memoria del conversor (RNF-02 y RNF-03, spec `reconstruccion-3d`; design §2.3 `Medicion` y §7).

- **Metas** (a validar): con los valores por defecto y una foto de 1024 px de lado largo, menos de 5 min en CPU (i7-1165G7) y menos de 30 s en GPU (Colab), con un pico de VRAM de 6 GB o menos.
- **Equipo local:** Intel Core i7-1165G7, 15,4 GB de RAM, Intel Iris Xe (sin GPU NVIDIA), Windows 11.
- Cada registro lleva hardware, fecha y versiones (Python, torch y las demás del lock; ver `docs/compatibilidad.md`, sección 1.3).
- Cada tarea escribe **solo en su sección** (`tasks.md`, "Archivos compartidos"). Una sección que dice "Pendiente" corresponde a una tarea que todavía no se hizo. Las secciones marcadas "preliminar" no cuentan para RNF-02: la medición formal es la de 9.1 y 9.2.

| Sección | Tarea | Issue |
|---|---|---|
| [Primera corrida de TripoSR (preliminar)](#35--primera-corrida-de-triposr-preliminar) | 3.5 | [#16](https://github.com/JustinBr88/conversor3d/issues/16) |
| [Horneado de textura](#43--horneado-de-textura) | 4.3 | [#22](https://github.com/JustinBr88/conversor3d/issues/22) |
| [Conversión de punta a punta (preliminar)](#63--conversión-de-punta-a-punta-preliminar) | 6.3 | [#29](https://github.com/JustinBr88/conversor3d/issues/29) |
| [Mediciones en CPU](#91--mediciones-en-cpu) | 9.1 | [#38](https://github.com/JustinBr88/conversor3d/issues/38) |
| [Mediciones en GPU (Colab)](#92--mediciones-en-gpu-colab) | 9.2 | [#39](https://github.com/JustinBr88/conversor3d/issues/39) |

---

## 3.5 · Primera corrida de TripoSR (preliminar)

Tarea 3.5, issue [#16](https://github.com/JustinBr88/conversor3d/issues/16).

**Veredicto: la primera malla real de TripoSR sale en CPU (hito H2).** En el i7, cargar el modelo toma ≈ 30–37 s, `codificar` ≈ 30 s y `extraer_malla` a 256³ ≈ 50–60 s. Son unos 2 min de TripoSR por foto. Es una medición preliminar: no cuenta para RNF-02, que mide la 9.1.

- **Equipo y versiones:**
  - i7-1165G7 (8 hilos lógicos), 15,4 GB de RAM, sin GPU NVIDIA, Windows 11 Pro 10.0.26200;
  - CPython 3.12.13, torch 2.15.0 (CPU), transformers 4.57.6, numpy 2.5.5, omegaconf 2.3.1, scikit-image 0.26.0;
  - rembg 2.0.89, onnxruntime 1.32.0 y numba 0.68.1.
- **Cómo se midió:** con `time.perf_counter` alrededor de cada paso de `tests/integracion/test_reconstruccion_real.py`. El comando fue `uv run pytest -m integracion -k reconstruccion -s`, con `CONVERSOR3D_MODELOS` apuntando a los pesos del checkout principal.
  - Foto: `taza.jpg`, de 1004×1599 px, con los valores por defecto (marching cubes a 256).
  - Cada corrida es un proceso nuevo, así que todo es "en frío" para el modelo.
  - La segunda corrida se hizo minutos después de la primera, con la caché de disco del sistema ya caliente.
- **Condiciones:** había otras tres sesiones de Claude Code y un navegador abiertos. Al arrancar quedaban entre 1,8 y 2,3 GiB de RAM libres, y durante la primera corrida bajaron a 0,45 GiB: el proceso paginó. Los tiempos son una cota alta.

| Paso | Corrida 1 | Corrida 2 | Qué incluye |
|---|---|---|---|
| Recorte | 102,6 s | 7,7 s | `cargar_imagen`, la sesión de rembg (importar rembg y onnxruntime, abrir `u2net.onnx`), la máscara y `preparar_imagen` |
| Carga del modelo | 36,7 s | 29,2 s | `cargar_triposr`: importar torch y `tsr`, `TSR(cfg)`, `torch.load` de 1,7 GB (`weights_only`, `mmap`) y `load_state_dict` |
| `codificar` | 31,7 s | 29,3 s | DINO y el transformer: de la imagen a los triplanos |
| `extraer_malla` (256³) | 51,9 s | 62,1 s | 16,8 M consultas de densidad en 256 cortes en X, más marching cubes |
| `consultar_color` | 1,1 s | 0,4 s | 88 016 puntos (los vértices) |
| Prueba completa | 246 s | 143 s | Incluye arrancar pytest |

- **Malla (igual en las dos corridas):**
  - 88 016 vértices y 176 028 caras, estanca;
  - dos componentes: la taza y una de 32 caras, que quitará la limpieza de 4.1;
  - extensión (x, y, z) de 0,94 × 1,01 × 1,07, dentro del cubo de ± 0,87;
  - volumen con signo de +0,304 (caras hacia afuera);
  - color medio RGB de (0,25; 0,33; 0,39): azul, como la taza.
- **Pico de RAM del proceso** (`peak_wset` de psutil): 3,56 GiB en la corrida 1 y 4,10 GiB en la 2. El pico depende de cuánto pagine Windows.
- **Qué pesa:**
  - El recorte en frío (102,6 s) supera a toda la carga de TripoSR. En caliente baja a 7,7 s: el costo es leer del disco las bibliotecas de rembg, onnxruntime y numba, y los 176 MB del modelo u2net, con la PC paginando. Lo tienen que mirar la 6.3 y la 9.1, porque la primera conversión de la web la paga.
  - `extraer_malla` es el paso más largo de TripoSR. A 256³ son 2048 lotes de 8192 puntos por el decodificador. Bajar `--mc-resolucion` lo reduce aproximadamente con el cubo de la resolución (sin medir).

---

## 4.3 · Horneado de textura

Tarea 4.3, issue [#22](https://github.com/JustinBr88/conversor3d/issues/22).

**Veredicto: 1,6 s a 2048 px, muy por debajo del umbral de 10 s. La tarea 4.4 (respaldo con moderngl) no se activa.**

- **Equipo y versiones:** i7-1165G7 (8 hilos lógicos), Windows 11 Pro 10.0.26200, CPython 3.12.13, numpy 2.5.5 y xatlas 0.0.11.
- **Malla:** la `icosfera(5)` de `tests/conftest.py`, de 20 480 caras, cerca del objetivo por defecto de 20 000. Con el campo de color sintético de la spec (la posición normalizada) y el despliegue de `desplegar_uv` a la misma resolución.
- **Cómo se midió:** `time.perf_counter` alrededor de cada llamada, mediana de 5 corridas en un mismo proceso. Hubo otras sesiones usando la PC al mismo tiempo, así que los tiempos son orientativos.

| Resolución | Malla (triángulos) | Tiempo de `hornear` (mediana; mín.–máx.) | Fecha |
|---|---|---|---|
| 1024 px | 20 480 | 0,40 s (0,34–0,46) | 2026-12-06 |
| 2048 px | 20 480 | 1,63 s (1,55–1,93) | 2026-12-06 |

- **Qué pesa:** `hornear` incluye `rasterizar_uv`, el campo de color, la dilatación y el relleno.
  - La primera versión de la dilatación recorría la imagen entera en cada paso, y a 2048 px se llevaba más de la mitad del tiempo (≈ 1,7 s de 3,3 s).
  - La versión final calcula solo el frente de cada paso y da los mismos colores, verificado en 30 casos aleatorios.
  - Con el campo real de TripoSR, la consulta de color va a pesar más que este campo sintético. Lo mide la 6.3.

### `desplegar_uv` y el costo del proceso hijo

xatlas corre en un proceso hijo (`conversor3d/_proceso_xatlas.py`) para que su caída con la icoesfera regular no tumbe la app (`docs/compatibilidad.md`, sección 1.6). Mismas condiciones, mediana de 5:

| Medición | 1024 px | 2048 px |
|---|---|---|
| xatlas en el mismo proceso | 5,21 s | 5,82 s |
| `desplegar_uv` (hijo, ida y vuelta de los arrays y validación) | 5,66 s | 6,26 s |
| **Costo del proceso hijo** | **0,45 s** | **0,44 s** |

- **Arranque solo:** `python -I` más los imports de numpy y xatlas tarda 0,50 s de mediana (0,48–0,53). Eso es casi todo el costo del hijo.
- **Icoesfera regular de 81 920 caras**, a 1024 px:
  - el primer intento cae con 0xC0000005 en 0,66 s;
  - el reintento, con las posiciones perturbadas solo para xatlas (σ = 1e-4 de la diagonal), despliega en 29,4 s y da UV válidas;
  - en total, 30,1 s.
- **xatlas no da un atlas de R×R:** con `texels_per_unit = 0`, el atlas mide entre 1,0 y 1,3 veces R por lado. Por ejemplo, 914×1196 con R = 1024 y 20 480 caras. `desplegar_uv` reescala las UV con un solo factor. Pedir R×R exacto con `texels_per_unit` fijo exige un segundo `generate`, que repite el cálculo de las cartas y duplica estos tiempos.

---

## 6.3 · Conversión de punta a punta (preliminar)

Tarea 6.3, issue [#29](https://github.com/JustinBr88/conversor3d/issues/29).

**Veredicto (2026-12-09): la CLI convierte la taza de punta a punta en el i7 y no supera los 5 min.** En frío tardó entre 56 y 111 s, y en caliente 49 s. Con la PC saturada llegó a 239 s, el 80 % del límite. Es preliminar: no cuenta para RNF-02, que mide la 9.1. **Pendiente:** la botella y la tercera foto, que todavía no están (3.1).

- **Equipo y versiones:**
  - i7-1165G7 (8 hilos lógicos), 15,4 GB de RAM, sin GPU NVIDIA, Windows 11 Pro 10.0.26200;
  - CPython 3.12.13, torch 2.15.0 (CPU), transformers 4.57.6, numpy 2.5.5, scikit-image 0.26.0, rembg 2.0.89, onnxruntime 1.32.0, fast-simplification 0.2.0, xatlas 0.0.11 y trimesh 5.2.2.
- **Entrada:** `taza.jpg`, de 1004×1599 px (RNF-02 mide con 1024 px de lado largo), con los valores por defecto: 20 000 triángulos, textura de 1024 px, 1,0 m y marching cubes a 256.
- **Cómo se midió:** los pesos se leyeron de `models/` con `CONVERSOR3D_MODELOS`.
  - **En frío:** un proceso nuevo, que importa las bibliotecas y carga rembg y TripoSR. No se vació la caché de disco de Windows.
  - **En caliente:** la segunda conversión del mismo proceso, con los modelos en memoria. La CLI convierte una foto por proceso y siempre paga el frío; el caliente es el caso de la web.
  - Los tiempos por etapa son los `Tiempos` del pipeline. Salen de un script que llama dos veces a `convertir` (no está versionado).

### Tiempo por etapa

| Etapa | En frío | En caliente | Qué incluye |
|---|---|---|---|
| Recorte | 10,1 s | 0,9 s | Leer la foto, rembg (en frío abre `u2net.onnx`) y preparar la imagen |
| Carga del modelo | 25,4 s | 0,0 s | `cargar_triposr` |
| Reconstrucción | 52,3 s | 40,6 s | `codificar` y `extraer_malla` a 256³; en frío, además, importar torch |
| Simplificación | 0,8 s | 0,5 s | Limpieza, decimación, normalización y normales |
| Horneado | 6,3 s | 6,8 s | UV con xatlas en su proceso hijo, color de TripoSR y validación |
| Exportación | 0,4 s | 0,4 s | Los cuatro archivos |
| **Total** | **95,3 s** | **49,2 s** | |

### Todas las corridas

| Corrida | Al empezar: RAM libre y CPU en uso | Total |
|---|---|---|
| `conversor3d taza.jpg --salida …`, en frío | 3,9 GiB y 45 % | 110,8 s (`tiempo_s`); 115,5 s de reloj con `uv run` |
| `convertir`, en frío (tabla de arriba) | 1,4 GiB y 36 % | 95,3 s |
| `convertir`, en caliente (mismo proceso) | 1,5 GiB y 56 % | 49,2 s |
| Prueba `test_cli_sin_red.py`, en frío | 0,95 GiB y 100 % | 238,9 s |
| La misma prueba, horas después, dentro de `-m integracion` | sin registrar | 55,8 s |

- **La carga de la PC manda.** Había otras sesiones de Claude Code trabajando. La 6.2 había medido 70,3 s con el mismo comando (`docs/ai-log.md`). Para la demo (10.8) conviene cerrar lo que no se use.
- **Pico de RAM** (`peak_wset` de psutil, proceso de las dos conversiones): 4,08 GiB.
- **Misma salida:** las cuatro primeras corridas de la tabla dieron los cuatro archivos idénticos byte a byte (SHA-256), con 19 991 triángulos y 0,944 × 1,000 × 0,877 m.
- **Qué pesa:** la reconstrucción es la etapa más larga. En el horneado pesa xatlas: unos 5 s de los 6 según la medición de 4.3, hecha con otra malla.

---

## 9.1 · Mediciones en CPU

Tarea 9.1, issue [#38](https://github.com/JustinBr88/conversor3d/issues/38).

**Veredicto (2026-12-09): cumple la meta de menos de 5 min en el i7-1165G7.** Con la taza, la mediana de 3 conversiones es de **66,2 s en frío** (69,2 s de reloj del proceso) y **56,0 s en caliente**, con un **pico de RAM de 4,09 GiB**.

**Una excepción, que queda documentada y escalada:** la primera conversión de una instalación nueva superó los 5 min (325,7 s). Ver [más abajo](#la-primera-conversión-de-una-instalación-nueva). **Pendiente:** repetir con la botella cuando exista (3.1).

- **Equipo:** Intel Core i7-1165G7 a 2,80 GHz (4 núcleos y 8 hilos; torch usa 4), 15,4 GiB de RAM, sin GPU NVIDIA, Windows 11 Pro 10.0.26200.
- **Versiones:** CPython 3.12.13, torch 2.15.0 (CPU), transformers 4.57.6, numpy 2.5.5, scikit-image 0.26.0, rembg 2.0.89, onnxruntime 1.32.0, numba 0.68.1, fast-simplification 0.2.0, xatlas 0.0.11, trimesh 5.2.2, Pillow 12.3.0 y psutil 7.2.2.
- **Código:** `ec7fa41` (agrega `scripts/medir.py`; el paquete `conversor3d` es el de `main` en `c482615`).
- **Entrada:** `taza.jpg` (SHA-256 `14e8518b71c1…`, sin versionar hasta la 3.1), de 1004×1599 px, medida en una copia de 643×1024 px. Valores por defecto: 20 000 triángulos, textura de 1024 px, 1,0 m y marching cubes a 256.
- **Cómo se midió:** con `scripts/medir.py` (design §2.3 y §7).
  - En frío: 3 procesos nuevos. En caliente: un solo proceso, después de una conversión de calentamiento que no cuenta.
  - Los segundos por etapa salen de un observador del pipeline, y la carga del modelo la informa el propio pipeline. La mediana es por etapa, así que la suma puede no dar el total.
  - La RAM es la memoria residente del proceso y la del hijo de xatlas, muestreada con psutil; en la primera conversión de cada proceso cuenta además el pico que registra Windows.
- **Condiciones:** había otras sesiones de Claude Code y un navegador abiertos, y no se cerró nada; otros procesos usaron del 16 % al 43 % de la CPU. Antes de empezar había 6,7 GiB de RAM libre. La caché de disco de Windows no se vació, y las de bytecode y de numba ya estaban creadas.

```bash
CONVERSOR3D_MODELOS=<carpeta de modelos> uv run python scripts/medir.py <foto> --salida medicion
```

### Mediana de 3 conversiones

| Etapa | En frío | En caliente | Pico de RAM en frío | Pico de RAM en caliente |
|---|---|---|---|---|
| Recorte | 3,2 s | 0,7 s | 0,69 GiB | 2,94 GiB |
| Carga del modelo | 11,3 s | 0,0 s | (con la reconstrucción) | no aplica |
| Reconstrucción | 48,4 s | 49,1 s | 4,08 GiB | 3,20 GiB |
| Simplificación | 0,5 s | 0,5 s | 2,63 GiB | 2,96 GiB |
| Horneado | 5,5 s | 5,5 s | 2,73 GiB | 3,05 GiB |
| Exportación | 0,4 s | 0,3 s | 2,64 GiB | 2,94 GiB |
| **Total** | **66,2 s** | **56,0 s** | **4,09 GiB** | **3,20 GiB** |
| Proceso completo (reloj) | 69,2 s | no aplica | | |
| **Cumple la meta (< 5 min)** | **sí** | **sí** | | |

El reloj del proceso suma arrancar Python e importar el paquete: es lo que espera quien usa la CLI. El pico de VRAM no aplica sin CUDA; lo mide la 9.2.

### Cada corrida

| Corrida | Total | Proceso (reloj) | Pico de RAM | RAM libre al empezar | CPU de otros procesos |
|---|---|---|---|---|---|
| frío 1 | 77,8 s | 80,5 s | 4,09 GiB | 6,67 GiB | 43 % |
| frío 2 | 59,8 s | 63,3 s | 4,08 GiB | 4,19 GiB | 21 % |
| frío 3 | 66,2 s | 69,2 s | 4,08 GiB | 4,47 GiB | 16 % |
| calentamiento (no cuenta) | 69,9 s | no aplica | 4,08 GiB | 4,45 GiB | 20 % |
| caliente 1 | 51,3 s | no aplica | 3,19 GiB | 2,05 GiB | 16 % |
| caliente 2 | 56,0 s | no aplica | 3,20 GiB | 1,82 GiB | 23 % |
| caliente 3 | 65,9 s | no aplica | 3,20 GiB | 3,95 GiB | 35 % |

En caliente, la RAM libre ya descuenta lo que ocupa el propio proceso con los modelos cargados.

### Memoria (RNF-03)

- **Pico residente:** 4,09 GiB en la primera conversión del proceso (en la reconstrucción, junto con la carga del modelo) y 3,20 GiB en las siguientes.
- **Memoria comprometida** (en RAM o paginada): 5,60 GiB. Con menos que eso libre, Windows puede paginar y la conversión tarda más.
- Cabe en los 15,4 GiB del equipo; la spec no fija un límite de RAM.
- Dos procesos tienen dos copias del modelo. La pregunta de design §12 sobre abrir la web y el servidor MCP a la vez no se midió: el MCP quedó fuera del plan (0.9).

### La primera conversión de una instalación nueva

La primera pasada del script, minutos antes, se hizo en un `.venv` recién creado:

| | En frío | En caliente |
|---|---|---|
| Mediana de 3 (total; reloj) | 102,1 s; 107,1 s | 68,4 s |
| Peor corrida (total; reloj) | **325,7 s; 339,5 s** (frío 1) | 80,1 s |
| Pico de RAM | 4,08 GiB | 3,21 GiB |

- **Su frío 1 superó los 5 min**, con 213,8 s solo en el recorte. La mediana igual cumple.
- **Causa principal:** la primera vez que se importa rembg, numba compila `pymatting` y guarda 58 archivos de caché dentro del entorno. En esa corrida se escribieron a lo largo de 3,3 min. Reproducido después, apuntando `NUMBA_CACHE_DIR` a una carpeta vacía: `import rembg` tarda **53,3 s** sin caché y **2,8 s** con ella. El resto de la diferencia no se aisló (leer por primera vez un entorno nuevo, la carga de la PC).
- **Se paga una vez por instalación:** en la segunda pasada, el recorte en frío tardó 3 s.
- **Además, esa pasada no es comparable con la de arriba:** se corrió con `PYTHONDONTWRITEBYTECODE=1`, que el entorno del agente tiene puesta, así que cada proceso nuevo recompilaba las bibliotecas. El script ahora anota esa condición.
- **Decisión del Director (2026-12-09):** se aprobó sumar `uv run python -c "import rembg"` como último paso de la instalación (README, 10.3) y correrlo en la PC de la demo antes del 14-dic (10.8). Es la opción recomendada: no toca código. En un runtime nuevo de Colab (9.2) también se va a pagar.

---

## 9.2 · Mediciones en GPU (Colab)

Tarea 9.2, issue [#39](https://github.com/JustinBr88/conversor3d/issues/39).

**Pendiente.** Resultado de `scripts/medir.py` en Colab:

- GPU, driver, CUDA, torch y fecha;
- pico de VRAM (`nvidia-smi` y `torch.cuda.max_memory_allocated`);
- tiempos por etapa en frío y en caliente;
- si cumple las metas de menos de 30 s y 6 GB o menos.
