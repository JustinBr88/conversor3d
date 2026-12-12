# Índice de entregables

La guía del curso pide los entregables con nombres propios. Este proyecto los cubre con los artefactos de SDD de [`openspec/changes/conversor-2d-3d/`](../../openspec/changes/conversor-2d-3d/), que son la fuente de verdad. Este índice dice dónde está cada uno y qué falta.

| Nombre en la guía | Qué es | Estado |
|---|---|---|
| [outcome](#outcome) | Problema, usuario y resultado buscado | Disponible |
| [architecture](#architecture) | Arquitectura y sus decisiones | Disponible; el diagrama final y el modelo de datos, en borrador (tarea 10.2) |
| [business-rules](#business-rules) | Reglas de comportamiento del conversor | Disponible |
| [api](#api) | Pipeline, línea de comandos, web y MCP | Disponible (diseño); el MCP quedó fuera del plan |
| [acceptance criteria](#acceptance-criteria) | Escenarios que debe cumplir el sistema | Escenarios disponibles; falta verificarlos (tarea 9.7) |
| [ai-log](#ai-log) | Registro del trabajo con agentes de IA | En curso (se cierra con la tarea 10.5) |
| [extras](#extras) | Exploración, modelo de datos, plan, mediciones y más | En curso |

## outcome

- [Problema, usuario y outcome](01-problema-outcome.md): el [resultado buscado](01-problema-outcome.md#resultado-que-queremos-conseguir-outcome) y [cómo se mide](01-problema-outcome.md#cómo-vamos-a-medir-que-lo-logramos).
- [Propuesta, «Intención»](../../openspec/changes/conversor-2d-3d/proposal.md#intención): por qué el alcance pasó de un relieve 2.5D a un modelo 3D completo, y sus [criterios de éxito](../../openspec/changes/conversor-2d-3d/proposal.md#criterios-de-éxito).

## architecture

Todo está en [`design.md`](../../openspec/changes/conversor-2d-3d/design.md):

- [§1 Enfoque y arquitectura](../../openspec/changes/conversor-2d-3d/design.md#1-enfoque-y-arquitectura): núcleo puro, adaptadores, una sola orquestación y las puertas de entrada.
- [§1.1 Diagrama de arquitectura](../../openspec/changes/conversor-2d-3d/design.md#11-diagrama-de-arquitectura) (Mermaid).
- [§6 Decisiones de arquitectura](../../openspec/changes/conversor-2d-3d/design.md#6-decisiones-de-arquitectura): cada decisión con lo que se descartó y por qué.
- Complementos: [§4 Flujo de datos](../../openspec/changes/conversor-2d-3d/design.md#4-flujo-de-datos) y [§5 Secuencia del pipeline](../../openspec/changes/conversor-2d-3d/design.md#5-secuencia-del-pipeline-completo).

El diseño incluye una tercera puerta, el servidor MCP, que quedó fuera del plan ([decisión 0.9 (a)](../../openspec/changes/conversor-2d-3d/tasks.md#fase-0-decisiones-del-director-sdd-apply-no-las-ejecuta-sin-él)): no se implementa en esta entrega.

Diagramas:

- **Original**, de alto nivel: [PNG](02-arquitectura.png) · [SVG](02-arquitectura.svg) · [fuente draw.io](02-arquitectura.drawio). Es anterior al diseño técnico: todavía nombra `torchmcubes`, `moderngl` y `trimesh`, que el diseño reemplazó (§6, A3, A4, A5 y A7).
- **Final**, según lo construido: [PNG](03-arquitectura-final.png) · [SVG](03-arquitectura-final.svg) · [fuente draw.io](03-arquitectura-final.drawio). Es un borrador del 8 de diciembre; se cierra con la [tarea 10.2](https://github.com/JustinBr88/conversor3d/issues/46).

Explicación de lo construido:

- [Arquitectura final](03-arquitectura-final.md): los módulos, lo que está en curso y la tabla [original → final](03-arquitectura-final.md#original--final).
- [Modelo de datos](04-modelo-datos.md): design §2 contrastado con el código.

## business-rules

Las reglas son los requisitos de las specs. `MUST`, `SHOULD` y `MAY` indican si son obligatorias, recomendadas u opcionales.

| Regla | Resumen | Definida en |
|---|---|---|
| Formatos | JPG, PNG o WebP, reconocidos por el contenido; lo demás se rechaza antes de cargar modelos | [entrada-imagen: formatos](../../openspec/changes/conversor-2d-3d/specs/entrada-imagen/spec.md#requisito-formatos-admitidos-rf-01) |
| Tamaño máximo | Si el lado largo pasa de 4096 px, se reduce a 4096 px y se avisa | [entrada-imagen: tamaño](../../openspec/changes/conversor-2d-3d/specs/entrada-imagen/spec.md#requisito-tamaño-máximo-rf-01) |
| Máscara del objeto | Se usa el alfa si tiene píxeles transparentes; si no, se quita el fondo. Se descartan las partes menores al 1 % de la máscara; con menos del 0,1 % de la imagen no hay objeto | [entrada-imagen: máscara](../../openspec/changes/conversor-2d-3d/specs/entrada-imagen/spec.md#requisito-máscara-del-objeto-rf-02) |
| Imagen preparada | Cuadrada, con el objeto centrado al 85 % del lado sobre gris | [entrada-imagen: imagen preparada](../../openspec/changes/conversor-2d-3d/specs/entrada-imagen/spec.md#requisito-imagen-preparada-rf-02) |
| Rangos | Triángulos 1 000–100 000 (20 000 por defecto); textura 512, 1024 o 2048 px (1024); dimensión mayor 0,01–100 m (1,0); en la CLI, además, `--mc-resolucion` 64–512 (256). Fuera de rango no se procesa | [postproceso: parámetros](../../openspec/changes/conversor-2d-3d/specs/postproceso-utilizable/spec.md#requisito-parámetros-rf-04-rf-05-rf-06) y [cli: sintaxis](../../openspec/changes/conversor-2d-3d/specs/cli/spec.md#requisito-sintaxis-rf-09) |
| Geometría | Se limpia la malla y se simplifica al objetivo ± 10 %; si ya tiene menos, no se toca y se avisa | [limpieza](../../openspec/changes/conversor-2d-3d/specs/postproceso-utilizable/spec.md#requisito-limpieza-rf-04) y [simplificación](../../openspec/changes/conversor-2d-3d/specs/postproceso-utilizable/spec.md#requisito-simplificación-rf-04) |
| Textura y escala | UV sin solapamiento y textura horneada; Y arriba, base en el suelo y la dimensión mayor elegida | [UV y textura](../../openspec/changes/conversor-2d-3d/specs/postproceso-utilizable/spec.md#requisito-uv-y-textura-horneada-rf-05) y [normalización](../../openspec/changes/conversor-2d-3d/specs/postproceso-utilizable/spec.md#requisito-normalización-rf-06) |
| Dispositivo y memoria | GPU CUDA si hay; si no, CPU con aviso. Sin memoria se falla, sin reintentar en otro dispositivo | [elección de dispositivo](../../openspec/changes/conversor-2d-3d/specs/reconstruccion-3d/spec.md#requisito-elección-de-dispositivo-rf-10) y [memoria](../../openspec/changes/conversor-2d-3d/specs/reconstruccion-3d/spec.md#requisito-memoria-insuficiente-rnf-03) |
| Avisos | CPU, imagen reducida, varios objetos y pocos triángulos: informan y la conversión sigue | [design §2.4](../../openspec/changes/conversor-2d-3d/design.md#24-avisos) y [cli: avisos](../../openspec/changes/conversor-2d-3d/specs/cli/spec.md#requisito-avisos-no-fatales-rf-10) |
| Errores | Mensaje claro, sin traza ni archivos parciales; en la CLI, código 2 para argumentos y 1 para el resto | [design §2.5](../../openspec/changes/conversor-2d-3d/design.md#25-errores), [cli: errores](../../openspec/changes/conversor-2d-3d/specs/cli/spec.md#requisito-errores-con-código-de-salida-rf-09) y [web: errores y avisos](../../openspec/changes/conversor-2d-3d/specs/interfaz-web/spec.md#requisito-errores-y-avisos-legibles-rf-08-rf-10) |
| Archivos de salida | `.glb` con la textura dentro, más `.obj`, `.mtl` y `.png` con referencias relativas | [exportacion: archivos](../../openspec/changes/conversor-2d-3d/specs/exportacion/spec.md#requisito-conjunto-de-archivos-rf-07) |
| Escritura atómica | Los cuatro archivos se publican solo cuando están completos; ante un error, lo que ya existía queda intacto | [exportacion: escritura atómica](../../openspec/changes/conversor-2d-3d/specs/exportacion/spec.md#requisito-escritura-atómica-rf-07) y [design §6.1](../../openspec/changes/conversor-2d-3d/design.md#61-escritura-atómica-punto-1) |

Además:

- [design §9](../../openspec/changes/conversor-2d-3d/design.md#9-decisiones-de-comportamiento-añadidas-a-las-specs): decisiones B1–B18, el comportamiento que las specs no fijaban.
- [design §10](../../openspec/changes/conversor-2d-3d/design.md#10-conflictos-con-las-specs): tres puntos en conflicto con las specs. El Director aprobó las interpretaciones de C1 (la atomicidad cubre los errores que el proceso puede capturar, no un corte de energía) y C3 (solo afecta al servidor MCP) en las [decisiones 0.1 y 0.2](../../openspec/changes/conversor-2d-3d/tasks.md#fase-0-decisiones-del-director-sdd-apply-no-las-ejecuta-sin-él). C2 no se aplicó: [xatlas resultó determinista](../compatibilidad.md#16--determinismo-de-xatlas-c2), así que la paridad entre la CLI y la web no se relaja (decisión 0.5).

## api

El proyecto no define una API HTTP propia. Su interfaz son los contratos de los módulos y las puertas de entrada, que llaman al mismo pipeline. Todo está en [design §3](../../openspec/changes/conversor-2d-3d/design.md#3-api).

| Parte | Qué define | Dónde |
|---|---|---|
| Módulos y contratos internos | Responsabilidad de cada módulo y firmas, como el `Protocol Reconstructor` | [§3.1](../../openspec/changes/conversor-2d-3d/design.md#31-módulos) y [§3.2](../../openspec/changes/conversor-2d-3d/design.md#32-contratos-internos-núcleo-y-adaptadores) |
| Pipeline | `preparar`, `completar` y `convertir` | [§3.3](../../openspec/changes/conversor-2d-3d/design.md#33-pipeline-la-usan-las-tres-puertas) |
| Línea de comandos | `conversor3d <imagen> [opciones]` | [§3.4](../../openspec/changes/conversor-2d-3d/design.md#34-cli) y [spec cli](../../openspec/changes/conversor-2d-3d/specs/cli/spec.md) |
| Interfaz web | Eventos y funciones detrás de la app de Gradio | [§3.5](../../openspec/changes/conversor-2d-3d/design.md#35-interfaz-web) y [spec interfaz-web](../../openspec/changes/conversor-2d-3d/specs/interfaz-web/spec.md) |
| Servidor MCP | **Fuera del plan** por la [decisión 0.9 (a)](../../openspec/changes/conversor-2d-3d/tasks.md#fase-0-decisiones-del-director-sdd-apply-no-las-ejecuta-sin-él): no se implementa en esta entrega. Queda especificado y diseñado como mejora futura | [§3.6](../../openspec/changes/conversor-2d-3d/design.md#36-servidor-mcp-opcional-rf-11) y [spec servidor-mcp](../../openspec/changes/conversor-2d-3d/specs/servidor-mcp/spec.md) |

## acceptance criteria

Cada requisito de las specs trae escenarios «Dado, Cuando, Entonces». Son 58 escenarios para 41 requisitos:

| Spec | Trazabilidad | Requisitos | Escenarios |
|---|---|---|---|
| [entrada-imagen](../../openspec/changes/conversor-2d-3d/specs/entrada-imagen/spec.md) | RF-01, RF-02 | 4 | 8 |
| [reconstruccion-3d](../../openspec/changes/conversor-2d-3d/specs/reconstruccion-3d/spec.md) | RF-03, RF-10, RNF-02, RNF-03 | 5 | 7 |
| [postproceso-utilizable](../../openspec/changes/conversor-2d-3d/specs/postproceso-utilizable/spec.md) | RF-04, RF-05, RF-06, RNF-07 | 6 | 8 |
| [exportacion](../../openspec/changes/conversor-2d-3d/specs/exportacion/spec.md) | RF-07 | 4 | 6 |
| [interfaz-web](../../openspec/changes/conversor-2d-3d/specs/interfaz-web/spec.md) | RF-02, RF-08, RF-10 | 5 | 7 |
| [cli](../../openspec/changes/conversor-2d-3d/specs/cli/spec.md) | RF-09, RF-10 | 4 | 5 |
| [calidad](../../openspec/changes/conversor-2d-3d/specs/calidad/spec.md) | RNF-01, RNF-04–RNF-07 | 5 | 7 |
| [servidor-mcp](../../openspec/changes/conversor-2d-3d/specs/servidor-mcp/spec.md) (fuera del plan) | RF-11 (opcional), RNF-01, RNF-06 | 8 | 10 |
| **Total** | | **41** | **58** |

Sin el servidor MCP quedan 48 escenarios dentro del plan.

**Verificación: pendiente**, [tarea 9.7](https://github.com/JustinBr88/conversor3d/issues/44). Producirá `openspec/changes/conversor-2d-3d/verify-report.md`, con cada escenario, su prueba o evidencia y el resultado.

## ai-log

- [AI Development Log](../ai-log.md): por sesión, la fecha, el rol, la herramienta y el modelo, lo que se pidió, lo que se produjo y lo que corrigió el humano.
- [Roles de los agentes](../../CLAUDE.md#roles) y [commits humano o agente](../../CLAUDE.md#commits-humano-vs-agente), con el comando para listarlos.
- [Resumen en borrador](../ai-log.md#resumen-borrador-se-cierra-el-10-dic): sesiones por rol, commits, PR, correcciones del Director y lecciones.
- **Pendiente**, [tarea 10.5](https://github.com/JustinBr88/conversor3d/issues/49): cerrar el resumen el 10 de diciembre.

## extras

| Tema | Dónde | Estado |
|---|---|---|
| Exploración | [exploration.md](../../openspec/changes/conversor-2d-3d/exploration.md): opciones evaluadas, datos verificados y requisitos | Disponible |
| Modelo de datos | [design §2](../../openspec/changes/conversor-2d-3d/design.md#2-modelo-de-datos), con su [diagrama](../../openspec/changes/conversor-2d-3d/design.md#27-diagrama-del-modelo-de-datos), y el [contraste con el código](04-modelo-datos.md) | Contraste en borrador; se cierra con la [tarea 10.2](https://github.com/JustinBr88/conversor3d/issues/46) |
| Plan de trabajo | [tasks.md](../../openspec/changes/conversor-2d-3d/tasks.md): tareas, decisiones y [lo que califica el curso](../../openspec/changes/conversor-2d-3d/tasks.md#cobertura-de-lo-que-califica-el-profesor) | Disponible |
| Mediciones | [mediciones.md](../mediciones.md): tiempos y memoria | En curso; las formales son las tareas [9.1](https://github.com/JustinBr88/conversor3d/issues/38) y [9.2](https://github.com/JustinBr88/conversor3d/issues/39) |
| Compatibilidad | [compatibilidad.md](../compatibilidad.md): versiones y verificaciones, una sección por tarea | En curso |
| Licencias | [licencias.md](../licencias.md), con [los puntos escalados al Director](../licencias.md#5-contraste-con-rnf-06-escalado-al-director) | Disponible; la [tarea 9.5](https://github.com/JustinBr88/conversor3d/issues/42) actualiza las versiones |
| Ingeniería inversa (REA) | [exploration §7](../../openspec/changes/conversor-2d-3d/exploration.md#7-rea) y [design §6.10](../../openspec/changes/conversor-2d-3d/design.md#610-plan-rea-punto-12) | Informe: [`docs/rea_triposr.md`](../rea_triposr.md), con la arquitectura observada (bloques, formas y parámetros), [tarea 3.8](https://github.com/JustinBr88/conversor3d/issues/19) |
| Diseño de interfaz | [Guía «Porcelana y cuarzo»](../diseno/estilo-porcelana-cuarzo.md), [maqueta](../diseno/interfaz/index.html) (se abre en el navegador tras clonar) y [`tokens.css`](../diseno/interfaz/tokens.css) | Disponible |
| Temas de laboratorio | [Los 16 temas del curso](05-temas-laboratorio.md): dónde se aplicó cada uno | Disponible |

## Comprobación de enlaces

```bash
uv run pytest tests/test_indice_entregables.py
```

Verifica que cada enlace local apunte a un archivo del repo, que cada ancla exista y que cada nombre de la guía tenga su apartado. Corre también en el CI: si una tarea mueve o renombra un destino, como el archivado del cambio SDD ([10.9](https://github.com/JustinBr88/conversor3d/issues/53)), el PR falla hasta actualizar este índice.
