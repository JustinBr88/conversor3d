# Verificación contra specs: conversor-2d-3d

> Tarea 9.7, issue [#44](https://github.com/JustinBr88/conversor3d/issues/44) · 2026-12-12 · Rol: QA (agente) · Base: `8dce5ae`

**Alcance reducido** (recorte del Director del 2026-12-12, transmitido por el Orquestador): una tabla de los 58 escenarios con su evidencia. No se volvió a correr nada para cada fila: la evidencia sale de las pruebas y los documentos del repo. No incluye la matriz de RF/RNF ni el repaso de los desvíos.

**Corridas que respaldan la tabla:**

- **CI** sobre `8dce5ae` ([corrida 48466750776](https://github.com/JustinBr88/conversor3d/actions/runs/48466750776), 2026-12-10, Linux, sin pesos): `uv sync --locked` instaló 110 paquetes y `uv run pytest` dio 1201 en verde, 1 omitida y 4 deseleccionadas (`integracion`).
- **Integración** con los pesos reales en el i7, sin GPU (2026-12-09, `docs/ai-log.md`, tarea 6.3): 3 en verde y 1 omitida (la botella).
- **Web real** en el i7, en el navegador (2026-12-09, `docs/ai-log.md`, tarea 7.4).

**Resultado:** *cumple* (una prueba o un registro cubre el escenario; donde dice "doble", sin el modelo o el hardware reales) · *parcial* (cubre una parte) · *recortado* (fuera por decisión del Director) · *pendiente* (sin evidencia).

Las líneas de las pruebas corresponden a `8dce5ae`.

## calidad

| Escenario | Evidencia | Resultado |
|---|---|---|
| CLI sin red | `tests/integracion/test_cli_sin_red.py`: pasó con los pesos reales y la red bloqueada dentro del proceso. Falta con la red deshabilitada (9.4) | parcial |
| Web sin red | `tests/test_app.py:122` y `:218` (modo sin red y `share=False`). No hay corrida sin red (9.4) | parcial |
| Instalación limpia | CI: `uv sync --locked` y `--help` (`tests/test_cli.py:748`). Además, en Windows (`docs/ai-log.md`, 9.5): `uv sync` en un clon (10-dic) y `uv run conversor3d --help` en el worktree (12-dic) | cumple |
| Suite sin pesos | CI; `tests/test_modelos.py:284` | cumple |
| Inventario de licencias | `docs/licencias.md`: todo figura con su licencia; E1 y E2 tienen **decisión pendiente** | parcial |
| glTF Validator | Sin evidencia: `docs/compatibilidad.md` §9.3 dice "Pendiente" | pendiente |
| Importación en Blender | Sin evidencia: `docs/compatibilidad.md` §9.3 dice "Pendiente" | pendiente |

## cli

| Escenario | Evidencia | Resultado |
|---|---|---|
| Conversión por defecto | `tests/test_cli.py:106`; `tests/integracion/test_cli_sin_red.py` | cumple |
| Paridad con doble de prueba | `tests/test_cli.py:655` | cumple |
| Sin GPU | `tests/test_cli.py:190` | cumple |
| Formato no admitido | `tests/test_cli.py:384` | cumple |
| Rango inválido | `tests/test_cli.py:309` | cumple |

## entrada-imagen

| Escenario | Evidencia | Resultado |
|---|---|---|
| Imagen admitida | `tests/test_entrada.py:62` | cumple |
| Formato no admitido o archivo corrupto | `tests/test_entrada.py:129` | cumple |
| Imagen muy grande | `tests/test_entrada.py:248` | cumple |
| Límite exacto | `tests/test_entrada.py:248` | cumple |
| Sin alfa útil | `tests/test_segmentacion.py:111` (doble) | cumple |
| PNG con alfa existente | `tests/test_segmentacion.py:141` | cumple |
| No se encuentra objeto | `tests/test_segmentacion.py:185` y `:200` | cumple |
| Encuadre y fondo | `tests/test_segmentacion.py:364` | cumple |

## exportacion

| Escenario | Evidencia | Resultado |
|---|---|---|
| Exportación por defecto | `tests/test_exportacion.py:747`; `tests/integracion/test_cli_sin_red.py` | cumple |
| Carpeta movida | `tests/test_exportacion.py:812` | cumple |
| Inspección del glb | `tests/test_exportacion.py:311` | cumple |
| glb contra obj | `tests/test_exportacion.py:589` | cumple |
| Falla a mitad de la escritura | `tests/test_exportacion.py:837` | cumple |
| Carpeta no escribible | `tests/test_exportacion.py:1142` | cumple |

## interfaz-web

| Escenario | Evidencia | Resultado |
|---|---|---|
| Valores por defecto | `tests/test_app.py:233` | cumple |
| Vista del recorte | `tests/test_web.py:1019`; `tests/test_app.py:449` | cumple |
| Resultado | `tests/test_app.py:383` y `:601` (controles de cámara); web real (7.4) | cumple |
| PC sin GPU | `tests/test_app.py:344`; web real (7.4) | cumple |
| Sin objeto | `tests/test_app.py:418`; web real (7.4) | cumple |
| Imagen muy grande | `tests/test_app.py:352`; web real (7.4) | cumple |
| Pesos faltantes al arrancar | `tests/test_app.py:293` | cumple |

## postproceso-utilizable

| Escenario | Evidencia | Resultado |
|---|---|---|
| Parámetro inválido | `tests/test_pipeline.py:164` | cumple |
| Fragmentos sueltos | `tests/test_postproceso.py:138` | cumple |
| Decimación al objetivo | `tests/test_postproceso.py:327` | cumple |
| Objetivo mayor que la malla | `tests/test_postproceso.py:355` | cumple |
| Campo de color sintético | `tests/test_textura.py:148` | cumple |
| Caja sintética | `tests/test_postproceso.py:513` | cumple |
| Orientación real (integración) | La prueba de la botella se salta: falta la foto (3.1). La taza solo confirma la rotación (`docs/compatibilidad.md` §3.6) | pendiente |
| Verificación final | `tests/test_postproceso.py:762` | cumple |

## reconstruccion-3d

| Escenario | Evidencia | Resultado |
|---|---|---|
| Objeto de referencia (integración) | `tests/integracion/test_reconstruccion_real.py:70` | cumple |
| Malla vacía | `tests/test_pipeline.py:255` (doble) | cumple |
| Con CUDA | `tests/test_reconstruccion.py:38` y `tests/test_cli.py:199` (doble). Sin corrida en GPU (9.2) | parcial |
| Sin GPU | `tests/test_reconstruccion.py:46`; `docs/mediciones.md` §9.1 | cumple |
| Pesos faltantes | `tests/test_adaptador_triposr.py:67`; `tests/test_pipeline.py:217` | cumple |
| Sin memoria en GPU | `tests/test_pipeline.py:283` (doble) | cumple |
| Mediciones registradas | `docs/mediciones.md` §9.1 (i7). Falta Colab (§9.2) | parcial |

## servidor-mcp

La fase 8 quedó fuera (decisión 0.9 (a), 2026-12-06). RF-11 es MAY.

| Escenario | Evidencia | Resultado |
|---|---|---|
| Sin el extra instalado | — | recortado |
| Conversión desde un cliente MCP | — | recortado |
| Paridad con la CLI | — | recortado |
| Sin GPU | — | recortado |
| Rango inválido | — | recortado |
| Imagen inexistente | — | recortado |
| Dos conversiones seguidas | — | recortado |
| Carpeta con otros archivos | — | recortado |
| Sin red | — | recortado |
| Pesos faltantes | — | recortado |

## Resumen

| Spec | Cumple | Parcial | Pendiente | Recortado | Total |
|---|---|---|---|---|---|
| calidad | 2 | 3 | 2 | 0 | 7 |
| cli | 5 | 0 | 0 | 0 | 5 |
| entrada-imagen | 8 | 0 | 0 | 0 | 8 |
| exportacion | 6 | 0 | 0 | 0 | 6 |
| interfaz-web | 7 | 0 | 0 | 0 | 7 |
| postproceso-utilizable | 7 | 0 | 1 | 0 | 8 |
| reconstruccion-3d | 5 | 2 | 0 | 0 | 7 |
| servidor-mcp | 0 | 0 | 0 | 10 | 10 |
| **Total** | **40** | **5** | **3** | **10** | **58** |

## Pendientes

El "Hecho" original de la 9.7 pide que ningún MUST quede sin evidencia o sin desvío aprobado. **Todavía no se cumple**: estas filas necesitan la prueba o el visto bueno del Director.

| Qué falta | Escenarios | Cómo se cierra |
|---|---|---|
| glTF Validator y Blender (RNF-07) | glTF Validator, Importación en Blender | Tarea 9.3 |
| Foto de la botella (RF-06) | Orientación real | Tareas 3.1 y 3.6 |
| Corrida sin red (RNF-01) | CLI sin red, Web sin red | Tarea 9.4 |
| GPU en Colab (RF-10, RNF-02, RNF-03) | Con CUDA, Mediciones registradas | Tarea 9.2 |
| Licencias (RNF-06) | Inventario de licencias | Decisiones E1 y E2 |
