# Arquitectura final

> **Borrador del 2026-12-08** ([tarea 10.2](https://github.com/JustinBr88/conversor3d/issues/46)). Refleja `main` en `96ff924`. La versión final se cierra después de la tarea 7.4 (`app.py`).

![Arquitectura final: puertas de entrada, pipeline, las seis etapas del paquete conversor3d, los pesos y las herramientas de desarrollo](03-arquitectura-final.png)

También en [SVG](03-arquitectura-final.svg) y [draw.io](03-arquitectura-final.drawio). El diagrama original es [02-arquitectura](02-arquitectura.png).

**Cómo leerlo:** lo de trazo continuo ya está en `main`; lo punteado, en naranja, todavía no.

## Idea de fondo

Es la arquitectura hexagonal liviana de [design §1](../../openspec/changes/conversor-2d-3d/design.md#1-enfoque-y-arquitectura): etapas independientes, los modelos de IA detrás de contratos (`Reconstructor`, `QuitadorFondo`, `ExtractorIsosuperficie`), una sola orquestación (`pipeline.py`) y puertas de entrada que solo traducen. Por eso la suite corre sin pesos (RNF-05).

Las seis etapas ya están construidas y probadas por separado. **Todavía no hay una conversión de punta a punta:** falta `pipeline.py`, que las encadena.

El diseño preveía una tercera puerta, el servidor MCP. Quedó fuera del plan ([decisión 0.9 (a)](../../openspec/changes/conversor-2d-3d/tasks.md#fase-0-decisiones-del-director-sdd-apply-no-las-ejecuta-sin-él)) y por eso no está en el diagrama.

## Módulos en `main`

| Módulo | Qué hace | Importa del paquete | Librerías principales |
|---|---|---|---|
| `entrada.py` | Valida y carga la foto | `errores`, `exportacion` (`nombre_seguro`), `tipos` | Pillow, NumPy |
| `segmentacion.py` | Máscara del objeto e imagen preparada de 512 px | `errores`, `tipos` | SciPy, scikit-image; rembg y onnxruntime solo al usarlos |
| `reconstruccion.py` | Contrato `Reconstructor` y su implementación con TripoSR | `errores`, `isosuperficie`, `modelos`, `tipos` | torch, omegaconf y `tsr`, solo al usarlos |
| `isosuperficie.py` | Marching cubes y paso de índices a coordenadas | ninguno | scikit-image |
| `postproceso.py` | Limpiar, decimar, normalizar, normales y validación final | `errores`, `tipos` | SciPy, fast-simplification |
| `textura.py` | Despliegue de UV y horneado | `_proceso_xatlas` (una constante), `errores`, `tipos` | NumPy |
| `_proceso_xatlas.py` | Proceso hijo que ejecuta xatlas | ninguno | xatlas |
| `exportacion.py` | GLB, OBJ, MTL y PNG, y su publicación atómica (`exportar`) | `__version__`, `errores`, `tipos` | Pillow, NumPy |
| `web.py` | Eventos y regiones HTML de la web, sin Gradio | `tipos` | Pillow |
| `tema.py` | Tema de Gradio a partir de `tokens.css` | ninguno | gradio, solo al construir el tema |
| `tipos.py` | Datos, rangos y constantes | ninguno | NumPy |
| `errores.py` | Jerarquía de errores y textos únicos | `tipos` | |
| `modelos.py` | Archivos de modelo obligatorios y modo sin red | `tipos` | |

Fuera del paquete: `app.css` (estilos de la web), `vendor/triposr/tsr` (TripoSR con los [parches P1 a P3](../../vendor/triposr/ORIGEN.md)), `models/` (pesos; de ahí solo se versionan los `SHA256SUMS`) y `scripts/` (`obtener_modelos.py`, `calibrar_ejes.py`, `ckpt_a_safetensors.py` y `determinismo_xatlas.py`).

## Lo que está en curso

| Pieza | Tarea | Qué aporta |
|---|---|---|
| `pipeline.py` | [6.1](https://github.com/JustinBr88/conversor3d/issues/27) | La orquestación: `validar_parametros`, `preparar`, `completar` y `convertir` |
| `cli.py` | [6.2](https://github.com/JustinBr88/conversor3d/issues/28) | El comando `conversor3d` |
| `convertir_web`, en `web.py` | [7.3](https://github.com/JustinBr88/conversor3d/issues/32) | La conversión desde la web y la paridad con la CLI |
| `app.py` | [7.4](https://github.com/JustinBr88/conversor3d/issues/33) | La interfaz Gradio con el visor 3D |
| `docs/colab.ipynb` | [3.7](https://github.com/JustinBr88/conversor3d/issues/18) | La demo con GPU |
| Mediciones y compatibilidad del `.glb` | [9.1](https://github.com/JustinBr88/conversor3d/issues/38) a [9.3](https://github.com/JustinBr88/conversor3d/issues/40) | Tiempos, memoria, glTF Validator y Blender |

## Original → final

El [diagrama original](02-arquitectura.png) es del 2 de diciembre, anterior al diseño técnico. Las letras A y B remiten a [design §6](../../openspec/changes/conversor-2d-3d/design.md#6-decisiones-de-arquitectura) y [§9](../../openspec/changes/conversor-2d-3d/design.md#9-decisiones-de-comportamiento-añadidas-a-las-specs).

| Original | Final | Por qué | Referencia |
|---|---|---|---|
| Reconstrucción con `torchmcubes` | Rejilla de densidad en `reconstruccion.py` y marching cubes de scikit-image (`isosuperficie.py`) | `torchmcubes` se compila desde git y exige las Build Tools de C++ | A3, parche P1 |
| Horneado de la textura con `moderngl` | Rasterizado en el espacio UV con NumPy (`textura.py`) | `moderngl` necesita un contexto OpenGL y no corre en las pruebas sin GPU | A4; la tarea 4.4 quedó fuera (0.9 (b)) |
| `xatlas` llamado desde el programa | `xatlas` en un proceso hijo, con un reintento sobre la malla perturbada | Con una icoesfera regular de 81 920 caras, xatlas termina el proceso, y `try/except` no lo atrapa | [Tarea 1.6](../compatibilidad.md#16--determinismo-de-xatlas-c2) y 4.3 |
| Post-proceso con `trimesh` | NumPy y SciPy, con `fast-simplification` para decimar | Control directo de cada paso | A5, A15 |
| Exportación con `trimesh` | Escritor propio de GLB, OBJ y MTL; el PNG con Pillow. `trimesh` sigue instalado porque `tsr` lo importa, y las pruebas leen con él lo exportado | El exportador de `trimesh` controla a medias los atributos y el material, y cambia entre versiones | A7 |
| «≤ 20.000 triángulos» | 20 000 ± 10 % (hasta 22 000), configurable entre 1 000 y 100 000 | La spec pide un objetivo con tolerancia, no un máximo | RF-04; `tipos.py:60` y `tipos.py:106` |
| TripoSR como dependencia externa | Copia de `tsr` en `vendor/triposr/`, detrás del contrato `Reconstructor` | Instalar y ejecutar sin descargas extra, y probar sin pesos | A1, A2, parches P1 a P3 |
| Pesos: `model.ckpt`, `config.yaml` y U²-Net | Además, `dino-vitb16/config.json` y un `SHA256SUMS` por carpeta | `tsr` pedía la configuración de DINO a Hugging Face; ahora es local | B12, parche P2; `modelos.py:45` |
| Interfaz web como un solo bloque | `app.py` (Gradio, en curso), `web.py` (sin Gradio), `tema.py` y `app.css` | La lógica de la web se prueba sin navegador, y el tema sale de `tokens.css` | A20, A21 |
| Sin módulos compartidos | `tipos.py`, `errores.py` y `modelos.py` | Un solo lugar para los rangos, los textos y las rutas de los pesos | [design §2](../../openspec/changes/conversor-2d-3d/design.md#2-modelo-de-datos) |
| `pytest` del post-proceso y la exportación | Pruebas de todo el paquete con dobles y mallas sintéticas; las de pesos reales van aparte (`integracion`); GitHub Actions exige la suite en cada PR | La suite no depende de 1,7 GB de pesos | RNF-05; `pyproject.toml` |
| REA, como herramienta prevista | [Informe hecho](../rea_triposr.md). REA no lee `model.ckpt`, así que se convirtió a safetensors; la aplicación sigue cargando `model.ckpt` | REA solo lee GGUF y safetensors | [Tarea 3.8](https://github.com/JustinBr88/conversor3d/issues/19) |
| glTF Validator y Blender comprueban el `.glb` | Pendiente, con la versión web del validador. La prueba automática en `pytest` quedó fuera | Evita descargar el binario del validador | Tarea 9.3; 5.3 fuera (0.9 (b)) |

**Sin cambios:** los formatos de entrada y el máximo de 4096 px; rembg y el objeto al 85 %; los cuatro archivos de salida y su escritura atómica (ya construida, tarea 5.2); CPU local y GPU en Colab (el notebook, en curso); la web y la línea de comandos sobre el mismo `pipeline.py` (en curso).

**Dos cambios que no son diferencias contra el diagrama original:**

- El cambio de alcance, de un relieve 2.5D a un modelo 3D con TripoSR, es del 1 de diciembre. El diagrama original es posterior y ya dibuja TripoSR.
- El servidor MCP nunca estuvo en el diagrama original: entró al diseño el 3 de diciembre y salió del plan el 6 (0.9 (a)).
