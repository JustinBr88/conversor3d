# Propuesta: conversor-2d-3d (v2: objetos 3D utilizables)

## Intención

**Cambio de alcance (2026-12-01, decisión del usuario):** el objetivo deja de ser un relieve 2.5D. `conversor3d` debe convertir el **objeto principal** de una foto en un **modelo 3D completo y utilizable** en Blender, motores de juego y web/AR. Un relieve solo modela la cara visible y no sirve como asset; TripoSR reconstruye el objeto en 360° y corre en CPU. **No** es para impresión 3D (no se exige malla cerrada ni STL). Hoy no hay código. Fuente de verdad: [exploration.md](./exploration.md); la versión anterior está en el commit `2b1e5c2`.

## Decisiones por defecto (el usuario puede cambiarlas)

| # | Valor **[por defecto]** | Si se cambia |
|---|-------------------------|--------------|
| D1 | Motor **TripoSR** (MIT, CPU, textura con UV) | SF3D rinde mejor, pero su licencia rompe RNF-06 |
| D3 | **Un** objeto por foto | Varios exigen segmentación por instancias (más alcance) |
| D4 | **Local en CPU + Google Colab con GPU** (la PC no tiene GPU NVIDIA) | Cambian las metas de RNF-02/RNF-03 y el notebook |

## Alcance

### Incluido
- Entrada JPG/PNG/WebP (RF-01) → aislamiento con alfa o `rembg` y vista previa (RF-02) → reconstrucción TripoSR (RF-03).
- Post-proceso propio: limpieza, decimación a N triángulos (RF-04), UV + horneado (RF-05), normalización de escala/orientación (RF-06).
- Exportación atómica `.glb` y `.obj` + `.mtl` + `.png` (RF-07); web Gradio `Model3D` (RF-08); CLI (RF-09); CUDA o CPU con aviso (RF-10).
- **Opcional** (D8, RF-11): servidor MCP por stdio con la herramienta `convertir_imagen` sobre el mismo `pipeline`, para conectar el conversor a otras IA (spec `servidor-mcp`).
- pytest del post-proceso y la exportación con mallas sintéticas (RNF-05).
- Docs: REA de TripoSR (`model.ckpt` → `.safetensors`), mediciones RNF-02/RNF-03, notebook de Colab.

### Excluido
- Impresión 3D, entrenamiento, video/multivista, despliegue público.
- Relieve 2.5D y Depth Anything V2 (su análisis REA queda como antecedente).
- **Mejoras futuras**: varios objetos por foto (SAM), motor SF3D si se acepta su licencia, exportar FBX/USDZ.

## Enfoque

- Paquete `conversor3d/` por responsabilidad (exploration §6): `entrada`, `segmentacion`, `reconstruccion` (adaptador `Protocol` + dispositivo), `postproceso` y `textura` (testeables sin pesos), `exportacion`, `pipeline` (compartido por `cli`, `app.py` y el `mcp_server` opcional).
- TripoSR (`tsr`) con commit fijado; pesos y modelo de `rembg` locales en `models/` (RNF-01).
- "Utilizable" según exploration §4.

## Áreas afectadas

| Área | Impacto | Descripción |
|------|---------|-------------|
| `conversor3d/*.py`, `app.py` | Nuevo | Pipeline, CLI y Gradio |
| `conversor3d/mcp_server.py` | Nuevo (opcional) | Servidor MCP, extra `[mcp]` |
| `tests/` | Nuevo | Post-proceso, normalización, exportación |
| `docs/` | Nuevo | REA, mediciones, notebook |
| `pyproject.toml`, `uv.lock` | Modificado/Nuevo (en apply) | Deps de TripoSR, `rembg`, `xatlas`, `moderngl` |
| `models/` | Contenido nuevo | `triposr/` + modelo de `rembg`; `depth-anything-v2-small/` queda sin uso |

## Riesgos

| Riesgo | Prob. | Mitigación |
|--------|-------|------------|
| `torchmcubes` compila desde git en Windows | Alta | Build Tools de C++; alternativa `scikit-image` o PyMCubes |
| TripoSR fija `transformers==4.35.0`, `trimesh==4.0.5`; `pyproject.toml` pide `>=4.45` y `>=4.4` | Alta | Resolver versiones en design |
| `moderngl` en Colab necesitaría EGL (**sin verificar**) | Media | Probarlo primero |
| Tiempo en CPU desconocido (RNF-02) | Media | Medir; bajar `mc-resolution`/textura |
| Rotación de salida de TripoSR (**sin verificar**) | Media | Test con malla conocida |
| Licencias de `rembg`, `xatlas`, `moderngl`, decimación (**sin verificar**) | Media | Verificar antes de apply (RNF-06) |
| `model.ckpt` es pickle | Baja | Solo fuente oficial, `weights_only=True` |
| Parte trasera inventada; objetos finos o transparentes | Alta | Documentar el límite |

## Plan de rollback

- Planificación: la v1 sigue en `2b1e5c2` (`git checkout 2b1e5c2 -- openspec/`).
- Código: todo nuevo; revertir = `git revert` de los commits de apply.
- `models/`: solo se agregan carpetas; las existentes no se tocan.

## Dependencias

- Stack de exploration §6; Colab con GPU; Build Tools de C++ en Windows.
- RNF-06 (2026-11-30): Apache-2.0, MIT, BSD-3-Clause, MIT-CMU.

## Criterios de éxito

- [ ] RF-01..RF-10 cumplen su criterio de aceptación (exploration §5); RF-11 también, si se implementa.
- [ ] Triángulos en objetivo ± 10 % (RF-04), UV + textura (RF-05), Y arriba y base en y = 0 (RF-06).
- [ ] El `.glb` pasa el glTF Validator y abre en Blender sin advertencias (RF-07, RNF-07).
- [ ] `uv run pytest` pasa sin cargar el modelo (RNF-05).
- [ ] Funciona sin internet tras instalar (RNF-01).
- [ ] RNF-02 y RNF-03 medidos en i7-1165G7 y Colab, con fecha.
- [ ] `uv.lock` reproducible (RNF-04); dependencias permisivas (RNF-06).
