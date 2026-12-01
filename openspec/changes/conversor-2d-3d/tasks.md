# Tareas: conversor-2d-3d

> Entradas: [proposal.md](./proposal.md), [specs/](./specs/) (7 dominios), [design.md](./design.md), `openspec/config.yaml`. Fecha: 2026-11-30.
> Nota de tamaño: supera el presupuesto habitual de 530 palabras porque el orquestador pidió, para cada tarea, archivos, criterio de "hecho" y trazabilidad RF/RNF.

## Convenciones

- Formato: archivos y acción · **Hecho:** criterio verificable · `[spec · IDs]`. Los criterios de las fases 2–4 se automatizan en la fase 5.
- `apply.tdd: false`. El relieve (CPU, local) queda completo **y probado** antes del modo 360°. Por eso "Pruebas y medición" va antes del 360°; las pruebas del 360° y RNF-03 viven en la fase 6.
- Regla del usuario: NO ejecutar comandos de build después de los cambios (`uv build` u otros). Se verifica con `uv run pytest`. `uv lock` y `uv sync` solo se usan para preparar el entorno (1.4, 1.5, 6.2).
- `models/` es de solo lectura. Todo dato externo no confirmado se marca "sin verificar".

## Resumen

| Fase | Tipo | Estimación |
|---|---|---|
| 0. Decisiones pendientes del usuario | — | — |
| 1. Entorno | infraestructura | 0,5–1 h |
| 2. Relieve: profundidad | implementación | 1–2 h |
| 3. Relieve: malla y exportación | implementación | 2–3 h |
| 4. Interfaz Gradio + CLI | implementación | 1–2 h |
| 5. Pruebas y medición (relieve) | pruebas | 2–3 h |
| 6. Modo 360° (Google Colab; la PC no tiene GPU NVIDIA) | implementación + pruebas | 2–4 días |
| 7. Documentación y demo | documentación | 2–4 h |
| **Total** | | ≈ 4–6 días |

## Fase 0: Decisiones pendientes del usuario (sdd-apply NO las ejecuta sin el usuario)

- [x] 0.1 RNF-06: ¿se acepta ampliar el criterio a BSD-3-Clause (PyTorch, NumPy) y MIT-CMU (Pillow)? **Respuesta (2026-11-30): sí.** El criterio vigente es Apache-2.0, MIT, BSD-3-Clause o MIT-CMU; ya está reflejado en proposal, exploration, specs/calidad y design. `[calidad · RNF-06]`
- [x] 0.2 ¿`git init` + commit base (conventional commit, sin atribución de IA) antes de apply, para poder hacer rollback? **Respuesta (2026-11-30): sí.** Repositorio creado en la rama `main` con commit base; `.gitignore` excluye los pesos (`*.safetensors`, `*.ckpt`), los entornos y las salidas. `[proposal · rollback]`

## Fase 1: Infraestructura — Entorno (0,5–1 h)

- [x] 1.1 ~~Copiar `pyproject.toml` a `pyproject.toml.bak`~~. No hace falta: el commit base de 0.2 cubre el rollback (`git restore pyproject.toml`).
- [ ] 1.2 [riesgo] Crear `README.md` mínimo y `conversor3d/__init__.py` (`__version__`, sin efectos secundarios) ANTES de cualquier `uv sync`, porque hatchling falla si falta el README. **Hecho:** ambos existen. `[calidad · RNF-04]`
- [ ] 1.3 Actualizar el borrador `pyproject.toml` según design §2 y §7: cotas `transformers<5` y `gradio<6`; extra `objeto360`; índice `pytorch-cu124` + `[tool.uv.sources]`; markers `modelo`/`paridad`; `addopts = "-m 'not modelo'"`. Crear `.python-version` (`3.12`). **Hecho:** coincide con design §7. `[calidad · RNF-04]`
- [ ] 1.4 [riesgo] `uv lock` con `torch` en la base (PyPI) y en el extra (índice CUDA). Si uv lo rechaza, aplicar el plan B de design §7 (extras `cpu`/`cuda` + `[tool.uv] conflicts`; relieve con `uv sync --extra cpu`) y anotar el resultado en `design.md` §7/§13. **Hecho:** `uv.lock` generado. `[calidad · RNF-04]`
- [ ] 1.5 `uv sync --locked` (o `--extra cpu` si se aplicó el plan B). **Hecho:** `uv run python -c "import torch, transformers, gradio, trimesh"` funciona, y TripoSR y `torchmcubes` no están instalados. `[calidad · RNF-04]`

## Fase 2: Implementación — Relieve: profundidad (1–2 h)

- [ ] 2.1 `conversor3d/preprocesamiento.py` (E/S): `FORMATOS_ADMITIDOS`, `LADO_MAXIMO`, errores, `ParametrosDPT`, `ImagenEntrada` y `cargar_imagen` (formato por contenido, `exif_transpose`, `L`/`P`→RGB/RGBA, alfa sin componer, tope de 4096 con LANCZOS + aviso), según design §5.1. **Hecho:** 8000×6000 → 4096×3072 con aviso; `.bmp` → mensaje "JPG, PNG o WebP". `[entrada-imagen · RF-01, RF-02, RF-04, RF-05]`
- [ ] 2.2 Mismo archivo (parte pura): `tamano_salida_dpt` y `preprocesar_dpt` (design §5.2–5.3). **Hecho:** sale (1,3,h,w) float32 con h y w múltiplos de 14; 4096×10 → `ImagenDegeneradaError`. `[profundidad · RF-02]`
- [ ] 2.3 [riesgo] `tests/conftest.py` (imágenes sintéticas con semilla) + `tests/test_paridad_dpt.py` (marker `paridad`; `DPTImageProcessor` lento; los 6 tamaños de design §5.4; `atol=1e-3`; imprime la diferencia máxima). **Hecho:** `uv run pytest -m paridad` en verde. Si la regla `keep_aspect_ratio` difiere, se corrige 2.2 (manda transformers). `[profundidad · RF-02, RNF-05]`
- [ ] 2.4 `conversor3d/profundidad.py`: Protocol `EstimadorProfundidad`, `ModeloNoEncontradoError`, `EstimadorDepthAnything` (`local_files_only=True`, verifica `config.json`/`model.safetensors`, CPU por defecto), `redimensionar_disparidad`, `normalizar_disparidad`, `disparidad_a_png16` y `guardar_png16`. **Hecho:** si falta el modelo, el error nombra la ruta y no se intenta descargar; disparidad constante → ceros sin NaN. `[profundidad · RF-02, RF-08, RNF-01]`

## Fase 3: Implementación — Relieve: malla y exportación (2–3 h)

- [ ] 3.1 `conversor3d/malla.py` (puro): `ParametrosMalla`, `MallaRelieve`, `MallaVaciaError`, `validar_parametros` (dominios de design §1), `posiciones_grilla` y `triangular` (`[a,c,b]`, `[b,c,d]`). **Hecho:** resolución 1, umbral 1.5 e intensidad −1 dan un error que nombra el dominio válido. `[malla-relieve · RF-03, RF-05]`
- [ ] 3.2 Mismo archivo: `mascara_caras` y `construir_malla` según design §6 (vecino más cercano; lado largo = 1.0; Y-up; `Z = intensidad·d`; corte por rango de `d`; alfa < 0.5; compactación; UV en centro de píxel; colores RGBA). **Hecho:** si no quedan caras → `MallaVaciaError`. `[malla-relieve · RF-03, RF-04, RF-05]`
- [ ] 3.3 Mismo archivo: `exportar_glb` (`TextureVisuals` + `PBRMaterial`: RGBA → `MASK` 0.5, RGB → `OPAQUE`, `doubleSided`) y `exportar_ply` (binario, color por vértice). **Hecho:** el `.glb` recargado con trimesh tiene UV y una textura del tamaño de la imagen de trabajo. `[malla-relieve · RF-03, RF-08]`
- [ ] 3.4 `conversor3d/pipeline.py`: `dir_modelos` (`CONVERSOR3D_MODELOS`), `obtener_estimador` (`lru_cache`), `ResultadoRelieve` y `convertir_relieve` (`mkdtemp(dir=salida)` + `os.replace`; nombres de design §3; `tiempos` por etapa). **Hecho:** con un estimador falso genera los 3 archivos, y ante un error no queda nada en `salida`. `[malla-relieve, cli · RF-02–RF-05, RF-08, RF-09]`

## Fase 4: Implementación — Interfaz Gradio + CLI (1–2 h)

- [ ] 4.1 `conversor3d/objeto360.py` (solo detección): `EstadoGPU` y `detectar_gpu` con el orden de chequeos de design §8 (CUDA → `find_spec` de `tsr`/`rembg`/`torchmcubes` → pesos), sin importar TripoSR. **Hecho:** en la PC (Iris Xe) devuelve deshabilitado con "requiere GPU CUDA". `[objeto-360 · RF-10]`
- [ ] 4.2 `conversor3d/cli.py`: `construir_parser` (`--modo`, `--salida ./salida`, `--intensidad`, `--resolucion`, `--umbral-bordes`, `--tiempos`) y `main` (variables offline antes de importar transformers; códigos 0/1/2/3; errores y avisos en stderr, sin traza; imprime las rutas). **Hecho:** `uv run conversor3d --help` muestra modos, defectos y dominios. `[cli · RF-01, RF-05, RF-08, RF-09, RF-10, RNF-01, RNF-04]`
- [ ] 4.3 `app.py`: variables offline antes de importar gradio; radio de modo (360° con `interactive=False` + aviso que remite a `docs/colab_objeto360.ipynb`); sliders con dominios; `gr.Model3D`; vista previa a 8 bits; `gr.File` (`.glb`, `.ply`, PNG de 16 bits); `gr.Warning`/`gr.Error`; `launch(server_name="127.0.0.1", share=False)`; fuentes del sistema. **Hecho:** convierte y muestra un `.glb` que se puede rotar. `[interfaz-web · RF-05, RF-07, RF-08, RF-10, RNF-01]`
- [ ] 4.4 Prueba manual del relieve: CLI con `--salida out` (código 0, 3 archivos) y con `--modo objeto` (código 3 + referencia a Colab); en la web, 6000×4000 (aviso 4096×2731), `.bmp`, intensidad 0.5 con umbral 0.2; importar el `.glb` en Blender. **Hecho:** la foto se ve sobre el relieve, sin espejado y con +Y arriba. `[malla-relieve, interfaz-web, cli]`

## Fase 5: Pruebas y medición — relieve (2–3 h)

- [ ] 5.1 `tests/test_preprocesamiento.py`: escenarios de entrada-imagen (JPG 800×600; `.bmp`/`.gif`/`.tiff`; texto renombrado a `.png`; `L`/`P`; RGBA; 8000×6000; 4096×2000 sin aviso), tamaños DPT, normalización y `ParametrosDPT` == `preprocessor_config.json`. `[entrada-imagen, profundidad · RF-01, RF-02, RF-04, RF-05]`
- [ ] 5.2 `tests/test_profundidad.py`: normalización de 2,5–7,5; constante → ceros; PNG16 de 640×480 (1 canal, 65535/0, ida y vuelta con Pillow); interpolación; modelo ausente. `[profundidad · RF-02, RF-08, RNF-01]`
- [ ] 5.3 `tests/test_malla.py` (todos los escenarios de malla-relieve, más winding +Z, UV en (0,1), compactación y dominios) y `tests/test_exportacion.py` (GLB RGBA/RGB recargado; PLY con colores). `[malla-relieve · RF-03, RF-04, RF-05, RF-08]`
- [ ] 5.4 `tests/test_pipeline.py` (estimador falso; sin archivos parciales; paridad CLI/web con 0.4/128/0.1 y tolerancia 1e-6); `tests/test_cli.py` (ayuda; defectos; códigos ante ruta inexistente, `.bmp` y valores fuera de dominio; aviso en stderr con código 0); `tests/test_objeto360.py` (CUDA parcheado como ausente → deshabilitado sin importar TripoSR; extra faltante → aviso de instalar el extra; código 3). `[cli, objeto-360 · RF-09, RF-10]`
- [ ] 5.5 Guardia "suite sin pesos" en `tests/conftest.py` (falla si se cargan pesos fuera del marker `modelo`) + `tests/test_modelo_real.py` (`@pytest.mark.modelo`: inferencia real + SHA-256 del safetensors; opt-in con `uv run pytest -m modelo`). **Hecho:** `uv run pytest` en verde, incluida la paridad DPT. `[calidad · RNF-05]`
- [ ] 5.6 RNF-02 en el i7-1165G7 con el protocolo de design §9: 1024×768 y 1024×1024; en frío con `--tiempos`; en caliente con 1 calentamiento + 5 corridas de `convertir_relieve` y la mediana. Registrar en `docs/mediciones.md` CPU, RAM, SO, versiones, hilos, fecha y si cumple < 10 s. Si no cumple, documentarlo y consultar al usuario si baja la resolución o los topes (design §13). `[calidad · RNF-02]`
- [ ] 5.7 RNF-01: con la red deshabilitada, la CLI y `app.py` convierten en modo relieve sin errores de red y sin enlace `*.gradio.live`. Registrarlo en `docs/mediciones.md`. `[calidad, interfaz-web · RNF-01]`

## Fase 6: Implementación + pruebas — Modo 360° en Google Colab (2–4 días; la PC no tiene GPU NVIDIA)

- [ ] 6.1 [riesgo, primero] Verificar contra el repo oficial de TripoSR, en un commit fijado, todo lo "sin verificar": `requirements.txt`, flags de `run.py`, método de instalación (paquete o `sys.path`), nombre, formato y tamaño de los pesos, descargas de rembg/U²-Net y `facebook/dino-vitb16`, comportamiento de `weights_only` en `torch.load` (torch ≥ 2.6) y licencias. **Hecho:** notas de `design.md` §7, §8 y §13 actualizadas, cada dato confirmado con su fuente o todavía marcado. `[objeto-360 · RF-06, RNF-01, RNF-06]`
- [ ] 6.2 Ajustar el extra `objeto360` de `pyproject.toml` según 6.1 y regenerar `uv.lock`, sin instalar el extra en la PC. **Hecho:** el `uv sync --locked` local sigue sin TripoSR. `[calidad · RNF-04]`
- [ ] 6.3 `docs/colab_objeto360.ipynb`, celdas 1–5 de design §8: `nvidia-smi`; subir el proyecto; clonar TripoSR + `CONVERSOR3D_TRIPOSR_DIR`; `pip install -e ".[objeto360]"`; pesos en `models/{triposr,u2net}` con SHA-256. **Hecho:** en Colab, `detectar_gpu()` devuelve disponible. `[objeto-360 · RF-06, RF-10]`
- [ ] 6.4 `conversor3d/objeto360.py`: `ParametrosObjeto`; `reconstruir_objeto` (rembg desde `models/u2net`; primer plano 0.85; `TSR.from_pretrained` local y en caché; MC 256; rotación a Y-up calibrada en Colab; OOM → error claro + `empty_cache`); `exportar_objeto` (`.glb`, `.obj`). **Hecho:** en Colab, trimesh recarga ambos archivos con vértices y caras. `[objeto-360 · RF-06, RF-08, RNF-01]`
- [ ] 6.5 `conversor3d/pipeline.py`: `ResultadoObjeto` y `convertir_objeto` (temporal + `os.replace`, `tiempos`, `vram_pico_gb`). Conectar `--modo objeto` en `cli.py` y el modo 360° en `app.py` (descargas `.glb`/`.obj`). **Hecho:** la CLI y la web convierten en Colab; en la PC el modo sigue deshabilitado. `[objeto-360, cli, interfaz-web · RF-06, RF-08, RF-10]`
- [ ] 6.6 Ampliar `tests/test_objeto360.py` (sin GPU): pesos ausentes con CUDA simulado → error con la ruta esperada, sin descarga; `OutOfMemoryError` simulado → error claro y ningún archivo parcial. **Hecho:** `uv run pytest` en verde en la PC. `[objeto-360 · RF-06, RNF-01]`
- [ ] 6.7 Notebook, celdas 6–7: modo offline; CLI `--modo objeto --tiempos`; medición de VRAM; descarga de `.glb`/`.obj`. **Hecho:** "Ejecutar todo" funciona en un runtime nuevo sin editar código. `[objeto-360 · RF-06, RF-10]`
- [ ] 6.8 RNF-03 en Colab: registrar en `docs/mediciones.md` el pico de `nvidia-smi` y `max_memory_reserved()`, con GPU, driver, CUDA, torch, fecha y si cumple ≤ 6 GB. `[objeto-360 · RNF-03]`

## Fase 7: Documentación y demo (2–4 h)

- [ ] 7.1 `docs/rea_hallazgos.md`: hallazgos REA de exploration §7 (DINOv2 ViT-S/14, neck DPT, head, parámetros, coherencia con `config.json`); relación entre 518 px / 14 → 37×37 parches y el preprocesamiento; límites de REA (no lee `.ckpt` pickle; pesos de TripoSR según 6.1). **Hecho:** cada dato cita su fuente. `[proposal · estudio REA]`
- [ ] 7.2 `docs/licencias.md`: dependencias directas, extra `objeto360` y modelos (Depth Anything V2 Small, TripoSR, U²-Net), cada uno con su licencia, según el criterio de 0.1. **Hecho:** ningún componente copyleft ni de uso no comercial. `[calidad · RNF-06]`
- [ ] 7.3 Completar `README.md`: instalación (`uv sync --locked` o plan B), CLI y web, defectos y dominios, salidas, límites (profundidad relativa, PLY sin textura), modo offline, Colab, `uv run pytest` y `-m modelo`. `[calidad · RNF-01, RNF-04]`
- [ ] 7.4 Sección "Demo" en `README.md`: relieve local (CLI, web, Blender) y 360° en Colab, con imágenes de ejemplo y los resultados de `docs/mediciones.md`. **Hecho:** demo ensayada de punta a punta.
