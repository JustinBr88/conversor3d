# Especificación: postproceso-utilizable

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RF-04, RF-05, RF-06, RNF-07 · Fuente: `exploration.md` §3.4, §4.

## Propósito

Convertir la malla densa de TripoSR en un modelo utilizable (§4), testeable con mallas sintéticas (RNF-05).

## Requisitos

### Requisito: Parámetros (RF-04, RF-05, RF-06)

| Parámetro | Por defecto | Valores válidos |
|-----------|-------------|-----------------|
| Triángulos objetivo | 20 000 | entero 1 000–100 000 |
| Resolución de textura | 1024 px | 512, 1024 o 2048 |
| Dimensión mayor | 1,0 m | real 0,01–100 m |

Un valor fuera de rango MUST rechazarse antes de procesar, nombrando el rango y sin crear archivos.

#### Escenario: Parámetro inválido
- **Dado** triángulos objetivo 500 (o 200 000, textura 300, dimensión 0)
- **Cuando** se inicia la conversión
- **Entonces** se rechaza indicando el rango válido y no se reconstruye

### Requisito: Limpieza (RF-04)

El sistema MUST eliminar caras degeneradas (área ≤ 1e-12 o índices repetidos), vértices sin referenciar y componentes conexas con menos del 1 % de las caras, conservando siempre la componente más grande.

#### Escenario: Fragmentos sueltos
- **Dado** una icoesfera de 1 280 caras, un tetraedro aislado y 3 caras de área cero
- **Cuando** se limpia
- **Entonces** quedan solo las 1 280 caras de la esfera y ningún vértice sin referenciar

### Requisito: Simplificación (RF-04)

La malla limpia MUST decimarse a objetivo ± 10 % triángulos y SHOULD conservar la caja envolvente (± 2 % de la dimensión mayor por eje). Si ya tiene ≤ objetivo triángulos, MUST NOT decimarse ni subdividirse y MUST emitirse un aviso con la cantidad real.

#### Escenario: Decimación al objetivo
- **Dado** una icoesfera de 81 920 triángulos y objetivo 20 000
- **Cuando** se simplifica
- **Entonces** quedan 18 000–22 000 triángulos y la caja difiere ≤ 2 %

#### Escenario: Objetivo mayor que la malla
- **Dado** una icoesfera de 5 120 triángulos y objetivo 20 000
- **Cuando** se simplifica
- **Entonces** conserva sus 5 120 triángulos y se avisa que tiene menos que el objetivo

### Requisito: UV y textura horneada (RF-05)

Sobre la malla simplificada, el sistema MUST generar UV en [0, 1] sin solapamiento y hornear una textura PNG RGB cuadrada de la resolución elegida desde el color del objeto (`reconstruccion-3d`), no solo colores por vértice. Los bordes de las islas SHOULD dilatarse para evitar costuras. Contexto OpenGL en Colab: **sin verificar**.

#### Escenario: Campo de color sintético
- **Dado** una icoesfera y el campo de color = posición normalizada a [0, 1]
- **Cuando** se hornea a 1024 px
- **Entonces** la textura mide 1024×1024 y, en el UV del centroide de cada cara, coincide con el campo (± 8/255) en ≥ 95 % de las caras

### Requisito: Normalización (RF-06)

La malla MUST transformarse solo con rotación propia, escala uniforme positiva y traslación (sin reflejos) para quedar con Y arriba, frente (lado visible en la foto) hacia +Z, centro de la caja en x = z = 0, base en y = 0 y dimensión mayor igual a la elegida (± 1e-6 relativo). La rotación desde los ejes de TripoSR está **sin verificar**; MUST definirse en un solo lugar.

#### Escenario: Caja sintética
- **Dado** una caja de 2 × 4 × 1 desplazada del origen, ya con Y arriba
- **Cuando** se normaliza con dimensión mayor 1,0 m
- **Entonces** mide 0,5 × 1,0 × 0,25 m, con mínimo y = 0, centro en x = z = 0 y normales hacia afuera

#### Escenario: Orientación real (integración, con pesos)
- **Dado** la foto de una botella de pie con la etiqueta hacia la cámara
- **Cuando** se convierte
- **Entonces** el eje largo queda en Y y la etiqueta mira hacia +Z

### Requisito: Geometría válida para motores (RNF-07)

La malla final MUST NOT contener NaN/Inf, índices fuera de rango, caras degeneradas ni vértices sin referenciar, y MUST tener normales por vértice unitarias.

#### Escenario: Verificación final
- **Dado** la malla final de cada escenario anterior
- **Cuando** se inspecciona
- **Entonces** cumple esas condiciones
