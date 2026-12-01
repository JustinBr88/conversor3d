# Especificación: entrada-imagen

> Cambio `conversor-2d-3d` · dominio nuevo (spec completa; no hay spec principal previa).
> Trazabilidad: RF-01, RF-02, RF-04, RF-05 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Aceptar, validar y normalizar la imagen de entrada que consumen los modos relieve y objeto 360°, desde la web y desde la CLI.

## Requisitos

### Requisito: Formatos admitidos (RF-01)

El sistema MUST aceptar imágenes JPG, PNG y WebP, identificadas por su contenido decodificado y no solo por la extensión. Cualquier otro formato, o un archivo no decodificable, MUST rechazarse con un mensaje claro que nombre los formatos admitidos, sin traza de excepción y sin generar archivos de salida. Un PNG en escala de grises o con paleta MUST convertirse a RGB (RGBA si tiene transparencia).

#### Escenario: Imagen admitida
- **Dado** un archivo `foto.jpg` JPEG válido de 800×600
- **Cuando** se carga
- **Entonces** se obtiene una imagen RGB de 800×600 lista para procesar

#### Escenario: Formato no admitido
- **Dado** un archivo `dibujo.bmp` (o `.gif`, `.tiff`)
- **Cuando** se intenta cargar
- **Entonces** se rechaza con un mensaje que indica "JPG, PNG o WebP"
- **Y** no se crea ningún archivo de salida

#### Escenario: Extensión engañosa o archivo corrupto
- **Dado** un archivo de texto renombrado a `falso.png`
- **Cuando** se intenta cargar
- **Entonces** se rechaza con el mismo tipo de mensaje claro, sin traza de excepción

#### Escenario: PNG con paleta o en escala de grises
- **Dado** un PNG en modo `L` o `P`
- **Cuando** se carga
- **Entonces** se convierte a RGB (RGBA si la paleta tiene transparencia) y se procesa normalmente

### Requisito: Conservación del canal alfa (RF-01, RF-04)

Si la entrada tiene canal alfa (PNG/WebP), el sistema MUST conservarlo junto a la imagen de trabajo para que la malla excluya los píxeles transparentes y la textura lo mantenga (ver `malla-relieve`). La estimación de profundidad MUST usar solo los canales RGB.

#### Escenario: PNG o WebP transparente
- **Dado** un PNG o WebP RGBA con fondo totalmente transparente
- **Cuando** se carga
- **Entonces** la imagen de trabajo conserva el alfa original
- **Y** el modelo de profundidad recibe solo RGB

#### Escenario: Imagen sin alfa
- **Dado** un JPG
- **Cuando** se carga
- **Entonces** se trata como totalmente opaca (alfa = 1 en todos los píxeles)

### Requisito: Tamaño máximo de entrada (RF-02, RF-05)

Si el lado largo de la entrada supera 4096 px, el sistema MUST reducirla para que el lado largo mida exactamente 4096 px, conservando la relación de aspecto (lado corto redondeado al entero más cercano) y reduciendo el alfa de la misma forma, y MUST emitir un aviso visible en la web y en la CLI con el tamaño original y el nuevo. Las imágenes con lado largo ≤ 4096 px MUST NOT redimensionarse en este paso. La imagen resultante es la **imagen de trabajo**: define el tamaño del PNG de profundidad y de la textura.

#### Escenario: Imagen muy grande
- **Dado** una imagen de 8000×6000
- **Cuando** se carga
- **Entonces** la imagen de trabajo mide 4096×3072
- **Y** se emite un aviso que informa 8000×6000 → 4096×3072

#### Escenario: Límite exacto
- **Dado** una imagen de 4096×2000
- **Cuando** se carga
- **Entonces** no se redimensiona ni se emite aviso
