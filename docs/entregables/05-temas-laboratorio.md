# Temas de laboratorio

Los 16 temas de Tópicos Especiales II (Prof. Regis Rivera, grupo 1GS242) frente a lo que hay en este repositorio al 12 de diciembre de 2026 (tarea 10.6).

- **Aplicado**: se usó o se construyó en este proyecto, y hay algo que se puede abrir y mostrar.
- **Parcial**: hay algo real del tema, pero falta una parte que el tema pide.
- **No aplicado**: no hay registro en el repositorio. Haberlo hecho en su laboratorio no cuenta acá.

## Resumen

| Estado | Cantidad | Temas |
|---|---|---|
| Aplicado | 4 | 9, 10, 13 y 16 |
| Parcial | 5 | 5, 7, 8, 11 y 12 |
| No aplicado | 7 | 1, 2, 3, 4, 6, 14 y 15 |

Los aplicados **no llegan a la mayoría**: son 4 de 16, y con los parciales, 9 de 16.

**Cómo usar IA con multiagentes para acelerar el ciclo sin sacrificar calidad.** La respuesta de este proyecto es dar a cada agente un rol y una tarea acotada, correr varios en paralelo, cada uno en su worktree, y no dejar la calidad en manos de la velocidad: especificación antes del código, pruebas, CI obligatorio y revisión antes del merge, con una persona que fija el alcance y aprueba lo que sale hacia afuera.

## Aplicados

| # | Tema | Tarea y PR | Qué abrir y mostrar | Matiz |
|---|---|---|---|---|
| 9 | Agent Skills (skill reutilizable) | 10.6; el procedimiento se usó antes, con un script provisorio, en los PR [#93](https://github.com/JustinBr88/conversor3d/pull/93) a [#96](https://github.com/JustinBr88/conversor3d/pull/96) | La skill propia [`combinar-ai-log`](../../.claude/skills/combinar-ai-log/SKILL.md), su [script](../../.claude/skills/combinar-ai-log/scripts/combinar_ai_log.py) y sus [pruebas](../../tests/test_skill_ai_log.py), que corren en el CI | Une el AI log cuando dos ramas agregan entradas a la vez. Se ordenó como skill el 12-dic, después de repetir el procedimiento en cuatro PR. El flujo usó además skills de terceros: `sdd-*`, `code-review` y `rea` |
| 10 | CLI Agent (Claude Code) | Las tareas con código; por ejemplo, la 6.2 ([#85](https://github.com/JustinBr88/conversor3d/pull/85)) | El campo «Herramienta y modelo» de cada entrada del [AI log](../ai-log.md) y los [trailers de los commits](../../CLAUDE.md#commits-humano-vs-agente) | Se usó Claude Code **en la app de escritorio**, no en la terminal. Es el mismo agente: recibe un objetivo, lee el repo, ejecuta comandos, edita y commitea |
| 13 | Spec-Driven Development | Planificación y fase 0 ([#1](https://github.com/JustinBr88/conversor3d/pull/1)) | [Exploración](../../openspec/changes/conversor-2d-3d/exploration.md), [propuesta](../../openspec/changes/conversor-2d-3d/proposal.md), [specs](../../openspec/changes/conversor-2d-3d/specs/), [diseño](../../openspec/changes/conversor-2d-3d/design.md) y [tareas](../../openspec/changes/conversor-2d-3d/tasks.md). Una cadena completa: el requisito sin red de la [spec calidad](../../openspec/changes/conversor-2d-3d/specs/calidad/spec.md) y su [prueba de integración](../../tests/integracion/test_cli_sin_red.py) | La verificación contra specs (9.7) entró con [#94](https://github.com/JustinBr88/conversor3d/pull/94) y deja escenarios parciales; el cambio no se archivó (10.9) |
| 16 | Flujo de tres agentes (Planificador, Implementador, Revisor) con MCP, PR y CI | Planificación y 6.1 ([#83](https://github.com/JustinBr88/conversor3d/pull/83) → [#86](https://github.com/JustinBr88/conversor3d/pull/86)) | Los [roles](../../CLAUDE.md#roles); el [Planificador](../ai-log.md#2026-12-05--orquestador-arquitecto-y-planificador); el Revisor con [subagentes de contexto fresco](../ai-log.md#2026-12-04--arquitecto-diseño-de-interfaz-y-revisor) y sus [hallazgos sobre la 6.1, corregidos en otro PR](../ai-log.md#2026-12-09--desarrollador-revisión-de-la-61-hallazgos-menores); el [CI](../../.github/workflows/ci.yml), check obligatorio para fusionar | En muchas tareas el Revisor fue la skill `code-review` **en la misma sesión** que escribió el código. Los MCP (Context7 y REA) fueron fuentes de datos, no el canal entre los agentes. Desde la [decisión 0.9 (g)](../../openspec/changes/conversor-2d-3d/tasks.md#fase-0-decisiones-del-director-sdd-apply-no-las-ejecuta-sin-él), el Orquestador fusiona los PR en verde y revisados sin esperar al Director |

## Parciales

| # | Tema | Qué hay | Qué falta |
|---|---|---|---|
| 5 | Local + privado (modelo abierto en la propia computadora, con Ollama) | TripoSR y u2net corren en la PC (6.3 y 7.4, [#89](https://github.com/JustinBr88/conversor3d/pull/89) y [#91](https://github.com/JustinBr88/conversor3d/pull/91)). [`app.py`](../../app.py) escucha en 127.0.0.1, sin enlace público ni analítica; [`activar_offline`](../../conversor3d/modelos.py) desactiva las descargas de Hugging Face; la [prueba de integración](../../tests/integracion/test_cli_sin_red.py) convierte una foto sin salir de la máquina (no corre en el CI) | **No se usó Ollama** ni un modelo local para programar: Claude Code trabaja en la nube. La excepción de privacidad es el [notebook de Colab](../colab.ipynb): la foto que se sube ahí va a Google. Falta la prueba con la red deshabilitada (9.4) |
| 7 | Servidor MCP en Python, probado con MCP Inspector | Un servidor propio especificado y diseñado ([spec](../../openspec/changes/conversor-2d-3d/specs/servidor-mcp/spec.md) y [design §6.11](../../openspec/changes/conversor-2d-3d/design.md#611-servidor-mcp-punto-13-rf-11-opcional)). Sí se **consumieron** servidores MCP: REA (3.8, [#79](https://github.com/JustinBr88/conversor3d/pull/79), [informe](../rea_triposr.md)) y [Context7](../ai-log.md#2026-12-05--orquestador-arquitecto-y-planificador) | El servidor **no se construyó ni se probó con MCP Inspector**: la [fase 8](../../openspec/changes/conversor-2d-3d/tasks.md#fase-8-servidor-mcp-opcional-rf-11-55-h-fuera-del-plan-por-09-a) quedó fuera por la decisión 0.9 (a) |
| 8 | Agente con agent loop y herramientas | El desarrollo lo hicieron agentes que leen, ejecutan, editan y llaman herramientas, con [roles definidos](../../CLAUDE.md#roles) y su trabajo en el [AI log](../ai-log.md) | Se **usó** el agent loop de Claude Code; no se programó uno. El producto no tiene ningún agente ni LLM |
| 11 | Prompt injection: ataques directos e indirectos, y defensas por capas | Límites por capas a lo que un agente puede hacer: [ninguna acción hacia afuera sin el visto bueno del Director](../../CLAUDE.md#ramas-issues-y-prs), `main` solo por PR con el check `pytest` obligatorio (1.5) y un [CI](../../.github/workflows/ci.yml) de solo lectura con las acciones fijadas por SHA | **No se diseñó ni se probó ningún ataque**. Cargar los pesos con `weights_only=True` y SHA-256 ([script](../../scripts/ckpt_a_safetensors.py), [adaptador](../../conversor3d/reconstruccion.py)) es otra defensa: frena código ejecutable en un archivo manipulado, no texto que un LLM obedezca como instrucción. El producto no tiene LLM; la superficie está en lo que leen los agentes (issues, páginas y salidas de herramientas) |
| 12 | Agente cloud: issue → rama → Pull Request | El circuito issue → rama → PR en casi todo el proyecto; por ejemplo, issue [#19](https://github.com/JustinBr88/conversor3d/issues/19) → [#79](https://github.com/JustinBr88/conversor3d/pull/79) (3.8) e issue [#22](https://github.com/JustinBr88/conversor3d/issues/22) → [#73](https://github.com/JustinBr88/conversor3d/pull/73) (4.3) | Fueron [sesiones **locales**, cada una en su worktree](../ai-log.md#2026-12-05--orquestador-fases-1-y-2-en-paralelo-merges-y-tarea-15), no un agente en la nube sobre una copia remota del repo |

## No aplicados

| # | Tema | Motivo | Lo más parecido que hay |
|---|---|---|---|
| 1 | Autocompletado con IA dentro del editor | No hay registro de sugerencias en línea: los agentes entregaron tareas completas | Nada comparable |
| 2 | Programación con un chat web | No hay registro: el trabajo fue con un agente con acceso al repo, sin copiar y pegar desde un chat en el navegador | Las conversaciones con Claude Code, que sí actúa sobre los archivos |
| 3 | Editor con IA | No hay registro de un editor con IA | Claude Code, que es un agente y no un editor |
| 4 | Web Builder (Bolt.new y similares) | La interfaz se escribió en el repo, no en una plataforma que genere y aloje el proyecto | La [maqueta HTML](../diseno/interfaz/index.html) y la app de Gradio |
| 6 | RAG básico (fragmentos, embeddings y Top-k) | El proyecto no tiene fragmentos, embeddings de texto ni recuperación Top-k | Los agentes consultaron documentación con Context7, pero ese flujo no es del proyecto |
| 14 | IA dentro de un flujo de automatización (n8n) | No se usó n8n ni hay un modelo dentro de una automatización | El [CI de GitHub Actions](../../.github/workflows/ci.yml) automatiza las pruebas, sin IA adentro |
| 15 | Decisiones tipadas frente a un LLM generativo | El producto no toma decisiones con un LLM ni se compararon los dos enfoques | Nada comparable |

El nombre del tema 3 sale de la guía del laboratorio 4: la guía del laboratorio 3 no está disponible.
