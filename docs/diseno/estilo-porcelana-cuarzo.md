# Estilo "Porcelana y cuarzo"

Guía visual de la interfaz web de conversor3d (RF-08). La maqueta navegable está en [`interfaz/index.html`](interfaz/index.html) y los valores, en [`interfaz/tokens.css`](interfaz/tokens.css), que es la fuente única: la app Gradio toma esos mismos números.

Para verla:

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory docs/diseno/interfaz
```

Después abre `http://127.0.0.1:8765/`. La barra de abajo cambia entre los cinco estados; `?estado=listo` (o `inicio`, `foto`, `convirtiendo`, `error`) abre uno directo.

## 1. Concepto

- **Metáfora.** Una pared de losas de porcelana. Las losas se tocan y la junta, de 6 px, forma la grilla: se lee como colocación de piezas, no como divisores de un tablero. El visor del modelo es una losa de cuarzo con vetas, la única piedra de la pared.
- **Gesto.** Dejas una foto en un cuenco de porcelana y sale una pieza.
- **Momento firma.** La conversión es una reparación *kintsugi*. Una grieta gris cruza el cuarzo y, a medida que terminan las cinco etapas (recorte, reconstrucción, simplificación, horneado de textura, exportación), el oro la va llenando, con un nodo por etapa. Al terminar, un brillo de esmalte recorre el visor una sola vez.
- **Detalles con sentido.**
  - El botón **Convertir** es *bizcocho* (porcelana mate, todavía sin esmaltar) mientras no hay foto y se *esmalta* en cobalto cuando la cargas.
  - El cuenco lleva el doble filete de cobalto de los platos azul y blanco.
  - Los archivos de salida son azulejos de la misma pared. Sin modelo son bizcocho; con el modelo listo, el `.glb` se esmalta porque es el paso siguiente.
  - Mientras convierte, el nombre de la etapa en curso ocupa el lugar del título; si algo falla, el mensaje de error ocupa ese mismo lugar.

## 2. Materiales

| Material | Token | Valor | Dónde |
|---|---|---|---|
| Porcelana esmaltada (fría, *qingbai*) | `--porcelana` | `#F6F8FB` | Todas las losas |
| Porcelana honda | `--porcelana-honda` | `#ECEFF3` | Cuenco, campos, rieles |
| Brillo del esmalte | `--porcelana-brillo` | `oklch(99% 0.005 250)` | Reflejos, nunca como fondo |
| Bizcocho | `--bizcocho` | `#E5E2DC` | Controles deshabilitados y azulejos sin modelo |
| Cuarzo | `--cuarzo` | `#F1EEE9` | Losa del modelo |
| Veta del cuarzo | `--veta-cuarzo` | `#7D766B` | Vetas, con opacidad baja |
| Junta | `--junta` | `#BFC6CF` | La grilla |
| Cobalto | `--cobalto` | `#23407A` | Acento único: acción, selección, foco |
| Oro (kintsugi) | `--oro` / `--oro-texto` | `#9C7838` / `#7A5E2C` | Veta y etapas hechas |

La porcelana es fría y el cuarzo, tibio. Ese contraste es lo que separa la pared del visor sin bordes. La porcelana **no tiene grano**: el esmalte es liso, y el grano de papel era un recurso gastado.

Las vetas del cuarzo son líneas diagonales que `feDisplacementMap` deforma con ruido (`feTurbulence`), con un halo difuso, como en el mármol: van en una dirección y no forman curvas de nivel. Una máscara las calma en dos zonas: detrás del texto grande y en la banda de abajo, donde corren la veta de oro y los nombres de las etapas.

## 3. Tinta, estados y contraste

Medido con la fórmula de luminancia de WCAG 2.2:

| Par | Contraste | Uso |
|---|---|---|
| `--grafito-3` sobre porcelana / porcelana honda / cuarzo | 5,7 / 5,2 / 5,2 : 1 | Texto secundario |
| `--cobalto` sobre porcelana / cuarzo | 9,6 / 8,7 : 1 | Acento y foco |
| `--porcelana` sobre `--cobalto` | 9,6 : 1 | Texto del botón |
| `--oro` sobre cuarzo | 3,5 : 1 | Veta (gráfico, mínimo 3:1) |
| `--oro-texto` sobre cuarzo | 5,2 : 1 | Etapas hechas |
| `--aviso` sobre `--aviso-fondo` | 6,1 : 1 | Aviso de CPU |
| `--error` sobre `--error-fondo` | 7,2 : 1 | Errores |
| `--borde-campo` sobre porcelana honda | 3,4 : 1 | Borde del campo numérico y del riel del deslizador |
| `--grafito-2` sobre cuarzo | 6,8 : 1 | Pista del visor, paso de la etapa |
| Filete exterior del cuenco (cobalto al 65 %) sobre porcelana honda | 3,6 : 1 | Borde del cuenco |
| `--cobalto` sobre porcelana honda | 8,7 : 1 | Borde de la perilla y de la textura elegida |

## 4. Tipografía

Solo fuentes del sistema, porque RNF-01 pide que funcione sin red. Hay tres familias, cada una con un papel:

| Papel | Token | Fuente (Windows) | Se usa en |
|---|---|---|---|
| Títulos | `--font-display` | Sitka Heading | Marca, títulos de losa, "Tu foto, hecha pieza." |
| Texto | `--font-body` | Segoe UI Variable Text | Etiquetas, ayudas, botones, mensajes |
| Cifras y medidas | `--font-outlier` | Bahnschrift | Triángulos, metros, px, extensiones |

- La escala es 1,2 (`--text-xs` 12 px a `--text-6xl` 57 px). El texto corrido arranca en 16 px.
- Las etiquetas van en la fuente de texto, un paso más chicas, en oración y sin espaciado extra. Nunca en versalitas.
- No hay cursivas sueltas dentro de un título.
- El jarrón del lienzo usa los mismos tokens: el script los lee con `getComputedStyle`.

## 5. Medidas

- Espaciado en la escala de 4 px (`--space-2xs` 4 a `--space-xl` 40).
- Junta de 6 px (`--junta-ancho`).
- Radios: losa 3 px, campo 10 px, cuenco 14 px.
- Alturas: campo 44 px, segmentos y controles del visor 40 px, botón principal 52 px.
- La pared se limita a 1440 px y se centra. A 1440 × 900 entra entera en pantalla: mide 900 px justos.
- Por debajo de 1180 px pasa a seis columnas, y por debajo de 760 px, a una.

## 6. Movimiento

Solo se mueve algo cuando cambia el estado; nada se mueve en reposo.

| Momento | Qué pasa | Duración |
|---|---|---|
| Se carga la foto | El botón se esmalta: un brillo lo cruza una vez | 1 s |
| Avanza una etapa | El oro avanza por la grieta hasta el nodo, el nodo en curso late y su nombre aparece en grande | 760 ms |
| Se muestra el recorte | El medallón aparece (RF-02: antes del modelo) | 220 ms |
| Termina | Se cierran las ramas de oro, pasa el brillo y los azulejos suben uno tras otro | 1,15 s |
| Resultado | El jarrón aparece y da un giro de presentación que frena solo; después queda quieto | 4,5 s |

- El giro dura menos de 5 s y no vuelve a arrancar, así que no hace falta un botón de pausa (WCAG 2.2.2).
- El hover de Convertir solo aclara el esmalte. No hay barridos al pasar el puntero ni pulsos en el resumen.
- Con `prefers-reduced-motion: reduce` no hay giro, barridos ni escalonado: los estados cambian al instante.
- El lienzo deja de dibujar cuando sale de la pantalla (IntersectionObserver).

## 7. Estados

| Estado | Foto | Botón | Modelo | Resumen y archivos |
|---|---|---|---|---|
| inicio | Cuenco vacío; recibe la foto con clic o soltándola | Bizcocho, "Primero elige una foto" | "Tu foto, hecha pieza." | Raya fina en cada cifra; azulejos bizcocho, "Sin generar" |
| foto | Copia enmarcada y ficha | Esmaltado, "Puede tardar varios minutos" | Igual | Igual |
| convirtiendo | Deshabilitado | "Convirtiendo", "2 de 5" | Aviso de CPU, nombre de la etapa en grande, veta avanzando, recorte | Raya fina |
| listo | Copia | "Convertir de nuevo" en segundo plano (porcelana con filete); se vuelve a esmaltar si cambia un ajuste | Jarrón, controles de la vista, escala en metros, ejes | Cifras, con "Tiempo: lo mide la app"; `.glb` esmaltado y los otros tres azulejos activos |
| error | Copia; el cuenco se enciende | "Convertir" | El mensaje ocupa el lugar del título, con "Elegir otra foto"; el nodo falla en rojo | Raya fina |

En `listo`, cambiar un ajuste no cambia el modelo en vista: la escala y el resumen siguen mostrando la conversión hecha hasta que se convierte de nuevo.

El texto del aviso de CPU es el de la spec `reconstruccion-3d`: "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos". El de error es el de `interfaz-web`.

## 8. Accesibilidad

- Hay un enlace para saltar al contenido.
- Todo control tiene `:focus-visible` instantáneo en cobalto. En los azulejos el anillo va hacia adentro, para que el azulejo vecino no lo tape; en el `.glb` esmaltado es de porcelana.
- Los deshabilitados cambian tres cosas a la vez: el fondo, la tinta y el cursor.
- **Convertir usa `aria-disabled`, no `disabled`.** Así el foco no se pierde al pulsarlo y "Primero elige una foto" se puede alcanzar con el teclado. Si la conversión falla, el foco pasa a "Elegir otra foto". La página nunca se desplaza sola.
- Un `aria-live` anuncia las etapas, el resultado y la foto cargada.
- **Cada etapa dice su estado en texto**, no solo en color: "completada", "en curso", "pendiente" o "falló", en texto oculto. La etapa en curso lleva además `aria-current="step"`.
- **El visor se usa sin arrastrar** (WCAG 2.5.7). Una fila de botones gira a cada lado, acerca, aleja y vuelve a la vista inicial. El lienzo tiene un nombre corto y apunta con `aria-describedby` a la pista visible; también responde a flechas, `+` y `-`.
- El lienzo solo recibe el puntero cuando hay modelo, y con `touch-action: pan-y`: en el teléfono, deslizar en vertical sigue moviendo la página.
- Lo que se desvanece (el título vacío, el medallón, los controles del visor) pasa a `visibility: hidden` al terminar, para que el lector de pantalla no lea lo que no se ve.
- El recorte tiene texto alternativo, porque está para que el usuario lo revise.
- **La dimensión se valida y avisa** (WCAG 3.3.1). Fuera de 0,01 a 100, el campo se marca con `aria-invalid`, aparece "Escribe un valor entre 0,01 y 100." y Convertir lleva el foco al campo. El valor nunca se corrige a escondidas.
- Los componentes llegan a 3:1 o más: filete del cuenco, perilla, riel y textura elegida (ver la tabla de contraste).
- Los azulejos sin modelo dicen "todavía no hay modelo" en su nombre accesible.
- El cuenco cambia de nombre accesible cuando ya hay foto ("Cambiar foto").
- Sin JavaScript se ve el estado inicial completo; nada depende del script para aparecer.

## 9. Qué cambió con Hallmark

La primera versión de la maqueta tenía buena idea, pero caía en el aspecto de plantilla:

- etiquetas en versalitas espaciadas;
- cadenas con punto medio;
- puntos de estado decorativos;
- un sello girado;
- cursiva dentro del título;
- grano de papel;
- biseles;
- una cifra inventada ("≈ 3 min en CPU");
- 66 colores sueltos fuera de los tokens.

El linter de Hallmark (`sloplint`) daba **99 FAIL y 41 REFLEX**. Después del rediseño da **0 FAIL, 0 REFLEX y 0 WARN**, y conserva los enlaces, campos e ids del original.

Las decisiones que quedan registradas en el sello del CSS:

- **El gris del recorte es `#808080` exacto**, porque TripoSR compone el objeto sobre gris 0,5.
- **Solo dos objetos con relieve**: el botón esmaltado y el cuenco hundido. Son el material que pidió el usuario; el resto de las losas es plano.

Otros cambios de contenido:

- La foto de muestra informa su tamaño real (600 × 800 px).
- El tiempo del resumen dice "Lo mide la app". RNF-02 todavía no está medido, y la maqueta no muestra un tiempo que la app no midió.
- La barra de estados lo aclara: "Maqueta con datos de muestra".
- Los azulejos no anuncian una descarga que no ocurrió.

### Revisiones finales

Dos revisiones en subagentes de contexto fresco, sin acceso a la conversación:

- **Revisión final de Hallmark: 8 hallazgos, 7 resueltos y 1 contestado.**
  - Resueltos:
    - la losa vacía mientras convierte, que ahora muestra la etapa;
    - el error centrado;
    - los azulejos inactivos en bizcocho;
    - las vetas que parecían curvas de nivel;
    - la junta de 2 px, que se leía como divisor;
    - el barrido del hover y el pulso del resumen, eliminados;
    - la barra de escala que en el teléfono chocaba con el medallón.
  - Contestado: el pedido de volver a "≈ 3 min en CPU" queda afuera porque la cifra no está medida. Se usa el texto de la spec, "Puede tardar varios minutos".
- **Crítica de diseño y accesibilidad (`design:design-critique` + `design:accessibility-review`): 12 hallazgos, 10 resueltos y 2 en parte.** Están en la sección 8. Los dos parciales:
  - **La rueda sigue acercando en `listo`.** `gr.Model3D` hace lo mismo con `zoom_speed`, y en los demás estados el lienzo ya no atrapa la rueda.
  - **Solo el cuenco recibe la foto soltada.** El revisor proponía toda la losa de cuarzo, pero en la app eso lo hace `gr.Image` solo en su área. En su lugar se reforzó el cuenco: el filete pasó a 3,6:1 y se enciende al arrastrar encima.

## 10. Paso a Gradio

Verificado en la documentación oficial de Gradio:

- Un nombre de fuente como texto se carga como fuente del sistema; `GoogleFont` la bajaría de internet.
- `.set()` acepta variables y sus versiones `_dark`.
- `Model3D` tiene `clear_color` (RGBA de 0 a 1), `camera_position`, `zoom_speed` y `height`.
- `gr.DownloadButton` descarga un archivo.

Mapeo de regiones:

| Maqueta | Gradio |
|---|---|
| Pared y losas | `gr.Blocks` con `gr.Row`/`gr.Column` y `elem_classes="losa"`; la junta es el `gap` sobre fondo `--junta` |
| Cuenco | ~~`gr.Image(type="filepath", sources=["upload"])`~~ → `gr.File(file_count="single", file_types=["image"])` con `elem_id="cuenco"`, más una copia propia: `gr.Image` de solo lectura y la ficha (`web.html_ficha`). Desvío A13, aprobado en la decisión 0.3 de `tasks.md`: `gr.File` conserva el nombre, los bytes y el alfa |
| Triángulos, textura y dimensión | `gr.Slider(1000, 100000, step=1000, value=20000)`, `gr.Radio([512, 1024, 2048], value=1024)` y `gr.Number(value=1.0, minimum=0.01, maximum=100)` |
| Convertir | `gr.Button(variant="primary")`; en `listo` pasa a secundario hasta que cambie un ajuste |
| Recorte | `gr.Image` de salida, que se muestra antes del modelo (RF-02) |
| Visor | `gr.Model3D(clear_color=(0, 0, 0, 0))`: el fondo transparente deja ver las vetas, puestas como `background-image` del contenedor |
| Controles de la vista | Fila de `gr.Button` que cambia `camera_position` del `gr.Model3D`. En la app llevan el nombre en texto ("Girar a la izquierda"…) y no el ícono: `gr.Button` no acepta `aria-label`. Por eso la pista baja a su propia línea |
| Etapas y veta | `gr.HTML` con el SVG de la veta, actualizado desde el generador de la conversión (`yield` por etapa) |
| Aviso y error | En la app (7.4): el aviso de CPU, en la cinta (`gr.HTML`); los demás avisos, en `gr.Warning(title="Aviso")`; el error, en la cinta que ocupa el lugar del título, con "Elegir otra foto" |
| Resumen | `gr.HTML` o `gr.Markdown` con las cuatro cifras |
| Archivos | Cuatro `gr.DownloadButton`, uno por archivo |

Tema (boceto; los nombres de variables salen de la guía de theming de Gradio):

```python
tema = gr.themes.Base(
    font=["Segoe UI Variable Text", "Segoe UI", "system-ui", "sans-serif"],
    font_mono=["Bahnschrift", "Segoe UI", "monospace"],
).set(
    body_background_fill="#ECEFF3",
    block_background_fill="#F6F8FB",
    block_border_width="0px",
    button_primary_background_fill="linear-gradient(180deg, #2E5096 0%, #23407A 55%, #182E59 100%)",
    button_primary_text_color="#F6F8FB",
    slider_color="#23407A",
)
```

- Con `gradio>=5` el tema va en `gr.Blocks(theme=tema)`. En Gradio 6 pasó a `demo.launch(theme=tema)`. Con la 6.17.3 de `uv.lock`, `app.py` pasa `theme` y `css` a `launch` (V8, confirmado en la 7.4).
- El resto (vetas, veta de oro, bizcocho, azulejos) va como CSS propio, sacado de `tokens.css` y pasado con `css=` / `css_paths=`.

## 11. Puntos abiertos

- **Forzar el tema claro.** Gradio sigue el modo oscuro del sistema. Hay dos caminos: abrir con `?__theme=light` o repetir los valores en las variables `_dark`. Falta elegir uno.
- **Nombres sin verificar.** Los selectores internos de Gradio para el contenedor de `Model3D` y del `gr.Image` cambian entre versiones; se fijan en apply.
- **Controles de la vista en Gradio.** Falta confirmar que `gr.Model3D` acepte un `camera_position` nuevo desde un evento sin recargar el modelo. Si no lo acepta, los botones se arman con JavaScript propio sobre el visor.
- **Convertir secundario y `.glb` esmaltado.** Falta confirmar que el evento pueda devolver `gr.Button(variant="secondary")` y que `gr.DownloadButton` acepte `variant="primary"` en la versión fijada.
- **Aviso de la dimensión.** Falta ver cómo avisa `gr.Number` cuando el valor sale de rango. Si no alcanza, la función valida y devuelve el mensaje junto al campo.
- **Medallón y jarrón en el teléfono.** A 375 px, el borde izquierdo del medallón roza unos 12 px del hombro del jarrón. Se ve como una pieza apoyada encima; si molesta, el medallón baja a 88 px.
- **Capturas del panel del editor.** El panel dibuja un cuadro solo cuando captura, así que una transición que arrancó entre dos capturas aparece en su punto de partida: por ejemplo, el título vacío "fantasma" detrás de la etapa. No es un error de la maqueta: una segunda captura sale limpia.
- **Captura con el render de Hallmark.** No corrió porque `puppeteer-core` no está instalado. Las capturas se hicieron con el navegador del editor.
- **Familias fuera de Windows.** En macOS o Linux, Sitka, Segoe UI Variable y Bahnschrift caen a Georgia, el sans del sistema y DIN si existe. La maqueta se revisó solo en Windows.

## Referencias

- Skills usados:
  - `unique-web-design`: concepto, metáfora y momento firma, con las fichas Santal, Agrumea y Bulletproof de su galería;
  - Hallmark: piso, linter y revisión final;
  - `design:design-critique` y `design:accessibility-review`: en lugar de Impecable, que no está instalado.
- Specs: `interfaz-web`, `reconstruccion-3d` y `entrada-imagen` en `openspec/changes/conversor-2d-3d/specs/`.
