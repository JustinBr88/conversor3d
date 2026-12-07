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

**Pendiente.** Tiempo de la primera reconstrucción real con la foto de la taza en el i7 (CPU): carga del modelo, `codificar` y `extraer_malla`, con la fecha y las versiones.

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
