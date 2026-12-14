# AI Development Log

Registro de cada sesión de agente que dejó un commit o un artefacto (regla del `CLAUDE.md` del repo).

- **Rol**: uno de la tabla de roles del `CLAUDE.md`.
- **Herramienta y modelo**: con qué se hizo.
- **Corrección humana**: qué decidió o corrigió el Director (Justin Barrios).

Las cinco primeras entradas (del 2026-11-30 a la tarde del 2026-12-03) se reconstruyeron el 2026-12-07, desde el historial de git y las transcripciones locales de Claude Code, que no se publican. Lo que no se pudo confirmar dice "sin verificar".

Al final hay un [resumen](#resumen) por rol, commits, PR, correcciones y lecciones.

---

## 2026-11-30 · Ingeniería inversa (REA sobre Depth Anything V2 Small)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con REA (MCP, `inspect_model_artifact`). La conversación empezó el 2026-11-25 y siguió el 30.
- **Pedido**: usar [REA](https://github.com/morluto/rea) para ver cómo funciona un conversor de imagen 2D a 3D y replicarlo, instalándolo si faltaba. Después, la vía más fácil y rápida, con su estimado.
- **Producido**:
  - propuesta: analizar un archivo de modelo y construir un conversor propio (estimado del agente: 5 a 8 h), con el aviso de que salía un relieve 2.5D y no un objeto completo;
  - descarga de Depth Anything V2 Small a `models/depth-anything-v2-small/`;
  - análisis del `model.safetensors` sin ejecutarlo: backbone DINOv2 ViT-S/14, neck DPT y head (`exploration.md` §7 en `2b1e5c2`);
  - borrador de `pyproject.toml`.
- **Hallazgos**: REA ya estaba disponible como plugin. Lee declaraciones de safetensors y GGUF, pero no un `.ckpt` en formato pickle.
- **Corrección humana**: el Director pidió la opción más fácil y rápida, y aprobó la descarga del modelo.

## 2026-11-30 · Orquestador, Explorador, Analista, Arquitecto y Planificador (SDD v1: relieve 2.5D)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. Subagentes en segundo plano (Claude Opus 5.5) con las skills `sdd-*`, y uno de lectura web (Claude Haiku 5.5) para los datos de TripoSR.
- **Pedido**: el proyecto quedó aprobado; hacer la especificación, el plan, el stack y el funcionamiento del sistema.
- **Producido**:
  - alcance v1: relieve 2.5D en CPU con Depth Anything V2 Small y modo de objeto 360° con TripoSR en Google Colab;
  - `openspec/`: configuración, exploración, propuesta, 7 dominios de specs (30 requisitos y 51 escenarios), `design.md` (10 decisiones), `tasks.md` (38 tareas en 7 fases) y `state.yaml`;
  - un documento de especificación para entregar, fuera del repo;
  - `git init` y el commit base `2b1e5c2`.
- **Incidente**: el primer subagente (init y propuesta) se colgó. Dejó la configuración y la exploración; la propuesta se relanzó con un encargo más acotado.
- **Nota sobre la autoría**: `2b1e5c2` lo commiteó el agente sin trailer `Agente:`, porque la convención nació el 3-dic.
- **Corrección humana**:
  - pidió las dos cosas: documento para entregar y artefactos en el repo;
  - eligió "2.5D + objeto 360°" y no la opción recomendada (solo relieve);
  - pidió reintentar tras el fallo del subagente;
  - amplió RNF-06 a licencias permisivas (suma BSD-3-Clause y MIT-CMU);
  - aprobó el `git init` y el commit.

## 2026-12-01 · Orquestador, Explorador y Analista (cambio de alcance a v2)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con subagentes (Claude Opus 5.5) para `sdd-propose`, `sdd-spec` y `sdd-design`.
- **Pedido**: cambio drástico de objetivo. Ya no un relieve 2.5D, sino convertir el objeto de la imagen en un modelo 3D utilizable; "no imprimibles sino utilizables".
- **Producido**:
  - verificación de TripoSR, SF3D, TRELLIS y Hunyuan3D-2 en sus fuentes oficiales;
  - `exploration.md` v2 (D1 a D7), propuesta nueva y 7 dominios de specs (33 requisitos y 48 escenarios), sin `profundidad`, `malla-relieve` ni `objeto-360`;
  - `config.yaml`: en `models/` se pueden sumar carpetas de pesos sin tocar las que existen;
  - el documento de entrega reescrito, fuera del repo.
  - Todo entró recién el 3-dic, en `fd3226c`.
- **Decisión**: TripoSR (MIT). La licencia de SF3D no cumple RNF-06, TRELLIS pide 16 GB de VRAM, y Hunyuan3D-2, 16 GB para generar la textura.
- **Incidente**: el subagente de diseño no llegó a escribir `design.md`, que siguió en la v1, igual que `tasks.md`.
- **Corrección humana**:
  - **el cambio de alcance**, de relieve 2.5D a modelo 3D utilizable, antes de que existiera código;
  - la aclaración de que no es para impresión 3D;
  - rechazó las preguntas sobre el motor, los objetos por foto y dónde corre. El agente siguió con valores marcados "[por defecto]". En la pregunta rechazada había recomendado SF3D; sin respuesta, eligió TripoSR por la licencia.

## 2026-12-02 · Documentador (entregables de la etapa: outcome y arquitectura)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. Un script de un solo uso generó el `.drawio` y el SVG; el PNG se renderizó con Edge.
- **Pedido**: los dos entregables que pidió el profesor para ese día: problema y outcome en Markdown, y un diagrama de arquitectura de alto nivel.
- **Producido**: `docs/entregables/01-problema-outcome.md` y `02-arquitectura.{drawio,svg,png}`, commiteados el 3-dic en `fd3226c`.
- **Hallazgos**: el usuario objetivo lo definió el agente, porque la spec no lo nombraba, y quedó a revisar. Si se revisó y cuándo se enviaron: sin verificar.
- **Corrección humana**: el agente había empezado a trabajar con documentos de otro proyecto; el Director lo frenó y aclaró que el pedido era para el conversor 3D.

## 2026-12-03 · Orquestador (commit del replanteo v2 y relanzamiento del diseño)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con un subagente `sdd-design`.
- **Pedido**: commitear el árbol de trabajo, seguir con el diseño, y explicar el plan, los casos de uso y el flujo del sistema.
- **Producido**:
  - commit `fd3226c`, con el replanteo del 1-dic y los entregables del 2-dic;
  - `state.yaml` corregido: marcaba todo como terminado;
  - un borrador v2 de `design.md`, que se cerró el 5-dic.
- **Hallazgos**:
  - `problematica.md` y `diagrama.png` eran copias idénticas (SHA-256) de los archivos numerados; quién las creó: sin verificar. Se borraron el 7-dic (tarea 10.1).
  - El subagente de diseño se cortó al reiniciarse la sesión.
  - `fd3226c` también lo commiteó el agente sin trailer.
- **Corrección humana**: ninguna. El Director pidió el commit y aprobó seguir.

## 2026-12-03 · Orquestador y Analista

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5.
- **Pedido**:
  - definir cómo distinguir commits humanos y de agente;
  - sumar un servidor MCP opcional para usar el conversor desde otras IA.
- **Producido**:
  - `CLAUDE.md` del repo con roles, convención de commits (trailers `Agente:` y `Co-Authored-By`), ramas, PR y este log;
  - spec `servidor-mcp` (8 requisitos), D8 y RF-11 en `exploration.md` y `proposal.md`;
  - `state.yaml` al día.
- **Corrección humana**: el Director eligió la opción "Trailer de agente" y pidió que el MCP fuera opcional.

## 2026-12-04 · Orquestador

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con `gh`.
- **Pedido**: publicar el repositorio y proteger `main`.
- **Producido**:
  - repo público https://github.com/JustinBr88/conversor3d con `main` en `fd3226c`;
  - etiquetas `agente` y `humano`;
  - protección de `main`: solo por PR, también para admins, sin force push ni borrado, conversaciones resueltas.
- **Corrección humana**: el Director aprobó cada paso: repo público, crearlo y proteger `main`.

## 2026-12-04 · Arquitecto (diseño de interfaz) y Revisor

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5.
  - Skills: `unique-web-design`, Hallmark (rediseño completo y `sloplint`), y `design:design-critique` + `design:accessibility-review` del plugin `design`.
  - Revisión final en dos subagentes de contexto fresco.
- **Pedido**:
  - un estilo "moderno pero elegante, como una pared de porcelana o cuarzo", con un toque único;
  - después, pasarlo por Hallmark e Impecable para que no parezca genérico.
- **Producido**:
  - maqueta navegable `docs/diseno/interfaz/index.html` con sus cinco estados;
  - tokens `docs/diseno/interfaz/tokens.css` y `base.css`;
  - guía `docs/diseno/estilo-porcelana-cuarzo.md` con el paso a Gradio;
  - `.claude/launch.json`, para servir la maqueta en local.
  - El linter de Hallmark pasó de 99 FAIL y 41 REFLEX a 0.
- **Revisiones** (Revisor, subagentes de contexto fresco):
  - **Revisión final de Hallmark: 8 hallazgos, 7 resueltos.**
    - Se resolvieron estos:
      - etapa en grande mientras convierte;
      - error en el lugar del título;
      - azulejos inactivos en bizcocho;
      - vetas direccionales con zonas calmas;
      - junta de 6 px;
      - sin barrido en el hover;
      - escala a la izquierda en el teléfono.
    - El agente no aceptó volver a "≈ 3 min en CPU", porque es una cifra sin medir (RNF-02).
  - **Crítica de diseño y accesibilidad: 12 hallazgos, 10 resueltos y 2 en parte.**
    - Se resolvieron estos:
      - foco que no se pierde al convertir;
      - giro de menos de 5 s;
      - botones del visor;
      - estado de cada etapa en texto;
      - contraste de 3:1 en controles;
      - validación de la dimensión;
      - `.glb` esmaltado en `listo`.
    - Quedaron en parte la rueda en `listo` y que solo el cuenco reciba la foto soltada: así se comportan `gr.Model3D` y `gr.Image`.
  - Verificado en el navegador a 1440 × 900 (la pared mide 900 px), 820 px y 375 px, en los cinco estados, sin scroll horizontal ni errores de consola.
- **Corrección humana**:
  - El Director pidió usar Hallmark e Impecable después de ver la primera versión.
  - Impecable no está instalado ni en el catálogo de plugins. En su lugar se usó el pase de crítica y accesibilidad del plugin `design`, sin descargar código de terceros.

## 2026-12-05 · Orquestador, Arquitecto y Planificador

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. El Orquestador coordinó a dos subagentes en secuencia, porque las tareas dependen del diseño:
  - Arquitecto con `sdd-design`;
  - Planificador con `sdd-tasks`.
  
  Las APIs se verificaron con Context7, sobre la documentación oficial del SDK `mcp` y de Gradio.
- **Pedido**: el Director preguntó si ya se podía empezar a desarrollar. Antes había que cerrar el diseño y reescribir las tareas para la v2, y pidió hacerlo.
- **Producido**:
  - **`design.md` v2 cerrado:**
    - modelo de datos (§2) y API (§3) como secciones propias;
    - diseño del servidor MCP (§6.11);
    - web alineada con la maqueta y `tokens.css`, con las verificaciones V1–V10;
    - diagrama de arquitectura final en Mermaid (§1.1).
  - **`tasks.md` reescrito:**
    - 53 tareas en 10 fases, cada una pensada para un issue y un PR;
    - 8 decisiones del Director en la Fase 0;
    - calendario con hitos hasta la entrega del 16 de diciembre;
    - cruce de cada entregable del profesor con sus tareas.
  - `openspec/config.yaml` (`context`) y `state.yaml` alineados con la v2: `design` y `tasks` cerrados, `next: [apply]`.
- **Hallazgos**:
  - En `mcp` 2.x, `FastMCP` pasó a llamarse `MCPServer` (`mcp.server.mcpserver`) y el import viejo falla. El Orquestador lo verificó en la guía oficial de migración.
  - `state.yaml` no parseaba como YAML por notas con `: ` sin comillas; se corrigió.
  - En `docs/entregables/` hay dos archivos duplicados, idénticos byte a byte. No se borró nada: lo resuelve la tarea 10.1 con el Director.
- **Corrección humana**:
  - El Director aprobó los tres commits, uno por rol, y la apertura del PR [#1](https://github.com/JustinBr88/conversor3d/pull/1).
  - En la Fase 0 aceptó las opciones recomendadas para 0.1 C1, 0.2 C3, 0.3 A13, 0.4 rutas MCP, 0.5 C2 y 0.8 compuerta del MCP.
  - Siguen abiertas 0.6 (lista de los 16 temas) y 0.7 (merge, issues y descargas).

## 2026-12-05 · Orquestador (merge, issues y plantillas)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con `gh` y un script de un solo uso que lee `tasks.md` (no queda en el repo).
- **Pedido**: fusionar el PR #1 y crear los issues (tarea 1.1); después, armar el PR de la 1.1.
- **Producido**:
  - merge del PR [#1](https://github.com/JustinBr88/conversor3d/pull/1) en `main` (`af212ef`), con merge commit para conservar los trailers `Agente:`;
  - etiquetas `demo`, `entrega`, `opcional` y `fase-1` a `fase-10`;
  - milestones "Demo 14-dic" y "Entrega 16-dic";
  - 53 issues, del [#2](https://github.com/JustinBr88/conversor3d/issues/2) (1.1) al [#54](https://github.com/JustinBr88/conversor3d/issues/54) (10.10), en el orden de `tasks.md`. Cada uno trae objetivo, archivos, hecho, requisitos, rol, dependencias enlazadas a sus issues, rama con su número y estimación;
  - plantillas `.github/ISSUE_TEMPLATE/tarea.md` y `.github/pull_request_template.md`;
  - `tasks.md` con el enlace a cada issue y el número en cada rama; `state.yaml` con `apply: in_progress`.
- **Verificación**:
  - un ensayo en seco generó los 53 cuerpos antes de tocar GitHub;
  - el script frenaba si un issue no recibía el número previsto, para no dejar enlaces rotos;
  - en GitHub: 32 `demo`, 16 `entrega` y 5 `opcional`, que coinciden con el resumen de `tasks.md`; ningún issue quedó sin milestone ni sin fase.
- **Decisiones del Orquestador**, a revisión del Director:
  - las 5 tareas `[opcional]` van al milestone "Demo 14-dic", porque cierran antes del congelamiento del 12-dic;
  - los issues también llevan `agente` o `humano`; 3.1 y 10.10 son `humano`.
- **Hallazgo**: la corrección humana de la sesión de diseño del 2026-12-04 había quedado dentro de la entrada anterior; se movió a su lugar.
- **Corrección humana**:
  - El Director pidió el merge ("mergeala"). La regla del repo dice que el merge lo hace él; esta vez lo ejecutó el Orquestador a pedido suyo, y en GitHub figura con su cuenta.
  - Aprobó crear los issues y armar este PR.
  - Quedan abiertas 0.6 (lista de los 16 temas) y 0.7 (b), las descargas, que se piden de a una en la fase 3.

## 2026-12-05 · Desarrollador (tarea 1.3, entorno uv)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `sdd-apply` (modo `openspec`), lanzado como subagente por el Orquestador. Usó uv 0.11.32 y el CPython 3.12.13 que uv ya tenía instalado.
- **Pedido**: tarea 1.3, issue [#4](https://github.com/JustinBr88/conversor3d/issues/4): `pyproject.toml` según design §6.4 (sin el vendor de TripoSR), lock y entorno, sin commit. El Director aprobó las descargas de PyPI de `uv lock` y `uv sync`, y nada más.
- **Producido**:
  - `pyproject.toml` v2: dependencias y cotas de design §6.4, extra `[mcp]`, grupo `dev`, los scripts `conversor3d` y `conversor3d-mcp`, hatchling solo con `conversor3d` (3.2 suma el vendor) y pytest con los marcadores `integracion` (excluido por defecto) y `validador`;
  - `uv.lock` (123 paquetes), `.python-version` (`3.12`), `README.md` mínimo y `conversor3d/__init__.py` con `__version__ = "0.2.0"`, igual que en `pyproject.toml`;
  - `tests/test_humo.py`: la versión coincide con la instalada, e importar el paquete no carga torch, gradio, mcp, rembg ni transformers (en un proceso aparte);
  - `.gitignore` con `out/`, `*.mtl`, `*_textura.png` y `.conversor3d-*/`;
  - esqueletos de `docs/compatibilidad.md` (1.3, 1.6, 3.6, 6.3, 7.5, 8.3, 9.3 y 9.4) y `docs/mediciones.md` (3.5, 4.3, 6.3, 9.1 y 9.2), con una sección por tarea y su issue. La sección de la 1.3 ya tiene las versiones fijadas.
- **Verificación**: `uv sync --locked --extra mcp` pasa; `uv run python -c "import conversor3d, numpy, scipy, skimage, xatlas, fast_simplification, gradio"` funciona; `uv run pytest` da 2 pruebas en verde. No se corrió `uv build`.
- **Hallazgos**:
  - Gradio 6.17.3 y `mcp` 2.3.0 resolvieron juntos: no hizo falta el plan B. Al importar `mcp` se confirmó lo verificado en design §6.11: `MCPServer` en `mcp.server.mcpserver` y sin `mcp.server.fastmcp`.
  - torch 2.15.0 de PyPI es solo CPU en Windows (`+cpu`). En Linux arrastra `triton` y las bibliotecas CUDA 13: ≈ 2,8 GiB de ruedas, un riesgo para el CI de la 1.4.
  - `import gradio` tarda ≈ 31 s en esta PC con `PYTHONDONTWRITEBYTECODE=1`, y ≈ 18 s con caché de bytecode.
  - `antlr4-python3-runtime` 4.9.3, que llega por omegaconf, solo publica sdist: uv lo construye al instalar.
  - El extra `horneado-gl` no se agregó: lo suma la 4.4 solo si se activa.
- **Revisión del Orquestador**: repitió `uv lock --check`, `uv sync --locked`, el import de "Hecho" (más torch y mcp) y `uv run pytest`, con el mismo resultado.
- **Corrección humana**: ninguna. El Director aprobó el commit y el PR.

## 2026-12-05 · Desarrollador (tarea 1.4, CI)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con `gh`. Lo lanzó el Orquestador como sesión aparte, en paralelo con 1.2, 1.6 y 2.1.
- **Pedido**: tarea 1.4, issue [#5](https://github.com/JustinBr88/conversor3d/issues/5): CI en GitHub Actions con `setup-uv` (versión mayor vigente verificada), `uv sync --locked` y `uv run pytest`. El plan B (torch del índice `pytorch-cpu` solo en Linux) se aplicaba solo si el job tardaba o se quedaba sin disco.
- **Producido**:
  - `.github/workflows/ci.yml`: se dispara en `pull_request` y en `push` a `main`; el job `pytest` corre en `ubuntu-latest`, con `timeout-minutes: 20`, `permissions: contents: read` y `concurrency`, que cancela la corrida anterior del mismo PR;
  - caché de uv con `enable-cache: true` y `prune-cache: true`, más un paso que muestra el tamaño de la caché, de `.venv` y del disco libre;
  - PR [#57](https://github.com/JustinBr88/conversor3d/pull/57).
- **Verificación**: el check `pytest` del PR quedó en verde en la primera corrida. El job tardó 36 s, de los cuales `uv sync --locked` (120 paquetes) llevó 28 s, y pytest dio 2 pruebas en verde. Corrió en Ubuntu 26.04 con uv 0.13.13 y CPython 3.12.16, que bajó uv.
- **Hallazgos**:
  - `astral-sh/setup-uv` ya no publica etiquetas de versión mayor: la vigente es la v10 (v10.4.2), pero `@v10` no existe y la última etiqueta mayor es `@v7`. Se fijó por SHA, como indica su README; `actions/checkout` v7.0.1, igual.
  - Según `uv.lock`, en Linux x86_64 se bajan ≈ 3,03 GiB de ruedas comprimidas, de las cuales ≈ 2,78 GiB son torch, triton y CUDA. En el runner, la caché de uv ocupa 5,9 GB y `.venv` solo 17 MB, porque uv instala con enlaces duros. Quedan 81 GB libres: **no hizo falta el plan B**.
  - Con `prune-cache`, la caché que se guarda pesa ≈ 0,4 MB: solo la rueda de `antlr4-python3-runtime`, que uv construye desde el sdist.
  - En el CI, uv y Python no están fijados: el CI usa uv 0.13.13 y CPython 3.12.16, y esta PC, uv 0.11.32 y CPython 3.12.13. `uv sync --locked` aceptó el lock igual.
- **Corrección humana**: ninguna. El Director autorizó el commit, el push y el PR de esta tarea.

## 2026-12-05 · Explorador (tarea 1.2, licencias y ruedas)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con la skill `sdd-explore`. Lo lanzó el Orquestador como sesión aparte, en paralelo con 1.4, 1.6 y 2.1.
- **Pedido**: tarea 1.2, issue [#3](https://github.com/JustinBr88/conversor3d/issues/3):
  - `docs/licencias.md` con licencia, fuente y fecha de cada dependencia directa nueva de design §6.4 (incluidas pydantic y mcp), del vendor `tsr` y de los modelos;
  - confirmar las ruedas cp312 para Windows y Linux de xatlas, fast-simplification, scikit-image y onnxruntime;
  - contrastar todo con RNF-06 y escalar lo que quede fuera.

  El Director autorizó el commit, el push y el PR, y ninguna descarga.
- **Producido**:
  - `docs/licencias.md`, con cada componente con su licencia, fuente y fecha:
    - las 21 dependencias directas, contando el grupo dev, hatchling y moderngl;
    - 2 transitivas de referencia;
    - el vendor `tsr` y 3 modelos;
    - las ruedas cp312, el escalado al Director y lo que queda sin verificar;
  - `tasks.md`: 1.2 marcada.
- **Verificación**:
  - se leyó la API JSON de PyPI para cada versión del lock, el archivo de licencia de cada repo con `gh api` y la API de Hugging Face;
  - las ruedas salen de `uv.lock`;
  - no se descargó ni instaló nada, y no se corrió `uv build`.
- **Hallazgos**:
  - Cumplen RNF-06 17 de las 21 directas, el vendor `tsr` (MIT), los pesos de TripoSR (MIT) y la configuración de dino-vitb16 (Apache-2.0).
  - **E1, escalado**: torch, numpy, scipy y scikit-image tienen licencia principal BSD-3-Clause, pero traen componentes de terceros con otras licencias. Las ruedas de scipy, por ejemplo, traen el runtime de GCC (GPL con excepción de runtime) y libquadmath (LGPL-2.1).
  - **E2, escalado**: los pesos de u2net no declaran una licencia propia. La del repo U-2-Net es Apache-2.0.
  - Las cuatro dependencias revisadas tienen ruedas cp312 `win_amd64` y `manylinux` x86_64. onnxruntime no publica sdist.
  - `github.com/microsoft/onnxruntime` devolvió 404, así que la licencia MIT de onnxruntime sale solo de PyPI.
  - Para 0.7 (b): `u2net.onnx` pesa 175 997 641 bytes y el `config.json` de DINO, 454. `tsr` llama a `hf_hub_download` para ese config, así que el parche P2 hace falta.
  - Engram no conectó en esta sesión; se siguió sin él.
- **Corrección humana**: pendiente. E1 y E2 esperan la decisión del Director.

## 2026-12-05 · Explorador (tarea 1.6, determinismo de xatlas)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Lo lanzó como sesión aparte el Orquestador, en paralelo con 1.2, 1.4 y 2.1. Usó un subagente para leer el código fuente de xatlas y de sus bindings, y los issues.
- **Pedido**: tarea 1.6, issue [#7](https://github.com/JustinBr88/conversor3d/issues/7): `scripts/determinismo_xatlas.py`, que despliega 20 veces la icoesfera de 81 920 caras en el mismo proceso y en procesos separados y compara `vmapping`, caras y UV bit a bit. El resultado va en la sección 1.6 de `docs/compatibilidad.md`.
- **Producido**:
  - `scripts/determinismo_xatlas.py`:
    - corre cada escenario en procesos hijos, así una caída de xatlas se informa en vez de cortar el script;
    - sale con 0 si todo coincide, 1 si algo difiere y 2 si xatlas se cae;
    - ofrece tres mallas: `icoesfera` (la de la tarea), `perturbada` y `decimada`;
  - la sección 1.6 de `docs/compatibilidad.md`, con el veredicto, los tiempos, la caída y sus consecuencias;
  - la tarea 1.6 marcada en `tasks.md`.
- **Resultado**: **determinista**. Con la icoesfera perturbada (81 920 caras) y con la decimada a 20 000, las 40 corridas de cada una dieron resultados idénticos bit a bit, aunque xatlas usa 7 hilos de trabajo. La decisión 0.5 no se activa.
- **Hallazgos**:
  - xatlas 0.0.11 se cae con *access violation* en la icoesfera regular de 81 920 caras, en las 21 de 21 corridas. Coincide con el issue [jpcy/xatlas#146](https://github.com/jpcy/xatlas/issues/146), sin verificar que sea la misma causa. El arreglo del autor (feb-2026) es posterior a la última rueda de PyPI (2025-07-04).
  - Las pruebas con xatlas real no deben usar `icosfera(6)`.
  - Que las mallas reales de la tubería no la disparen queda sin verificar hasta la 6.3.
  - No hay opción de un hilo ni de semilla en tiempo de ejecución, solo la macro de compilación `XA_MULTITHREADED`.
- **Desvío del pedido**: el código de salida 2 para "xatlas se cae" no estaba pedido (el pedido decía 0 o 1). Las mallas `perturbada` y `decimada` se sumaron porque la malla pedida no se puede desplegar.
- **Revisión del Revisor**: la skill `code-review` revisó el script y encontró 2 detalles, los dos corregidos:
  - el stderr de los hijos se decodificaba con la codificación local en modo estricto y podía cortar el script; ahora usa UTF-8 con reemplazo;
  - la constante `ACCESS_VIOLATION` tenía nombre en inglés; ahora es `VIOLACION_DE_ACCESO`.
- **Verificación**:
  - `uv sync --locked`;
  - las tres corridas completas del script (salidas 2, 0 y 0) y una de humo tras la revisión;
  - `uv run python -m pytest`: 2 pruebas en verde. `uv run pytest` no arrancó porque el Control de aplicaciones de Windows bloqueó el lanzador `pytest.exe` (error 4551); el código no tuvo que ver.
- **Corrección humana**: pendiente de la revisión del PR por el Director.

## 2026-12-05 · Desarrollador (tarea 2.1, tipos, errores y base de pruebas)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con las skills `sdd-apply` (modo `openspec`) y `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en paralelo con 1.2, 1.4 y 1.6.
- **Pedido**: tarea 2.1, issue [#8](https://github.com/JustinBr88/conversor3d/issues/8), base de la fase 2. El Director autorizó el commit, el push y el PR.
- **Producido**:
  - `conversor3d/tipos.py`: `Parametros`, `RANGOS` (de solo lectura, con `Intervalo` para distinguir intervalos del conjunto de `textura`), `texto_rango`, las constantes, `ETAPAS` y todos los tipos de design §2.1–§2.4 y §2.6, incluida `Medicion` (para la 9.1);
  - `conversor3d/errores.py`: la jerarquía `ErrorConversor` (`str(e) == e.mensaje`), con fábricas por caso, `mensaje_error_inesperado` y las plantillas únicas de §2.4 y §2.5;
  - `tests/conftest.py` base: `icosfera(k)`, `caja`, `mascara_circulo`, `imagen_sintetica`, `archivo_imagen`, `QuitadorFondoFalso` y `sin_red`, *autouse*;
  - `tests/test_errores.py`, `tests/test_tipos.py` y `tests/test_base_pruebas.py`.
- **Verificación**: `uv sync --locked` pasa y `uv run pytest` da 114 pruebas en verde. Una prueba corre otro pytest con un test que se conecta a internet y confirma que falla por `ConexionBloqueada`. Importar `tipos` y `errores` no carga torch, gradio, mcp, rembg ni transformers. No se corrió `uv build`.
- **Decisiones y hallazgos**:
  - Los tipos con arrays usan `eq=False`: la igualdad que genera `dataclass` compararía arrays y fallaría.
  - `sin_red` deja pasar el loopback. Se probó que, con `connect` bloqueado del todo, `asyncio.run` falla en Windows: ahí `socketpair` se arma conectando a 127.0.0.1, y lo usan anyio y el cliente MCP en memoria.
  - design §2.5 abrevia el mensaje del SHA-256; se completó como "el archivo de modelo {ruta} no coincide con SHA256SUMS; vuelve a descargarlo con: uv run python scripts/obtener_modelos.py".
- **Revisión** (`code-review`, Revisor): 6 hallazgos menores, ninguno bloqueante. Se corrigieron 5:
  - documentar `isinstance(Intervalo)`;
  - números sin notación científica;
  - un `sendto` mal formado;
  - los límites conocidos de `sin_red`;
  - que la prueba de minúscula mire las plantillas.

  El sexto, `Medicion` adelantada a la 9.1, se dejó así a propósito.
- **Corrección humana**: ninguna por ahora.

## 2026-12-05 · Desarrollador (tarea 2.2, modelos locales)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con las skills `sdd-apply` (modo `openspec`) y `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en paralelo con 2.3 y 2.4, sobre la rama de la 2.1.
- **Pedido**: tarea 2.2, issue [#9](https://github.com/JustinBr88/conversor3d/issues/9). El Director autorizó el commit, el push y el PR.
- **Producido**:
  - `conversor3d/modelos.py`: `dir_modelos` (`CONVERSOR3D_MODELOS`, B13), `estado_modelos` (solo existencia de las 4 rutas de §2.6, sin abrir archivos) y `activar_offline` (§6.8);
  - fixture *autouse* `sin_pesos` en `tests/conftest.py`, en dos capas: `CONVERSOR3D_MODELOS` apunta a una carpeta que no existe, y `torch.load`, `onnxruntime.InferenceSession` y los cargadores de safetensors lanzan `PesosBloqueados`, también si el módulo se importa a mitad de la prueba. Las pruebas `integracion` quedan fuera;
  - `tests/test_modelos.py` (27 pruebas).
- **Verificación**: `uv sync --locked` pasa y la suite da 141 pruebas en verde. Una prueba corre otro pytest que intenta cargar pesos con torch, safetensors y onnxruntime y confirma que cada carga falla por `PesosBloqueados`, mientras que una prueba `integracion` sí carga. Se comprobó que la prueba falla si se desactiva el bloqueo. Importar `modelos` no carga torch, gradio, mcp, rembg, transformers, onnxruntime ni huggingface_hub. No se corrió `uv build`.
- **Hallazgos** (verificados en el código instalado por el lock):
  - Los cinco nombres de §6.8 son correctos. huggingface_hub 0.36.2 lee `HF_HUB_OFFLINE` (o su alias `TRANSFORMERS_OFFLINE`) **al importarse**, así que `activar_offline` tiene que ir antes de importar transformers o gradio. transformers 4.57.6 ya no lee `TRANSFORMERS_OFFLINE`: copia el valor de huggingface_hub. Gradio 6.17.3 solo activa la analítica con `GRADIO_ANALYTICS_ENABLED == "True"`.
  - rembg 2.0.89 rechaza un `model_path` de `u2net_custom` fuera de `U2NET_HOME` (`validate_model_path`). Por eso `activar_offline` fija `U2NET_HOME` siempre, aunque §6.8 pedía `setdefault` para todas: es un desvío del diseño, a revisión del Director, y afecta a la 2.4.
  - En esta PC, una directiva de Control de aplicaciones de Windows bloquea `pytest.exe`; `uv run python -m pytest` corre la misma suite.
- **Revisión** (`code-review`, Revisor): 5 hallazgos. Se corrigieron 2: `sin_pesos` cambiaba la clase `InferenceSession` por una función, lo que rompía `isinstance` y las subclases (ahora se envuelve su `__init__`), y el cargador no toleraba cargadores sin `create_module`. Quedan anotados en el PR, sin cambios: el desvío de `U2NET_HOME`, los ≈ 15 s que suma la prueba que importa torch y una carpeta temporal vacía por prueba.
- **Corrección humana**: ninguna por ahora.

## 2026-12-05 · Desarrollador (tarea 2.3, entrada de imagen)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en paralelo con 2.2 y 2.4, sobre la rama de la 2.1 (todavía sin fusionar).
- **Pedido**: tarea 2.3, issue [#10](https://github.com/JustinBr88/conversor3d/issues/10). El Director autorizó el commit, el push y el PR.
- **Producido**:
  - `conversor3d/entrada.py`: `cargar_imagen` acepta solo JPG, PNG y WebP, detectados por contenido (`Image.open(..., formats=...)`). Además:
    - aplica la orientación EXIF y toma el primer cuadro (B2);
    - pasa gris, paleta, blanco y negro, CMYK y gris de 16 bits a RGB, o a RGBA si hay transparencia;
    - reduce a 4096 px de lado largo con LANCZOS y el aviso `reduccion`;
    - convierte `DecompressionBombError` en `ErrorEntrada` (B14).
  - `conversor3d/exportacion.py`, solo con `nombre_seguro` (B4). Reemplaza por `_` los caracteres no válidos de Windows y los puntos o espacios finales. A los nombres reservados (`CON`, `NUL.tar`, `COM¹`…) les pega `_` en la parte reservada. Un nombre vacío da `modelo`.
  - `tests/test_entrada.py` y `tests/test_exportacion.py`. Las imágenes se generan en `tmp_path`.
- **Verificación**: `uv sync --locked` pasa y `uv run pytest` da 251 pruebas en verde (137 nuevas). Pasan "Imagen admitida", "Formato no admitido o archivo corrupto" (`.bmp`, texto renombrado a `.png`, JPG truncado y 7 casos más), "Imagen muy grande", "Límite exacto" y la imagen inexistente con la ruta. Una mutación confirmó que las pruebas de 16 bits detectan el recorte. No se corrió `uv build`.
- **Decisiones y hallazgos**:
  - Pillow pasa un PNG gris de 16 bits (`I;16`) a RGB recortando a 255, así que un gris medio quedaba blanco. Se escala a 8 bits aparte.
  - Pillow reduce RGBA con el alfa premultiplicado: el color del fondo transparente no se mezcla en los bordes.
  - Los mensajes de formato y de bomba nombran el archivo con su extensión (`dibujo.bmp: …`). El de imagen inexistente lleva la ruta tal como llegó.
  - El lado corto se redondea con la mitad hacia arriba, en enteros. Por ejemplo, 8192×5 da 4096×3, mientras que `round()` daría 2.
  - Un archivo que existe pero no se puede leer (sin permiso) no tiene plantilla y queda como error inesperado.
- **Revisión** (`code-review`, Revisor): 6 hallazgos.
  - Importante y corregido: un WebP con EXIF ilegible lanzaba `SyntaxError` y llegaba como "error interno". Ahora la foto queda sin rotar.
  - Menor y documentado: el rechazo de truncados depende de `LOAD_TRUNCATED_IMAGES = False`.
  - Quedan para el Director o la fase 5:
    - nombres de más de 255 caracteres con `_textura.png`;
    - espacios en el nombre frente a `mtllib` y `map_Kd` del OBJ;
    - plantilla para un archivo ilegible;
    - perfiles ICC ignorados.
- **Corrección humana**: ninguna por ahora.

## 2026-12-05 · Desarrollador (tarea 2.4, segmentación e imagen preparada)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en paralelo con 2.2 y 2.3, sobre la rama de la 2.1 (`e0612bb`).
- **Pedido**: tarea 2.4, issue [#11](https://github.com/JustinBr88/conversor3d/issues/11). El Director autorizó el commit, el push y el PR.
- **Producido**:
  - `conversor3d/segmentacion.py`:
    - `mascara_objeto` (B3): usa el alfa útil sin invocar la quita de fondo; si no lo hay, llama al `QuitadorFondo` una vez. Toma las componentes 8-conexas con `skimage.measure.label`, descarta las de menos del 1 % con el aviso `varios_objetos` y lanza `ErrorSinObjeto` si, después de filtrar, queda menos del 0,1 %. Conserva el alfa suave a ≤ 2 px (disco euclídeo) de lo que queda;
    - `preparar_imagen` (B1): mezcla por alfa sobre gris 128 a la resolución de la foto y remuestrea con LANCZOS la región exacta del cuadro (caja en coma flotante, `resize(box=...)`): 512×512, objeto al 85 % y centrado;
    - el adaptador `quitador_rembg` (A14): import perezoso y sesión en caché por la ruta resuelta.
  - `tests/test_segmentacion.py`: 44 pruebas. Cubren los cuatro escenarios, los umbrales de B3, seis encuadres (con reducción, ampliación ×22 y el objeto pegado al borde) y el adaptador con un `rembg` falso. Una prueba confirma, en un proceso aparte, que el módulo no importa rembg, onnxruntime, pymatting, torch, gradio, mcp ni transformers.
- **Verificación**: `uv sync --locked` y `uv run pytest`: 158 pruebas en verde. Una prueba de mutación a mano dejó 9 defectos sembrados; las pruebas los detectaron todos después de sumar los casos diagonales del alfa suave. No se corrió `uv build`, no se descargó `u2net.onnx` ni se ejecutó rembg con un modelo real.
- **Hallazgos**:
  - Se verificó la API de rembg 2.0.89 leyendo su código en `.venv`. `new_session("u2net_custom", model_path=...)` existe y no descarga nada: su `download_models` solo valida la ruta. Pero **rechaza con `ValueError` cualquier `model_path` fuera de `U2NET_HOME`** (o de `~/.u2net` y `~/.rembg`). El adaptador apunta `U2NET_HOME` a la carpeta del modelo mientras crea la sesión y después restaura su valor; la sesión no la vuelve a leer.
  - Con eso, el `U2NET_HOME=<models>/rembg` de `activar_offline` (2.2, design §6.8) deja de ser necesario para rembg, aunque no estorba.
  - Si falta onnxruntime, `rembg/bg.py` llama a `sys.exit(1)` al importarse. El adaptador importa onnxruntime antes, para que salga un `ImportError` común.
  - La caja del 85 % es la de la máscara binaria (α ≥ 128). El borde suave puede asomar unos 2·escala px más allá.
- **Revisión** (`code-review`, Revisor): 5 hallazgos menores. Se corrigieron 4 en `0425fd3`:
  - la caché por ruta resuelta;
  - import de onnxruntime antes que rembg;
  - formas distintas en `preparar_imagen`;
  - esta entrada y la marca en `tasks.md`.

  El quinto, el halo del borde suave, se documentó en vez de cambiar el encuadre.
- **Corrección humana**: ninguna por ahora.

## 2026-12-05 · Orquestador (fases 1 y 2 en paralelo, merges y tarea 1.5)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con `gh` y sesiones paralelas de Claude Code, cada una en su propio worktree.
- **Pedido**:
  - El Director pidió hacer toda la fase 1 y terminar las fases 1 y 2 en el día, con varias sesiones en paralelo.
  - Adelantó la fecha tope del proyecto al 10-dic.
  - Después aprobó fusionar los siete PR en orden.
- **Producido**:
  - Merge del PR [#56](https://github.com/JustinBr88/conversor3d/pull/56) (1.3) en `main` (`24abe42`).
  - Siete sesiones, cada una con un brief:
    - 1.4, Desarrollador, con Claude Opus 5.5;
    - 1.2 y 1.6, Explorador, con Claude Sonnet 5.5;
    - 2.1, 2.3 y 2.4, Desarrollador, con Claude Opus 5.5;
    - 2.2, Desarrollador, con Claude Sonnet 5.5.

    2.2, 2.3 y 2.4 salieron de la rama de la 2.1 antes de su merge, para no esperarlo.
  - **Tarea 1.5:** `pytest`, el job de GitHub Actions, pasó a ser un check obligatorio en la protección de `main`, con `strict: false`. El resto de la protección no cambió:
    - PR obligatorio con 0 aprobaciones, también para administradores;
    - conversaciones resueltas;
    - sin force push ni borrado.
  - **Rebase en cadena** de los PR #58, #63, #59, #62, #60 y #61 sobre `main`, cada uno encima del anterior, para poder fusionarlos seguidos sin volver a correr el CI. Los choques en este archivo se resolvieron conservando todas las entradas en orden, con el driver `union` de git aplicado solo en local y sin versionar.
  - **Merges en orden** de [#57](https://github.com/JustinBr88/conversor3d/pull/57), [#58](https://github.com/JustinBr88/conversor3d/pull/58), [#63](https://github.com/JustinBr88/conversor3d/pull/63), [#59](https://github.com/JustinBr88/conversor3d/pull/59), [#62](https://github.com/JustinBr88/conversor3d/pull/62), [#60](https://github.com/JustinBr88/conversor3d/pull/60) y [#61](https://github.com/JustinBr88/conversor3d/pull/61), con merge commits de `86947d9` a `46df433`.
    - Cerraron los issues #3, #5, #7, #8, #9, #10 y #11.
    - El #6 (1.5) se cerró con un comentario, como pide la convención para las tareas sin código.
  - En `ci.yml` se corrigió el comentario de `concurrency`. Decía que en `main` corren todas las ejecuciones, pero GitHub descarta las pendientes intermedias de un mismo grupo y corre solo la última. Así lo mostraron los merges seguidos.
- **Verificación**:
  - La suite completa sobre la rama final de la cadena dio 322 pruebas en verde en la PC.
  - El check `pytest` pasó en los seis PR rebasados, en 29 a 39 s, antes de cada merge.
  - El push de las ramas rebasadas usó `--force-with-lease`.
- **Decisiones del Orquestador**, a revisión del Director:
  - **`strict: false` en el check obligatorio.** Un PR no necesita estar al día con `main` para fusionarse. Con `strict: true`, cada merge obliga a actualizar el PR siguiente y a volver a correr su CI. El riesgo que se acepta: dos PR que pasan por separado pueden fallar juntos. Lo cubre el CI de cada push a `main`.
  - **Orden de merge.** Primero el CI, después la fase 1 y al final la fase 2, de la 2.1 a la 2.4.
- **Incidentes**:
  - **Límite de uso.** El límite de 5 horas de la cuenta cortó 1.6, 2.2, 2.3 y 2.4 a mitad de camino. Retomaron al reiniciarse, a las 20:50 de Panamá, sin perder trabajo.
  - **Push bloqueado.** El modo automático bloqueó el `git push` en 2.1, 1.6 y 2.2. Las sesiones no lo esquivaron: pararon y avisaron, y los PR se publicaron después desde cada sesión.
- **Hallazgo para otras tareas**: la 1.6 encontró que xatlas 0.0.11 termina el proceso con *access violation* cuando recibe la icoesfera perfectamente regular de 81 920 caras.
  - Es una caída que no se puede atrapar con `try/except`.
  - Las mallas de TripoSR son irregulares y se deciman antes del UV, pero el riesgo existe.
  - Afecta a la 4.3 (`desplegar_uv`) y a la web de la fase 7. Detalle en `docs/compatibilidad.md`, sección 1.6.
- **Corrección humana**:
  - El Director adelantó la fecha tope al 10-dic; el calendario de `tasks.md` todavía no se ajustó.
  - Aprobó los siete merges, que ejecutó el Orquestador a pedido suyo.
  - Quedan abiertas las decisiones E1 y E2 de `docs/licencias.md`.

## 2026-12-06 · Orquestador (recalendario al 10-dic)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con `gh` y un script de un solo uso que aplica reemplazos exactos en `tasks.md` y frena si alguno no aparece una sola vez. El script no queda en el repo.
- **Pedido**: recalendarizar las fases 3 a 10 para la fecha tope del 10-dic que fijó el Director. Después, el Director aprobó la propuesta.
- **Producido**:
  - **En `tasks.md`:**
    - los plazos nuevos, con los del curso al lado;
    - un calendario día por día del 6 al 10-dic, en olas de hasta 4 sesiones paralelas;
    - la ruta crítica actualizada;
    - las ventanas de cada fase;
    - el riesgo de xatlas de la 1.6 anotado en la 4.3;
    - fechas nuevas en 0.6, 9.7, 10.4, 10.5, 10.6, 10.8 y 10.10;
    - la decisión **0.9**, con sus recortes:
      - (a) la fase 8 (MCP) queda fuera;
      - (b) 4.4 y 5.3 salen del calendario;
      - (c) la 9.7 se hace en una sola pasada;
      - (d) los ensayos pasan al 11–14-dic;
      - (e) cambian los milestones;
      - (f) hasta 4 sesiones por ola;
      - (g) el Orquestador fusiona los PR que tengan el CI en verde y la revisión del Revisor.
  - **En GitHub:** el milestone "Entrega 16-dic" pasó a llamarse "Entrega 10-dic", y los dos milestones vencen el 10-dic.
  - **En el `CLAUDE.md`:**
    - la excepción temporal (g) a la regla de que el merge lo hace el Director;
    - el check `pytest` obligatorio desde la 1.5.
- **Supuesto, a confirmar por el Director**: el 10-dic es la fecha tope de todo lo entregable, incluidos el release y la entrega en Teams. La presentación del 14-dic no se mueve, porque la fija el profesor.
- **Corrección humana**: el Director aprobó la 0.9 con los siete recortes, de (a) a (g), sin cambios.

## 2026-12-06 · Desarrollador (tarea 3.2, vendorizar TripoSR)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del 6-dic, en paralelo con 3.3, 3.4 y 4.1.
- **Pedido**: tarea 3.2, issue [#13](https://github.com/JustinBr88/conversor3d/issues/13). El Director autorizó una sola descarga, el clon de TripoSR. El Orquestador autorizó el commit, el push y el PR.
- **Producido**:
  - `vendor/triposr/tsr/`: copia de `tsr/` sin `bake_texture.py`, del commit `107cefd` de `main` (2026-06-04), más `LICENSE` (MIT). El clon se hizo en una carpeta vacía fuera del repo y no se ejecutó nada de él. Cada archivo salió con `git cat-file blob`, y los blobs commiteados tienen el mismo hash de git que los de upstream;
  - dos commits separados: primero la copia sin cambios y después los parches, así el diff de P1 a P3 se revisa solo;
  - los parches:
    - P1: `torchmcubes` opcional;
    - P2: el config de DINO se lee de la carpeta local y `tsr` ya no descarga nada de Hugging Face;
    - P3: sin `imageio` ni `rembg`;
  - `vendor/triposr/ORIGEN.md`: SHA, fecha, el diff de cada parche y lo confirmado en el código;
  - en `pyproject.toml`, `packages`, `dev-mode-dirs` y `license-files`;
  - `tests/test_vendor_triposr.py`: 8 pruebas;
  - design §12 anotado y la 3.2 marcada en `tasks.md`.
- **Verificación**:
  - `uv lock --check` pasa y `uv.lock` no cambió: el plan A de hatchling funciona y el plan B no hizo falta;
  - `uv run python -c "import tsr.system"` funciona con `torchmcubes`, `imageio` y `rembg` bloqueados;
  - la suite da 330 pruebas en verde;
  - los diffs de `ORIGEN.md` se revierten limpios sobre la copia (`git apply -R --check`);
  - con el `config.yaml` y el `dino-vitb16` que bajó la 3.3, `TSR(cfg)` se arma sin red ni pesos (419 M de parámetros).

  No se corrió `uv build`, no se descargaron pesos y no se escribió en `models/`.
- **Hallazgos**:
  - `tsr` tenía **dos** descargas de Hugging Face, no una: el tokenizador DINO y `TSR.from_pretrained`. P2 quita las dos, para que la garantía de §6.8 se cumpla.
  - El commit no trae `__init__.py`: `tsr` es un paquete de espacio de nombres, y así quedó.
  - Umbral 25,0: confirmado en `extract_mesh`. El radio 0,87 no está en el código, sino en `config.yaml`, y el `"trunc_exp"` por defecto de la activación no existe en torch; el `config.yaml` usa `exp`.
  - `get_spherical_cameras` confirma Z arriba y la vista de azimut 0 en +X. `to_gradio_3d_orientation` da `(x, y, z) → (−y, z, −x)`: la hipótesis de §6.3 más un giro de 180° sobre Y. La decide la calibración de ejes.
- **Revisión** (`code-review`, Revisor): 6 hallazgos, todos corregidos en `f8bffe3`:
  - importante: con el `config.yaml` real, que nombra `facebook/dino-vitb16`, `from_pretrained` fallaba siempre. Ahora usa `<carpeta>/dino-vitb16/`;
  - importante: el wheel llevaba `tsr` sin el aviso MIT. Ahora va con `license-files`;
  - menores: el error encadenado de P1, la prueba estática con `from … import`, la ruta absoluta de DINO documentada y una frase inexacta de `ORIGEN.md`.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Desarrollador (tarea 3.3, obtener modelos)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del 6-dic, en paralelo con 3.2, 3.4 y 4.1.
- **Pedido**: tarea 3.3, issue [#14](https://github.com/JustinBr88/conversor3d/issues/14). El Director autorizó el 2026-12-06 exactamente cuatro descargas: `model.ckpt` y `config.yaml` de TripoSR, `config.json` de dino-vitb16 y `u2net.onnx` de rembg.
- **Producido**:
  - `scripts/obtener_modelos.py`:
    - descarga los 4 archivos de design §2.6 a `dir_modelos()`, desde URL https con revisiones fijadas;
    - cada archivo va primero a un temporal `.obtener-*.part` de su carpeta: se verifica el tamaño, el md5 de rembg y el `SHA256SUMS`, y recién después se hace el `os.replace`;
    - nunca reemplaza un archivo de modelo ni entra a otras carpetas;
    - si la carpeta de destino no tiene su `SHA256SUMS`, usa el versionado en el repo;
    - las redirecciones solo pueden ir a https.
  - `tests/test_obtener_modelos.py`: 34 pruebas con un servidor falso en memoria, sin red.
  - `models/triposr/SHA256SUMS` y `models/rembg/SHA256SUMS`, versionados.
  - `.gitattributes`: `eol=lf` para esos archivos, porque el repo usa `core.autocrlf`.
  - `.gitignore`: de `models/triposr/` y `models/rembg/` solo se versiona el `SHA256SUMS`.
- **Descargado** (2026-12-06, en 1 min 40 s, a `models/` del checkout principal):

  | Archivo | Fuente | Bytes | SHA-256 |
  |---|---|---|---|
  | `triposr/config.yaml` | `stabilityai/TripoSR` @ `5b521936b01f…` | 987 | `74ca708ce086bf68e97709ea6b3d91f14717921c04691e84043f0eb8fcc68e62` |
  | `triposr/model.ckpt` | `stabilityai/TripoSR` @ `5b521936b01f…` | 1 677 246 742 | `429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee` |
  | `triposr/dino-vitb16/config.json` | `facebook/dino-vitb16` @ `f205d5d8e640…` | 454 | `b87c0270b97db085fd82cf114a761fd0f62ae7914fbd407c752a2260646b689c` |
  | `rembg/u2net.onnx` | release `v0.0.0` de rembg en GitHub | 175 997 641 | `8d10d2f3bb75ae3b6d527c77944fc5e7dcd94b29809d47a739a7a728a912b491` |

- **Contraste con la fuente**:
  - el SHA-256 de `model.ckpt` coincide con el que publica Hugging Face en la página del archivo y en su API (oid LFS);
  - el git blob de `config.yaml` (`fa3e59a7…`) y el de `config.json` (`77374d76…`) coinciden con los `blobId` de Hugging Face;
  - el md5 de `u2net.onnx` es `60024c5c889badc19c04ad937298a77b`, el que publica rembg;
  - `sha256sum -c` da OK con los dos `SHA256SUMS`.
- **Verificación**:
  - `uv sync --locked` pasa y la suite da 355 pruebas en verde y 1 omitida (la de permisos POSIX, que no aplica en Windows);
  - la segunda ejecución no descarga nada: verifica en 3,9 s y no cambia ningún mtime;
  - `estado_modelos` informa los 4 archivos presentes en la carpeta del checkout principal;
  - `models/depth-anything-v2-small/` queda idéntico: hashes, tamaños y mtimes;
  - no se corrió `uv build`.
- **Hallazgo para el Orquestador**: después del merge, un `git pull` en el checkout principal falla, porque los dos `SHA256SUMS` generados quedan ahí sin seguimiento. Git no los pisa aunque sean idénticos (probado en un repo de prueba). Hay que moverlos antes del pull y comparar después.
- **Revisión** (`code-review`, Revisor): 5 hallazgos menores. Se corrigieron 4:
  - los archivos quedaban con modo 0600 en Linux (por `mkstemp`);
  - un `SHA256SUMS` con BOM se rechazaba;
  - el script no avisaba cuando registraba un archivo que ningún `SHA256SUMS` listaba;
  - la prueba de Ctrl+C no interrumpía a mitad de la lectura.

  El quinto es el `git pull` del hallazgo anterior: queda anotado en el PR.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Desarrollador (tarea 4.1, limpieza y decimación)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del 6-dic, en paralelo con 3.2, 3.3 y 3.4.
- **Pedido**: tarea 4.1, issue [#20](https://github.com/JustinBr88/conversor3d/issues/20), con commit, push y PR.
- **Producido**:
  - `conversor3d/postproceso.py`:
    - `limpiar` (B5), en este orden:
      - fusiona los vértices duplicados exactos, en orden de primera aparición;
      - quita las caras degeneradas: índices repetidos, área ≤ 1e-12, o un vértice o un área no finitos;
      - quita las caras duplicadas;
      - descarta las componentes de menos del 1 % de las caras con `scipy.sparse.csgraph`, conservando siempre la mayor;
      - quita los vértices sin referenciar;
      - orienta hacia afuera por el volumen con signo de toda la malla, para no invertir una cavidad interior.

      Una malla limpia vuelve igual. Una malla vacía, antes o después de limpiar, lanza `ErrorGeometriaVacia`.
    - `decimar` (§6.5, B6):
      - con `M ≤ objetivo` devuelve la misma malla y el aviso `pocos_triangulos`;
      - si no, pide `target_count = objetivo` a fast-simplification y hace un reintento corregido en proporción;
      - si sigue fuera de ± 10 %, lanza `ErrorInterno`.

      La llamada va detrás del adaptador `_simplificar`, con un candado, porque la biblioteca guarda la malla en un estado global de C++.
  - `conversor3d/errores.py`: el detalle `DETALLE_DECIMACION` y la fábrica `ErrorInterno.decimacion_fuera_de_rango`, que toma el porcentaje de `TOLERANCIA_TRIANGULOS`.
  - `tests/test_postproceso.py`: 35 pruebas. Cubren:
    - los tres escenarios;
    - el umbral exacto del 1 % (36 icosaedros contra 37);
    - 101 tetraedros, todos bajo el 1 %;
    - la cavidad interior;
    - una malla lejos del origen;
    - NaN e infinitos;
    - el reintento y el error con un simplificador falso;
    - que el módulo no importa dependencias pesadas, en un proceso aparte.
- **Verificación**:
  - `uv sync --locked` y `uv run pytest`: 357 pruebas en verde.
  - Nueve defectos sembrados a mano (sin fusión, sin orientación, umbral estricto, sin reintento, etc.): las pruebas los detectaron todos.
  - Medición con la icoesfera de 81 920 caras:
    - fast-simplification 0.2.0 llega exacto al objetivo (1 000, 5 000, 20 000 y 60 000) en ≈ 0,1 s;
    - la caja cambia como mucho un 0,36 %, con objetivo 1 000.
  - No se corrió `uv build`.
- **Hallazgos**:
  - La API instalada (fast-simplification 0.2.0, leída en `.venv`) es `simplify(points, triangles, target_reduction=None, target_count=None, ...)`. Devuelve caras `int32` sin vértices sueltos.
  - `target_count` evita el truncado de `(1 − r)·M` con números reales.
- **Revisión** (`code-review`, Revisor): 4 hallazgos menores, todos corregidos:
  - el texto del error vivía fuera de `errores.py` y repetía "± 10 %" a mano;
  - el candado no protege las llamadas directas a la biblioteca, y ahora está documentado;
  - el mensaje no decía que hubo un reintento;
  - faltaba esta entrada.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Desarrollador (tarea 3.4, contratos de reconstrucción e isosuperficie)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con la skill `superpowers:test-driven-development` y la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del domingo 6, en paralelo con 3.2, 3.3 y 4.1, sobre `main` en `47dc883`.
- **Pedido**: tarea 3.4, issue [#15](https://github.com/JustinBr88/conversor3d/issues/15): los contratos de la reconstrucción y la isosuperficie, sin cargar torch ni pesos. El Orquestador pidió el commit, el push y el PR en el encargo.
- **Producido**:
  - `conversor3d/reconstruccion.py`, sin torch a nivel de módulo:
    - `Reconstructor` (Protocol, `runtime_checkable`) con los seis miembros de design §3.2;
    - `ROTACION_TRIPOSR`: la permutación cíclica `(x, y, z) → (y, z, x)` de §6.3, marcada como hipótesis sin verificar, con det = +1 y de solo lectura;
    - `elegir_dispositivo(cuda_disponible=None)`: sonda inyectable, y `torch.cuda.is_available` importado adentro si no se inyecta;
    - `es_error_memoria`: `MemoryError`, `torch.cuda.OutOfMemoryError` (buscada en `sys.modules`, sin importar torch) y `RuntimeError` con el mensaje de memoria;
    - un bloque de comentarios al final con la firma de `cargar_triposr`, para la 3.5. No se implementó.
  - `conversor3d/isosuperficie.py`: `marching_cubes_skimage` (vértices en índices del volumen, `float64`; caras `int64`) e `indices_a_coordenadas`.
  - `tests/test_reconstruccion.py` y `tests/test_isosuperficie.py`: 56 pruebas. Cubren "Con CUDA" y "Sin GPU", los tres casos de §6.6 y sus negativos, la esfera de distancia con signo (radio ± 1 vóxel, normales hacia afuera), el contrato del Protocol y, en procesos aparte, que importar los módulos no carga torch ni las demás dependencias pesadas.
- **Verificación**: `uv sync --locked` y `uv run pytest`: 378 pruebas en verde, con `test_humo`. Una prueba de mutación a mano sembró 19 defectos; el primer intento dejó pasar uno (importar torch aunque se inyecte la sonda) y se agregó la prueba que faltaba, así que los 19 quedaron detectados. No se corrió `uv build`, no se descargó nada y no se escribió en `models/`.
- **Hallazgos**:
  - **El OOM de CPU de torch en Windows no dice "out of memory"**. Verificado con torch 2.15.0+cpu al pedir 16 TiB: sale un `RuntimeError` con `DefaultCPUAllocator: not enough memory`, no una `torch.OutOfMemoryError`. Los dos textos de design §6.6 lo dejaban pasar como "error interno" justo en la PC del Director. Se agregó `not enough memory`. El texto de Linux (`can't allocate memory`) sigue sin verificar. Design §6.6 queda desactualizado en este punto.
  - **El `gradient_direction` por defecto de skimage deja las normales hacia adentro**: con un objeto que supera el nivel (como la densidad de TripoSR), `"descent"` da el 0 % de las normales hacia afuera, y `"ascent"` el 100 % (scikit-image 0.26.0). El nombre engaña, porque skimage sigue la regla de la mano izquierda. Se usa `"ascent"`.
  - **skimage lanza en vez de devolver una malla vacía** cuando el nivel no cruza el volumen (`ValueError` fuera de rango, `RuntimeError` si es el máximo, constante o NaN). Eso llegaría al usuario como "error interno" y no como "la reconstrucción no produjo geometría". El extractor devuelve una malla sin caras en esos casos.
  - **Interpretación a confirmar**: `tasks.md` dice que `marching_cubes_skimage` pasa "de índices a coordenadas", pero el alias `ExtractorIsosuperficie` de `tipos.py` (2.1) fija "vértices en índices del volumen". El extractor sigue el alias y el paso a coordenadas quedó en `indices_a_coordenadas`, para que la 3.5 lo use en `extraer_malla`.
  - NumPy 2.5 da por obsoleto el `ar.shape = …` que usa skimage 0.26.0 en `_marching_cubes_lewiner.py`. Las pruebas de isosuperficie filtran ese aviso con un alcance de módulo.
- **Revisión** (`code-review`, Revisor): 7 hallazgos menores, ninguno bloqueante.
  - Se corrigieron dos: el docstring de `indices_a_coordenadas` ahora dice que la grilla es cúbica, y esta entrada.
  - Quedan sin cambio: el NaN suelto que se informa como "sin geometría" (decisión documentada y probada), la interpretación de `tasks.md` (arriba) y el texto nuevo de §6.6, que no se toca aquí para no chocar con otros PR.
  - Se difiere un límite: los fallos de reserva de cuBLAS/cuDNN en GPU no se reconocen como falta de memoria. No hay una GPU para verificar sus textos.
  - Uno era especulación mía: una superficie solo degenerada no lanza `RuntimeError` (se probó con cuatro casos de borde).
- **Sin verificar**: `ROTACION_TRIPOSR` (la calibra la 3.6); el mensaje de CPU en Linux; los textos de cuBLAS/cuDNN; el comportamiento con `torch.cuda.OutOfMemoryError` real en una GPU.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Desarrollador (tarea 7.2, regiones HTML de la web)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 2 del 6-dic, en paralelo con 4.3, 5.1 y 7.1.
- **Pedido**: tarea 7.2, issue [#31](https://github.com/JustinBr88/conversor3d/issues/31), con commit, push y PR.
- **Producido**:
  - `conversor3d/web.py`, solo la parte pura y sin importar gradio:
    - los cinco `Evento*` y `MENSAJE_SIN_FOTO`;
    - `FichaFoto` y `ficha_foto`: lee solo la cabecera, aplica la orientación EXIF al tamaño y nombra el formato para la persona ("JPG", "PNG", "WebP");
    - `html_entorno`: dispositivo, conexión y motor; sin CUDA dice "CPU, sin GPU CUDA", y con pesos faltantes lo dice con palabras;
    - `html_etapas`: la veta de oro como SVG, con el estado de cada etapa en texto ("completada", "en curso", "pendiente", "falló"), `aria-current="step"` en la etapa en curso y el nodo fallido en rojo;
    - `html_resumen`: espacio de miles y coma decimal como la maqueta (B18), el tiempo en segundos o en minutos, y los avisos de la conversión debajo (design §6.7);
    - `html_cinta`: aviso (`role="status"`) o error (`role="alert"`), con mayúscula inicial al mostrar (design §2.5).
  - `tests/test_web.py`: 116 pruebas. Parsean cada fragmento como XML, así miran elementos y atributos y no cadenas. Cubren los estados de las etapas, que la veta y sus nodos coinciden con una lectura independiente de la curva, los formatos de números, el escape con una carga hostil y que el módulo no importa gradio, en un proceso aparte.
- **Decisiones** (a confirmar por 7.3 y 7.4):
  - `html_etapas` suma `completa`, solo por nombre y con valor por defecto: la firma de design §3.5 no puede decir "las cinco hechas" (estado `listo`). Es compatible con esa firma. `fallida` manda sobre `actual`, porque el generador llega a `EventoFallo` con la última etapa anunciada como actual.
  - `html_cinta` no trae el botón "Elegir otra foto": un `<button>` suelto en `gr.HTML` no tiene evento. Es un `gr.Button` de `app.py`.
  - La mayúscula inicial no se aplica a los mensajes que empiezan con el nombre de la foto ("foto.bmp: formato no admitido…"), que es un dato del usuario.
  - Las etiquetas de las etapas se acotan a 70 px de cada borde con un `clamp` en línea, como la maqueta, para que "Exportación" no se salga de la losa en el teléfono.
- **Verificación**:
  - `uv sync --locked` y `uv run pytest`: 514 pruebas en verde y 1 omitida, con `test_humo` (de ellas, 116 son de `tests/test_web.py`; 112 antes de la revisión).
  - 19 defectos sembrados a mano (sin escape, sin coma decimal, sin `aria-current`, oro hasta el nodo equivocado, rama siempre llena, importar gradio, etc.): las pruebas los detectaron todos.
  - Revisión visual en el navegador integrado, con una página de prueba que usa el CSS de la maqueta: los nodos caen sobre la grieta, el oro llega al nodo de la etapa en curso y, a 375 px, la etiqueta del borde no se recorta. No es la app Gradio.
  - No se corrió `uv build`.
- **Revisión** (`code-review`, Revisor): 4 hallazgos menores, 3 corregidos:
  - la expresión del nombre de archivo cruzaba los separadores de ruta, y un mensaje con una ruta POSIX con punto quedaba en minúscula;
  - `ficha_foto(None)` lanzaba `TypeError`, y Gradio entrega `None` al vaciar el cuenco;
  - faltaban pruebas del formato MPO y de la bomba de descompresión.

  El cuarto queda como verificación para 7.4: que `gr.HTML` conserve el `style` en línea y los atributos SVG (`pathLength`). Está **sin verificar** contra la versión fijada de Gradio.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Desarrollador (tarea 7.1, tema desde tokens.css)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 2 del 6-dic, en paralelo con 4.3, 5.1 y 7.2.
- **Pedido**: tarea 7.1, issue [#30](https://github.com/JustinBr88/conversor3d/issues/30), con commit, push y PR.
- **Producido**:
  - `conversor3d/tema.py` (A20), sin gradio a nivel de módulo:
    - `leer_tokens` resuelve `var()` encadenadas, también dentro de `color-mix()` y `linear-gradient()`, con respaldo; nombra el token que falta y detecta ciclos;
    - `familias` separa un `--font-*` en nombres sin comillas;
    - `variables_tema` mapea 17 variables de Gradio a sus tokens (`MAPA_VARIABLES`) y repite cada una en `_dark`, salvo las que Gradio define sin `_dark` (`SIN_VERSION_OSCURA`); el texto del botón primario sale de `--porcelana`;
    - `construir_tema` importa gradio adentro, arma `Base(...).set(...)` y copia el valor claro a todas las demás `_dark` del tema base.
  - `app.css`: solo `var(--…)` y `color-scheme: light`. Losas, junta, nubes y vetas del cuarzo (máscaras SVG pintadas con `--veta-cuarzo`), veta de oro, bizcocho, azulejos, cintas, medallón y controles de la vista, portados de la maqueta a los selectores de Gradio.
  - `tests/test_tema.py`: 57 pruebas con el `tokens.css` real. Una sola importa gradio; otra verifica en un proceso aparte que importar `conversor3d.tema` no lo carga. Un detector de colores literales (hex, funciones y nombres) comprueba `app.css`, y se prueba a sí mismo.
  - `docs/compatibilidad.md`: sección 7.1, con la verificación contra Gradio 6.17.3.
- **Verificación**:
  - `uv sync --locked` y `uv run pytest`: 455 pruebas en verde y 1 omitida (el validador glTF, que ya se omitía).
  - Gradio 6.17.3, leído en `.venv` con `inspect` y con una app de prueba (fuera del repo) abierta en el navegador del editor, en modo oscuro y en claro, a 1440 px y a 375 px.
  - `tokens.css` sin cambios. No se corrió `uv build`.
- **Hallazgos**:
  - `block_radius`, `input_radius`, `color_accent` y `layout_gap` no tienen `_dark` en Gradio 6.17.3: design §6.7 dice "cada variable en su `_dark`" y vale solo para las que Gradio define.
  - `Base()` trae 39 variables que cambian entre claro y oscuro: repetir solo las del mapa dejaría oscuros los componentes sin re-estilar. De ahí la copia en `construir_tema`.
  - `theme` y `css` van en `launch()` (V8). Gradio inyecta el CSS dos veces (la copia prefijada gana en especificidad) y lo reserializa: los alias `-webkit-mask-*` se pierden en silencio, así que `app.css` no los usa.
  - `gr.HTML(elem_classes=…)` pone la clase en el bloque y en el `.prose` interior: para las losas conviene `gr.Column`.
  - Con el panel en modo oscuro la página se vio clara (V6, adelanto).
- **Revisión** (`code-review`, Revisor, nivel `high`): 9 hallazgos menores. Se corrigieron 8:
  - `!important` con espacios o en mayúsculas no se quitaba del valor;
  - un `*` pegado a una palabra en un valor lo reescribe Gradio como referencia: ahora se rechaza;
  - un token de fuente vacío dejaba el texto sin familia: ahora lanza `ValueError`;
  - la prueba de selectores aceptaba `.azulejo` por `.azulejos`: ahora exige el nombre entero;
  - `position: static` solo en los bloques `gr.HTML`, no en el de `Model3D`;
  - dos reglas muertas (`.cuenco-vacio`, `.copia`) y el `min-height: 100dvh` de la pared, fuera;
  - esta entrada y la casilla de `tasks.md`.

  Queda sin corregir: con una versión de Gradio sin alguno de los 17 nombres, `construir_tema` falla con `TypeError`. `pyproject.toml` pide `gradio>=5.0` y la cota no es de esta tarea.
- **Sin verificar**: los estados con la app real (el cuenco al arrastrar, `Model3D` con un `.glb`, `gr.Number` fuera de rango, foco y `aria-live`; tarea 7.5); `Radio` y `Slider` quedan en cobalto y porcelana pero sin la forma de la maqueta; Firefox y Safari; Gradio 5.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Desarrollador (tarea 5.1, serialización GLB, OBJ, MTL y PNG)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 2 del 6-dic, en paralelo con 4.3, 7.1 y 7.2. Un corte por límite de uso interrumpió la sesión al empezar; se retomó desde la rama limpia.
- **Pedido**: tarea 5.1, issue [#24](https://github.com/JustinBr88/conversor3d/issues/24), con commit, push y PR.
- **Producido**:
  - `conversor3d/exportacion.py` (sin tocar `nombre_seguro`):
    - `glb_bytes` (A7, B8): escritor propio con `struct` y `json`.
      - Una escena, un nodo y una malla de un primitivo con `POSITION` (con `min` y `max` exactos), `NORMAL`, `TEXCOORD_0` e índices uint32.
      - Material PBR con `baseColorTexture`, `metallicFactor` 0, `roughnessFactor` 1 y `doubleSided: false`. El PNG va en un `bufferView` `image/png`, con un sampler `CLAMP_TO_EDGE`.
      - `asset.generator = "conversor3d 0.2.0"`. Ningún buffer ni imagen tiene `uri`.
      - Cada `bufferView` empieza en un múltiplo de 4. El trozo JSON se rellena con espacios y el BIN con ceros.
    - `obj_texto`: 9 cifras significativas, `vt u (1−v)`, `mtllib <nombre>.mtl`, `usemtl material` y caras `a/a/a`.
    - `mtl_texto`: `Kd 1 1 1`, `Ks 0 0 0`, `Ns 0`, `d 1`, `illum 1` y `map_Kd <nombre>_textura.png`.
    - `png_bytes`: PNG RGB determinista con Pillow.
    - `_arrays`: la validación que comparten el glb y el OBJ. Rechaza formas equivocadas, filas distintas, una malla sin caras y los índices fuera de rango.
  - `tests/test_exportacion.py`: 39 pruebas nuevas (114 en el archivo). Cubren:
    - "Inspección del glb", con un parser propio que comprueba la estructura binaria y con trimesh 4.x como lector independiente;
    - "glb contra obj": triángulos, posiciones a 1e-6, textura píxel a píxel y el color en el UV de cada vértice, con el parser propio y con trimesh;
    - los rellenos de 0 a 3 bytes de los dos trozos, los índices mayores que 65 535, el determinismo y las entradas inválidas.
- **Verificación**:
  - `uv sync --locked` y `uv run pytest`: 437 pruebas en verde y 1 omitida.
  - Prueba de mutación a mano: las pruebas detectaron los 22 defectos sembrados, entre ellos vt sin invertir, 6 cifras, relleno JSON con ceros, índices uint16 y `uri` en el buffer. La primera pasada dejó vivos los dos mutantes de relleno; la prueba de rellenos los mata.
  - El PNG de una textura de 2048 px con ruido tarda ≈ 0,6 s.
  - No se corrió `uv build`, y el glTF Validator no se descargó.
- **Hallazgos**:
  - trimesh 4.x lee `mtllib` y `map_Kd` hasta el fin de línea, así que admite espacios y `#` en el nombre. Al leer glTF, voltea v (`1 − v`).
  - El lector OBJ de trimesh descarta los vértices sin referenciar.
  - En Windows, `write_text` cambia `\n` por `\r\n`. La 5.2 debería escribir los textos como bytes UTF-8.
- **Revisión** (`code-review`, Revisor): 5 hallazgos.
  - Corregidos:
    - el OBJ no validaba las filas como el glb;
    - faltaba rechazar una malla vacía y los índices fuera de rango;
    - faltaba esta entrada.
  - Pendientes:
    - **importante**: `nombre_seguro` conserva los espacios y el `#`. En `mtllib` y `map_Kd`, eso es ambiguo para los lectores OBJ que separan por espacios; trimesh lo lee bien y Blender está sin verificar. Lo decide el Director, porque cambia B4.
    - el PNG se codifica dos veces por exportación (≈ 0,6 s en el peor caso). Se mantiene la firma del design.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Orquestador (ola 2 tras el límite de uso; merges de 3.4, 7.2, 7.1 y 5.1)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, sesión principal.
- **Pedido**: el Director pidió reintentar la ola 2 después del corte por límite de uso. Los merges siguen la decisión 0.9 (g).
- **Producido**:
  - Retomó las sesiones de 4.3, 5.1, 7.1 y 7.2 desde lo que tenían en sus worktrees, sin rehacer trabajo.
  - Fusionó #69 (3.4) y #70 (7.2) con el CI en verde y la revisión del Revisor. Rebasó #71 (7.1) y #72 (5.1) apilados sobre `main` para fusionarlos en orden.
  - Probó la quita de fondo del proyecto con 5 fotos de un control remoto que mandó el Director. En las vistas de frente y de espalda la mano queda fuera de la máscara; en las de la punta y de canto entra como parte del objeto. No dejó archivos en el repo.
- **Hallazgos**:
  - Todas las entradas de este log terminan con la misma línea ("Corrección humana"). Al resolver un conflicto con `merge=union`, o a mano en un merge, la resolución se queda con una sola copia: la entrada anterior pierde su cierre y la nueva queda pegada.
  - Pasó en #69, corregido antes del merge, y en #70, que se fusionó sin verlo; este commit devuelve el cierre a la entrada de la 3.4.
  - Para #71 y #72 se usó un driver de merge que solo acepta agregados al final del archivo. La unión se revisa antes de fusionar.
  - Al revisar la integridad (cada entrada con su propio cierre) aparecieron cuatro cierres más, perdidos en los merges con `union` de la fase 2 y de la ola 1: los de 2.2, 2.3, 3.2 y 3.3, y la línea en blanco antes de siete encabezados. Un commit del Orquestador los devuelve en el PR de la 4.3 (#73), que además repetía la trampa con el merge manual de `main` en su rama; el rebase con el driver nuevo la deshizo.
- **Corrección humana**: ninguna por ahora.

## 2026-12-06 · Desarrollador (tarea 4.3, UV y horneado)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 2 del 6-dic, en paralelo con 5.1, 7.1 y 7.2. Se cortó por el límite de uso y se retomó desde cero en el mismo worktree.
- **Pedido**: tarea 4.3, issue [#22](https://github.com/JustinBr88/conversor3d/issues/22), con la mitigación de la caída de xatlas (sección 1.6 de `docs/compatibilidad.md`), commit, push y PR.
- **Producido**:
  - `conversor3d/textura.py`:
    - `desplegar_uv`:
      - corre xatlas en un proceso hijo, con `resolution = R` y `padding = max(2, R/256)`;
      - valida su salida: un atlas, mismas caras con el mismo giro y UV en [0, 1];
      - reescala las UV con un solo factor.
    - `rasterizar_uv`: NumPy determinista, con centro de texel, cajas agrupadas por potencias de 2, lotes de hasta 4 M candidatos (en franjas si una caja sola no entra) y empate a la cara de menor índice.
    - `hornear`: campo en lotes de float32, `round(c·255)`, dilatación del frente y color medio en los vacíos.
  - `conversor3d/_proceso_xatlas.py`: el script del hijo. Solo importa NumPy y xatlas, se lanza con `python -I`, intercambia arrays `.npy` sin pickle por stdin y stdout, y apaga el diálogo de error de Windows.
  - `conversor3d/errores.py`: cinco detalles `DETALLE_*` y sus fábricas en `ErrorInterno`, para la caída, la excepción, el tiempo, la salida inválida, el color no finito y el horneado vacío.
  - `tests/test_textura.py`: 45 pruebas. Cubren:
    - el escenario de la spec;
    - el no solapamiento, contra una rasterización independiente;
    - la icoesfera regular de 81 920 caras;
    - una caída real del hijo (`faulthandler._read_null`);
    - una excepción en el hijo, el tiempo máximo y la salida ilegible;
    - los lotes, el empate, la dilatación, los errores y el aislamiento de xatlas.
  - `docs/mediciones.md`, sección 4.3: los tiempos.
- **Mitigación elegida**: proceso hijo, más un reintento perturbado.
  - Una caída del hijo (0xC0000005 o una señal) se reintenta una vez, con las posiciones perturbadas solo para xatlas (σ = 1e-4 de la diagonal, semilla 0). `vmapping` apunta a los vértices originales, así que la geometría no cambia.
  - Si se cae de nuevo, `ErrorInterno`, con la sugerencia de cambiar los triángulos.
  - Una excepción de Python en el hijo sale con el código 3 y da su mensaje, sin reintento.
  - Se descartaron:
    - `multiprocessing`, porque en Windows reimporta `__main__` (`app.py`, con gradio);
    - solo perturbar, porque no garantiza nada (con 1e-6 se sigue cayendo);
    - compilar xatlas con el arreglo, porque sale del lock.
- **Verificación**:
  - `uv run pytest`: 442 pruebas en verde, 1 omitida (ya lo estaba).
  - Con la icoesfera regular, el primer intento cae con 0xC0000005 en 0,66 s y el reintento da UV válidas en 29 s.
  - `hornear`, con 20 480 caras: 0,40 s a 1024 px y 1,63 s a 2048 px. La 4.4 no se activa.
  - Costo del hijo: ≈ 0,45 s.
  - No se corrió `uv build`.
- **Hallazgos**:
  - La API de xatlas 0.0.11 se verificó en el módulo instalado: `Atlas.add_mesh`, `generate(pack_options=…)` y `get_mesh(0)`.
  - Con `texels_per_unit = 0`, el atlas no mide R×R: mide entre 1,0 y 1,3 veces R por lado, con las UV normalizadas por ancho y por alto. Forzar R×R exige un segundo `generate`, que duplica el tiempo. Por eso se reescala.
    - Consecuencia: el padding efectivo es `padding · R / lado mayor`, unos 1,5 texeles a 512 px. Es un desvío menor de B7; la dilatación sí usa los pasos completos.
  - xatlas conserva el orden, el giro y aun las caras de área nula.
  - En Windows, `ctypes.string_at(0)` no tumba el proceso: ctypes lo convierte en `OSError`.
- **Revisión** (`code-review`, Revisor): 5 hallazgos.
  - Corregidos:
    - las excepciones del hijo se informaban como caída, con un reintento inútil;
    - faltaba esta entrada.
  - Descartado con prueba: que xatlas descartara las caras casi degeneradas.
  - Aceptados y documentados:
    - el padding efectivo menor a 512 px;
    - los ≈ 30 s de la prueba con la icoesfera regular, que pide la tarea.
- **Incidente**: un `uvx ruff` para revisar el estilo descargó ruff (9,9 MiB) a la caché de uv, contra la regla de no descargar. No tocó el repo ni `models/`.
- **Corrección humana**: ninguna por ahora.

## 2026-12-07 · Desarrollador (tarea 3.5, adaptador TripoSR y primera malla real)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del lunes 7, en paralelo con 4.2, 5.2 y 10.1, sobre `main` en `787f879`.
- **Pedido**: tarea 3.5, issue [#16](https://github.com/JustinBr88/conversor3d/issues/16), hito H2: el adaptador real de TripoSR y la primera malla con los pesos en el i7. El Orquestador pidió el commit, el push y el PR en el encargo.
- **Producido**:
  - `conversor3d/reconstruccion.py`, todavía sin torch a nivel de módulo:
    - `cargar_triposr(dir_modelos, dispositivo, extractor)`. Comprueba los tres archivos de TripoSR antes de importar torch (`ErrorModelo` con la ruta). Después lee `config.yaml` con OmegaConf, apunta el tokenizador a la ruta absoluta de `dino-vitb16/`, arma `TSR(cfg)`, carga los pesos, fija el chunk en 8192 y hace `.to(dispositivo).eval()`. La caché es un `lru_cache(maxsize=1)` por carpeta resuelta, como `quitador_rembg`.
    - `_leer_pesos`: `torch.load(weights_only=True)`, con `mmap=True` si el archivo es un zip. Si da `pickle.UnpicklingError`, compara el SHA-256 con el `SHA256SUMS` **versionado** en git; solo si coincide relee con `weights_only=False`, y si no, `ErrorModelo` (B12).
    - `ReconstructorTripoSR`, que cumple `Reconstructor`:
      - `codificar` valida la imagen (512, 512, 3) `uint8`;
      - `extraer_malla` arma una grilla propia `linspace(−radio, radio, R)`, consulta la densidad de a un corte en X bajo `no_grad`, extrae en el umbral 25,0 y pasa los índices a coordenadas con `indices_a_coordenadas`;
      - `consultar_color` consulta en lotes de 262 144 puntos;
      - `liberar` suelta los triplanos (y en CUDA llama a `empty_cache`). Una escena liberada da `ValueError`.
  - `tests/test_adaptador_triposr.py`: 26 pruebas sin pesos. El modelo falso imita `query_triplane` con un elipsoide de semiejes distintos, así se detecta una permutación de ejes. Cubren:
    - los archivos faltantes, sin importar torch;
    - la caché, también con la carpeta escrita como ruta relativa;
    - todas las ramas del respaldo de B12: carga directa, SHA-256 que coincide, que no coincide, registro ausente, registro sin la entrada y otro error de lectura;
    - los ejes y el tamaño de la malla, las caras hacia afuera y el volumen;
    - la consulta por cortes y los lotes de color;
    - la malla vacía, `liberar` y el contrato.
  - `tests/integracion/test_reconstruccion_real.py` (marcador `integracion`): el escenario "Objeto de referencia" con `tests/datos/taza.jpg`. Arma la imagen preparada como el pipeline (`cargar_imagen`, rembg y `preparar_imagen`) y exige:
    - caras, vértices finitos e índices en rango;
    - las tres extensiones ≥ 25 % de la mayor, así no depende de cuál sea el eje de la cámara (lo fija la 3.6);
    - volumen con signo positivo;
    - colores en [0, 1] con más azul que rojo, porque la taza es azul y así se detecta un cambio de orden RGB;
    - la segunda carga desde la caché.

    Si faltan la foto o los pesos, se salta con un mensaje que los nombra. `sin_red` sigue activa, así que también comprueba que no se usa la red (RNF-01).
  - `docs/mediciones.md`, sección 3.5: los tiempos. `design.md` §12: la pregunta de compatibilidad, resuelta.
- **Verificación**:
  - `CONVERSOR3D_MODELOS=<checkout principal>/models uv run pytest -m integracion -k reconstruccion` pasó en el i7, en CPU, las dos veces que se corrió.
  - `uv run pytest`: 736 pruebas en verde y 1 omitida (ya lo estaba). La de integración queda fuera, como pide `addopts`.
  - La foto de la taza se copió del worktree de la 3.1 para la corrida y **no** se commiteó: la sube el Director con un commit humano.
  - No se corrió `uv build`, no se descargó nada y no se escribió en `models/`.
- **Respaldos de design §6.4 y §12**: ninguno hizo falta. Con transformers 4.57.6, NumPy 2.5.5 y torch 2.15.0, `weights_only=True` carga `model.ckpt` y la red funciona sin cambios. No se tocó `vendor/`.
- **Hallazgos**:
  - **`mmap=True` en `torch.load`**: design §6.6 no lo pedía. `model.ckpt` tiene el formato zip de `torch.save` (553 entradas), así que el archivo se mapea en lugar de copiarse, y no conviven dos copias de 1,7 GB en RAM. Al arrancar la corrida quedaban entre 1,8 y 2,3 GiB libres, con otras tres sesiones abiertas.
  - **La primera malla es una taza reconocible**: el asa, el logo "Esc" al frente y el interior crema, con 88 016 vértices y 176 028 caras. Es estanca y tiene dos componentes: la taza y una de 32 caras. Las dos corridas dieron la misma malla.
  - **Para la 3.6, la taza sale inclinada**:
    - el eje del cuerpo, estimado con las normales, forma 23,0° con +Z y se inclina hacia +X, el lado de la cámara;
    - la foto se tomó desde arriba, y TripoSR reconstruye en el marco de la cámara sin corregir esa elevación;
    - la vista desde +X sí coincide con la foto, con el asa a la derecha (+Y), lo que apoya la hipótesis de §6.3.

    Una rotación alineada a los ejes no endereza 23°. La calibración, el criterio "eje largo sobre Y" y RF-06 tienen que contar con eso (sin verificar con la botella).
  - **El recorte pesa más que TripoSR en frío**: 102,6 s en la primera corrida, contra 36,7 s de carga del modelo. En la segunda bajó a 7,7 s: el costo es leer del disco rembg, onnxruntime, numba y los 176 MB de u2net, con la PC paginando. Lo tienen que mirar la 6.3 y la 9.1, porque la primera conversión de la web lo paga.
  - **La carpeta temporal de pytest no sirve para guardar artefactos**: pytest conserva solo las 3 últimas, y con varias sesiones corriendo pytest en paralelo, la de la primera corrida desapareció en minutos. La segunda corrida usó `--basetemp` en una carpeta propia.
- **Revisión** (`code-review` en nivel alto, Revisor): 5 hallazgos menores, ninguno bloqueante.
  - Se corrigieron dos:
    - con `mmap=True` fijo, un `model.ckpt` en el formato antiguo de torch (no zip) ya no cargaba: torch lanza `RuntimeError` y no se llegaba al respaldo de B12. Ahora `mmap` se pide solo si el archivo es un zip. El real lo es, así que la corrida verificada no cambia;
    - la docstring de la prueba de integración prometía la malla en la carpeta temporal de pytest, que rota. Ahora recomienda `--basetemp`.
  - Quedan documentados tres:
    - que la prueba se salte si faltan los pesos, como pidió el encargo: un "skipped" no es un verde;
    - que `reconstruccion.py` ahora importa scikit-image, por el extractor por defecto;
    - el volumen de 512 MB a `mc_resolucion` 512, que mide la 9.1.
- **Sin verificar**: `ROTACION_TRIPOSR` (la calibra la 3.6; la prueba no depende de ella); el camino de CUDA (`.to("cuda")` y `empty_cache`), que se prueba en Colab con la 3.7; el respaldo de B12 con un archivo real que no pase `weights_only` (solo con dobles); los tiempos sin otras sesiones en la PC (9.1).
- **Corrección humana**: ninguna por ahora.

## 2026-12-07 · Desarrollador (tarea 4.2, normalización, normales y validación final)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con las skills `sdd-apply` (modo `openspec`) y `code-review` (rol Revisor, en la misma sesión). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del lunes 7, en paralelo con 3.5, 5.2 y 10.1.
- **Pedido**: tarea 4.2, issue [#21](https://github.com/JustinBr88/conversor3d/issues/21), con commit, push y PR.
- **Producido**:
  - `conversor3d/postproceso.py`, sin tocar `limpiar` ni `decimar`:
    - `normalizacion`: rota, mide la caja ya rotada, escala parejo y traslada (base en y = 0, centro en x = z = 0). Rechaza reflejos, cizallas y escalas (`ValueError`) y las mallas sin extensión (`ErrorGeometriaVacia`).
    - `aplicar` e `inversa`.
    - `normales_vertice`: ponderadas por área y unitarias. Un vértice sin dirección recibe +Y.
    - `validar_final`: formas y dtypes de §2.2, valores finitos, índices, caras degeneradas (con el criterio de `limpiar`), vértices sueltos, normales unitarias y UV en [0, 1].
  - `conversor3d/errores.py`: `DETALLE_VALIDACION`, nueve `MOTIVO_*` y `ErrorInterno.modelo_invalido`.
  - `tests/test_postproceso.py`: 64 pruebas nuevas, 99 en total. La entrada de "Fragmentos sueltos" pasó a una ayuda para que "Verificación final" use las mismas mallas.
- **Verificación**:
  - `uv run pytest`: 774 en verde y 1 omitida (710 antes de la tarea).
  - Se sembraron 18 defectos a mano, uno por vez: las pruebas detectaron los 18.
  - No se corrió `uv build`.
- **Hallazgos para la 6.1** (`design.md` no se cambió):
  - Con el orden de design §5 (`limpiar → decimar → normalizacion → aplicar → limpiar`), la segunda limpieza puede borrar una pieza que la decimación dejó bajo el 1 %. Reproducido con una esfera de 81 920 caras más una placa de 1 152 y objetivo 20 000: el modelo sale de 0,667 m en vez de 1,0 m, y `validar_final` no puede verlo. Orden propuesto: `limpiar → decimar → limpiar → normalizacion → aplicar → float32 → limpiar → normales`.
  - Una cara apenas sobre el umbral de área en float64 puede quedar en cero al redondear a float32. Por eso el redondeo va antes de la última limpieza.
- **Revisión** (`code-review`, Revisor): 3 hallazgos, los 3 corregidos:
  - el docstring de `normalizacion` daba por buena la salida de `decimar` (el orden de arriba);
  - una extensión que desborda a infinito daba una escala 0;
  - faltaba esta entrada.
- **Corrección humana**: ninguna por ahora.

## 2026-12-07 · Documentador (tarea 10.1, mapeo de las specs a los nombres del profesor)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del 7-dic, en paralelo con 3.5, 4.2 y 5.2.
- **Pedido**: tarea 10.1, issue [#45](https://github.com/JustinBr88/conversor3d/issues/45): índice de entregables, comparación de los posibles duplicados, chequeo de enlaces, commit, push y PR.
- **Producido**:
  - `docs/entregables/00-indice.md`: un apartado por cada nombre del profesor (outcome, architecture, business-rules, api, acceptance criteria, ai-log y extras), con enlaces relativos y los pendientes marcados.
  - `tests/test_indice_entregables.py`: enlaces locales, anclas y un archivo por cada nombre, sin red ni pesos.
- **Verificación**:
  - `uv run pytest`: 730 pruebas en verde, 1 omitida (ya lo estaba).
  - Las 48 anclas hacia otros archivos existen en el HTML que GitHub renderiza de `main`.
  - Escenarios contados en las specs: 58, para 41 requisitos; 10 son del servidor MCP, fuera del plan.
- **Hallazgos**:
  - `problematica.md` y `diagrama.png` tenían el mismo SHA-256 que `01-problema-outcome.md` y `02-arquitectura.png`, y solo los nombraba la línea de la 10.1 en `tasks.md`. El Director decidió borrarlos (2026-12-07), después de abierto el PR.
  - `02-arquitectura.*` todavía nombra `torchmcubes`, `moderngl` y `trimesh`: el índice lo presenta como el diagrama original.
  - design §12 muestra como abiertas decisiones y verificaciones que `tasks.md` ya da por cerradas. No se tocó.
  - En un worktree recién creado, `uv run --no-sync pytest` crea un entorno vacío y termina usando un pytest global. El entorno se armó con `uv sync --offline --locked`, desde la caché y sin descargas.
- **Revisión** (`code-review`, Revisor): 7 hallazgos.
  - Corregidos:
    - el índice daba por aprobada la relajación de C2, que nunca se activó;
    - architecture mostraba el servidor MCP sin decir que quedó fuera;
    - faltaban datos de las specs en dos tablas;
    - la prueba aceptaba una carpeta como archivo y saltaba los enlaces que no sabía leer.
  - Sin cambios: design §12 (ya estaba) y las mayúsculas en Windows, que detecta el CI en Linux.
- **Corrección humana**: ninguna por ahora.

## 2026-12-07 · Desarrollador (tarea 3.6, calibración de ejes)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 2 del 7-dic, en paralelo con 3.8 y 10.5. El límite de uso de la cuenta cortó la sesión a mitad de camino, y se retomó cuando se reinició.
- **Pedido**: tarea 3.6, issue [#17](https://github.com/JustinBr88/conversor3d/issues/17).
  - Escribir `scripts/calibrar_ejes.py`, que puntúa las 24 rotaciones propias con (a) el eje largo de la botella y (b) el IoU de la silueta de la taza.
  - Copiar la mejor matriz en `ROTACION_TRIPOSR`.
  - Fijarla con `tests/integracion/test_orientacion.py`.
- **Producido**:
  - `scripts/calibrar_ejes.py`:
    - reconstruye cada foto una sola vez y guarda la malla en una caché `.npz`, cuyo nombre lleva el SHA-256 de la foto;
    - puntúa las 24 rotaciones con los dos criterios, multiplica los puntajes disponibles y avisa si dos totales empatan;
    - para la silueta, reusa `textura.rasterizar_uv`.
  - `tests/test_calibrar_ejes.py`: 30 pruebas sin pesos. La más importante arma una taza sintética, la lleva a un marco "nativo" con una rotación conocida y comprueba que el script la recupera.
  - `tests/integracion/test_orientacion.py`: la prueba de la taza (IoU ≥ 0,8, sin empate) y la de la botella, que se salta mientras falte la foto.
  - `ROTACION_TRIPOSR` no cambió, porque la calibración confirmó la hipótesis de §6.3. Su docstring dice ahora que está calibrada y con qué datos.
  - La sección 3.6 de `docs/compatibilidad.md`, con la matriz y los puntajes de las 24 rotaciones.
- **Resultado**:
  - Gana `(x, y, z) → (y, z, x)`, con un IoU de 0,8429. La segunda, `(y, −z, −x)`, es la taza dada vuelta y da 0,7825.
  - El asa, que está por encima del centro, desempata arriba y abajo.
  - `to_gradio_3d_orientation` (`(−y, z, −x)`) da 0,4993: espeja el asa.
- **Pendiente**: el criterio (a), porque no hay `tests/datos/botella.jpg` (tarea 3.1). Por eso la 3.6 queda `[ ]` en `tasks.md` y el PR dice `Refs #17`.
- **Verificación**:
  - `CONVERSOR3D_MODELOS=… uv run pytest -m integracion -k orientacion`: 1 en verde (la taza, con los mismos puntajes que la calibración) y 1 omitida (la botella, porque falta la foto).
  - `uv run pytest`: 850 en verde y 1 omitida, que ya lo estaba. No carga pesos.
  - No se corrió `uv build`.
- **Revisión** (`code-review`, Revisor): 4 hallazgos menores, los 4 corregidos:
  - `--siluetas` guardaba los PNG a 256 px aunque `--lado` pidiera otro tamaño;
  - un `.npz` de caché dañado cortaba el script con una traza: ahora se vuelve a producir;
  - sin la foto de la taza, `--siluetas` no hacía nada y no lo decía;
  - a esta entrada le faltaban la revisión y la corrección humana.
- **Corrección humana**: ninguna por ahora.

## 2026-12-07 · Ingeniería inversa (tarea 3.8, REA de TripoSR)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con las skills `rea` (plugin REA 6.10.1) y `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte.
- **Pedido**: tarea 3.8, issue [#19](https://github.com/JustinBr88/conversor3d/issues/19): convertir `model.ckpt` a `model.safetensors` según design §6.10, inspeccionarlo con REA y documentar la arquitectura con formas y parámetros por bloque.
- **Producido**:
  - `scripts/ckpt_a_safetensors.py`: SHA-256 contra `models/triposr/SHA256SUMS`, `torch.load(weights_only=True)` y `--confiar-pickle` solo con el hash correcto (y vuelto a calcular justo antes de `weights_only=False`), tensores contiguos, escritura atómica (temporal, fsync, relectura y `os.replace`) con metadatos de origen, hash y fecha, y relectura con `torch.equal` de claves, formas, dtypes y valores.
  - `models/triposr/model.safetensors` (no versionado): 1 677 171 256 bytes, SHA-256 `d01ec297b6519fc04d8b2e713fdb9cc76b072ec9abe3b57d6ae4bb13e3fae5b8`. `model.ckpt` quedó igual (mismo hash y fecha).
  - `docs/rea_triposr.md`: flujo de datos con formas, parámetros por bloque y detalle de los cinco bloques con pesos, cada dato con su fuente (REA, el `.safetensors`, el código vendorizado y la configuración). Total: 549 tensores y 419 275 628 parámetros, todo F32; el backbone `Transformer1D` es el 78,6 %.
  - `tests/test_ckpt_a_safetensors.py`: 32 pruebas con checkpoints pequeños hechos en la prueba, sin los pesos reales.
  - `docs/entregables/00-indice.md`: el enlace al informe en lugar de "pendiente".
- **Verificación**:
  - Conversión real en 18,7 s: la relectura coincide en los 549 tensores; ningún tensor se clonó; no quedaron temporales.
  - REA (`inspect_model_artifact`, `hash: "full"`): mismo SHA-256, 549 tensores F32, `storage_validation` consistente. Cruce de REA contra el `.safetensors`: 0 diferencias en nombres, formas y dtypes.
  - `uv run pytest`: 849 en verde y 1 omitida, antes de los arreglos de la revisión; después, las 32 del script en verde.
  - Prueba de mutación: sin la relectura fallan 6 pruebas; sin la clonación, 2.
- **Hallazgos**:
  - El checkpoint no tiene tensores con almacenamiento compartido: clonar todos (como dice la línea de `tasks.md`) habría sumado 1,7 GB de RAM sin cambiar el resultado. Se siguió design §6.10, que clona solo los compartidos.
  - El pooler del ViT (`pooler.dense`, 590 592 parámetros) está en el checkpoint pero el código no lo usa.
  - En Windows, `pytest.exe` del entorno lo bloquea el Control de aplicaciones: se usa `python -m pytest`.
- **Revisión** (`code-review`, Revisor): 8 hallazgos, todos menores.
  - Corregidos: la ventana entre el hash y `weights_only=False`; las claves fuera de `state_dict` que se descartaban sin aviso; faltaban pruebas de los caminos de error (se sumaron 3); una afirmación del informe sin verificar sobre los IDs de Evidence; faltaba esta entrada.
  - Documentados: clonar solo los compartidos (informe §1.1 y PR) y la escritura en `models/triposr/`, que autorizan design §6.10 y el encargo.
  - Sin cambios: el ahorro de RAM depende de safetensors 0.8, que el lock fija.
- **Corrección humana**: ninguna por ahora.

## 2026-12-07 · Documentador (tarea 10.5, reconstrucción de las primeras sesiones)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Lo lanzó el Orquestador como sesión aparte, en la ola 2 del 7-dic, en paralelo con 3.6 y 3.8.
- **Pedido**: tarea 10.5, issue [#49](https://github.com/JustinBr88/conversor3d/issues/49), parte del 7-dic: reconstruir las sesiones anteriores al 3-dic, comprobar la cobertura de los PR, preparar un resumen en borrador, revisar, push y PR.
- **Producido**:
  - las cinco entradas reconstruidas;
  - el [resumen en borrador](#resumen), con la tabla de cada PR y su entrada;
  - `tests/test_ai_log.py`: la forma de cada entrada y los enlaces de la tabla de PR, sin red ni pesos;
  - el apartado ai-log del [índice de entregables](entregables/00-indice.md#ai-log), al día.
  - El límite de uso cortó la sesión después de las entradas; se retomó desde su commit.
- **Hallazgos**:
  - Cobertura: los 23 PR de agente fusionados (#1 y #55 a #76) tienen entrada; el encargo decía 18.
  - Al corte `f51c31a` hay 73 commits con `Agente:` y 25 sin trailer. Los 25 los ejecutó un agente: 23 merges de PR, `2b1e5c2` y `fd3226c`. El comando del `CLAUDE.md` los cuenta como humanos.
- **Revisión** (`code-review` en nivel alto, Revisor): 7 hallazgos.
  - Corregidos:
    - la prueba fallaba con paréntesis anidados en un título y con un `## ` dentro de un bloque de código;
    - el resumen atribuía al Director autorizaciones que en varias entradas dio el Orquestador, y decía que ninguna sesión cortada rehizo trabajo, contra lo que dice la 4.3;
    - dos precisiones: la VRAM de Hunyuan3D-2 y quién hizo los commits.
  - Anotado sin corregir, porque es la entrada de otra sesión: la de la 10.1 cierra con "ninguna por ahora", aunque el Director decidió borrar los duplicados.
- **Corrección humana**: ninguna por ahora.

## 2026-12-07 · Desarrollador (tarea 5.2, publicación atómica)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, con las skills `sdd-apply` y `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte, en la ola 1 del 7-dic, en paralelo con 3.5, 4.2 y 10.1.
- **Pedido**: tarea 5.2, issue [#25](https://github.com/JustinBr88/conversor3d/issues/25), con commit, push y PR.
- **Producido**:
  - `conversor3d/exportacion.py`: `exportar` (§6.1 según 0.1; B9), sin tocar las funciones de la 5.1 ni `nombre_seguro`.
    - Serializa en memoria; los textos van como bytes UTF-8 con `\n`.
    - Staging en `.conversor3d-*` dentro de la salida, con `fsync` de cada archivo; respaldo de los homónimos con `copy2`; publicación con `os.replace`.
    - Ante cualquier excepción (también `KeyboardInterrupt`), revierte lo publicado: restaura el respaldo o borra el archivo nuevo.
    - Borra el staging y, si falló, las carpetas que creó y quedaron vacías (B9, extendido a los padres que creó).
    - `ErrorSalida` con la ruta que falló y la causa de `strerror`, sin las rutas del staging. `Archivos` con rutas absolutas (`resolve`).
  - `conversor3d/errores.py`: cuatro detalles `DETALLE_SALIDA_*` para los casos en que la reversión o la limpieza fallan.
  - `tests/test_exportacion.py`: 50 pruebas nuevas (164 en el archivo), con monkeypatch de `_escribir`, `os.fsync`, `os.replace`, `os.remove`, `shutil.rmtree` y `tempfile.mkdtemp`. Valen igual en Windows y en Linux; dos son de un solo sistema (el archivo abierto en Windows y el `chmod 0o555` en POSIX).
- **Decisiones propias** (para el Director):
  - La limpieza no es un `finally` literal. Si un original no se pudo restaurar, el staging **no se borra**: tiene la única copia, y el mensaje dice dónde quedó. Es la única excepción a "nunca queda una carpeta `.conversor3d-*`".
  - La limpieza nunca tapa el error que se propaga: reintenta 3 veces y, si no puede, lo agrega al mensaje.
  - Si la limpieza falla **después** de publicar los cuatro archivos, `exportar` lanza `ErrorSalida` y aclara que se exportaron completos. La alternativa es devolver `Archivos` y dejar la carpeta.
- **Verificación**:
  - `uv sync --locked` y `uv run pytest`: 759 en verde y 2 omitidas.
  - Verificado en este Windows (Python 3.12): `os.open` de una carpeta da `PermissionError` (por eso el `fsync` de la carpeta es "lo mejor posible"); `os.replace` sobre un archivo abierto o de solo lectura da WinError 5; `rmtree` no borra un archivo de solo lectura; `str` del error incluye las rutas del staging.
  - Prueba de mutación a mano: las pruebas mataron los 20 defectos sembrados. La primera pasada dejó vivo "sin B9 tras el staging", y se sumó su prueba.
  - No se corrió `uv build`.
- **Hallazgos**:
  - `copy2` copia el modo: el respaldo de un original de solo lectura queda de solo lectura, y en Windows dejaba la carpeta `.conversor3d-*`. Se resolvió con un manejador `onexc` que quita el atributo.
  - En Windows, publicar sobre un original de solo lectura falla (WinError 5) y se revierte; en Linux se reemplaza.
- **Revisión** (`code-review`, Revisor): 7 hallazgos.
  - Corregidos:
    - **importante**: un Ctrl+C entre un `os.replace` exitoso y su registro dejaba ese archivo sin revertir, y la limpieza borraba su respaldo;
    - `Path.resolve` fuera del `try`: un byte NUL o un bucle de enlaces salía como "error interno";
    - faltaba esta entrada.
  - Aceptados y documentados:
    - la limpieza fallida tras publicar da `ErrorSalida` (lo decide el Director);
    - un enlace simbólico como destino se restaura como archivo común;
    - los respaldos no llevan `fsync`, dentro del límite C1;
    - en POSIX, el manejador de solo lectura cambia el modo de un archivo del staging antes de relanzar.
- **Corrección humana**: ninguna por ahora.

## 2026-12-08 · Documentador (tarea 10.2, arquitectura final y modelo de datos, borrador)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, en una sesión lanzada por el Orquestador.
- **Pedido**: el borrador de la 10.2: diagrama de la arquitectura según lo construido, con lo que falta marcado como "en curso"; design §2 y §2.7 contrastados con el código; y una tabla "original → final" con cada fila verificada.
- **Producido**:
  - `docs/entregables/03-arquitectura-final.{drawio,svg,png}`, generados con un script temporal que no va al repo, y `03-arquitectura-final.md` con los módulos y la tabla.
  - `docs/entregables/04-modelo-datos.md`: diagrama actualizado y cada diferencia con archivo y línea.
  - Enlaces desde `00-indice.md`. La 10.2 queda abierta hasta la versión final, después de la 7.4.
- **Hallazgos**:
  - Dos filas del ejemplo de la tarea no son diferencias contra `02-arquitectura`: el cambio de relieve 2.5D a TripoSR es anterior a ese diagrama, y el MCP nunca estuvo en él.
  - `html_resumen` lista también el aviso de CPU, que design §2.4 pone solo en la cinta: se confirma en la 7.4.
  - `pyproject.toml` todavía declara `conversor3d-mcp` y el extra `[mcp]`, aunque el MCP quedó fuera del plan.
- **Verificación**: las referencias a archivo y línea se tomaron de `main` en `96ff924`; el PNG se revisó a la vista. El `.drawio` no se abrió en draw.io (no está instalado): solo se comprobó que el XML se lee y que los identificadores no se repiten.
- **Corrección humana**: ninguna por ahora.

## 2026-12-08 · Desarrollador (tarea 6.1, pipeline)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. Lo lanzó el Orquestador como sesión aparte, el 8-dic, con la 6.1 como ruta crítica (detrás vienen la 6.2 y la 7.3).
- **Pedido**: tarea 6.1, issue [#27](https://github.com/JustinBr88/conversor3d/issues/27), con commit, push y PR. Reutilizar los módulos que ya estaban y usar el orden del post-proceso que propuso la 4.2, no el de design §5.
- **Producido**:
  - `conversor3d/pipeline.py`:
    - `Dependencias`, `Observador` y `OBSERVADOR_NULO`;
    - `validar_parametros` y `verificar_modelos`;
    - `preparar`, `completar` y `convertir`;
    - `dependencias_reales`, que no importa torch ni rembg al armarse.
    - Solo orquesta: llama a `entrada`, `segmentacion`, `reconstruccion`, `postproceso`, `textura` y `exportacion` sin repetir su lógica.
  - `tests/conftest.py`: `ReconstructorFalso` (malla configurable, campo de color = posición normalizada, demora, registro de llamadas, error inyectable y escenas que se pueden liberar) y `DepsFalsas` (fábricas perezosas que cuentan las cargas, dispositivo `cpu` o `cuda` y archivos faltantes). Los usan también la 6.2, la 7.3 y la 8.1.
  - `tests/test_pipeline.py`: 72 pruebas. Cubren:
    - los escenarios "Parámetro inválido", "Malla vacía", "Pesos faltantes" y "Sin memoria en GPU";
    - el orden de las validaciones y de las etapas, y los avisos en `Resultado`;
    - el horneado con `consultar_color ∘ T⁻¹`, con una rotación distinta de la identidad;
    - el caso de la placa de la 4.2;
    - que importar `pipeline` no carga torch, gradio ni mcp.
- **Desvío de design §5** (aprobado por el Director el 8-dic; design §2.3 y §5 se actualizaron en el mismo PR): el post-proceso va `limpiar → decimar → limpiar → normalizacion → aplicar → float32 → limpiar → normales`, como propuso la 4.2. Con el orden de §5, la prueba de la placa da 0,6669 m en vez de 1,0 m.
- **Decisiones propias** (aprobadas por el Director el 8-dic):
  - Si la última limpieza todavía quita caras (caras que quedan bajo 1e-12 m² al escalar o al redondear), se vuelve a normalizar sobre la malla limpia. Sin eso, una pieza diminuta lejos del objeto dejaba un modelo de 0,0033 m en vez de 0,01.
  - Los campos enteros de `Parametros` no aceptan `1024.0` ni `True`: cada puerta convierte el tipo antes de llamar.
  - `ErrorMemoria` se lanza fuera del `except` y sin encadenar, para que la escena y el volumen se liberen de verdad. El costo es que se pierde la traza original.
  - `Tiempos.carga_modelo` se mide siempre. Con el modelo en caché da microsegundos, no un 0 exacto.
- **Verificación**:
  - `uv run pytest` sobre la 5.2 rebasada (`7cc4ae8`, el mismo árbol que `origin/main`) más los commits de la 6.1: 1017 en verde, 2 omitidas y 3 deseleccionadas (las de `integracion`, que usan los pesos). Sin cargar pesos (RNF-05).
  - ruff (`check` y `format --check`, líneas de 100) limpio en los tres archivos.
  - Prueba de mutación a mano sobre `pipeline.py`: las pruebas mataron 13 de 14 defectos sembrados. El sobreviviente era un chequeo de finitud redundante, que se quitó. La mutación "orden de design §5" sobrevivía al principio, porque la red de seguridad la tapaba; se sumó un espía de `normalizacion` a la prueba de la placa.
  - Corrida manual con `dependencias_reales`, los pesos reales y la foto de la taza (1004×1599), en CPU (sin CUDA). La foto y la salida no se commitearon.
    - En caliente: 65,3 s en total. Recorte 3,5 s, carga del modelo 14,4 s, reconstrucción 42,3 s, simplificación 0,5 s, horneado 4,3 s y exportación 0,3 s. Salen 19 991 triángulos y 0,944 × 1,000 × 0,877 m.
    - La primera corrida en el equipo tardó 107,5 s: el recorte se llevó 40,5 s por la primera importación de rembg, onnxruntime y numba.
    - Las dos corridas dieron los cuatro archivos idénticos byte a byte.
  - No se corrió `uv build`.
- **Hallazgos para la 6.2 y la 7.3**:
  - `preparar` anuncia `etapa("recorte")` antes de validar. Una puerta que no quiera mostrar progreso para un parámetro inválido llama antes a `validar_parametros`, que es barata. `completar` vuelve a validar.
  - Un `gr.Slider` sin `precision=0` puede entregar `float` (Gradio 6.17.3): la 7.3 usa `precision=0` o pasa `int(...)` en `triangulos`, `textura` y `mc_resolucion`.
  - Las puertas tienen que llamar a `activar_offline()` antes de usar las fábricas de `dependencias_reales`, que son las que importan rembg y transformers.
  - La primera conversión de cada proceso paga la carga de rembg dentro de `recorte` (unos 3 s; 40 s en la primera corrida del equipo) y la de TripoSR en `carga_modelo` (unos 14 s). La web puede precargarlos al arrancar.
  - Para las pruebas de las puertas: `deps_falsas(...)` devuelve un `DepsFalsas`; a `convertir` se le pasa `.deps`, y `.cargas` y `.reconstructor.registro` sirven para ver qué pasó. `reconstructor_falso` es la clase.
- **Corrección humana**: ninguna por ahora.

## 2026-12-08 · Desarrollador (tarea 3.7, Colab temprano)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Lo lanzó el Orquestador como sesión aparte.
- **Pedido**: tarea 3.7, issue [#18](https://github.com/JustinBr88/conversor3d/issues/18): `docs/colab.ipynb` con las celdas 1 a 5 de design §6.9 y una prueba de humo en `cuda`, para que lo corra el Director; averiguar en una fuente oficial el Python de Colab; push y PR.
- **Producido**:
  - `docs/colab.ipynb`: GPU y Python, clonado con `REF` como parámetro, foto opcional, instalación sin torch, comprobación de CUDA, modelos y la prueba de humo, que imprime lo que hay que anotar;
  - design §6.9 (el comando de `uv export`) y §12 (la versión de Python);
  - en `tasks.md`, las decisiones del Director sobre la 3.7 y sobre un hallazgo de la 5.2 (#80).
- **Hallazgos**:
  - El runtime por defecto de Colab trae Python 3.13.18 y el proyecto exige `<3.13`. Se escaló al Director sin tocar `pyproject.toml`; hoy el notebook corre con la versión de runtime 2026.07.
  - El `uv export --no-emit-package torch` de design §6.9 dejaba 22 paquetes que solo trae torch; se usa `--prune torch`.
  - `!comando` no detiene "Ejecutar todo" cuando falla, y la instalación editable no se ve en el kernel ya abierto: el notebook usa su propia función y procesos nuevos.
- **Verificación** (sin GPU ni descargas de modelos):
  - en local: la estructura del notebook con un chequeo propio (`nbformat` no está instalado), las celdas que no piden GPU y las guardas;
  - la prueba de humo en CPU, con las comprobaciones de `cuda` cambiadas a `cpu`, sobre `main` en `96ff924` y con los pesos reales en solo lectura: la imagen sintética dio 56 870 vértices y 113 736 caras;
  - **sin correr**: Colab, CUDA y los `pip install`.
- **Revisión** (Revisor): la celda de la foto usaba como ruta la clave que devuelve `files.upload()`. En el código actual de `colabtools` es la ruta completa, pero la documentación solo promete el nombre, y así la prueba de humo no encontraba la foto. Ahora la celda la guarda con ruta absoluta; se probó imitando las dos formas.
- **Corrección humana**: ninguna al notebook. El Director decidió usar el runtime 2026.07 y no admitir Python 3.13 (lo transmitió el Orquestador).

## 2026-12-09 · Desarrollador (revisión de la 6.1, hallazgos menores)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, en la misma sesión de la 6.1. Lo pidió el Orquestador después del merge del #83.
- **Pedido**: corregir los hallazgos 1 a 4 que el Revisor dejó sobre la 6.1 (issue [#27](https://github.com/JustinBr88/conversor3d/issues/27)) en un PR `fix/` aparte. El 5 entró con las decisiones del Director; el 6 (xatlas sin memoria) queda para la 9.6.
- **Producido**:
  - `conversor3d/pipeline.py`:
    - el aviso `pocos_triangulos` y el control de ± 10 % de B6 usan las caras que quedan después de las limpiezas que siguen a `decimar` (`_controlar_triangulos`); si se decimó y las limpiezas dejan el conteo fuera de rango, `ErrorInterno` como en B6;
    - `ErrorMemoria` nombra el dispositivo que se quedó sin memoria: `cpu` para un `MemoryError` de Python o NumPy y para el asignador de CPU de torch, aunque la sesión use CUDA;
    - `preparar` traduce los errores de memoria a `ErrorMemoria` en `cpu`, sin encadenar.
  - `conversor3d/reconstruccion.py`: `dispositivo_sin_memoria`, junto a `es_error_memoria` y con sus mismos textos.
  - `conversor3d/postproceso.py`: `en_tolerancia`, el control de ± 10 % que comparten `decimar` y el pipeline.
  - 25 pruebas nuevas:
    - en `test_pipeline.py`, `MemoryError` al decimar y al exportar, la rama CUDA de `_error_memoria` con un torch falso que cuenta `empty_cache`, la memoria en `preparar`, el aviso con el conteo final y el `ErrorInterno`;
    - en `test_reconstruccion.py` y `test_postproceso.py`, las de `dispositivo_sin_memoria` y `en_tolerancia`.
- **Decisiones propias**:
  - Para el hallazgo 1, `ErrorInterno` y no una segunda decimación: las limpiezas solo quitan caras, así que el conteo solo puede quedar por debajo, y decimar otra vez no lo sube. En el PR queda como decisión pendiente si el Director prefiere entregar el modelo con un aviso.
  - En una sesión CUDA, la caché de CUDA se vacía aunque la memoria agotada sea la RAM: no cuesta nada.
- **Verificación**:
  - `uv run pytest`: 1042 en verde, 2 omitidas y 3 deseleccionadas;
  - la reproducción del Revisor ahora avisa 1 280 triángulos, los mismos del resultado;
  - ruff `check` limpio en los archivos tocados.
- **Revisión** (`code-review`, nivel medium): 5 hallazgos, ninguno bloqueante.
  - Decisiones pendientes para el Director:
    - el `ErrorInterno` del hallazgo 1;
    - design §2.4 y B6 todavía atribuyen el aviso y el error solo a `decimar`.
  - Preexistente, verificado con onnxruntime 1.32.0: `RuntimeException` hereda de `Exception` y no de `RuntimeError`, así que `es_error_memoria` no reconoce una falta de memoria de rembg. Queda para la 9.6, con el hallazgo 6.
  - Menor: el consejo de `ErrorMemoria` en `cpu` es genérico.
  - Esta entrada, que faltaba.
- **Corrección humana**: ninguna por ahora.

## 2026-12-09 · Documentador (tarea 10.7, diapositivas, borrador del contenido)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Lo lanzó el Orquestador como sesión aparte, el 9-dic.
- **Pedido**: tarea 10.7, issue [#51](https://github.com/JustinBr88/conversor3d/issues/51): el borrador del contenido de las diapositivas, con 5 como máximo para 4 minutos. Por cada una, el título, el contenido visible, la imagen, las notas del orador y el tiempo. Las cifras salen del repo, cada una con su fuente en un comentario, y lo que no existe va como pendiente. Sin generar `.pptx` ni PDF y sin instalar nada: el formato lo elige el Director. Commit, push y PR. Después, el Orquestador trasladó la elección del Director («HTML + PDF con Edge», del 9-dic, en la sesión del Orquestador) y pidió sumar al mismo PR el HTML y el PDF.
- **Producido**:
  - `docs/presentacion/diapositivas.md`: las 5 diapositivas (problema y outcome; arquitectura original y final; entregables; AI log y roles; cierre y paso a la demo), con 3:45 en total; las notas suman 462 palabras. Al final, la tabla de cifras con el comando de cada una.
  - `docs/presentacion/diapositivas.html`: las 5 diapositivas a 1920×1080 px, con flechas y barra espaciadora, las notas ocultas (tecla N) y los colores y fuentes de `tokens.css`, sin colores sueltos (algunas medidas son propias de la diapositiva). Las imágenes van por ruta relativa.
  - `docs/presentacion/diapositivas.pdf`: 5 páginas, exportado con Edge headless.
  - La sección «Formato» del `.md` pasó de las tres opciones a lo elegido, con el comando para regenerar el PDF.
  - Esta entrada. La 10.7 queda abierta: faltan las imágenes de la taza, la versión final del diagrama (10.2) y el ensayo cronometrado.
- **Hallazgos**:
  - La imagen `03-arquitectura-final.png` es del 8-dic y todavía dibuja `pipeline.py` y el notebook de Colab como «en curso», aunque ya están en `main` (PR #83 y #82). La diapositiva 2 necesita la versión final de la 10.2.
  - Los 132 commits de `main` tienen como autor a Justin Barrios: lo único que distingue a un agente es el trailer. Hoy 100 llevan `Agente:` y los 32 sin trailer son 30 merges de PR y los 2 previos a la convención. Ningún commit es trabajo escrito a mano, y los 30 PR llevan `agente` y ninguno `humano`. El primer commit manual previsto es el de las fotos de referencia (3.1, abierta). La diapositiva 3 lo dice y deja una nota para el Director.
  - El resumen de este log cortó sus cifras el 7-dic (98 commits, 23 PR, 33 entradas). Hoy son 132, 30 y 39 (sin contar esta). Se recuentan en la 10.5, el 10-dic; la diapositiva 4 ya usa las de hoy.
  - Faltan la foto de la taza (3.1) y una captura del modelo en Blender o en el visor (9.3 o el ensayo). La web (7.3 y 7.4), la CLI (6.2), las mediciones formales (9.1 y 9.2), la verificación (9.7), el README y el CHANGELOG van marcados como pendientes.
- **Verificación**:
  - `uv run pytest` no pudo correr en el worktree: Windows (Control de aplicaciones) bloqueó el `pytest.exe` del entorno nuevo, error 4551. Con el Python del checkout principal: 1016 en verde, 2 omitidas, 3 deseleccionadas y 1 fallida, `test_importar_tsr_system_sin_torchmcubes_imageio_ni_rembg`. Esa prueba exige que `tsr` salga del `vendor/triposr` del propio árbol, y el `_conversor3d.pth` de ese entorno apunta al del checkout principal. Con `PYTHONPATH` en el `vendor/triposr` del worktree, el archivo pasa completo (8 de 8).
  - Cada cifra se recontó con `git log`, `gh` y `rg` sobre `origin/main` en `e31ab5b`; los comandos están en la tabla final del archivo. Los 41 requisitos y 58 escenarios coinciden con el índice de la 10.1.
  - El tiempo es una estimación por palabras (140 por minuto): las notas dan unos 3:18 y el plan suma 3:45. **Sin ensayar con cronómetro.**
  - HTML: las 5 diapositivas a 1920×1080 px en el panel del navegador, las flechas, `#n` y las notas. Un primer PDF salió con 6 páginas por un elemento oculto que seguía ocupando lugar al imprimir; se corrigió y salen 5, de 1440×810 pt (1920×1080 px). El comando de regeneración documentado se probó y da el mismo tamaño.
  - **Sin verificar**: las páginas del PDF como imágenes. No hay `pdftoppm`, el panel del navegador descarga los PDF y el modo auto bloqueó un script de PowerShell con `-ExecutionPolicy Bypass`, que no se rodeó. Se revisó la maquetación de impresión con una copia temporal del HTML (no commiteada) y la estructura del PDF; el Director debe abrir el PDF una vez. Tampoco que los diagramas se lean proyectados: miden 3200×2000 px y el texto interno queda chico.
- **Revisión** (Revisor, vía el Orquestador): sin hallazgos que bloqueen; las cifras coinciden con el repo. Cuatro detalles corregidos: la nota de la diapositiva 2 pasó a futuro, porque la CLI y la web aún no están en `main`; la de la 4 se recortó de 116 a 97 palabras, para dejar holgura en sus 0:50; el `.md` aclara que solo los colores y las fuentes salen de los tokens, y esta entrada ya no cita las tres opciones de formato. El PDF se regeneró.
- **Corrección humana**: ninguna por ahora.

## 2026-12-09 · Desarrollador (tarea 6.2, CLI)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. Lo lanzó el Orquestador como sesión aparte, el 9-dic, con la 6.2 en la ruta crítica: detrás vienen la 6.3 (H3) y la 7.3. La sesión se cortó una vez por el límite de uso y siguió donde había quedado.
- **Pedido**: tarea 6.2, issue [#28](https://github.com/JustinBr88/conversor3d/issues/28), con commit, push y PR: `conversor3d/cli.py` sobre el pipeline de la 6.1, sin tocar `pipeline.py`, y `tests/test_cli.py` con `main(argv, deps)`.
- **Producido**:
  - `conversor3d/cli.py`:
    - `main(argv, deps) -> int`, con los códigos 0, 1 y 2;
    - argparse con las opciones de la spec cli y `--depurar`. La ayuda se genera desde `Parametros()` y `texto_rango`, sin números escritos a mano;
    - `validar_parametros` antes de `activar_offline()` y de `dependencias_reales()`: un rango inválido sale con 2 sin tocar nada;
    - `ObservadorConsola`: `etapa: {etapa}` y `aviso: {texto}` en stderr en el momento, con `flush`;
    - stdout apto para scripts (B18): las cuatro rutas y `triangulos=… dimensiones_m=x,y,z dispositivo=… tiempo_s=…`;
    - `if __name__ == "__main__"`, para `python -m conversor3d.cli`. El entry point de `pyproject.toml` ya apuntaba a `cli:main`.
  - `tests/test_cli.py`: 50 pruebas. Cubren:
    - "Conversión por defecto", "Sin GPU", "Formato no admitido" (BMP y archivo dañado) y "Rango inválido" (los cuatro casos de la spec, más NaN e infinito);
    - cada fila de la tabla de errores (imagen inexistente, sin objeto, pesos faltantes con dobles y con `dependencias_reales`, memoria en CPU y en CUDA, salida no escribible), la malla vacía y los errores de sintaxis de argparse;
    - `--help` con opciones, valores por defecto y rangos, y que la ayuda cambia si cambian `Parametros` o `RANGOS`;
    - que la CLI produce los mismos bytes que `convertir`, que las opciones llegan al pipeline con su tipo y que importar la CLI no carga torch, gradio ni mcp.
  - `tasks.md`: la 6.2 marcada, con la decisión del Director; design §3.4, con la misma decisión.
- **Decisiones propias** (las tres primeras, aprobadas por el Director el 9-dic en la sesión del Orquestador; están en design §3.4):
  - Progreso por etapas en stderr (`etapa: {etapa}`, en el orden de `ETAPAS`), con stdout sin cambios. Design §3.4 limitaba stderr a avisos y errores, y en CPU quedaba casi un minuto sin salida después del aviso de CPU. En la primera versión del PR las etapas no se mostraban; se sumaron con la aprobación.
  - argparse habla en español en lo común (uso, tipo inválido, falta un valor, argumentos que faltan o sobran) y no acepta abreviaturas de opciones (`allow_abbrev=False`).
  - Formato del resumen: las dimensiones van con hasta 6 decimales, sin ceros de más; el tiempo, con 1 decimal.
  - `--depurar` muestra la traza solo de los errores imprevistos: un `ErrorConversor` nunca la muestra (design §2.5).
- **Verificación**:
  - `uv run pytest` completo: 1067 en verde, 2 omitidas y 3 deseleccionadas (las de `integracion`), sobre `e31ab5b` más los commits de la 6.2, sin cargar pesos (RNF-05).
  - ruff (`check`, con E501, y `format --check`; líneas de 100) limpio en los dos archivos.
  - Prueba de mutación a mano sobre `cli.py`: las pruebas mataron los 11 defectos sembrados. Al principio sobrevivía "dimensiones con 2 decimales", porque la icoesfera mide lo mismo en los tres ejes; la prueba de stdout ahora usa un elipsoide con factores irracionales.
  - Corrida manual con `uv run conversor3d taza.jpg --salida …`, los pesos reales (`CONVERSOR3D_MODELOS` apuntando a `models/`, solo lectura) y la foto de la taza, en CPU. La foto y la salida no se commitearon. Código 0, las cuatro rutas y `triangulos=19991 dimensiones_m=0.94449,1,0.877243 dispositivo=cpu tiempo_s=70.3`, con el aviso de CPU en stderr. Es la primera conversión del proceso, con las cargas de rembg y de TripoSR incluidas; las medidas coinciden con las de la 6.1. El glb se recarga con trimesh: 19 991 caras. Una primera corrida se cortó con la sesión, sin dejar archivos.
  - No se corrió `uv build`.
- **Revisión** (Revisor, skill `code-review` en medium): tres hallazgos menores, corregidos. En Windows, un stdout redirigido usa la página de códigos local de forma estricta, y una ruta con caracteres fuera de ella tiraba la CLI con traza y código 1 después de publicar los archivos: ahora esos caracteres salen como escapes. Una tubería cerrada (`| head`) ya no cambia el código 0. Faltaba esta entrada.
- **Hallazgos para la 6.3 y la 7.3**:
  - La 6.3 puede llamar a `main([...])` en proceso o correr `conversor3d` en un subproceso: las dos vías están probadas.
  - Para la paridad de la 7.3, `test_la_cli_produce_los_mismos_archivos_que_el_pipeline` muestra que la CLI no agrega nada a `convertir`: los mismos bytes con los dobles. Basta comparar la web con `convertir`.
  - Con PowerShell, si se canaliza stdout (`| Out-File`), una ruta con tildes puede verse mal según la página de códigos; en la consola se ve bien. `PYTHONUTF8=1` lo evita.
- **Corrección humana**: ninguna por ahora.

## 2026-12-09 · Desarrollador (tarea 7.3, conversión web y paridad)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. Lo lanzó el Orquestador como sesión aparte, el 9-dic, con la 7.3 en la ruta crítica (detrás viene la 7.4, H4). La sesión se cortó una vez por el límite de uso, con el código ya commiteado, y siguió donde había quedado.
- **Pedido**: tarea 7.3, issue [#32](https://github.com/JustinBr88/conversor3d/issues/32), con commit, push y PR: `web.convertir_web` según A21, sin tocar `pipeline.py` ni `cli.py` (había un PR abierto sobre el pipeline, #86) y sin importar gradio en `web.py`; ampliar `tests/test_web.py` y sumar la paridad CLI/web a `tests/test_cli.py`.
- **Producido**:
  - `conversor3d/web.py`:
    - `ObservadorCola`: pone cada etapa y cada aviso en una `queue.SimpleQueue` como eventos, y no repite la etapa en curso;
    - `convertir_web`: sin foto da "Primero elige una foto"; valida los parámetros antes de anunciar etapas; llama a `activar_offline()`; corre `preparar` en el generador y emite la etapa `recorte`, sus avisos y `EventoRecorte`; después corre `completar` en un `Thread` y emite cada etapa y cada aviso en el momento, hasta `EventoListo` o `EventoFallo`;
    - nunca lanza: un `ErrorConversor` da su mensaje y la etapa en curso; otra excepción da "error interno (Tipo)", con la traza solo en el registro (`logging`, logger `conversor3d.web`).
  - `tests/test_web.py`: 29 pruebas nuevas. Cubren:
    - "Vista del recorte": cuando llega `EventoRecorte`, el reconstructor todavía no se cargó ni se usó, y la imagen es la de `preparar`;
    - las etapas en el orden de `ETAPAS`, la secuencia completa sin avisos y que los avisos llegan en su etapa y son los de `Resultado`;
    - que los eventos llegan en el momento: con `codificar` en pausa, la etapa y el aviso de CPU ya salieron;
    - cada fila de la tabla de errores (imagen inexistente, sin objeto, pesos faltantes, malla vacía, memoria, salida no escribible, error imprevisto en `preparar` y en `completar`): un solo `EventoFallo` al final, con mensaje y etapa, sin escenas vivas ni hilos sueltos;
    - sin foto, los parámetros fuera de rango y los enteros que llegan como `float`;
    - cerrar el generador a mitad de camino espera al hilo.
  - `tests/test_cli.py`: el escenario "Paridad con doble de prueba" (mismos nombres y triángulos, posiciones a 1e-6 en el glb y en el obj, textura idéntica píxel a píxel y, además, los mismos bytes) y que la CLI y la web anuncian las mismas etapas y avisos, en el mismo orden.
  - `tasks.md`: la 7.3 marcada.
- **Decisiones propias**:
  - `convertir_web` anuncia `recorte` antes de llamar a `preparar`, que también la anuncia; `ObservadorCola` no repite la etapa en curso. Si no, el recorte en curso no se vería mientras dura, y la primera conversión del proceso tarda ahí unos 40 s por la carga de rembg (hallazgo de la 6.1).
  - Los enteros que llegan como `1000.0` pasan a `int`; uno con decimales (`1500.5`) o un `bool` llegan tal cual a `validar_parametros`, que los rechaza: la web no redondea a escondidas (guía §8). `dimension_max` pasa a `float`, como en la CLI.
  - Si el generador se cierra antes del final, espera a que termine el hilo de `completar`: así la cola de Gradio no empieza otra conversión con esta en curso (design §3.3). La conversión abandonada llega al final y publica sus archivos. El hilo es `daemon`, para que Ctrl+C cierre la app.
  - La decisión 0.5 no se activó: la textura de la web y la de la CLI son idénticas píxel a píxel (xatlas es determinista, `docs/compatibilidad.md`, 1.6).
- **Verificación**:
  - `uv run pytest` completo: 1098 en verde, 2 omitidas y 3 deseleccionadas (las de `integracion`); después de los arreglos de la revisión, `test_ai_log`, `test_web` y `test_cli` otra vez: 211 en verde, sobre `0903b71` más los commits de la 7.3, sin cargar pesos (RNF-05). En el worktree, `uv run` funcionó sin el bloqueo 4551.
  - ruff `check` (E501 a 100, F, B) limpio en las líneas nuevas; quedan dos E501 previos en `tests/test_web.py`, de la 7.2.
  - Sin corrida manual con los pesos reales: la web con Gradio es de la 7.4.
- **Revisión** (Revisor, skill `code-review` en medium): 5 hallazgos menores, ninguno bloqueante. Se corrigieron el docstring del módulo, que seguía diciendo que la conversión "llega después", cuatro líneas de más de 100 caracteres y la falta de esta entrada y de la marca en `tasks.md`. Los dos de concurrencia quedan como hallazgos para la 7.4.
- **Hallazgos para la 7.4**:
  - `convertir_web(ruta, triangulos, textura, dimension_max, deps=..., salida=...)` acepta lo que entregan `gr.File` (ruta en texto o `None`), `gr.Slider`, `gr.Radio` y `gr.Number` tal cual: no hace falta `precision=0`.
  - Cada evento se traduce en componentes: `EventoEtapa` → `html_etapas(etapa)`; `EventoAviso` → `gr.Warning` (o la cinta, si es el de CPU); `EventoRecorte` → el medallón; `EventoListo` → visor, resumen, descargas y `html_etapas(None, completa=True)`; `EventoFallo` → `html_cinta("error", mensaje)` y `html_etapas(None, fallida=etapa)`. Con `etapa=None` (sin foto o parámetro inválido) no hay nodo que marcar.
  - Si Gradio cierra el generador al cancelar, `close()` espera en `hilo.join()` hasta que termina `completar` (cerca de un minuto en CPU). Hay que verificar desde qué hilo lo cierra Gradio: si es el del bucle de eventos, la interfaz se congela mientras tanto.
  - La traza de un error imprevisto sale por `logging` (logger `conversor3d.web`); sin configuración, Python la escribe en stderr.
  - `app.py` también tiene que llamar a `activar_offline()` antes de importar gradio. `convertir_web` la vuelve a llamar, pero eso no alcanza para la importación de gradio.
- **Corrección humana**: ninguna por ahora.

## 2026-12-09 · QA (tarea 6.3, primera conversión real)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Lo lanzó el Orquestador como sesión aparte. La sesión se cortó una vez por el límite de uso y siguió donde había quedado.
- **Pedido**: tarea 6.3, issue [#29](https://github.com/JustinBr88/conversor3d/issues/29), con commit, push y PR: la prueba "CLI sin red", la corrida manual de la taza en frío y en caliente, y sus anotaciones en `docs/`, sin tocar `pipeline.py` ni `cli.py`.
- **Producido**:
  - `tests/integracion/test_cli_sin_red.py`: `main` sobre la taza con los pesos reales y `sin_red`. Comprueba el código 0, las etapas, los cuatro archivos (y solo esos), stdout, y recarga todo con trimesh y Pillow: base en y = 0, dimensión mayor de 1,0 m y la altura como dimensión mayor. Suma un espía sobre `sin_red`, porque `main` atrapa cualquier excepción y una biblioteca podría tragarse el bloqueo.
  - `docs/mediciones.md` y `docs/compatibilidad.md`, secciones 6.3.
  - `tasks.md`: la 6.3 queda **sin marcar**, con la nota de lo que falta (la botella y la tercera foto, de la 3.1).
- **Hallazgos**:
  - La taza convierte en 56 a 111 s en frío y 49 s en caliente; con la PC saturada, 239 s. No supera los 5 min.
  - El modelo queda inclinado de 20° a 25° hacia la cámara (ya visto en la 3.5) y no apoya plano, y la boca sale tapada. La inclinación quedó como decisión del Director.
  - La malla exportada tiene 6 aristas abiertas y 3 no variedad; las specs no piden que sea estanca.
  - No se encontraron errores en `pipeline.py` ni en `cli.py`.
- **Verificación**:
  - `uv run pytest -m integracion` con los pesos reales: 3 en verde y 1 omitida (la botella).
  - `uv run pytest`: 1067 en verde, 2 omitidas y 4 deseleccionadas.
  - Un intento de conexión que alguien se traga queda anotado por el espía (prueba temporal, no commiteada).
  - La foto de la taza se usó como copia local, sin commitearla.
- **Revisión** (skill `code-review` en medium, en la misma sesión): tres hallazgos, corregidos. El principal: un modelo boca abajo pasaba la comprobación "de pie"; ahora la prueba exige que el interior claro quede arriba.
- **Corrección humana**: ninguna por ahora.

## 2026-12-09 · Documentador (tarea 10.4, CHANGELOG, borrador)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con un subagente de lectura web para comprobar el formato. Lo lanzó el Orquestador como sesión aparte, el 9-dic.
- **Pedido**: tarea 10.4, issue [#48](https://github.com/JustinBr88/conversor3d/issues/48): el borrador de `CHANGELOG.md` (Keep a Changelog 1.1.0) con `0.1.0`, `0.2.0` y `1.0.0` sin publicar, solo con lo que sale del repo; commit, push y PR. Después, el Orquestador trasladó las decisiones del Director y pidió quitar el MCP del proyecto en el mismo PR.
- **Producido**:
  - `CHANGELOG.md`, con corte en `main` (`2f6539e`): la 1.0.0 agrupada por componente, con la autoría de cada PR y la lista de lo que falta, y las dos versiones de planificación.
  - La 10.4 queda abierta: faltan la fecha, los PR posteriores al corte y subir la versión a `1.0.0`.
  - En el segundo pedido: fuera de `pyproject.toml` el comando `conversor3d-mcp`, el extra `[mcp]` y `mcp` del grupo dev; `uv.lock` regenerado con `uv lock --offline` (12 paquetes menos y ninguno nuevo); corregidos el README y los comentarios que daban el MCP por existente. En el CHANGELOG entraron además el #87 y el #89 (corte en `c482615`) y los enlaces a las etiquetas.
- **Hallazgos**:
  - `5e7dc65` termina con `Agente: Orquestador`, pero una línea en blanco lo separa de `Co-Authored-By`. Git no lo lee como trailer, y el comando del `CLAUDE.md` lo da como humano. Después apareció el mismo caso en `1eefdaf` (#89). El recuento de la 10.5 tiene que contar los dos como de agente.
  - `pyproject.toml` declaraba el comando `conversor3d-mcp`, pero `conversor3d/mcp_server.py` no existía. `docs/licencias.md` todavía lista el extra: lo ajusta la 9.5, que lo completa contra el lock.
  - La página en español de Keep a Changelog deja los tipos de cambio en inglés; aquí se traducen y se anota la equivalencia.
- **Verificación**:
  - Un script temporal comparó el archivo con `gh pr list` y `git log`: los 35 PR fusionados y el #88 figuran una vez cada uno, la autoría de las 36 líneas coincide con los commits de su PR y no hay enlaces locales rotos.
  - Las cifras de specs y tareas de 0.1.0 y 0.2.0 se contaron sobre `2b1e5c2`, `fd3226c` y `af212ef`.
  - `uv run pytest` completo, con el entorno sincronizado sin `mcp`: 1092 en verde, 2 omitidas y 3 deseleccionadas, sobre la base `2f6539e` (sin el código del #87 ni del #89).
- **Revisión** (Revisor, skill `code-review` en medium, en la misma sesión): 5 hallazgos menores. Se corrigieron 3: un docstring que omitía a `web.convertir_web`, la línea del #88 en el CHANGELOG y las cifras de esta entrada. Quedan `docs/licencias.md`, que todavía lista el extra (9.5), y el README, que dice que no convierte (ya estaba; 10.3).
- **Corrección humana**: el Director aprobó, el 9-dic en la sesión del Orquestador (que lo transmitió), la 0.2.0 como estaba, crear las tres etiquetas con la v1.0.0 y quitar el comando y el extra del MCP. Sacar además `mcp` del grupo dev lo pidió el Orquestador, porque ningún archivo lo importa: amplía lo que aprobó el Director. E1 y E2 siguen pendientes.

## 2026-12-09 · QA (tarea 9.1, mediciones en CPU)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Lo lanzó el Orquestador como sesión aparte.
- **Pedido**: tarea 9.1, issue [#38](https://github.com/JustinBr88/conversor3d/issues/38), con commit, push y PR: `scripts/medir.py` con sus pruebas, la medición de la taza a 1024 px en el i7 y su registro en `docs/`.
- **Producido**:
  - `scripts/medir.py`: en frío (3 procesos nuevos) y en caliente (un proceso, tras un calentamiento), tiempo por etapa con un observador del pipeline, pico de RAM con psutil y de VRAM con torch si hay CUDA, carga de la PC y metas. Deja `medicion.json` y `medicion.md`, para que la 9.2 lo corra igual en Colab.
  - `tests/test_medir.py`: la lógica con `deps_falsas`, sin pesos.
  - `docs/mediciones.md`, sección 9.1, y la 9.1 marcada en `tasks.md`.
- **Hallazgos**:
  - La taza cumple la meta: 66,2 s en frío (69,2 s de reloj) y 56,0 s en caliente, con un pico de RAM de 4,09 GiB.
  - La primera conversión de un `.venv` recién creado tardó 325,7 s, por encima de la meta. Con la caché de numba vacía, `import rembg` tarda 53,3 s contra 2,8 s. Queda como decisión pendiente del Director.
  - El shell del agente tiene `PYTHONDONTWRITEBYTECODE=1`, que hace más lento cada arranque en frío. La medición que vale se repitió sin esa variable en sus procesos. Los tiempos de tareas anteriores tomados por agentes pueden tener el mismo sesgo (sin verificar).
  - El modo automático bloqueó una consulta sobre el origen de esa variable. No se buscó por otra vía: la medición no la necesitaba.
- **Verificación**:
  - `uv run pytest`: 1142 en verde, 2 omitidas y 4 deseleccionadas.
  - Las cifras de la sección 9.1 se contrastaron con los JSON de las dos pasadas.
  - La foto de la taza se usó desde otro worktree, sin copiarla al repo ni commitearla.
- **Revisión** (skill `code-review` en medium, en la misma sesión, antes de medir): cinco hallazgos menores, corregidos.
- **Corrección humana**: ninguna por ahora.

## 2026-12-09 · Desarrollador (tarea 7.4, app.py y H4)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. Lo lanzó el Orquestador como sesión aparte, el 9-dic, para llegar a H4: la web convierte una foto de punta a punta. El contexto se compactó una vez y la sesión siguió donde había quedado.
- **Pedido**: tarea 7.4, issue [#33](https://github.com/JustinBr88/conversor3d/issues/33), con commit, push y PR. Lo pedido:
  - `app.py` en Gradio 6.17.3, conectado a `convertir_web`;
  - pruebas sin pesos con `deps_falsas`;
  - una corrida real con la taza en el navegador integrado;
  - revisar lo que dejó abierto la 7.3: qué pasa al cancelar y si quedan temporales en `salida/`.
- **Producido**:
  - `app.py`:
    - arranque en el orden de design §6.7. Primero `activar_offline()` y después `import gradio`. `cargar_estilo` arma el tema con `tema.construir_tema` y el CSS con `tokens.css + app.css`; sin `tokens.css`, o con un defecto, usa `gr.themes.Base()` y lo avisa en la consola. Siguen `gr.Blocks(analytics_enabled=False)`, la cola de 1 con Convertir en `concurrency_limit=1`, y `launch(server_name="127.0.0.1", share=False, allowed_paths=[salida], theme=…, css=…, footer_links=[])`;
    - la pared de losas de la maqueta con componentes de Gradio. Tiene el cuenco `gr.File` con su copia y su ficha (A13), los tres ajustes, el medallón y el visor `Model3D`. Suma los cinco controles de la vista, la veta, el resumen y los cuatro `DownloadButton`;
    - `traducir` lleva cada evento de `convertir_web` a cambios por nombre de región, que se prueban sin navegador. Con la misma forma: `al_cargar`, `al_subir`, `al_vaciar`, `elegir_otra_foto`, `al_cambiar_ajuste` y `mover_camara`. `advertir` es `gr.Warning` con título "Aviso" y el texto escapado;
    - `Conversiones`: las conversiones van de a una y cancelar no congela la interfaz (ver Decisiones).
  - `conversor3d/web.py`, sin gradio: `HTML_VACIO`, `html_en_curso`, `texto_paso`, `html_ficha`, `html_anuncio`, `texto_para_persona` y `texto_listo`.
  - `app.css`: el titular, la cinta de CPU, los controles de la vista y el medallón van donde los pone la maqueta. Suma la ficha de la foto y `.otra-foto.hidden`.
  - `tests/test_app.py`, con 43 casos:
    - los escenarios "Valores por defecto" (sin `mc_resolucion` ni `foreground_ratio`), "Pesos faltantes al arrancar" (la ruta, sin traza y sin cargar nada), "Vista del recorte", "Resultado", "PC sin GPU", "Sin objeto" e "Imagen muy grande";
    - la traducción de cada evento;
    - la cola de 1 y el cierre a mitad de conversión: `close()` vuelve en menos de 1 s y la siguiente espera a la abandonada;
    - `cargar_estilo` sin `tokens.css`, con un defecto y sin `app.css`;
    - los argumentos de `launch` y los controles de la vista;
    - en un proceso aparte, que `HF_HUB_OFFLINE` ya vale `1` cuando `app` pide gradio.
  - `tests/test_web.py`: 15 casos de los textos nuevos.
  - Documentos:
    - la guía §10 anota el desvío A13 (decisión 0.3), los controles con nombre en texto y dónde van los avisos;
    - `docs/compatibilidad.md` llena la fila V8 y suma dos hallazgos de Gradio;
    - `tasks.md` marca la 7.4.
- **Decisiones propias**:
  - **Cancelar sin congelar.** Gradio 6.17.3 cierra el generador desde el hilo de su bucle de eventos: `SyncToAsyncIterator.aclose` llama a `iterator.close()`. Ahí `convertir_web` espera a `completar`, así que la interfaz se habría congelado hasta un minuto. `Conversiones` cierra `convertir_web` en un hilo `daemon` y un candado mantiene las conversiones de a una. Si llega otra mientras termina la abandonada, Convertir dice "Esperando a que termine la conversión anterior".
  - **El medallón siempre montado.** Con `visible=False`, Gradio no llegaba a mostrar el recorte. Ahora solo cambia su valor, y `app.css` lo oculta cuando no hay imagen.
  - **Los controles de la vista con nombre en texto.** `gr.Button` no acepta `aria-label`, así que no llevan los íconos de la maqueta. La pista baja a su propia línea para no tapar el medallón.
  - **Los avisos emergentes.** Llevan el título "Aviso" (el de Gradio dice "Warning"). El texto va escapado porque Gradio lo muestra como HTML.
  - **La cámara inicial** es (90°, 75°, 2,2 × la dimensión mayor): de frente y un poco desde arriba. **El pie** va sin los enlaces de Gradio (`footer_links=[]`).
- **Verificación**:
  - `uv run pytest` completo: 1180 en verde, 2 omitidas y 3 deseleccionadas (las de `integracion`), sin cargar pesos (RNF-05). Después de los últimos cambios (`advertir` y el largo de las líneas) se volvieron a correr `test_app`, `test_web`, `test_tema` y `test_ai_log`. ruff (E501 a 100, F, B) queda limpio en `app.py` y `tests/test_app.py`.
  - Corrida real con `uv run python app.py`, los pesos de `models/` y CPU sin CUDA, en el navegador integrado a 1440×900:
    - "Resultado" con `taza.jpg`: 19 991 triángulos y 0,94 × 1,00 × 0,88 m. Tardó 3 min 8 s en frío y 1 min 18 s en caliente. El medallón apareció a los 6 s y el modelo a los 78 s, de frente;
    - "PC sin GPU": la cinta de CPU arriba a la izquierda, y la conversión termina;
    - "Sin objeto" con un PNG transparente: "No se encontró un objeto en la foto", el nodo del recorte en rojo y "Elegir otra foto";
    - "Imagen muy grande" con una foto de 6000×4000: el aviso "Imagen reducida: 6000×4000 → 4096×2731", y la conversión termina (19 993 triángulos en 1 min 9 s);
    - cancelar: al recargar la pestaña a mitad de conversión, el servidor sigue respondiendo (unos 15 ms). La conversión abandonada termina y publica sus archivos, y la siguiente la espera. No quedan carpetas `.conversor3d-*` en `salida/`.
  - Durante la sesión, el Director convirtió una foto propia en la misma app: 20 000 triángulos en 1 min 27 s, en CPU.
- **Revisión** (Revisor, skill `code-review` en medium): 6 hallazgos menores, ninguno bloqueante.
  - Corregidos dos: "Elegir otra foto" dejaba el recorte de la conversión fallida en el medallón, y esta entrada decía "pendiente".
  - Quedan como están tres:
    - un fallo antes de la primera etapa borra el modelo en vista, a propósito: si no, la cinta de error queda encima del modelo;
    - `al_cargar` pregunta el dispositivo en cada carga, que es barato después del primer import de torch;
    - una conversión que espera a la abandonada no tiene tiempo límite (riesgo bajo; ver el PR).
  - Para la 7.5 (V7): el medallón se oculta con `:has()`, que Firefox soporta desde la 121.
- **Hallazgos para la 7.5**:
  - V1: el `gr.File` entrega la ruta de su caché con el nombre original (`taza.jpg`). Falta comparar el SHA-256.
  - V3 y V4: en `listo`, `#convertir` tiene la clase `secondary` y el `DownloadButton` del `.glb` la clase `primary`.
  - V7: Gradio oculta un componente con la clase `hidden`, y un `display` propio de `app.css` le gana. Pasó con "Elegir otra foto" y se corrigió con `.otra-foto.hidden`.
  - V8: cumple (fila llena en `docs/compatibilidad.md`).
  - V10: el anuncio `aria-live` es un `gr.HTML` que Gradio vuelve a crear en cada cambio; hay que probar si el lector de pantalla lo lee. El nombre accesible del cuenco queda en inglés ("Click to upload or drop files"), aunque el texto visible sale en español.
  - La rueda del mouse sobre el visor acerca el modelo y no mueve la página.
  - El cuenco muestra el nombre, el peso y el botón "Limpiar" de Gradio. El slider trae un botón "Reset to default value", en inglés.
  - Un `DownloadButton` vacío usa `disabled`, no `aria-disabled`.
  - Con Ctrl+C durante la exportación puede quedar una carpeta `.conversor3d-*` en `salida/` (límite C1): no se probó.
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · Documentador (tarea 10.2, arquitectura final y modelo de datos)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, sin subagentes. Antes del PR, la skill `code-review` en `low` sobre el diff: sin hallazgos. La sesión empezó el 10-dic (lectura del código) y se retomó el 12-dic.
- **Pedido**: el Orquestador pidió cerrar la 10.2: actualizar el diagrama y el modelo de datos a lo construido, corregir lo que el Revisor marcó en el #81 y marcar la tarea. El 12-dic sumó que el diagrama se lea bien en una diapositiva de 1920×1080.
- **Producido**:
  - `docs/entregables/03-arquitectura-final.{drawio,svg,png}`, rehechos en 1920×1080 con letra de 19 px como mínimo. Los genera un script que no va al repo (SVG y draw.io, y el PNG con Edge sin ventana), que falla si un texto no entra o si falta un módulo de `conversor3d/`;
  - `03-arquitectura-final.md` y `04-modelo-datos.md` sin la marca de borrador, con los números de línea de `8dce5ae`;
  - el índice de entregables y la 10.2 marcada en `tasks.md`.
- **Hallazgos**:
  - `scripts/medir.py` define su propia `Medicion`, con los mismos campos que la de `tipos.py`, que solo usan las pruebas. No se tocó: queda documentado en `04`.
  - El notebook de Colab hace una prueba de humo, no la conversión completa (9.2), y la compatibilidad del `.glb` (9.3) sigue pendiente. Por eso el diagrama no dibuja el glTF Validator ni Blender como verificación hecha.
  - El diagrama original se generó el 2-dic y se commiteó el 3 (`fd3226c`): la tabla dice las dos fechas.
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · Documentador (tarea 10.3, README)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Lo lanzó el Orquestador como sesión aparte: empezó el 10-dic y la retomó el 12-dic.
- **Pedido**: tarea 10.3, issue [#47](https://github.com/JustinBr88/conversor3d/issues/47): el `README.md` completo, con los comandos probados en este equipo, sin conversiones reales y con poco consumo de cupo.
- **Producido**:
  - `README.md`: qué hace y qué no, instalación con el calentamiento de rembg, CLI, web, salidas, tiempos, límites, uso sin internet, Colab, pruebas, proceso y licencia.
  - La 10.3 marcada en `tasks.md`, con la salvedad del clon limpio.
- **Hallazgos**:
  - En el `.venv` nuevo del worktree, Control de aplicaciones de Windows bloquea `conversor3d.exe` (os error 4551), también en un reintento. `uv run python -m conversor3d.cli` funciona, y el lanzador del checkout principal también. Si en la PC de la demo se recrea el entorno, hay que probarlo antes.
  - El Colab todavía no se ejecutó en una GPU (3.7 abierta) y el README lo dice.
  - El marcador `validador` está declarado, pero ninguna prueba lo usa (5.3 fuera del calendario): el README no lo menciona.
  - El repositorio no tiene un archivo de licencia propio.
- **Verificación**:
  - `uv run pytest`: 1200 en verde, 2 omitidas y 4 deseleccionadas.
  - Probados: `uv sync --locked`, el calentamiento (65 s), `--help` de la CLI y de `obtener_modelos.py`, los códigos de salida 1 y 2, `app.py` (responde en `127.0.0.1:7860`, sin enlace público) y el `git log` de la convención.
  - No ejecutados: `obtener_modelos.py` (descarga los modelos), una conversión real, `pytest -m integracion` (solo se listaron sus pruebas), el Colab y la instalación en un clon limpio.
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · QA (tareas 9.5 y 9.7, licencias y verificación contra specs)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5. Sesión aparte, lanzada por el Orquestador.
- **Pedido**: el 10-dic, la 9.5 completa (instalación limpia y licencias finales). El 12-dic, el Orquestador transmitió el recorte aprobado por el Director ("Lo esencial"): licencias sin clon limpio, y la 9.7 como tabla corta en el mismo PR.
- **Producido**:
  - `docs/licencias.md` final: versiones del lock, sin `mcp` ni `pydantic` como directas, transitivas (incluidas las 20 que solo se instalan en Linux) y E1 y E2 como **decisión pendiente**;
  - `openspec/changes/conversor-2d-3d/verify-report.md`: los 58 escenarios con evidencia: 40 cumplen, 5 parciales, 3 pendientes y 10 recortados;
  - `tasks.md` marca la 9.5 y la 9.7, con la nota del alcance reducido.
- **Hallazgos**:
  - En Linux, `torch` arrastra bibliotecas de NVIDIA; 13 paquetes no declaran licencia en PyPI.
  - `tsr` ya no importa `huggingface_hub`.
- **Verificación**:
  - El 10-dic, antes del recorte: clon de `8dce5ae` en una carpeta temporal y `uv sync --locked --offline` sin errores en 30 s (91 paquetes, desde la caché de uv, uv 0.11.32, CPython 3.12.13). La carpeta se borró.
  - El 12-dic, en el worktree (`8dce5ae`): `uv run --offline --locked conversor3d --help` termina con código 0.
  - La suite, una vez en el worktree: 1200 en verde, 2 omitidas y 4 deseleccionadas. Corrió con `python -m pytest`, porque el Control de aplicaciones de Windows bloqueó `pytest.exe` (error 4551).
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · QA y Desarrollador (tarea 7.5, verificaciones V1–V10)

- **Herramienta y modelo**: Claude Code (app de escritorio). Lo lanzó el Orquestador como sesión aparte: empezó el 10-dic con Claude Opus 5.5, que leyó la tarea y el código y se cortó antes de verificar, y siguió el 12-dic con Claude Sonnet 5.5.
- **Pedido**: tarea 7.5, issue [#34](https://github.com/JustinBr88/conversor3d/issues/34), con commit, push y PR, y el alcance reducido que aprobó el Director el 12-dic (transmitido por el Orquestador):
  - como máximo dos conversiones reales, y solo 1440×900;
  - corregir solo lo que rompería la demo y anotar lo demás;
  - una captura 1920×1080 del modelo en el visor para las diapositivas, sin la foto original.
- **Producido**:
  - `docs/compatibilidad.md` §7.5: las diez verificaciones, lo corregido, lo conocido, las diferencias con la maqueta y dos decisiones pendientes;
  - en `app.py` y `app.css`, con pruebas: V2 ("Vista inicial" tras arrastrar), V5 (dimensión fuera de rango junto al campo) y el desplazamiento oculto de la losa del modelo;
  - `docs/presentacion/img/web-modelo-en-visor.png`;
  - `tasks.md` marca la 7.5.
- **Verificación**: `uv run pytest`: 1210 en verde, 2 omitidas y 4 deseleccionadas (las de `integracion`), sin cargar pesos. Dos conversiones reales de `taza.jpg`: una en el navegador integrado a 1440×900 y otra en Edge sin ventana a 1920×1080, con un script propio no versionado.
- **Revisión** (Revisor, skill `code-review` en low): sin hallazgos.
- **Aprendido**:
  - el visor de Gradio solo aplica `camera_position` si cambia respecto de la última que recibió;
  - con `minimum`/`maximum`, `gr.Number` rechaza el valor antes de la función, con un aviso en inglés;
  - en Edge sin GPU, la animación de la veta frenó mucho la conversión, así que las capturas headless se hacen con las animaciones apagadas.
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · Documentador (tarea 10.6, temas de laboratorio)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, con la skill `code-review` (rol Revisor). Lo lanzó el Orquestador como sesión aparte.
- **Pedido**: tarea 10.6, issue [#50](https://github.com/JustinBr88/conversor3d/issues/50): mapear los 16 temas del curso a tareas, PR y archivos, sin inflar la cobertura.
- **Producido**:
  - `docs/entregables/05-temas-laboratorio.md`: 3 temas aplicados (10, 13 y 16), 6 parciales (5, 7, 8, 9, 11 y 12) y 7 no aplicados (1, 2, 3, 4, 6, 14 y 15).
  - La fila en `00-indice.md` y la marca de la 0.6. La 10.6 queda sin marcar: los aplicados no llegan a la mayoría y no se escaló antes del 9-dic.
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · Orquestador (licencias E1 y E2, y licencia MIT)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5.
- **Pedido**: registrar las tres decisiones de licencias que el Director aprobó en la sesión del Orquestador ("Sí, las recomendadas").
- **Producido**:
  - `LICENSE` (MIT, a nombre del Director) y su declaración en `pyproject.toml` y en el README;
  - `docs/licencias.md`, la spec `calidad` y `tasks.md`: E1 y E2 resueltas con la opción 1;
  - `verify-report.md`: "Inventario de licencias" pasa de parcial a cumple, y quedan 41 cumplen, 4 parciales, 3 pendientes y 10 recortados.
- **Verificación**: pruebas de documentos en el equipo; la instalación con el `pyproject.toml` nuevo la comprueba el CI.
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · Desarrollador (skill combinar-ai-log, tema 9)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5, en la sesión del Orquestador.
- **Pedido**: sumar una skill propia del proyecto para cubrir el tema 9 de los laboratorios. Lo aprobó el Director el 12-dic, a propuesta del Orquestador.
- **Producido**:
  - `.claude/skills/combinar-ai-log/`: la skill y su script, que une este log cuando dos ramas agregan entradas en paralelo;
  - `tests/test_skill_ai_log.py`: doce pruebas, una con un conflicto real en un repositorio git temporal;
  - `docs/entregables/05-temas-laboratorio.md`: el tema 9 pasa de parcial a aplicado, y quedan 4 aplicados, 5 parciales y 7 no aplicados.
- **Verificación**: las pruebas se escribieron antes que el script y fallaron por su ausencia; con el script, pasan.
- **Revisión** (Revisor, agente de contexto limpio, Claude Sonnet 5.5): pidió corregir. La comprobación final comparaba el resultado consigo mismo, así que el script duplicaba una entrada que estuviera en las dos ramas y perdía una que un lado hubiera borrado, siempre con salida 0. Se agregaron las cuatro pruebas que lo muestran y ahora se niega en los dos casos.
- **Aprendido**: el primer script miraba un solo lado del merge. Con varias entradas nuevas en `main` no encontraba una inserción única y había que invocarlo con los lados invertidos. Este prueba los dos y, si ninguno sirve, se niega a escribir.
- **Corrección humana**: ninguna por ahora.

## 2026-12-12 · Documentador (tareas 10.7 y 10.8, diapositivas y guion de la demo)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Sonnet 5.5, en una sesión lanzada por el Orquestador.
- **Pedido**: actualizar las cinco diapositivas sin cambiar el diseño aprobado, escribir el guion de la demo, regenerar el PDF y revisarlo, con commit y PR, sin correr conversiones.
- **Producido**:
  - `docs/presentacion/diapositivas.{md,html,pdf}`: tiempos de la 9.1, diagrama final, cifras de `main` en `e4c7363`, una corrección humana concreta y los límites; 3:45 estimados;
  - `docs/presentacion/img/web-visor.png`, recorte de la captura al visor;
  - `docs/presentacion/guion-demo.md`: antes de salir, demo de 3 minutos, plan B y preguntas probables;
  - `tasks.md`: 10.7 y 10.8 anotadas y sin marcar, porque faltan los ensayos del Director.
- **Verificación**: las 5 páginas del PDF, vistas como imágenes con la API de PDF de Windows; el perfil temporal de Edge quedó sin cuentas; los comandos de cifras, probados.
- **Aprendido**:
  - cuatro commits del Orquestador tienen la línea `Agente:` en un párrafo aparte y git no la cuenta como trailer;
  - `taza.jpg` y una carpeta de salida propia no están ignoradas por git: el guion escribe en `salida\`.
- **Corrección humana**: ninguna por ahora.

## 2026-12-14 · Orquestador (cierre de la v1.0.0)

- **Herramienta y modelo**: Claude Code (app de escritorio), Claude Opus 5.5. Coordinó sesiones aparte con Opus 5.5 y Sonnet 5.5.
- **Pedido**: entre el 8 y el 14 de diciembre, coordinar lo que faltaba, fusionar los PR con el CI en verde y revisión, y cerrar la v1.0.0.
- **Producido**:
  - los merges de los PR #77 a #99;
  - `CHANGELOG.md`, el resumen de este archivo y la versión `1.0.0` en `pyproject.toml`, `conversor3d/__init__.py` y `uv.lock`;
  - `docs/presentacion/conversor3d-presentacion.pptx` y su PDF, que el Director pidió el día de la entrega.
- **Decisiones del Director**: el 10-dic corrió el congelamiento de las 12:00 a la tarde. El 12-dic redujo la verificación a lo esencial, cerró como "no planeadas" las cinco tareas recortadas, resolvió E1, E2 y la licencia MIT, y renovó hasta la v1.0.0 el permiso para fusionar. El 14-dic aprobó el cierre.
- **Errores propios**:
  - fusionó el #80 sin ver que el cuerpo traía una decisión pendiente; desde entonces se busca ese texto antes de cada merge;
  - cinco commits perdieron la marca de rol por una línea en blanco entre los trailers (`5e7dc65`, `1eefdaf`, `9a94bc7`, `190d95c` y `72935a6`).
- **Aprendido**: unir este archivo a mano en cada merge no escala. Primero hubo un script provisorio, que puso las entradas antes del resumen, y después la skill `combinar-ai-log`, con pruebas.
- **Revisión** (Revisor, agente de contexto limpio, Claude Sonnet 5.5): las cuentas cierran; encontró líneas viejas en el índice de entregables y que faltaba el PR de cierre en el CHANGELOG. Corregido.
- **Pendiente**: 10.9 (archivar el cambio SDD) se pospuso, porque los entregables y la presentación enlazan a esa ruta.
- **Corrección humana**: el Director corrigió la fecha de entrega, que era el 14-dic y no el 16, y pidió la presentación en PowerPoint en lugar de HTML.

<!-- Las entradas nuevas van antes de este resumen. -->

## Resumen

Los commits y los PR son los de la etiqueta `v1.0.0` (2026-12-14), con el PR de cierre incluido. Las sesiones son las entradas de este archivo.

### Sesiones por rol

56 entradas. Una entrada puede nombrar varios roles en su título, así que la columna suma más.

| Rol | Entradas |
|---|---|
| Desarrollador | 26 |
| Orquestador | 12 |
| Documentador | 10 |
| Explorador | 4 |
| QA | 4 |
| Analista | 3 |
| Arquitecto | 3 |
| Ingeniería inversa | 2 |
| Planificador | 2 |
| Revisor | 1 |

El Revisor casi no figura en los títulos porque trabaja dentro de las sesiones: 30 entradas nombran la skill `code-review`.

### Commits: humano o agente

```bash
git log v1.0.0 --format="%h %s [%(trailers:key=Agente,valueonly,separator=)]"
```

| Grupo | Commits |
|---|---|
| Con `Agente:` y `Co-Authored-By` | 146 |
| Sin trailer: merges de PR | 47 |
| Sin trailer: `2b1e5c2` y `fd3226c` | 2 |
| Con la marca mal puesta: `5e7dc65`, `1eefdaf`, `9a94bc7`, `190d95c` y `72935a6` | 5 |
| **Total** | **200** |

- Por rol: Desarrollador 81, Orquestador 26, Documentador 23, QA 8, Explorador 3, Arquitecto 2, Analista 1, Ingeniería inversa 1 y Planificador 1.
- Por modelo: Claude Opus 5.5 en 92 y Claude Sonnet 5.5 en 54.
- **Los 54 sin trailer legible no son trabajo hecho a mano.** El comando los da como humanos, pero los ejecutó un agente: los dos primeros commits son anteriores a la convención, los merges los corrió el Orquestador con `gh`, con la cuenta del Director, y en los otros cinco falló el formato.
- Ningún commit lo hizo una persona. El Director aportó las decisiones, las aprobaciones y las correcciones de la tabla de más abajo.

### PR

47 PR fusionados, todos con la etiqueta `agente`; ninguno `humano` ni cerrado sin fusionar. El Director dio el visto bueno a los merges de #1 y de #55 a #65. Desde el #66 rige la excepción 0.9 (g), que renovó el 12-dic hasta la v1.0.0; los PR que tocaban una decisión suya esperaron su respuesta, salvo el #80, que se fusionó por un descuido.

```bash
gh pr list --state merged --label agente --limit 100
```

| PR | Qué trae | Entradas |
|---|---|---|
| [#1](https://github.com/JustinBr88/conversor3d/pull/1) | Planificación v2: maqueta, diseño y tareas | [3-dic](#2026-12-03--orquestador-y-analista), [4-dic](#2026-12-04--arquitecto-diseño-de-interfaz-y-revisor), [5-dic](#2026-12-05--orquestador-arquitecto-y-planificador) |
| [#55](https://github.com/JustinBr88/conversor3d/pull/55) | 1.1, plantillas e issues | [Orquestador](#2026-12-05--orquestador-merge-issues-y-plantillas) |
| [#56](https://github.com/JustinBr88/conversor3d/pull/56) | 1.3, entorno uv | [Desarrollador](#2026-12-05--desarrollador-tarea-13-entorno-uv) |
| [#57](https://github.com/JustinBr88/conversor3d/pull/57) | 1.4, CI | [Desarrollador](#2026-12-05--desarrollador-tarea-14-ci) |
| [#58](https://github.com/JustinBr88/conversor3d/pull/58) | 1.2, licencias y ruedas | [Explorador](#2026-12-05--explorador-tarea-12-licencias-y-ruedas) |
| [#59](https://github.com/JustinBr88/conversor3d/pull/59) | 2.1, tipos y errores | [Desarrollador](#2026-12-05--desarrollador-tarea-21-tipos-errores-y-base-de-pruebas) |
| [#60](https://github.com/JustinBr88/conversor3d/pull/60) | 2.3, entrada de imagen | [Desarrollador](#2026-12-05--desarrollador-tarea-23-entrada-de-imagen) |
| [#61](https://github.com/JustinBr88/conversor3d/pull/61) | 2.4, segmentación | [Desarrollador](#2026-12-05--desarrollador-tarea-24-segmentación-e-imagen-preparada) |
| [#62](https://github.com/JustinBr88/conversor3d/pull/62) | 2.2, modelos locales | [Desarrollador](#2026-12-05--desarrollador-tarea-22-modelos-locales) |
| [#63](https://github.com/JustinBr88/conversor3d/pull/63) | 1.6, determinismo de xatlas | [Explorador](#2026-12-05--explorador-tarea-16-determinismo-de-xatlas) |
| [#64](https://github.com/JustinBr88/conversor3d/pull/64) | 1.5, cierre de las fases 1 y 2 | [Orquestador](#2026-12-05--orquestador-fases-1-y-2-en-paralelo-merges-y-tarea-15) |
| [#65](https://github.com/JustinBr88/conversor3d/pull/65) | Recalendario al 10-dic | [Orquestador](#2026-12-06--orquestador-recalendario-al-10-dic) |
| [#66](https://github.com/JustinBr88/conversor3d/pull/66) | 4.1, limpieza y decimación | [Desarrollador](#2026-12-06--desarrollador-tarea-41-limpieza-y-decimación) |
| [#67](https://github.com/JustinBr88/conversor3d/pull/67) | 3.3, obtener los modelos | [Desarrollador](#2026-12-06--desarrollador-tarea-33-obtener-modelos) |
| [#68](https://github.com/JustinBr88/conversor3d/pull/68) | 3.2, vendorizar TripoSR | [Desarrollador](#2026-12-06--desarrollador-tarea-32-vendorizar-triposr) |
| [#69](https://github.com/JustinBr88/conversor3d/pull/69) | 3.4, contratos de reconstrucción | [Desarrollador](#2026-12-06--desarrollador-tarea-34-contratos-de-reconstrucción-e-isosuperficie) |
| [#70](https://github.com/JustinBr88/conversor3d/pull/70) | 7.2, regiones HTML | [Desarrollador](#2026-12-06--desarrollador-tarea-72-regiones-html-de-la-web) |
| [#71](https://github.com/JustinBr88/conversor3d/pull/71) | 7.1, tema de Gradio | [Desarrollador](#2026-12-06--desarrollador-tarea-71-tema-desde-tokenscss) |
| [#72](https://github.com/JustinBr88/conversor3d/pull/72) | 5.1, serialización | [Desarrollador](#2026-12-06--desarrollador-tarea-51-serialización-glb-obj-mtl-y-png), [Orquestador](#2026-12-06--orquestador-ola-2-tras-el-límite-de-uso-merges-de-34-72-71-y-51) |
| [#73](https://github.com/JustinBr88/conversor3d/pull/73) | 4.3, UV y horneado | [Desarrollador](#2026-12-06--desarrollador-tarea-43-uv-y-horneado), [Orquestador](#2026-12-06--orquestador-ola-2-tras-el-límite-de-uso-merges-de-34-72-71-y-51) |
| [#74](https://github.com/JustinBr88/conversor3d/pull/74) | 10.1, índice de entregables | [Documentador](#2026-12-07--documentador-tarea-101-mapeo-de-las-specs-a-los-nombres-del-profesor) |
| [#75](https://github.com/JustinBr88/conversor3d/pull/75) | 4.2, normalización y validación | [Desarrollador](#2026-12-07--desarrollador-tarea-42-normalización-normales-y-validación-final) |
| [#76](https://github.com/JustinBr88/conversor3d/pull/76) | 3.5, adaptador de TripoSR | [Desarrollador](#2026-12-07--desarrollador-tarea-35-adaptador-triposr-y-primera-malla-real) |
| [#77](https://github.com/JustinBr88/conversor3d/pull/77) | 3.6, calibración de ejes | [Desarrollador](#2026-12-07--desarrollador-tarea-36-calibración-de-ejes) |
| [#78](https://github.com/JustinBr88/conversor3d/pull/78) | 10.5, primeras sesiones reconstruidas | [Documentador](#2026-12-07--documentador-tarea-105-reconstrucción-de-las-primeras-sesiones) |
| [#79](https://github.com/JustinBr88/conversor3d/pull/79) | 3.8, REA de TripoSR | [Ingeniería inversa](#2026-12-07--ingeniería-inversa-tarea-38-rea-de-triposr) |
| [#80](https://github.com/JustinBr88/conversor3d/pull/80) | 5.2, publicación atómica | [Desarrollador](#2026-12-07--desarrollador-tarea-52-publicación-atómica) |
| [#81](https://github.com/JustinBr88/conversor3d/pull/81) | 10.2, arquitectura (borrador) | [Documentador](#2026-12-08--documentador-tarea-102-arquitectura-final-y-modelo-de-datos-borrador) |
| [#82](https://github.com/JustinBr88/conversor3d/pull/82) | 3.7, notebook de Colab | [Desarrollador](#2026-12-08--desarrollador-tarea-37-colab-temprano) |
| [#83](https://github.com/JustinBr88/conversor3d/pull/83) | 6.1, pipeline | [Desarrollador](#2026-12-08--desarrollador-tarea-61-pipeline) |
| [#84](https://github.com/JustinBr88/conversor3d/pull/84) | 10.7, diapositivas (borrador) | [Documentador](#2026-12-09--documentador-tarea-107-diapositivas-borrador-del-contenido) |
| [#85](https://github.com/JustinBr88/conversor3d/pull/85) | 6.2, CLI | [Desarrollador](#2026-12-09--desarrollador-tarea-62-cli) |
| [#86](https://github.com/JustinBr88/conversor3d/pull/86) | 6.1, hallazgos de la revisión | [Desarrollador](#2026-12-09--desarrollador-revisión-de-la-61-hallazgos-menores) |
| [#87](https://github.com/JustinBr88/conversor3d/pull/87) | 7.3, conversión web | [Desarrollador](#2026-12-09--desarrollador-tarea-73-conversión-web-y-paridad) |
| [#88](https://github.com/JustinBr88/conversor3d/pull/88) | 10.4, CHANGELOG (borrador) | [Documentador](#2026-12-09--documentador-tarea-104-changelog-borrador) |
| [#89](https://github.com/JustinBr88/conversor3d/pull/89) | 6.3, primera conversión real | [QA](#2026-12-09--qa-tarea-63-primera-conversión-real) |
| [#90](https://github.com/JustinBr88/conversor3d/pull/90) | 9.1, mediciones en CPU | [QA](#2026-12-09--qa-tarea-91-mediciones-en-cpu) |
| [#91](https://github.com/JustinBr88/conversor3d/pull/91) | 7.4, `app.py` | [Desarrollador](#2026-12-09--desarrollador-tarea-74-apppy-y-h4) |
| [#92](https://github.com/JustinBr88/conversor3d/pull/92) | 10.2, arquitectura final | [Documentador](#2026-12-12--documentador-tarea-102-arquitectura-final-y-modelo-de-datos) |
| [#93](https://github.com/JustinBr88/conversor3d/pull/93) | 10.3, README | [Documentador](#2026-12-12--documentador-tarea-103-readme) |
| [#94](https://github.com/JustinBr88/conversor3d/pull/94) | 9.5 y 9.7, licencias y verificación | [QA](#2026-12-12--qa-tareas-95-y-97-licencias-y-verificación-contra-specs) |
| [#95](https://github.com/JustinBr88/conversor3d/pull/95) | 7.5, verificaciones de la web | [QA y Desarrollador](#2026-12-12--qa-y-desarrollador-tarea-75-verificaciones-v1v10) |
| [#96](https://github.com/JustinBr88/conversor3d/pull/96) | 10.6, temas de laboratorio | [Documentador](#2026-12-12--documentador-tarea-106-temas-de-laboratorio) |
| [#97](https://github.com/JustinBr88/conversor3d/pull/97) | Skill `combinar-ai-log` | [Desarrollador](#2026-12-12--desarrollador-skill-combinar-ai-log-tema-9) |
| [#98](https://github.com/JustinBr88/conversor3d/pull/98) | E1, E2 y licencia MIT | [Orquestador](#2026-12-12--orquestador-licencias-e1-y-e2-y-licencia-mit) |
| [#99](https://github.com/JustinBr88/conversor3d/pull/99) | 10.7 y 10.8, presentación | [Documentador](#2026-12-12--documentador-tareas-107-y-108-diapositivas-y-guion-de-la-demo) |
| [#100](https://github.com/JustinBr88/conversor3d/pull/100) | 10.4 y 10.5, cierre de la v1.0.0 | [Orquestador](#2026-12-14--orquestador-cierre-de-la-v100) |

### Correcciones y decisiones del Director

Las que cambiaron el rumbo; las aprobaciones de commits, PR y merges están en cada entrada.

| Fecha | Qué decidió o corrigió |
|---|---|
| 30-nov | Eligió "2.5D + objeto 360°" y no solo el relieve, y amplió RNF-06 a licencias permisivas |
| 1-dic | **Cambió el objetivo**: de un relieve 2.5D a un modelo 3D utilizable, que no es para impresión 3D |
| 2-dic | Frenó al agente, que estaba trabajando sobre otro proyecto |
| 3-dic | Eligió marcar los commits de agente con un trailer y sumó el servidor MCP como opcional |
| 4-dic | Tras ver la primera maqueta, pidió pasarla por herramientas contra el diseño genérico |
| 5-dic | Aceptó las opciones recomendadas de la Fase 0, adelantó la fecha tope al 10-dic y pidió sesiones en paralelo |
| 6-dic | Aprobó los recortes de la 0.9 (el MCP queda fuera, entre otros) y decidió no cambiar todavía los nombres de archivo del OBJ: lo prueba la 9.3 en Blender |
| 7-dic | Mandó borrar las copias duplicadas de `docs/entregables/` |
| 9-dic | Aprobó que el orden del post-proceso se aparte del diseño (6.1) y que se quite el comando del servidor MCP, y eligió HTML y PDF para las diapositivas |
| 12-dic | Redujo la verificación a lo esencial, cerró las cinco tareas recortadas, resolvió E1 y E2, y eligió MIT para el código |
| 14-dic | Corrigió la fecha de entrega (14 y no 16), pidió la presentación en PowerPoint y aprobó cerrar la v1.0.0 |

- 43 de las 56 entradas cierran con "ninguna" o "pendiente". En muchas, el commit, el push y el PR venían autorizados en el encargo, y no se registró una corrección posterior. Una de ellas, la de la 10.1, sí tuvo una decisión del Director: figura en sus hallazgos y en la tabla de arriba.
- Siguen abiertas: las fotos de referencia (3.1), Colab con GPU (3.7 y 9.2), y Blender y glTF Validator (9.3).

### Lecciones

1. **Cerrar el objetivo antes de escribir código.** El cambio del 1-dic obligó a rehacer documentos, no código.
2. **Verificar en la fuente y en el código instalado.** Así aparecieron el renombre de `FastMCP` a `MCPServer`, que `setup-uv` ya no publica etiquetas mayores, que rembg rechaza modelos fuera de `U2NET_HOME` y que scikit-image deja las normales hacia adentro por defecto.
3. **Una prueba vale si falla cuando debe.** Varias tareas sembraron defectos a mano, y en 2.4, 3.4 y 5.1 la primera versión de las pruebas dejó pasar alguno.
4. **Paralelizar exige cuidar la unión.** El merge `union` borró cierres de entradas de este log sin avisar; ahora lo detecta `tests/test_ai_log.py`.
5. **La marca de autoría tiene que existir antes del primer commit y cubrir los merges.** Si no, la ausencia de trailer no prueba que haya trabajado una persona.
6. **El límite de uso es parte del plan.** Cortó sesiones el 5, el 6, el 7, el 10 y el 12-dic; se retomaron desde su rama o su worktree.
7. **Quien escribe no aprueba.** La skill `combinar-ai-log` tenía sus ocho pruebas en verde y aun así podía duplicar o perder una entrada. Lo encontró un Revisor que no había visto cómo se hizo.
