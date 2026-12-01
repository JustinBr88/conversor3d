# Propuesta: conversor-2d-3d

## Intención

Construir `conversor3d`: convierte una imagen 2D en un modelo 3D descargable, más un estudio REA del modelo de profundidad (proyecto semestral de "Tópicos"). Hoy no hay código. Detalle, requisitos y decisiones: [exploration.md](./exploration.md).

## Alcance

### Incluido
- **Relieve 2.5D** en CPU con Depth Anything V2 Small local: profundidad, malla texturizada con corte de bordes, exportación (RF-01..RF-05, RF-08).
- **Objeto 360°** con TripoSR en GPU CUDA (RF-06); detección de GPU y deshabilitación con aviso (RF-10).
- Web Gradio con visor `Model3D` (RF-07) y CLI equivalente (RF-09).
- Pruebas pytest sin cargar el modelo, incluido test de paridad contra `DPTImageProcessor` (RNF-05).
- Docs: hallazgos REA, mediciones RNF-02/RNF-03, notebook de Colab.

### Excluido
- Profundidad métrica, video, multivista, entrenamiento, despliegue público y modo 360° local.

## Enfoque

- Paquete `conversor3d/` por responsabilidad: núcleo puro NumPy (`preprocesamiento`, `malla`) separado del modelo (`profundidad`, `objeto360`) y de la UI (`cli`, `app.py`).
- Preprocesamiento propio que replica DPT (518 px, múltiplos de 14, bicúbico, normalización ImageNet).
- Modo 360° aislado en un extra opcional de uv con índice CUDA de PyTorch.
- **Hardware confirmado**: Intel Iris Xe, i7-1165G7, 15,4 GB RAM, sin GPU NVIDIA → relieve local en CPU; 360° se desarrolla, prueba y demuestra en Google Colab con GPU; localmente se ve deshabilitado (RF-10).

## Áreas afectadas

| Área | Impacto | Descripción |
|------|---------|-------------|
| `conversor3d/*.py` | Nuevo | Núcleo y adaptadores |
| `app.py` | Nuevo | Interfaz Gradio |
| `tests/` | Nuevo | Preprocesamiento, geometría, paridad |
| `docs/` | Nuevo | REA, mediciones, notebook Colab |
| `pyproject.toml`, `uv.lock`, `README.md` | Modificado / Nuevo | Dependencias, extra 360°, README que exige hatchling |
| `models/` | Sin cambios | Solo lectura |

## Riesgos

| Riesgo | Prob. | Mitigación |
|--------|-------|------------|
| Sin GPU local | Confirmado | Colab + RF-10 |
| Build CUDA de `torchmcubes` | Media | Colab (Linux); reinstalar desde el repo oficial |
| Detalles de TripoSR **sin verificar** (deps, flags, pesos, `rembg`) | Media | Verificar en design; pesos precargados en `models/` (RNF-01) |
| RNF-02 no alcanzado en CPU | Media | Medir; ajustar resolución por defecto |
| Bordes estirados, profundidad relativa | Media | Umbral ajustable (RF-04); documentar límite |

## Plan de rollback

- Sin git: antes de apply, copiar `pyproject.toml`; recomendable `git init` con commit base.
- Todo lo demás es nuevo: revertir = borrar `conversor3d/`, `app.py`, `tests/`, `docs/`, `uv.lock` y restaurar `pyproject.toml`.
- Modo 360° aislado: si falla, se quitan `objeto360.py` y el extra sin afectar el relieve.

## Dependencias

- Stack de exploration §6; Colab con GPU para 360°.
- RNF-06 ampliado por decisión del usuario (2026-11-30): licencias permisivas Apache-2.0, MIT, BSD-3-Clause y MIT-CMU.

## Criterios de éxito

- [ ] RF-01..RF-10 cumplen sus criterios de aceptación.
- [ ] El `.glb` de relieve abre en el visor web y en Blender.
- [ ] En Colab, el modo 360° exporta `.glb`/`.obj`; localmente aparece deshabilitado con aviso.
- [ ] `uv run pytest` pasa sin cargar el modelo, con paridad DPT en verde.
- [ ] RNF-02 (i7-1165G7) y RNF-03 (Colab) medidos con hardware y fecha.
- [ ] Funciona sin internet tras instalar (RNF-01).
