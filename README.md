# conversor3d

Convierte el objeto principal de **una foto** en un **modelo 3D utilizable** (Blender, motores de juego, web y AR) con TripoSR y un post-proceso propio. No está pensado para impresión 3D.

Proyecto semestral de Tópicos Especiales II (UTP FISC 1GS-242).

> **En desarrollo.** Todavía no convierte imágenes: por ahora solo están el entorno, las pruebas y la planificación. La fuente de verdad del diseño es [`openspec/changes/conversor-2d-3d/`](openspec/changes/conversor-2d-3d/). Este README se completa en la tarea 10.3.

## Instalación

Requiere [uv](https://docs.astral.sh/uv/). El proyecto usa Python 3.12 (lo fija `.python-version`).

```bash
uv sync --locked
```

Para incluir el servidor MCP opcional: `uv sync --locked --extra mcp`.

## Pruebas

```bash
uv run pytest
```

La suite no carga pesos de modelos. Las pruebas que los necesitan llevan el marcador `integracion` y se corren aparte con `uv run pytest -m integracion`.
