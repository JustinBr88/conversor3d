# Especificación: entrada-imagen

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RF-01, RF-02 · Fuente: `exploration.md` §3.1–3.2, D3 · RFC 2119 en mayúsculas.

## Propósito

Validar la foto y aislar el objeto principal (D3) en la **imagen preparada** para `reconstruccion-3d`.

## Requisitos

### Requisito: Formatos admitidos (RF-01)

El sistema MUST aceptar JPG, PNG y WebP detectados por contenido, no por extensión. Otro formato, o un archivo inexistente, vacío o corrupto, MUST rechazarse antes de cargar modelos, nombrando los formatos admitidos, sin traza y sin crear archivos. PNG en escala de grises o con paleta MUST convertirse a RGB (RGBA si tiene transparencia).

#### Escenario: Imagen admitida
- **Dado** un `foto.jpg` JPEG válido de 800×600
- **Cuando** se carga
- **Entonces** se obtiene una imagen RGB de 800×600

#### Escenario: Formato no admitido o archivo corrupto
- **Dado** un `dibujo.bmp`, un texto renombrado a `falso.png` o un JPG truncado
- **Cuando** se intenta cargar
- **Entonces** se rechaza con un mensaje que menciona "JPG, PNG o WebP", sin traza y sin crear archivos

### Requisito: Tamaño máximo (RF-01)

Si el lado largo supera 4096 px, la imagen (y su alfa) MUST reducirse a lado largo exactamente 4096 px, conservando la relación de aspecto (lado corto redondeado), y MUST emitirse un aviso con el tamaño original y el nuevo. Con lado largo ≤ 4096 px MUST NOT redimensionarse.

#### Escenario: Imagen muy grande
- **Dado** una imagen de 8000×6000
- **Cuando** se carga
- **Entonces** queda de 4096×3072 y el aviso informa "8000×6000 → 4096×3072"

#### Escenario: Límite exacto
- **Dado** una imagen de 4096×2000
- **Cuando** se carga
- **Entonces** no se redimensiona ni se emite aviso

### Requisito: Máscara del objeto (RF-02)

- Si la imagen tiene alfa con al menos un píxel transparente (α < 128 sobre 255), ese alfa MUST usarse como máscara (α ≥ 128) y MUST NOT invocarse la quita de fondo.
- Si no (sin alfa o alfa totalmente opaco), la máscara MUST obtenerse con `rembg` y su modelo local en `models/`.
- Las componentes conexas con menos del 1 % del área de la máscara MUST descartarse; si quedan varias, MUST tratarse como un único objeto y SHOULD emitirse el aviso "varios objetos".
- Si la máscara cubre menos del 0,1 % de la imagen, MUST fallar con "no se encontró un objeto en la foto", sin reconstruir ni crear archivos.

#### Escenario: Sin alfa útil
- **Dado** un JPG, o un PNG RGBA con α = 255 en todos los píxeles, y una quita de fondo de prueba que devuelve un círculo
- **Cuando** se aísla el objeto
- **Entonces** la quita de fondo se invoca una vez y la máscara es ese círculo

#### Escenario: PNG con alfa existente
- **Dado** un PNG RGBA con un círculo opaco sobre fondo transparente
- **Cuando** se aísla el objeto
- **Entonces** la máscara coincide con el círculo y la quita de fondo no se invoca

#### Escenario: No se encuentra objeto
- **Dado** un PNG totalmente transparente, o una quita de fondo que devuelve una máscara vacía
- **Cuando** se aísla el objeto
- **Entonces** falla con "no se encontró un objeto en la foto" y no se reconstruye ni se crea ningún archivo

### Requisito: Imagen preparada (RF-02)

El sistema MUST producir una imagen RGB cuadrada con el objeto centrado, el lado mayor de su caja envolvente igual al 85 % del lado del cuadro (`foreground_ratio` 0,85; ± 1 px) y el resto en gris 0,5 (128/255 ± 1), mezclando por alfa en los bordes. Esta imagen MUST quedar disponible para mostrarse antes de reconstruir (`interfaz-web`).

#### Escenario: Encuadre y fondo
- **Dado** una máscara rectangular de 300×100 px en una imagen de 1000×800
- **Cuando** se prepara la imagen
- **Entonces** es cuadrada, el objeto ocupa el 85 % del lado en horizontal y está centrado
- **Y** las esquinas valen gris 0,5
