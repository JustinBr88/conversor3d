# Changelog

Cambios notables de conversor3d. El formato se basa en [Keep a Changelog 1.1.0](https://keepachangelog.com/es-ES/1.1.0/), con la versión más reciente primero. Los tipos de cambio van en español: Añadido (`Added`), Cambiado (`Changed`) y Eliminado (`Removed`).

> **Borrador del 2026-12-09**, con corte en `main` (`c482615`) más el PR que quita el MCP. Se cierra el 10-dic con el hito H5 y la etiqueta `v1.0.0` (tareas 10.4 y 10.10 de [`tasks.md`](openspec/changes/conversor-2d-3d/tasks.md)). Las etiquetas `v0.1.0`, `v0.2.0` y `v1.0.0` se crean en la 10.10; hasta entonces, los enlaces de las versiones no resuelven.

**Autoría.** "Agente: rol" sale de los trailers `Agente:` de los commits de cada PR; los números entre paréntesis son las tareas de `tasks.md`. Al corte, todos los PR fusionados llevan la etiqueta `agente` y ninguno `humano`. Cuatro commits no muestran el trailer y tampoco son trabajo humano:

- `2b1e5c2` y `fd3226c` son anteriores a la convención: los commiteó un agente, según el [AI log](docs/ai-log.md).
- `5e7dc65` y `1eefdaf` dicen `Agente: Orquestador`, pero una línea en blanco lo separa de `Co-Authored-By` y git no lo lee como trailer.

## [1.0.0] - sin publicar

La aplicación. Al corte convierte una foto en un modelo 3D (`.glb`, `.obj`, `.mtl` y textura `.png`) desde la línea de comandos. La interfaz web todavía no se puede usar.

### Pendiente antes de publicar

- **Web:** `app.py` (7.4) y verificaciones en el navegador (7.5).
- **Pruebas con el modelo real:** fotos de referencia (3.1), criterio de la botella en la calibración de ejes (3.6), corrida en Colab con GPU (3.7) y conversión de punta a punta con las otras dos fotos (6.3).
- **Mediciones y QA:** CPU (9.1), GPU en Colab (9.2), compatibilidad del `.glb` y Blender (9.3), sin internet (9.4), instalación limpia y licencias finales (9.5), revisión integral (9.6) y verificación contra las specs (9.7).
- **Documentos:** README (10.3); cierre de la arquitectura (10.2), del AI log (10.5) y de las diapositivas (10.7); temas de laboratorio (10.6) y guion de la demo (10.8).
- **Publicación:** archivar el cambio SDD (10.9); crear las etiquetas `v0.1.0` (en `2b1e5c2`), `v0.2.0` (en `af212ef`) y `v1.0.0`, y publicar el release (10.10).
- **Cierre de este archivo (10.4):** poner la fecha, sumar los PR fusionados después del corte y subir a `1.0.0` la versión de `pyproject.toml`, `conversor3d.__version__` y `uv.lock`, que hoy dicen `0.2.0`.

> **Licencias:** el Director resolvió E1 y E2 de [`docs/licencias.md`](docs/licencias.md) el 2026-12-12, y el código propio salió con [licencia MIT](LICENSE).

### Añadido

#### Base y entorno

- Proyecto uv con Python 3.12, `uv.lock` y las primeras pruebas de humo (1.3). [#56](https://github.com/JustinBr88/conversor3d/pull/56) · Agente: Desarrollador
- Tipos del pipeline, jerarquía de errores con mensajes únicos y base de pruebas que bloquea la red (2.1). [#59](https://github.com/JustinBr88/conversor3d/pull/59) · Agente: Desarrollador

#### Entrada

- Carga de JPG, PNG y WebP detectados por contenido, con orientación EXIF y tope de 4096 px, y nombres de salida válidos también en Windows (2.3). [#60](https://github.com/JustinBr88/conversor3d/pull/60) · Agente: Desarrollador

#### Segmentación

- Máscara del objeto (alfa de la foto o rembg), con aviso si descarta otros objetos, e imagen preparada de 512×512 sobre gris (2.4). [#61](https://github.com/JustinBr88/conversor3d/pull/61) · Agente: Desarrollador

#### Reconstrucción con TripoSR

- Rutas de los modelos locales, comprobación de faltantes y modo sin conexión (2.2). [#62](https://github.com/JustinBr88/conversor3d/pull/62) · Agente: Desarrollador
- TripoSR vendorizado (commit `107cefd`, MIT) con tres parches: `torchmcubes` opcional, configuración DINO local y sin `imageio` ni `rembg` (3.2). [#68](https://github.com/JustinBr88/conversor3d/pull/68) · Agente: Desarrollador
- `scripts/obtener_modelos.py`, que descarga los modelos y verifica `SHA256SUMS` (3.3). [#67](https://github.com/JustinBr88/conversor3d/pull/67) · Agente: Desarrollador
- Contratos de reconstrucción, elección entre CPU y CUDA, e isosuperficie con scikit-image (3.4). [#69](https://github.com/JustinBr88/conversor3d/pull/69) · Agente: Desarrollador
- Adaptador real de TripoSR y prueba de integración de la primera malla (3.5). [#76](https://github.com/JustinBr88/conversor3d/pull/76) · Agente: Desarrollador
- Calibración de ejes con la foto de la taza; falta el criterio de la botella (3.6). [#77](https://github.com/JustinBr88/conversor3d/pull/77) · Agente: Desarrollador
- Estudio con REA: conversión de `model.ckpt` a `safetensors` e informe de la arquitectura (3.8). [#79](https://github.com/JustinBr88/conversor3d/pull/79) · Agente: Ingeniería inversa
- Notebook de Colab con prueba de humo en GPU; falta correrlo en un runtime con GPU (3.7). [#82](https://github.com/JustinBr88/conversor3d/pull/82) · Agente: Desarrollador

#### Post-proceso

- Verificación de que xatlas es determinista, y hallazgo de que se cae con una icoesfera regular de 81 920 caras (1.6). [#63](https://github.com/JustinBr88/conversor3d/pull/63) · Agente: Explorador
- Limpieza de la malla y decimación a la cantidad de triángulos pedida, ± 10 % (4.1). [#66](https://github.com/JustinBr88/conversor3d/pull/66) · Agente: Desarrollador
- Despliegue UV (xatlas en un proceso aparte, con un reintento si se cae) y horneado de la textura en NumPy (4.3). [#73](https://github.com/JustinBr88/conversor3d/pull/73) · Agente: Desarrollador y Orquestador
- Normalización (apoyado en y = 0, centrado y a la dimensión pedida), normales y validación final (4.2). [#75](https://github.com/JustinBr88/conversor3d/pull/75) · Agente: Desarrollador

#### Exportación

- Serialización a GLB (escritor propio, con la textura dentro), OBJ, MTL y PNG (5.1). [#72](https://github.com/JustinBr88/conversor3d/pull/72) · Agente: Desarrollador y Orquestador
- Publicación atómica de los cuatro archivos: ante un error que el proceso pueda capturar, se revierte (5.2). [#80](https://github.com/JustinBr88/conversor3d/pull/80) · Agente: Desarrollador

#### Pipeline

- Orquestación en cinco etapas (recorte, reconstrucción, simplificación, horneado y exportación), con tiempos por etapa y error de memoria sin reintento (6.1). El orden del post-proceso se apartó del diseño, con aprobación del Director. [#83](https://github.com/JustinBr88/conversor3d/pull/83) · Agente: Desarrollador y Orquestador
- Correcciones de la revisión de la 6.1: el aviso de pocos triángulos usa el conteo final, y el error de memoria nombra el dispositivo que se quedó sin ella. [#86](https://github.com/JustinBr88/conversor3d/pull/86) · Agente: Desarrollador y Orquestador

#### CLI

- Comando `conversor3d`, con valores por defecto y rangos en `--help`, progreso por etapas en stderr, salida apta para scripts y códigos 0, 1 y 2 (6.2). [#85](https://github.com/JustinBr88/conversor3d/pull/85) · Agente: Desarrollador
- Prueba de integración sin red y primera medición de punta a punta con la foto de la taza (6.3, abierta). Límite conocido: si la foto se toma desde arriba, el modelo sale inclinado. [#89](https://github.com/JustinBr88/conversor3d/pull/89) · Agente: QA y Orquestador

#### Web (parcial)

- Eventos y regiones HTML de la interfaz, todavía sin Gradio (7.2). [#70](https://github.com/JustinBr88/conversor3d/pull/70) · Agente: Desarrollador
- Tema de Gradio construido desde `tokens.css`, y `app.css` que solo usa sus variables (7.1). [#71](https://github.com/JustinBr88/conversor3d/pull/71) · Agente: Desarrollador
- Conversión web por eventos, con la misma salida que la CLI (7.3). [#87](https://github.com/JustinBr88/conversor3d/pull/87) · Agente: Desarrollador

#### CI

- GitHub Actions corre `uv run pytest` en cada PR y en cada push a `main` (1.4). [#57](https://github.com/JustinBr88/conversor3d/pull/57) · Agente: Desarrollador
- El check `pytest` pasa a ser obligatorio en `main`; cierre de las fases 1 y 2 (1.5). [#64](https://github.com/JustinBr88/conversor3d/pull/64) · Agente: Orquestador

#### Docs y proceso

- Plantillas de issue y de PR, y cada tarea enlazada a su issue (1.1). [#55](https://github.com/JustinBr88/conversor3d/pull/55) · Agente: Orquestador
- Inventario de licencias y de ruedas para Python 3.12 (1.2). [#58](https://github.com/JustinBr88/conversor3d/pull/58) · Agente: Explorador
- Índice que lleva las specs a los nombres del profesor, sin las dos copias duplicadas (10.1). [#74](https://github.com/JustinBr88/conversor3d/pull/74) · Agente: Documentador
- AI log: sesiones anteriores al 3-dic reconstruidas, resumen en borrador y prueba de su forma (10.5). [#78](https://github.com/JustinBr88/conversor3d/pull/78) · Agente: Documentador
- Borrador de la arquitectura final y del modelo de datos (10.2). [#81](https://github.com/JustinBr88/conversor3d/pull/81) · Agente: Documentador
- Borrador de las diapositivas: contenido, HTML y PDF (10.7). [#84](https://github.com/JustinBr88/conversor3d/pull/84) · Agente: Documentador

### Cambiado

- Plan recalendarizado para entregar el 10-dic. El servidor MCP (fase 8, RF-11), el horneado con moderngl (4.4) y el glTF Validator en pytest (5.3) quedan fuera. [#65](https://github.com/JustinBr88/conversor3d/pull/65) · Agente: Orquestador

### Eliminado

- El comando `conversor3d-mcp`, el extra `[mcp]` y la dependencia `mcp` del grupo dev: el servidor MCP no llegó a construirse. El mismo PR trae este CHANGELOG. [#88](https://github.com/JustinBr88/conversor3d/pull/88) · Agente: Documentador

## [0.2.0] - 2026-12-05

Alcance v2 y diseño, todavía sin código de la aplicación.

Reúne el commit `fd3226c` (3-dic) y el PR de la planificación v2, con la fecha de su merge. El PR de plantillas e issues, del mismo día, va en la 1.0.0 porque abre la implementación.

### Añadido

- Entregables del curso: problema y outcome, y diagrama de arquitectura. [`fd3226c`](https://github.com/JustinBr88/conversor3d/commit/fd3226c) · agente, sin trailer
- Planificación v2. [#1](https://github.com/JustinBr88/conversor3d/pull/1) · Agente: Analista, Arquitecto, Orquestador y Planificador
  - Diseño técnico con modelo de datos y API.
  - 53 tareas en 10 fases.
  - Maqueta de la interfaz "porcelana y cuarzo", con sus tokens y la guía de estilo.
  - Spec del servidor MCP opcional; con ella son 8 dominios, 41 requisitos y 58 escenarios.
  - `CLAUDE.md` con los roles y la convención de commits, y el AI Development Log.

### Cambiado

- El objetivo: de un relieve 2.5D con Depth Anything V2 Small a un modelo 3D utilizable con TripoSR, que no es para impresión 3D. [`fd3226c`](https://github.com/JustinBr88/conversor3d/commit/fd3226c) · agente, sin trailer
- Specs reescritas para ese alcance (7 dominios, 33 requisitos y 48 escenarios), con tres dominios nuevos: `exportacion`, `postproceso-utilizable` y `reconstruccion-3d`. [`fd3226c`](https://github.com/JustinBr88/conversor3d/commit/fd3226c) · agente, sin trailer

### Eliminado

- Specs `profundidad`, `malla-relieve` y `objeto-360`. [`fd3226c`](https://github.com/JustinBr88/conversor3d/commit/fd3226c) · agente, sin trailer

## [0.1.0] - 2026-11-30

Planificación v1 con SDD en `openspec/`, sin código de la aplicación. [`2b1e5c2`](https://github.com/JustinBr88/conversor3d/commit/2b1e5c2) · agente, sin trailer

### Añadido

- Alcance v1: relieve 2.5D en CPU con Depth Anything V2 Small y objeto 360° con TripoSR en Google Colab.
- Exploración, propuesta, specs (7 dominios, 30 requisitos y 51 escenarios), diseño y 38 tareas en 7 fases.
- Configuración de Depth Anything V2 Small en `models/` y borrador de `pyproject.toml`.

[1.0.0]: https://github.com/JustinBr88/conversor3d/compare/v0.2.0...v1.0.0
[0.2.0]: https://github.com/JustinBr88/conversor3d/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/JustinBr88/conversor3d/releases/tag/v0.1.0
