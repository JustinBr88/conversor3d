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

**Pendiente.** Tiempo total y por etapa (`Tiempos`: recorte, carga del modelo, reconstrucción, simplificación, horneado y exportación) de la corrida manual con las 3 fotos de referencia en el i7. Si supera 5 min en CPU, se escala al Director.

---

## 9.1 · Mediciones en CPU

Tarea 9.1, issue [#38](https://github.com/JustinBr88/conversor3d/issues/38).

**Pendiente.** Resultado de `scripts/medir.py` en el i7-1165G7 con la foto de referencia a 1024 px de lado largo:

- hardware, fecha y versiones;
- tiempos por etapa en frío y en caliente, como mediana de 3;
- pico de RAM (psutil);
- si cumple la meta de menos de 5 min. Si no la cumple, se documenta y se escala.

---

## 9.2 · Mediciones en GPU (Colab)

Tarea 9.2, issue [#39](https://github.com/JustinBr88/conversor3d/issues/39).

**Pendiente.** Resultado de `scripts/medir.py` en Colab:

- GPU, driver, CUDA, torch y fecha;
- pico de VRAM (`nvidia-smi` y `torch.cuda.max_memory_allocated`);
- tiempos por etapa en frío y en caliente;
- si cumple las metas de menos de 30 s y 6 GB o menos.
