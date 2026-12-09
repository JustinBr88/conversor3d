# Diapositivas: borrador del contenido

> **Borrador del 2026-12-09** de la [tarea 10.7](https://github.com/JustinBr88/conversor3d/issues/51). Es el **contenido** de las diapositivas. Las diapositivas mismas están en [`diapositivas.html`](diapositivas.html), y su exportación, en [`diapositivas.pdf`](diapositivas.pdf), según el [formato elegido por el Director](#formato-elegido-por-el-director). Las cifras salen de `main` en `e31ab5b` (2026-12-09) y se rehacen antes del ensayo con la [tabla del final](#cifras-y-cómo-rehacerlas).

La guía del curso pide una presentación de **4 minutos como máximo y 5 diapositivas como máximo**, y después la demo en vivo, que prepara la [tarea 10.8](https://github.com/JustinBr88/conversor3d/issues/52). El [índice de entregables](../entregables/00-indice.md) resume la guía. La presentación es el **lunes 14-dic a las 18:30**; la entrega del código y los documentos, el jueves 10-dic.

Cómo leer este archivo:

- Cada diapositiva trae su **título**, el **contenido visible** (poco texto), la **imagen o figura**, las **notas del orador** (lo que dice el Director) y su **tiempo**.
- Al lado de cada cifra hay un comentario HTML `<!-- fuente: … -->` con el comando o el archivo de donde salió. No se ve al renderizar; se ve al editar.
- **⏳ pendiente** marca lo que todavía no existe. No se presenta como hecho.

## Tiempo

| # | Diapositiva | Tiempo | Acumulado | Palabras de las notas |
|---|---|---|---|---|
| 1 | [Problema y outcome](#diapositiva-1--problema-y-outcome) | 0:40 | 0:40 | 88 |
| 2 | [Arquitectura original y final](#diapositiva-2--arquitectura-original-y-final) | 0:55 | 1:35 | 113 |
| 3 | [Entregables](#diapositiva-3--entregables) | 0:55 | 2:30 | 109 |
| 4 | [AI log y roles de los agentes](#diapositiva-4--ai-log-y-roles-de-los-agentes) | 0:50 | 3:20 | 116 |
| 5 | [Cierre y paso a la demo](#diapositiva-5--cierre-y-paso-a-la-demo) | 0:25 | 3:45 | 51 |
| | **Total** | **3:45** | | **477** |

- Quedan **0:15 de margen** bajo el tope de 4:00, para los cambios de diapositiva.
- Es una **estimación**: las notas suman 477 palabras, unos 3:24 de discurso a 140 palabras por minuto, y cada una entra en el tiempo de su diapositiva. **No está ensayada.** La [tarea 10.7](https://github.com/JustinBr88/conversor3d/issues/51) se cierra con el ensayo cronometrado en 4:00 o menos, y por eso sigue sin marcarse.

---

## Diapositiva 1 · Problema y outcome

**Título:** De una foto a un modelo 3D que ya se puede usar

**Contenido visible**

- **Problema:** pasar de «tengo una foto» a «tengo un modelo» cuesta horas de modelado, muchas fotos de fotogrametría o una malla de IA cruda, sin escala ni orientación. <!-- fuente: docs/entregables/01-problema-outcome.md, apartado «Problema» -->
- **Outcome:** una sola foto → en minutos → en tu propia computadora → sin saber modelar → un modelo 3D completo y listo para usar. <!-- fuente: docs/entregables/01-problema-outcome.md, apartado «Resultado que queremos conseguir (outcome)» -->
- **Listo para usar:** objeto entero en 360°, unos 20 000 triángulos (1 000 a 100 000), UV y textura de 1024 px, en metros con el eje Y arriba, `.glb` y `.obj`. <!-- fuente: docs/entregables/01-problema-outcome.md, lista «Listo para usar» -->
- **Hoy:** la taza se convierte en **65 s** en un i7 sin GPU, y sale con **19 991 triángulos**. <!-- fuente: docs/ai-log.md, entrada «2026-12-08 · Desarrollador (tarea 6.1, pipeline)», corrida manual en caliente: 65,3 s y 19 991 triángulos --> Meta: menos de 5 min en CPU. <!-- fuente: docs/entregables/01-problema-outcome.md, tabla «Cómo vamos a medir que lo logramos» -->
- Pie, en letra chica: la primera conversión de un proceso tarda más (107 s la primera vez en el equipo). <!-- fuente: docs/ai-log.md, entrada de la 6.1: «La primera corrida en el equipo tardó 107,5 s» --> Es una medición manual; las formales son la 9.1 (CPU) y la 9.2 (GPU), ⏳ pendientes. <!-- fuente: docs/mediciones.md, secciones 9.1 y 9.2: «Pendiente» -->

**Imagen o figura:** una tira de tres pasos. La foto de la taza (`taza.jpg`, 1004×1599 px) <!-- fuente: docs/mediciones.md, sección 3.5, «Foto: taza.jpg, de 1004×1599 px» --> → un recuadro «conversor3d» → una captura de la taza en Blender o en el visor. ⏳ Faltan las dos imágenes: la foto no está en el repo (las fotos de referencia son la [tarea 3.1](https://github.com/JustinBr88/conversor3d/issues/12), abierta) y la captura sale de la 9.3 o del ensayo. Hasta entonces va un recuadro con el texto «foto» y «modelo».

**Notas del orador**

> Quien necesita el modelo 3D de un objeto real tiene hoy tres caminos, y los tres son caros: modelarlo a mano, hacer fotogrametría con muchas fotos, o usar un generador con IA, que entrega una malla cruda, sin escala ni orientación. Nuestro objetivo es otro: una sola foto, en minutos, en la propia computadora y sin saber modelar, y un modelo completo, liviano, con textura, en metros y con el eje Y hacia arriba. Hoy la taza se convierte en 65 segundos, en un procesador i7 sin GPU. <!-- fuente: 65 s = docs/ai-log.md, entrada de la 6.1 (65,3 s en caliente) -->

**Tiempo:** 0:40

---

## Diapositiva 2 · Arquitectura original y final

**Título:** Arquitectura: lo que dibujamos y lo que construimos

**Contenido visible**

- **Sin cambios:** el flujo de seis etapas (entrada, segmentación, reconstrucción, post-proceso, UV y textura, exportación) y un solo `pipeline.py` para la web y la línea de comandos. <!-- fuente: docs/entregables/02-arquitectura.png y docs/entregables/03-arquitectura-final.md, «Sin cambios» -->
- **Cuatro cambios por dentro:** <!-- fuente: docs/entregables/03-arquitectura-final.md, tabla «Original → final», filas de torchmcubes, moderngl, xatlas y exportación con trimesh -->
  1. `torchmcubes` → marching cubes de scikit-image: no hay que compilar C++.
  2. `moderngl` → horneado con NumPy: corre sin GPU y se prueba en el CI.
  3. `xatlas` en un proceso hijo: con una malla regular termina el proceso.
  4. `trimesh` → escritor propio de GLB y OBJ.
- **Fuera del plan:** el servidor MCP (decisión 0.9 (a)). <!-- fuente: openspec/changes/conversor-2d-3d/tasks.md, Fase 0, decisión 0.9 (a) -->
- **Hecho:** `pipeline.py`, la orquestación (6.1, PR #83). <!-- fuente: git log origin/main: «Merge pull request #83: orquestación de la conversión (6.1)» -->
- ⏳ **Pendiente:** `cli.py` (6.2), `convertir_web` y `app.py` (7.3 y 7.4) y la versión final del diagrama (10.2). <!-- fuente: docs/entregables/03-arquitectura-final.md, «Lo que está en curso»; la web y la CLI no están en main (ls conversor3d/) -->

**Imagen o figura:** las dos imágenes del repo.

| Original (2-dic) | Final (borrador del 8-dic) |
|---|---|
| ![Arquitectura original](../entregables/02-arquitectura.png) | ![Arquitectura final, borrador](../entregables/03-arquitectura-final.png) |

- Son `docs/entregables/02-arquitectura.png` y `docs/entregables/03-arquitectura-final.png`, de 3200×2000 px. Con las dos lado a lado en una pantalla 16:9, el texto del diagrama queda ilegible desde el fondo del aula. En `diapositivas.html` va **la final grande y la original en miniatura**, con los cuatro cambios numerados debajo de la miniatura. Aun así, el texto interno del diagrama final no se lee proyectado: el orador señala las zonas, o el diagrama de la 10.2 se rehace con letra más grande.
- ⚠ **La imagen 03 está desactualizada en dos puntos.** Es el borrador del 8-dic (`main` en `96ff924`) y todavía dibuja `pipeline.py` y el notebook de Colab punteados, «en curso»; los dos ya están en `main` (PR #83 y #82). <!-- fuente: docs/entregables/03-arquitectura-final.md, encabezado; git log origin/main: PR #82 y #83 --> Hay que reemplazarla por la versión final de la 10.2, que se cierra después de la 7.4.

**Notas del orador**

> A la izquierda, el diagrama que dibujamos el 2 de diciembre, antes del diseño técnico. A la derecha, lo que construimos. El flujo no cambió: seis etapas, desde validar la foto hasta exportar el modelo, orquestadas por un solo pipeline que usan la web y la línea de comandos. Lo que cambió fue el interior, y cada cambio tiene su decisión escrita en el diseño. Reemplazamos torchmcubes, que obliga a compilar C++, por marching cubes de scikit-image. Reemplazamos moderngl, que necesita OpenGL, por NumPy, y así probamos sin GPU. xatlas corre en un proceso hijo porque con ciertas mallas se cae. Y la exportación es propia. El servidor MCP quedó fuera del plan.

**Tiempo:** 0:55

---

## Diapositiva 3 · Entregables

**Título:** Entregables: lo que hay en el repositorio

**Contenido visible**

Seis tarjetas con la cifra grande y el nombre debajo:

| Tarjeta | Cifra |
|---|---|
| Repositorio público, `JustinBr88/conversor3d` | **31 ramas** <!-- fuente: gh api "repos/JustinBr88/conversor3d/branches?per_page=100" --jq length --> |
| Issues | **53**, 24 cerrados <!-- fuente: gh issue list --state all --limit 300 --json state --jq 'group_by(.state)\|map({(.[0].state):length})\|add' --> |
| Pull requests | **30** fusionados, todos con la etiqueta `agente` <!-- fuente: gh pr list --state merged --label agente --limit 300 --json number --jq length (y la misma consulta sin --label da 30) --> |
| Commits | **132**: **100** con `Agente:` y 32 sin trailer <!-- fuente: git rev-list --count origin/main; git log origin/main --format="%h %s [%(trailers:key=Agente,valueonly,separator=)]" --> |
| CI y pruebas | **1017** pruebas en verde sin cargar pesos <!-- fuente: uv run pytest, corrido el 2026-12-09 con el Python del checkout principal: 1016 passed y 1 más que pasa con el entorno bien apuntado, 2 skipped y 3 deselected; ver «Pruebas» al final de este archivo -->; el CI está en verde en `main` <!-- fuente: gh run list --branch main --limit 1: CI success en e31ab5b --> y el check `pytest` es obligatorio <!-- fuente: .github/workflows/ci.yml y CLAUDE.md, «Ramas, issues y PR» --> |
| Specs | **8** specs, **41** requisitos, **58** escenarios <!-- fuente: docs/entregables/00-indice.md, «acceptance criteria»; recontado con rg '^### Requisito' y rg '^#### Escenario' en openspec/changes/conversor-2d-3d/specs/ --> |

- **Mapeo de la 10.1:** los siete nombres de la guía (outcome, architecture, business-rules, api, acceptance criteria, ai-log, extras) apuntan a su documento en `docs/entregables/00-indice.md`, y una prueba revisa que ningún enlace se rompa. <!-- fuente: docs/entregables/00-indice.md y tests/test_indice_entregables.py -->
- **Commits sin trailer, en letra chica:** 30 son merges de PR y 2 son anteriores a la convención. <!-- fuente: git log origin/main --merges --format="%s" da 30 asuntos «Merge pull request #N:»; git log origin/main --no-merges con el comando de arriba da 2 sin trailer: fd3226c y 2b1e5c2 -->
- ⏳ **Pendiente:** README (10.3), CHANGELOG (10.4), verificación contra las specs (9.7) y el release `v1.0.0` (10.10). <!-- fuente: gh issue list: #47, #48, #44 y #54 abiertos; ls README.md CHANGELOG.md: no existe el CHANGELOG, y el README tiene 25 líneas -->

**Imagen o figura:** dos piezas.

1. A la izquierda, las tarjetas.
2. A la derecha, la tabla de siete filas «nombre de la guía → dónde está», copiada del [índice de entregables](../entregables/00-indice.md), con el estado de cada una (acceptance criteria dice «verificación pendiente»).

Opcional, si sobra espacio: una captura de la lista de PR fusionados (`gh pr list --state merged --label agente`) o de `git log` con los trailers.

**Notas del orador**

> Estos son los entregables de la guía, con lo que hay hoy. Todo el trabajo está en un repositorio público: 53 issues, 30 pull requests fusionados y 132 commits. De esos commits, 100 llevan el trailer «Agente» con su rol. Los otros 32 son los merges y dos commits anteriores a esa convención. Cada pull request tiene que pasar el CI de GitHub Actions, que corre las pruebas sin cargar los pesos del modelo. Las specs tienen 41 requisitos y 58 escenarios, mapeados a los siete nombres de la guía en un índice. Y lo que falta lo decimos: el README, el CHANGELOG y la verificación contra las specs.

**Tiempo:** 0:55

**Para el Director, sobre los commits humano y agente:** la guía pide commits identificables como de humano o de agente. Hoy el comando da 32 «humanos», pero **ninguno es trabajo escrito a mano**: son merges que ejecutó un agente con la cuenta del Director y dos commits previos a la convención, según el [ai-log](../ai-log.md#commits-humano-o-agente). Además, los 132 commits tienen como autor a Justin Barrios (la marca de agente es solo el trailer), y los 30 PR llevan `agente`, ninguno `humano`. <!-- fuente: git log origin/main --format="%an <%ae>" | sort | uniq -c; gh pr list --state all --label humano --json number --jq length da 0 --> El primer commit manual previsto es el de las fotos de referencia (3.1, abierta). Si el profesor pregunta qué hizo el humano, la respuesta que sostiene el repo es: las decisiones, las aprobaciones y la dirección (tabla de correcciones del ai-log), no los commits.

---

## Diapositiva 4 · AI log y roles de los agentes

**Título:** Cómo trabajamos con agentes: el humano dirige

**Contenido visible**

- **11 roles:** el Director (humano) y **10 de agente**, cada uno con su skill cuando la hay: las de SDD (explorar, proponer, especificar, diseñar, planificar, implementar, verificar), `code-review` y `rea`. <!-- fuente: CLAUDE.md, tabla «Roles» -->
- **AI log:** **39** sesiones registradas, cada una con fecha, rol, modelo, pedido, producido y corrección humana. <!-- fuente: docs/ai-log.md; 39 encabezados «## AAAA-MM-DD · Rol» antes de la entrada de esta tarea (script en la tabla del final) -->
- **100 commits de agente**, con su rol en el trailer: Desarrollador 69, Orquestador 12, Documentador 11, el resto 8. <!-- fuente: git log origin/main --format="%(trailers:key=Agente,valueonly,separator=)" | sort | uniq -c -->
  Por modelo: Claude Opus 5.5 en 67 y Claude Sonnet 5.5 en 33. <!-- fuente: git log origin/main --format="%(trailers:key=Co-Authored-By,valueonly,separator=)" | sort | uniq -c -->
- **El humano decide:** el 1-dic cambió el objetivo, de un relieve 2.5D a un modelo 3D utilizable; el 5-dic adelantó la fecha tope al 10-dic; el 6-dic aprobó sacar el servidor MCP del plan. <!-- fuente: docs/ai-log.md, tabla «Correcciones y decisiones del Director» (filas 1-dic, 5-dic y 6-dic) -->
- **Calidad:** en el pipeline, las pruebas detectaron **13 de 14** defectos sembrados a mano. <!-- fuente: docs/ai-log.md, entrada de la 6.1, «Prueba de mutación a mano sobre pipeline.py» -->
- ⏳ **QA:** 0 sesiones; la verificación contra las specs es la tarea 9.7. <!-- fuente: docs/ai-log.md, resumen, fila QA; gh issue view 44 -->

**Imagen o figura:** un gráfico de barras horizontales, «sesiones por rol» y «commits por rol», que se arma en la diapositiva con esta tabla. Una sesión puede nombrar varios roles en su título, así que la columna de sesiones suma más de 39.

| Rol | Sesiones | Commits |
|---|---|---|
| Desarrollador | 20 | 69 |
| Orquestador | 10 | 12 |
| Documentador | 4 | 11 |
| Explorador | 4 | 3 |
| Analista | 3 | 1 |
| Arquitecto | 3 | 2 |
| Planificador | 2 | 1 |
| Ingeniería inversa | 2 | 1 |
| Revisor | 1 | 0 |
| QA | 0 | 0 |

<!-- fuente: sesiones, el título de cada entrada de docs/ai-log.md (el script del final); commits, git log origin/main --format="%(trailers:key=Agente,valueonly,separator=)" | sort | uniq -c. Los commits suman 100. El Revisor trabaja dentro de las sesiones con la skill code-review y no firma commits -->

**Notas del orador**

> La pregunta del curso es cómo usar agentes sin sacrificar calidad. Nuestra respuesta: el humano dirige y cada agente tiene un rol. Son diez roles de agente y el Director, y cada rol trabaja con su skill cuando la hay. Cada sesión queda en el AI log: 39 entradas con fecha, rol, modelo, lo que se pidió, lo que se produjo y lo que corrigió el humano. Los 100 commits de agente llevan su rol en el trailer. Y el humano decide: cambió el objetivo el 1 de diciembre y aprobó sacar el servidor MCP del plan el 6. En cuanto a calidad, en el pipeline las pruebas detectaron 13 de 14 defectos sembrados a mano.

**Tiempo:** 0:50

**Para el Director, sobre el AI log:** las cinco primeras entradas (del 30-nov al 3-dic) se reconstruyeron el 7-dic desde git y las transcripciones locales, y lo que no se pudo confirmar dice «sin verificar». <!-- fuente: docs/ai-log.md, párrafo inicial --> En la mayoría de las entradas, «Corrección humana» dice «ninguna por ahora»: el registro es fiel, pero conviene saberlo si preguntan por las correcciones. El [resumen del ai-log](../ai-log.md#resumen-borrador-se-cierra-el-10-dic) cortó sus cifras el 7-dic y se cierra el 10-dic (tarea 10.5): las de esta diapositiva se recontaron hoy con los comandos de la tabla del final.

---

## Diapositiva 5 · Cierre y paso a la demo

**Título:** Lo que aprendimos y a la demo

**Contenido visible**

- **Tres lecciones**, de las seis del AI log: <!-- fuente: docs/ai-log.md, «Lecciones» 1, 2 y 4 -->
  1. Cerrar el objetivo antes de escribir código.
  2. Verificar en la fuente, no en la memoria del modelo.
  3. Paralelizar exige cuidar la unión.
- **Demo en vivo:** una foto → `conversor3d` → el modelo en el visor 3D de la web o en Blender. Plan B: un modelo precargado. <!-- fuente: openspec/changes/conversor-2d-3d/tasks.md, cronograma, fila «lun 14»: «Modelo precargado y plan B listo» --> El guion exacto es la [tarea 10.8](https://github.com/JustinBr88/conversor3d/issues/52).
- ⏳ **Pendiente para que la demo sea la web:** `convertir_web` (7.3) y `app.py` (7.4); si no llegan, la línea de comandos (6.2, también ⏳). La compatibilidad del `.glb` con el glTF Validator y Blender (9.3) también está pendiente. <!-- fuente: ls conversor3d/ (no hay cli.py ni app.py); gh issue list: #28, #32, #33 y #40 abiertos -->
- Al pie: `github.com/JustinBr88/conversor3d`.

**Imagen o figura:** un fondo limpio con la palabra «Demo» y la foto de la taza, la misma de la diapositiva 1 (⏳ falta la foto, ver la diapositiva 1). Sin gráficos nuevos.

**Notas del orador**

> Cerramos con tres lecciones: cerrar el objetivo antes de escribir código, verificar en la fuente y no en la memoria del modelo, y cuidar la unión cuando se trabaja en paralelo. Y ahora lo que importa: una foto, una conversión y un modelo que se abre en pantalla. Veamos la demo.

**Tiempo:** 0:25

---

## Formato (elegido por el Director)

**Formato elegido por el Director el 9-dic (en la sesión del Orquestador): HTML + PDF con Edge.** No se instaló nada. La [tarea 10.7](https://github.com/JustinBr88/conversor3d/issues/51) decía «por defecto `.pptx` + PDF, a elección del Director».

- [`diapositivas.html`](diapositivas.html): una diapositiva por pantalla, 16:9 (1920×1080 px, escalada a la ventana).
  - Avanza con las flechas, Re Pág, Av Pág o la barra espaciadora; Inicio y Fin saltan a los extremos, y `#3` en la dirección abre la diapositiva 3.
  - **N** muestra u oculta las notas del orador, con su tiempo; están ocultas por defecto. **F** pone la pantalla completa.
  - Los colores, las fuentes y las medidas son los tokens de [`tokens.css`](../diseno/interfaz/tokens.css) («Porcelana y cuarzo»), enlazados desde el HTML y sin ningún color suelto. Las imágenes son las de [`docs/entregables/`](../entregables/), por ruta relativa.
  - Es un solo archivo, pero no se abre suelto: necesita `tokens.css` y las imágenes, así que se abre desde el repositorio clonado.
- [`diapositivas.pdf`](diapositivas.pdf): 5 páginas de 1920×1080 px, una por diapositiva, sin las notas. Se regenera, desde la raíz del repositorio y en Git Bash, con:

```bash
"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless --disable-gpu --no-pdf-header-footer --user-data-dir="$TEMP/edge-pdf" --print-to-pdf="$(pwd -W)/docs/presentacion/diapositivas.pdf" "file:///$(pwd -W)/docs/presentacion/diapositivas.html"
```

`--user-data-dir` usa un perfil aparte, para no chocar con un Edge ya abierto. El HTML y el PDF repiten el texto, las cifras y las notas de este archivo: si una cifra cambia, se rehace aquí, en el HTML y en el PDF.

**Qué se revisó, y qué no**

- Del HTML: las cinco diapositivas a 1920×1080 px en el panel del navegador, las flechas, el salto por `#n` y el panel de notas.
- Del PDF: su estructura, con 5 páginas de 1440×810 pt (los 1920×1080 px), y la maquetación de impresión, con una copia temporal del HTML que aplica las reglas de `@media print` en pantalla (cada diapositiva a su tamaño, sin notas y sin desbordes). La copia no se commiteó.
- **Las páginas del PDF no se vieron como imágenes.** En este equipo no hay `pdftoppm` ni otro rasterizador, el panel del navegador descarga los PDF en vez de abrirlos y el modo auto bloqueó un script de PowerShell con `-ExecutionPolicy Bypass`, que no se rodeó. **El Director tiene que abrir el PDF una vez antes del ensayo.**
- Sigue sin ensayarse con cronómetro, y quedan pendientes las dos imágenes de la taza y la versión final del diagrama (10.2).

Opciones descartadas por ahora: un `.pptx` a mano en PowerPoint, Google Slides o Canva, y uno generado con python-pptx o pptxgenjs, que sí pide una descarga que el Director tendría que aprobar. Si el profesor exige `.pptx`, se vuelve a esta decisión.

---

## Cifras y cómo rehacerlas

Corte: `main` en `e31ab5b`, **2026-12-09**. Hasta el 14-dic cambian los PR, los issues, los commits y las sesiones; **se rehacen el 13-dic**, antes del ensayo final.

| Cifra | Valor | Cómo se obtiene |
|---|---|---|
| Commits en `main` | 132 | `git rev-list --count origin/main` |
| Con `Agente:` / sin trailer | 100 / 32 | `git log origin/main --format="%h\|%(trailers:key=Agente,valueonly,separator=)"` y contar las líneas con y sin segunda columna |
| Sin trailer: merges y previos | 30 + 2 | `git log origin/main --merges --format="%s"` (30 «Merge pull request #N:») y `git log origin/main --no-merges` sin trailer: `fd3226c` y `2b1e5c2` |
| Commits por rol | 69, 12, 11, 3, 2, 1, 1, 1 | `git log origin/main --format="%(trailers:key=Agente,valueonly,separator=)" \| sort \| uniq -c` |
| Commits por modelo | Opus 5.5 en 67, Sonnet 5.5 en 33 | `git log origin/main --format="%(trailers:key=Co-Authored-By,valueonly,separator=)" \| sort \| uniq -c` |
| PR fusionados | 30 (todos `agente`, 0 abiertos, 0 `humano`) | `gh pr list --state merged --label agente --limit 300 --json number --jq length` |
| Issues | 53 (24 cerrados, 29 abiertos) | `gh issue list --state all --limit 300 --json state` |
| Ramas del remoto | 31 | `gh api "repos/JustinBr88/conversor3d/branches?per_page=100" --jq length` |
| Pruebas | 1017 en verde, 2 omitidas, 3 deseleccionadas (`integracion`, usan los pesos) | `uv run pytest`; ver la nota de abajo |
| Requisitos y escenarios | 41 y 58 (48 sin el MCP) | `rg -c '^### Requisito' openspec/changes/conversor-2d-3d/specs` y `rg -c '^#### Escenario' …`; ver [índice de entregables](../entregables/00-indice.md#acceptance-criteria) |
| Sesiones del AI log | 39 entradas (sin contar la de esta tarea) | los encabezados `## AAAA-MM-DD · Rol` de `docs/ai-log.md`; por rol, el mismo criterio que `roles_de` de `tests/test_ai_log.py` |
| Tiempo de la taza | 65,3 s en caliente; 107,5 s la primera vez | `docs/ai-log.md`, entrada de la 6.1. La medición formal es la 9.1 (⏳) |
| Roles | 11 (1 humano y 10 de agente) | `CLAUDE.md`, tabla «Roles» |
| Defectos detectados | 13 de 14 | `docs/ai-log.md`, entrada de la 6.1 |

**Pruebas:** el 2026-12-09, `uv run pytest` no pudo correr en el worktree de esta tarea: Windows (Control de aplicaciones) bloqueó el `pytest.exe` del entorno recién creado (error 4551). Se corrió con el Python del checkout principal, antes de sumar la entrada del ai-log: 1016 en verde, 2 omitidas, 3 deseleccionadas y 1 fallida, `test_importar_tsr_system_sin_torchmcubes_imageio_ni_rembg`. Esa prueba exige que `tsr` salga del `vendor/triposr` del propio árbol, y ese entorno apunta al del checkout principal (`_conversor3d.pth`). Con `PYTHONPATH` en el `vendor/triposr` del worktree, el archivo `tests/test_vendor_triposr.py` pasa completo (8 de 8). De ahí los **1017**, la misma cifra que registra la entrada de la 6.1. El CI, que arma su propio entorno, corre la suite completa en cada PR.
