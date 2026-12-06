# conversor3d: instrucciones del proyecto

Proyecto semestral de Tópicos Especiales II (UTP FISC 1GS-242). Convierte el objeto principal de **una foto** en un **modelo 3D utilizable** (Blender, motores de juego, web/AR) con TripoSR y post-proceso propio. No es para impresión 3D.

- Fuente de verdad: `openspec/changes/conversor-2d-3d/` (exploration → proposal → specs → design → tasks).
- Lo que ya está en `models/` es de solo lectura; se pueden agregar carpetas de pesos nuevas.
- Idioma de docs, specs, issues y PRs: español. Código (identificadores) en español, como en las specs.

## Roles

El humano dirige; los agentes ejecutan con un rol definido. Cada rol trabaja con su skill de SDD cuando la hay.

| Rol | Quién | Hace | Skill |
|-----|-------|------|-------|
| Director | Justin Barrios (humano) | Decide el alcance, aprueba specs, diseño y PRs, hace el merge | — |
| Orquestador | Claude (sesión principal) | Coordina fases, delega, resume y pide decisiones | — |
| Explorador | agente | Investiga opciones y verifica datos en fuentes oficiales | `sdd-explore` |
| Analista | agente | Escribe requisitos y escenarios | `sdd-propose`, `sdd-spec` |
| Arquitecto | agente | Diseño técnico, modelo de datos, API | `sdd-design` |
| Planificador | agente | Desglose en tareas e issues | `sdd-tasks` |
| Desarrollador | agente | Implementa tareas con pruebas | `sdd-apply` |
| Revisor | agente | Revisa el diff de cada PR | `code-review` |
| QA | agente | Verifica contra specs, corre pruebas y mediciones | `sdd-verify` |
| Ingeniería inversa | agente | Analiza la arquitectura del modelo con REA (MCP) | `rea` |
| Documentador | agente | README, CHANGELOG, AI log, diagramas | — |

## Commits: humano vs. agente

Decisión del Director (2026-12-03), pedida por la guía del profesor ("commits identificables: humano, agente"). **Es una excepción, válida solo en este repo, a la regla global de no atribuir commits a la IA.**

- Formato [Conventional Commits](https://www.conventionalcommits.org/): `tipo(alcance): descripción`, asunto en inglés e imperativo, como los commits existentes. Tipos: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`.
- **Commit de agente**: termina con estos dos trailers, en este orden, separados del cuerpo por una línea en blanco:

  ```
  feat(postproceso): add quadric decimation to target triangle count

  Agente: Desarrollador
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```

  `Agente:` lleva uno de los roles de la tabla. Si la sesión usa otro modelo, el `Co-Authored-By` nombra ese modelo.
- **Commit humano**: sin trailers.
- Para listarlos: `git log --format="%h %s [%(trailers:key=Agente,valueonly,separator=)]"` (vacío = humano).
- Un agente commitea solo cuando el Director lo pide o lo aprueba.

## Ramas, issues y PRs

- `main` recibe cambios **solo por PR**, y el merge lo hace el Director. Desde el 2026-12-04 GitHub lo hace cumplir, con la protección de rama:
  - PR obligatorio con 0 aprobaciones, también para administradores;
  - sin force push ni borrado;
  - conversaciones resueltas.

  Desde el 2026-12-05 también exige el check `pytest` del CI (tarea 1.5).
- **Excepción temporal** (decisión 0.9 (g) de `tasks.md`, aprobada el 2026-12-06): mientras dure el plan con fecha tope del 10-dic, el Orquestador fusiona los PR que tengan el CI en verde y la revisión del Revisor. Los PR que tocan una decisión del Director (licencias, descargas, recortes o alcance) esperan su visto bueno.
- Una rama por issue: `tipo/<nro-issue>-<slug>` (p. ej. `feat/12-decimacion`). Las ramas de planificación previas a los issues usan `docs/<slug>`.
- Cada PR enlaza su issue (`Closes #N`), dice qué requisitos (RF/RNF) cubre y cómo se probó. Etiqueta `agente` o `humano` según quién lo escribió; el PR de agente termina con la línea de atribución de Claude Code.
- El CI (GitHub Actions con `uv run pytest`) debe pasar antes del merge.
- Ninguna acción hacia afuera (crear el repo remoto, push, abrir PR, comentar) sin el visto bueno del Director.

## AI log

Toda sesión de agente que deje un commit o un artefacto suma una entrada en `docs/ai-log.md`: fecha, rol, herramienta y modelo, qué se pidió, qué se produjo y qué corrigió el humano.

## Pruebas

- `uv run pytest` no carga los pesos de TripoSR: usa un reconstructor de prueba y mallas sintéticas (RNF-05).
- Las pruebas que necesitan el modelo real se marcan aparte y no corren en el CI.
