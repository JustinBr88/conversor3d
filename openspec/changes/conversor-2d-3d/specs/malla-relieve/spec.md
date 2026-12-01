# Especificación: malla-relieve

> Cambio `conversor-2d-3d` · dominio nuevo (spec completa; no hay spec principal previa).
> Trazabilidad: RF-03, RF-04, RF-05, RF-08 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Convertir la imagen de trabajo y su disparidad normalizada en una malla 2.5D texturizada, sin bordes estirados, y exportarla.

## Parámetros

| Parámetro | Defecto | Dominio válido | Efecto |
|-----------|---------|----------------|--------|
| `intensidad` | 0.3 | ≥ 0 (tope en design) | `z = intensidad × disparidad_normalizada` |
| `resolución` | 256 | entero ≥ 2 (tope en design) | vértices en el lado largo de la grilla |
| `umbral de corte` | 0.08 | [0, 1] | salto máximo de disparidad por triángulo |

Valores fuera de dominio MUST rechazarse con un mensaje que indique el dominio válido.

## Requisitos

### Requisito: Geometría y ejes (RF-03, RF-05)

La malla MUST construirse sobre una grilla regular con `resolución` vértices en el lado largo (o el lado largo en píxeles de la imagen de trabajo, si es menor), lado corto proporcional y 2 triángulos por celda. La grilla completa MUST abarcar 1.0 unidad en el lado largo, centrada en el origen en XY. Ejes glTF: +Y arriba (fila superior de la imagen en +Y), +X a la derecha (columna izquierda en −X) y relieve hacia +Z (hacia el observador), con z = 0 en disparidad 0 y z = `intensidad` en disparidad 1.

#### Escenario: Escala y centrado
- **Dado** una imagen de 1024×512, `resolución` 256 e `intensidad` 0.3
- **Cuando** se genera la malla
- **Entonces** la grilla tiene 256 vértices en X y ≈128 en Y; X ∈ [−0.5, 0.5] e Y ≈ [−0.25, 0.25] (tolerancia 1 %)
- **Y** z ∈ [0, 0.3], con z = 0.3 en el píxel más cercano

#### Escenario: Intensidad cero
- **Dado** `intensidad` 0
- **Cuando** se genera la malla
- **Entonces** todos los vértices tienen z = 0

#### Escenario: Resolución mayor que la imagen
- **Dado** una imagen de 100×50 y `resolución` 256
- **Cuando** se genera la malla
- **Entonces** la grilla tiene como máximo 100×50 vértices

### Requisito: Corte de bordes estirados (RF-04)

El sistema MUST descartar todo triángulo cuyo salto de disparidad normalizada (máx − mín de sus 3 vértices) sea mayor que `umbral de corte`. Si no queda ningún triángulo, MUST informar un error claro y MUST NOT exportar archivos.

#### Escenario: Escalón fondo/primer plano
- **Dado** una disparidad sintética con mitad izquierda 0 y mitad derecha 1, `umbral` 0.08
- **Cuando** se genera la malla
- **Entonces** ningún triángulo tiene vértices a ambos lados del escalón
- **Y** cada mitad conserva todos sus triángulos

#### Escenario: Umbral máximo
- **Dado** la misma disparidad y `umbral` 1
- **Cuando** se genera la malla
- **Entonces** se conservan los 2 triángulos de cada celda

#### Escenario: Malla vacía
- **Dado** una imagen con todos los píxeles con alfa < 0.5
- **Cuando** se genera la malla
- **Entonces** se informa un error claro y no se escribe ningún archivo

### Requisito: Exclusión por transparencia (RF-04)

Si la imagen de trabajo tiene alfa, los vértices cuyo píxel tiene alfa < 0.5 MUST excluirse y todo triángulo con alguno de ellos MUST descartarse. La textura exportada MUST conservar el canal alfa.

#### Escenario: Recorte con alfa
- **Dado** un PNG RGBA con un círculo opaco sobre fondo transparente
- **Cuando** se genera la malla
- **Entonces** solo quedan triángulos dentro del círculo
- **Y** la textura del `.glb` es RGBA

#### Escenario: Alfa en el límite
- **Dado** un vértice cuyo píxel tiene alfa exactamente 0.5
- **Cuando** se genera la malla
- **Entonces** el vértice se conserva

### Requisito: Textura y exportación (RF-03, RF-08)

El sistema MUST asignar UV desde las coordenadas de píxel de cada vértice, usar la imagen de trabajo a resolución completa como textura y exportar `.glb` texturizado, `.ply` y PNG de profundidad (ver `profundidad`), con nombres derivados del nombre base de la imagen. Como PLY no embebe texturas, el `.ply` SHOULD llevar color por vértice muestreado de la imagen.

#### Escenario: Exportación completa
- **Dado** una conversión de relieve exitosa de `gato.jpg`
- **Cuando** se exporta al directorio de salida
- **Entonces** existen el `.glb`, el `.ply` y el PNG de profundidad
- **Y** el `.glb` recargado con trimesh tiene vértices, caras, UV y textura del tamaño de la imagen de trabajo

#### Escenario: Apertura en visor y Blender (manual)
- **Dado** el `.glb` exportado
- **Cuando** se abre en el visor web y se importa en Blender
- **Entonces** se ve la foto sobre el relieve, sin espejado y con +Y arriba
