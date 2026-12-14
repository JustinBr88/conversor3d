# Diapositivas de la presentación

> **Para presentar se usa [`conversor3d-presentacion.pptx`](conversor3d-presentacion.pptx)** ([PDF](conversor3d-presentacion.pdf)), que el Director pidió el 14-dic. Es el mismo contenido en PowerPoint, con las notas del orador y las cifras de la `v1.0.0`. El HTML y las cifras de este archivo son los del 12-dic.

> Versión del **2026-12-12** de la [tarea 10.7](https://github.com/JustinBr88/conversor3d/issues/51), con `main` en `e4c7363` (los escenarios, ya con las licencias decididas en `6020dc9`). Este archivo es el **contenido** y las notas del orador. Las diapositivas están en [`diapositivas.html`](diapositivas.html), y su exportación, en [`diapositivas.pdf`](diapositivas.pdf). **La tarea sigue abierta**: falta el ensayo cronometrado del Director.

La guía pide **4 minutos y 5 diapositivas como máximo**, y después la demo en vivo, que sigue el [guion](guion-demo.md). La presentación es el **lunes 14-dic a las 18:30**.

## Tiempo

| # | Diapositiva | Tiempo | Acumulado |
|---|---|---|---|
| 1 | [Problema y outcome](#1--problema-y-outcome) | 0:40 | 0:40 |
| 2 | [Arquitectura original y final](#2--arquitectura-original-y-final) | 0:55 | 1:35 |
| 3 | [Entregables](#3--entregables) | 0:50 | 2:25 |
| 4 | [AI log y roles](#4--ai-log-y-roles-de-los-agentes) | 0:50 | 3:15 |
| 5 | [Límites y paso a la demo](#5--límites-y-paso-a-la-demo) | 0:30 | **3:45** |

Quedan 0:15 de margen. Las notas suman 408 palabras, unos 2:55 de discurso a 140 palabras por minuto, y cada una entra en su tiempo. **Es una estimación: no está ensayada.**

## 1 · Problema y outcome

**Se ve:** el problema, los cinco pasos del outcome, qué es «listo para usar», el visor de la web con la taza ([`img/web-visor.png`](img/web-visor.png), recorte de [`img/web-modelo-en-visor.png`](img/web-modelo-en-visor.png)) y **56 s** en grande, con «66 s en frío». <!-- fuente: docs/mediciones.md, 9.1: 56,0 s en caliente y 66,2 s en frío, mediana de 3, i7-1165G7 sin GPU -->

**Notas del orador**

> Tener el modelo 3D de un objeto real hoy cuesta caro: horas de modelado, muchas fotos de fotogrametría, o una malla de inteligencia artificial cruda, sin escala ni orientación. Nosotros queríamos otra cosa: una sola foto, en la propia computadora y sin saber modelar, y un modelo liviano, con textura, en metros y bien parado. Con esta taza, en una notebook sin tarjeta gráfica, tarda 56 segundos en caliente y 66 en frío. La meta era menos de cinco minutos.

**Si preguntan por los tiempos:** la primera conversión de una instalación nueva llegó a 325 s, porque numba compila su caché una sola vez. Por eso la instalación termina con un paso de calentamiento. <!-- fuente: docs/mediciones.md, «La primera conversión de una instalación nueva» -->

## 2 · Arquitectura original y final

**Se ve:** el [diagrama final](../entregables/03-arquitectura-final.png) en grande, el [original](../entregables/02-arquitectura.png) en miniatura y los cuatro cambios por dentro: `torchmcubes` → scikit-image, `moderngl` → NumPy, `xatlas` en un proceso hijo y `trimesh` → GLB y OBJ propios. <!-- fuente: docs/entregables/03-arquitectura-final.md, «Original → final» -->

**Notas del orador**

> A la izquierda, en chico, el diagrama del 2 de diciembre. Grande, lo que quedó construido. El flujo no cambió: seis etapas y un solo pipeline para la web y para la línea de comandos, así las dos hacen lo mismo. En la demo van a ver cinco etapas y no seis, porque la foto se valida antes de empezar. Lo que cambió fue el interior. torchmcubes había que compilarlo: usamos scikit-image. moderngl necesitaba OpenGL: la textura la pintamos con NumPy. xatlas a veces cierra el programa: va en un proceso aparte. Y los archivos los escribimos nosotros. El servidor MCP quedó afuera para llegar a la fecha.

El diagrama tiene letra chica para el fondo del aula: conviene **señalar las zonas con la mano** (puertas de entrada arriba, seis etapas al medio, resultado a la derecha).

## 3 · Entregables

**Se ve:** seis cifras y el mapeo de los siete nombres de la guía ([índice](../entregables/00-indice.md)).

| Cifra | Qué es |
|---|---|
| **53** | issues: 38 cerrados y 15 abiertos |
| **43** | PR fusionados, todos con la etiqueta `agente` |
| **186** | commits: 136 con el trailer `Agente:` |
| **1211** | pruebas en verde en el CI, sin cargar pesos |
| **41** de 58 | escenarios que cumplen: 4 parciales, 3 pendientes y 10 recortados |
| **46** | ramas en el repositorio público |

**Pendiente, a la vista:** GPU en Colab, Blender y glTF Validator, prueba sin internet y el release `v1.0.0`.

**Notas del orador**

> Todo está en un repositorio público: 53 issues, 43 pull requests fusionados y 186 commits; 136 dicen qué rol de agente los escribió. GitHub no deja fusionar si las pruebas fallan: son 1211 pruebas que no necesitan los pesos del modelo. Y el dato honesto: de 58 escenarios de las specs, 41 cumplen, 4 a medias, 3 sin evidencia todavía y 10 los recortamos, que son los del servidor MCP. Los documentos que pide la guía están en un índice.

**Si preguntan por los 50 commits sin trailer, o qué escribió el humano.** Ninguno está escrito a mano:

- 43 son merges de PR;
- 5 son del Orquestador, con la línea `Agente:` en un párrafo aparte, y git no la cuenta como trailer (`190d95c`, `9a94bc7`, `1eefdaf`, `5e7dc65` y `72935a6`);
- 2 son anteriores a la convención (`fd3226c`, `2b1e5c2`).

Lo que puso la persona son las decisiones, las aprobaciones y la dirección, registradas en el [AI log](../ai-log.md).

## 4 · AI log y roles de los agentes

**Se ve:** la tabla de sesiones y commits por rol, **11** roles, **53** sesiones (con la de esta tarea), **136** commits de agente (Opus 5.5: 84, Sonnet 5.5: 52), una corrección concreta del 2-dic y el **13 de 14** de defectos sembrados. <!-- fuente: docs/ai-log.md, entradas «2026-12-02 · Documentador» y «2026-12-08 · Desarrollador (tarea 6.1, pipeline)» -->

**Notas del orador**

> ¿Cómo se usan agentes sin perder calidad? Dirige una persona y cada agente tiene un rol: diez roles de agente. Cada sesión queda anotada en el AI log, con lo que se pidió, lo que salió y lo que corregí. Y corregir importa: el 2 de diciembre un agente empezó a trabajar con documentos de otro proyecto, y lo frené. Un día antes había cambiado el objetivo entero, cuando todavía no había código. Además probamos las pruebas: rompimos el pipeline a propósito 14 veces y detectaron 13.

Conviene saberlo por si preguntan: en la mayoría de las entradas, «Corrección humana» dice «ninguna por ahora».

## 5 · Límites y paso a la demo

**Se ve:** tres límites (una sola foto, la boca tapada, la mejora futura), «Demo en vivo» y la dirección del repositorio. <!-- fuente: README.md, «Límites»; TRELLIS.2: github.com/microsoft/TRELLIS.2, consultado el 2026-12-12: código y modelo MIT, pide GPU NVIDIA de 24 GB o más y solo está probado en Linux -->

**Notas del orador**

> Los límites, sin maquillaje. Es una sola foto, así que la parte de atrás la inventa el modelo. Y la boca de la taza sale tapada, porque TripoSR guarda la forma con poco detalle. Más adelante se podría usar TRELLIS.2, que también es MIT pero pide una tarjeta NVIDIA. Ahora sí, la demo.

## Formato

El Director eligió **HTML + PDF** el 9-dic y aprobó el diseño («Porcelana y cuarzo», con los tokens de [`tokens.css`](../diseno/interfaz/tokens.css)).

- En [`diapositivas.html`](diapositivas.html): flechas o barra espaciadora para avanzar, **N** muestra las notas, **F** pone la pantalla completa. Se abre desde el repositorio clonado, porque usa imágenes por ruta relativa.
- El PDF se regenera desde la raíz, en Git Bash. Usá un perfil nuevo cada vez: Edge puede conectarse solo con la cuenta de Windows.

```bash
"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless=new --disable-gpu --disable-sync --disable-features=msImplicitSignin --no-first-run --no-pdf-header-footer --user-data-dir="$(cygpath -w "$(mktemp -d)")" --print-to-pdf="$(pwd -W)/docs/presentacion/diapositivas.pdf" "file:///$(pwd -W)/docs/presentacion/diapositivas.html"
```

El 12-dic se miraron las 5 páginas del PDF como imágenes (con la API de PDF de Windows): sin texto cortado ni encimado.

## Cifras y cómo rehacerlas

Cambian con cada PR: **rehacelas el 13-dic**. Desde la raíz, en Git Bash. Después se corrigen este archivo y el HTML, y se regenera el PDF.

```bash
git fetch origin
# issues, y PR fusionados [total, con etiqueta agente]
gh issue list --state all --limit 300 --json state --jq 'group_by(.state)|map({(.[0].state):length})|add'
gh pr list --state merged --limit 300 --json labels --jq '[length, ([.[]|select(any(.labels[]; .name=="agente"))]|length)]'
# commits, por rol (la línea sin nombre son los que no tienen trailer) y merges de PR
git rev-list --count origin/main
git log origin/main --format='%(trailers:key=Agente,valueonly,separator=)' | sort | uniq -c
git log origin/main --merges --grep='^Merge pull request' --oneline | wc -l
# por modelo, solo los commits con trailer Agente
git log origin/main --format='%(trailers:key=Agente,valueonly,separator=)|%(trailers:key=Co-Authored-By,valueonly,separator=)' | python -c "import sys,collections; print(collections.Counter(l.split('|')[1].strip() for l in sys.stdin if not l.startswith('|')).most_common())"
# ramas
gh api "repos/JustinBr88/conversor3d/branches?per_page=100" --jq length
# pruebas: el último CI en verde de main
gh run view "$(gh run list --branch main --status success --limit 1 --json databaseId --jq '.[0].databaseId')" --log | python -c "import re,sys; print(*re.findall(r'\d+ passed.*', sys.stdin.buffer.read().decode('utf-8','replace')))"
# sesiones del AI log, total y por rol
uv run python -X utf8 -c "import collections,sys; sys.path.insert(0,'tests'); from test_ai_log import *; a=[t for t,_,_ in apartados(LOG.read_text(encoding='utf-8')) if ENTRADA.fullmatch(t)]; print(len(a), collections.Counter(r for t in a for r in roles_de(t)).most_common())"
```

- **Escenarios:** la tabla «Resumen» de [`verify-report.md`](../../openspec/changes/conversor-2d-3d/verify-report.md).
- **Roles:** la tabla «Roles» de [`CLAUDE.md`](../../CLAUDE.md).
- **13 de 14:** la entrada de la tarea 6.1 en el [AI log](../ai-log.md). **Tiempos:** [`mediciones.md`](../mediciones.md), 9.1.
