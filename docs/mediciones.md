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

**Pendiente.** Tiempo de `hornear` a 1024 y a 2048 px en el i7, con la fecha. Si a 2048 px supera los 10 s (umbral provisional), se activa la tarea 4.4 (respaldo con moderngl).

| Resolución | Malla (triángulos) | Tiempo de `hornear` | Fecha |
|---|---|---|---|
| 1024 px | | | |
| 2048 px | | | |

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
