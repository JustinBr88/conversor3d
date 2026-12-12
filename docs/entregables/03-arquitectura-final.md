# Arquitectura final

> [Tarea 10.2](https://github.com/JustinBr88/conversor3d/issues/46), cerrada el 2026-12-12. Refleja `main` en `8dce5ae`.

![Arquitectura final: las dos puertas de entrada, pipeline.py, las seis etapas del paquete conversor3d, los pesos, TripoSR incluido y las herramientas de desarrollo](03-arquitectura-final.png)

También en [SVG](03-arquitectura-final.svg) y [draw.io](03-arquitectura-final.drawio). El lienzo es de 1920×1080, para usarlo en una diapositiva. El diagrama original es [02-arquitectura](02-arquitectura.png).

**Cómo leerlo:** en violeta, los modelos de IA preentrenados; en azul, el código propio; en verde, el resultado. La flecha punteada es la consulta de color que el horneado le hace a TripoSR.

## Idea de fondo

Es la arquitectura hexagonal liviana de [design §1](../../openspec/changes/conversor-2d-3d/design.md#1-enfoque-y-arquitectura): etapas independientes, los modelos de IA detrás de contratos (`Reconstructor`, `QuitadorFondo`, `ExtractorIsosuperficie`), una sola orquestación (`pipeline.py`) y puertas de entrada que solo traducen. La línea de comandos llama a `convertir`; la web llama a `preparar`, muestra el recorte y después llama a `completar`. Como es el mismo código, las dos puertas no pueden divergir (RF-09), y la suite corre sin pesos (RNF-05).

El diseño preveía una tercera puerta, el servidor MCP. Quedó fuera del plan ([decisión 0.9 (a)](../../openspec/changes/conversor-2d-3d/tasks.md#fase-0-decisiones-del-director-sdd-apply-no-las-ejecuta-sin-él)) y por eso no está en el diagrama.

El pipeline se aparta de design §5 en un punto: después de decimar vuelve a limpiar la malla antes de medirla, para que una pieza chica que se borre después no achique el modelo. El motivo está al principio de [`pipeline.py`](../../conversor3d/pipeline.py).

## Módulos en `main`

| Módulo | Qué hace | Importa del paquete | Librerías principales |
|---|---|---|---|
| `app.py` (en la raíz) | La web: componentes y eventos de Gradio | `web`, `tema`, `cli` (la carpeta de salida), `pipeline`, `modelos`, `errores`, `tipos` | gradio |
| `web.py` | La conversión como eventos (`convertir_web`) y las regiones HTML, sin Gradio | `pipeline`, `modelos`, `errores`, `tipos` | Pillow, NumPy |
| `tema.py` | Tema de Gradio a partir de `tokens.css` | ninguno | gradio, solo al construir el tema |
| `cli.py` | El comando `conversor3d` | `pipeline`, `modelos`, `errores`, `tipos` | |
| `pipeline.py` | La única orquestación: `validar_parametros`, `preparar`, `completar` y `convertir` | las etapas, `modelos`, `errores`, `tipos` | NumPy |
| `entrada.py` | Valida y carga la foto | `errores`, `exportacion` (`nombre_seguro`), `tipos` | Pillow, NumPy |
| `segmentacion.py` | Máscara del objeto e imagen preparada de 512×512 | `errores`, `tipos` | SciPy, scikit-image; rembg y onnxruntime solo al usarlos |
| `reconstruccion.py` | Contrato `Reconstructor` y su implementación con TripoSR | `isosuperficie`, `modelos`, `errores`, `tipos` | torch, omegaconf y `tsr`, solo al usarlos |
| `isosuperficie.py` | Marching cubes y paso de índices a coordenadas | ninguno | scikit-image |
| `postproceso.py` | Limpiar, decimar, normalizar, normales y validación final | `errores`, `tipos` | SciPy, fast-simplification |
| `textura.py` | Despliegue de UV y horneado | `_proceso_xatlas` (una constante), `errores`, `tipos` | NumPy |
| `_proceso_xatlas.py` | Proceso hijo que ejecuta xatlas | ninguno | xatlas |
| `exportacion.py` | GLB, OBJ, MTL y PNG, y su publicación atómica (`exportar`) | `__version__`, `errores`, `tipos` | Pillow, NumPy |
| `tipos.py` | Datos, rangos y constantes | ninguno | NumPy |
| `errores.py` | Jerarquía de errores y textos únicos | `tipos` | |
| `modelos.py` | Archivos de modelo obligatorios y modo sin red | `tipos` | |

Fuera del paquete: `app.css` (estilos de la web), `vendor/triposr/tsr` (TripoSR con los [parches P1 a P3](../../vendor/triposr/ORIGEN.md)), `models/` (pesos; de ahí solo se versionan los `SHA256SUMS`), [`docs/colab.ipynb`](../colab.ipynb) (prueba de humo en GPU) y `scripts/` (`obtener_modelos.py`, `medir.py`, `calibrar_ejes.py`, `determinismo_xatlas.py` y `ckpt_a_safetensors.py`).

## Original → final

El [diagrama original](02-arquitectura.png) se generó el 2 de diciembre y se commiteó el 3 (`fd3226c`), antes del diseño técnico. Las letras A y B remiten a [design §6](../../openspec/changes/conversor-2d-3d/design.md#6-decisiones-de-arquitectura) y [§9](../../openspec/changes/conversor-2d-3d/design.md#9-decisiones-de-comportamiento-añadidas-a-las-specs).

| Original | Final | Por qué | Referencia |
|---|---|---|---|
| Reconstrucción con `torchmcubes` | Rejilla de densidad en `reconstruccion.py` y marching cubes de scikit-image (`isosuperficie.py`) | `torchmcubes` se compila desde git y exige las Build Tools de C++ | A3, parche P1 |
| Horneado de la textura con `moderngl` | Rasterizado en el espacio UV con NumPy (`textura.py`); el color de cada texel cubierto se le consulta a TripoSR, no sale de colores por vértice | `moderngl` necesita un contexto OpenGL y no corre en las pruebas sin GPU | A4; la tarea 4.4 quedó fuera (0.9 (b)) |
| `xatlas` llamado desde el programa | `xatlas` en un proceso hijo, con un reintento sobre la malla perturbada | Con una icoesfera regular de 81 920 caras, xatlas termina el proceso, y `try/except` no lo atrapa | [Tarea 1.6](../compatibilidad.md#16--determinismo-de-xatlas-c2) y 4.3 |
| Post-proceso con `trimesh` | NumPy y SciPy, con `fast-simplification` para decimar | Control directo de cada paso | A5, A15 |
| Exportación con `trimesh` | Escritor propio de GLB, OBJ y MTL; el PNG con Pillow. `trimesh` sigue instalado porque `tsr` lo importa, y las pruebas leen con él lo exportado | El exportador de `trimesh` controla a medias los atributos y el material, y cambia entre versiones | A7 |
| «≤ 20.000 triángulos» | 20 000 ± 10 % (hasta 22 000), configurable entre 1 000 y 100 000 | La spec pide un objetivo con tolerancia, no un máximo | RF-04; `tipos.py:60` y `tipos.py:106` |
| TripoSR como dependencia externa | Copia de `tsr` en `vendor/triposr/`, detrás del contrato `Reconstructor` | Instalar y ejecutar sin descargas extra, y probar sin pesos | A1, A2, parches P1 a P3 |
| Pesos: `model.ckpt`, `config.yaml` y U²-Net | Además, `dino-vitb16/config.json` y un `SHA256SUMS` por carpeta. `model.ckpt` se carga con `torch.load(weights_only=True)` | `tsr` pedía la configuración de DINO a Hugging Face; ahora es local | B12, parche P2; `modelos.py:45`, `reconstruccion.py:315` |
| Interfaz web como un solo bloque | `app.py` (Gradio), `web.py` (sin Gradio), `tema.py` y `app.css` | La lógica de la web se prueba sin navegador, y el tema sale de `tokens.css` | A20, A21 |
| Sin módulos compartidos | `tipos.py`, `errores.py` y `modelos.py` | Un solo lugar para los rangos, los textos y las rutas de los pesos | [design §2](../../openspec/changes/conversor-2d-3d/design.md#2-modelo-de-datos) |
| `pytest` del post-proceso y la exportación | Pruebas de todo el paquete con dobles y mallas sintéticas; las de pesos reales van aparte (`integracion`); GitHub Actions exige la suite en cada PR | La suite no depende de 1,7 GB de pesos | RNF-05; `pyproject.toml` |
| REA, como herramienta prevista | [Informe hecho](../rea_triposr.md). REA no lee `model.ckpt`, así que se convirtió a safetensors **solo para ese estudio**; la aplicación sigue cargando `model.ckpt` | REA solo lee GGUF y safetensors | [Tarea 3.8](https://github.com/JustinBr88/conversor3d/issues/19) |
| Google Colab: notebook para la demo | El notebook hace una prueba de humo en GPU. La conversión completa y las mediciones en GPU están pendientes | | Tareas 3.7 y [9.2](https://github.com/JustinBr88/conversor3d/issues/39) |
| glTF Validator y Blender comprueban el `.glb` | Pendiente, con la versión web del validador; por eso no están en el diagrama final. La prueba automática en `pytest` quedó fuera | Evita descargar el binario del validador | [Tarea 9.3](https://github.com/JustinBr88/conversor3d/issues/40); 5.3 fuera (0.9 (b)) |

**Sin cambios:** los formatos de entrada y el máximo de 4096 px; rembg y el recorte a 512×512 sobre gris 128, con el objeto al 85 %; los cuatro archivos de salida y su escritura atómica; la descarga única de los pesos (`scripts/obtener_modelos.py`) y el uso posterior sin internet; CPU local y GPU en Colab; la web y la línea de comandos sobre el mismo `pipeline.py`.

**Dos cambios que no son diferencias contra el diagrama original:**

- El cambio de alcance, de un relieve 2.5D a un modelo 3D con TripoSR, es del 1 de diciembre. El diagrama original es posterior y ya dibuja TripoSR.
- El servidor MCP nunca estuvo en el diagrama original: se decidió el 3 de diciembre como opcional y salió del plan el 6 (0.9 (a)).
