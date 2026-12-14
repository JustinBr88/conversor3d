# Guion de la demo

[Tarea 10.8](https://github.com/JustinBr88/conversor3d/issues/52). Demo de **3 minutos** (la duración la fija el profesor: **sin verificar**). Va después de las [diapositivas](diapositivas.md). **Sin ensayar:** los dos ensayos cronometrados del Director van del 11 al 14-dic.

Todos los comandos son de PowerShell, desde la carpeta del proyecto de siempre.

## Antes de salir de casa

1. **No recrear el `.venv`.** En uno nuevo, Windows bloquea `uv run conversor3d` (os error 4551). Actualizá el código a más tardar el día anterior, no el mismo día.
2. Calentar la caché de rembg:

```powershell
uv run python -c "import rembg"
```

3. Hacer la corrida de la línea de comandos y **dejar esa terminal abierta** con la salida a la vista. Cambiá la ruta por la de tu foto y **no la copies al repositorio**, que es público (`salida\` ya está ignorada por git):

```powershell
uv run python -m conversor3d.cli "$HOME\Pictures\taza.jpg" --salida salida\demo-cli
```

4. Crear el archivo roto en el escritorio:

```powershell
Set-Content -Path "$HOME\Desktop\roto.jpg" -Value "esto no es una imagen"
```

5. En otra terminal, levantar la web y abrir <http://127.0.0.1:7860>:

```powershell
uv run python app.py
```

6. **Hacer una conversión de calentamiento** con `taza.jpg`. Después, recargar la página. No cerrar la terminal.
7. Copiar la carpeta `salida` a una carpeta de respaldo fuera del proyecto, y tener a mano el **video de respaldo** (lo graba el Director).
8. Notebook **enchufada** y sin ahorro de energía. Cerrar lo que sobre. Elegir el zoom del navegador y no tocarlo. A 1440×900 **hay que desplazarse** para llegar a Convertir, al resumen y a las descargas.

## En vivo

| # | Tiempo | Qué hacer | Qué decir |
|---|---|---|---|
| 1 | 0:00–0:15 | Mostrar la web, arriba | «Es local: corre en esta notebook, sin tarjeta gráfica.» |
| 2 | 0:15–0:30 | Arrastrar `taza.jpg`, señalar los ajustes, bajar y pulsar **Convertir** | «Una sola foto. Se pueden elegir triángulos, textura y tamaño real.» |
| 3 | 0:30–1:30 | Subir hasta el visor. Se ven el recorte y las etapas | El texto de abajo |
| 4 | 1:30–2:05 | Girar y acercar el modelo | «La parte de atrás la infirió el modelo. La boca sale tapada y queda un poco inclinada, porque la foto se tomó desde arriba.» |
| 5 | 2:05–2:20 | Bajar al resumen y a los archivos | «Unos veinte mil triángulos, medidas en metros, y cuatro archivos: glb, obj, mtl y la textura.» |
| 6 | 2:20–2:45 | Subir `roto.jpg` y pulsar **Convertir** | «Y si le doy un archivo roto, avisa en español qué pasó y qué formatos usar.» |
| 7 | 2:45–3:00 | Pasar a la terminal de la línea de comandos | «La misma conversión en una línea: es el mismo código que usa la web.» |

### Qué decir mientras convierte (paso 3, cerca de un minuto)

> Primero ven el recorte: la foto sin fondo y centrada, que es lo que le llega al modelo. Ahora está en la etapa larga, la reconstrucción: TripoSR, un modelo de IA con licencia MIT, infiere la forma completa, también lo que la foto no muestra. Todo pasa en esta notebook, y la foto no se manda a ningún servidor. Después vienen las etapas que escribimos nosotros: simplificar la malla a unos veinte mil triángulos, ponerla en metros con el eje Y hacia arriba, hornearle la textura y escribir los archivos. Eso es lo que convierte una malla cruda en un modelo que se puede usar.

- El error tiene que ser con un `.jpg` roto. **No usar un `.txt`**: ese aviso sale en inglés.
- Si no aparece «Elegir otra foto», recargar la página.
- **Blender:** abrir el `.glb` **solo si** ya lo probaste antes ([tarea 9.3](https://github.com/JustinBr88/conversor3d/issues/40), pendiente). Si no, no se abre.

## Plan B

| Si pasa esto | Hacer esto |
|---|---|
| A los 2 minutos la conversión no terminó, o da error | Decir «tengo una corrida anterior» y mostrar el video de respaldo |
| La web no levanta | Mostrar la terminal con la corrida ya hecha y la carpeta de respaldo |
| Nada anda en la PC | El video, y la captura [`img/web-modelo-en-visor.png`](img/web-modelo-en-visor.png) |

No hace falta internet para convertir, pero **la app con la red apagada no se probó de punta a punta** ([tarea 9.4](https://github.com/JustinBr88/conversor3d/issues/41)). Si lo preguntan, decirlo así.

## Preguntas probables

**¿Cómo se coordinan los agentes?** Una sesión principal, el Orquestador, reparte una tarea por sesión, cada una en su rama y su worktree, y como mucho cuatro a la vez por el límite de uso. `tasks.md` fija las dependencias y quién toca cada archivo compartido; todo llega a `main` por PR.
→ [`CLAUDE.md`](../../CLAUDE.md), [`tasks.md`](../../openspec/changes/conversor-2d-3d/tasks.md)

**¿Qué hizo el humano?** Decidió el alcance y la fecha, aprobó specs, diseño, descargas y recortes, y corrigió a los agentes cuando hacía falta. No escribió código a mano: su trabajo es dirigir.
→ [`ai-log.md`](../ai-log.md), «Correcciones y decisiones del Director»

**¿Por qué la calidad es esa, comparada con servicios como Tripo H3.1?** Elegimos TripoSR por su licencia MIT y porque corre en una CPU, sin nube; sus triplanos de 64×64 limitan el detalle. Los servicios comerciales son cerrados y corren en sus servidores; no los medimos. La mejora posible es TRELLIS.2: MIT, pero pide una GPU NVIDIA de 24 GB, y algunas de sus dependencias tienen otra licencia.
→ [`README.md`](../../README.md), «Límites»; [`exploration.md`](../../openspec/changes/conversor-2d-3d/exploration.md)

**¿Cómo se garantiza la calidad?** Las specs se escribieron antes que el código, con 58 escenarios. GitHub no deja fusionar sin el CI en verde, cada PR de código pasa por revisión, y el `verify-report` dice cuáles cumplen y cuáles no.
→ [`verify-report.md`](../../openspec/changes/conversor-2d-3d/verify-report.md), [`ci.yml`](../../.github/workflows/ci.yml)

**¿Por qué se recortó el servidor MCP?** El Director adelantó la fecha tope al 10-dic y el MCP era opcional (RF-11 es MAY). Quitarlo ahorró 5,5 horas; quedó escrito como decisión y mejora futura.
→ [`tasks.md`](../../openspec/changes/conversor-2d-3d/tasks.md), decisión 0.9 (a)

**¿Qué pasa si un agente se equivoca?** Hay capas: pruebas, CI, revisión y la persona. Un ejemplo real: la revisión de la tarea 6.3 vio que un modelo boca abajo pasaba la prueba de «de pie», y la prueba se corrigió.
→ [`ai-log.md`](../ai-log.md), «QA (tarea 6.3, primera conversión real)»

**¿Y las licencias?** El criterio es Apache-2.0, MIT, BSD-3-Clause o MIT-CMU; TripoSR y el código propio son MIT. Había dos casos dudosos, lo que empaquetan torch, numpy, scipy y scikit-image (E1) y los pesos de u2net (E2): el Director los aceptó el 12-dic y quedaron escritos.
→ [`licencias.md`](../licencias.md)
