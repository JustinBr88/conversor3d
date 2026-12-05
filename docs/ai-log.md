# AI Development Log

Registro de cada sesión de agente que dejó un commit o un artefacto (regla del `CLAUDE.md` del repo).

- **Rol**: uno de la tabla de roles del `CLAUDE.md`.
- **Herramienta y modelo**: con qué se hizo.
- **Corrección humana**: qué decidió o corrigió el Director (Justin Barrios).

Las sesiones anteriores al 2026-12-03 están pendientes de reconstruir desde el historial: los artefactos SDD v1 están en `2b1e5c2` y el replanteo v2 en `fd3226c`.

---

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
