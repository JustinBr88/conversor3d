# Especificación: profundidad

> Cambio `conversor-2d-3d` · dominio nuevo (spec completa; no hay spec principal previa).
> Trazabilidad: RF-02, RF-08, RNF-01, RNF-05 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Estimar la disparidad relativa de la imagen de trabajo con Depth Anything V2 Small local (`models/depth-anything-v2-small/`) y entregar un mapa normalizado y exportable. La salida es relativa (mayor = más cerca), sin escala métrica.

## Requisitos

### Requisito: Preprocesamiento equivalente a DPT (RF-02, RNF-05)

Antes de la inferencia, el sistema MUST transformar la imagen RGB igual que `DPTImageProcessor` configurado con el `preprocessor_config.json` local: conservar la relación de aspecto con tamaño objetivo 518, ambos lados múltiplos de 14, remuestreo bicúbico, escala ×1/255, normalización con mean `[0.485, 0.456, 0.406]` y std `[0.229, 0.224, 0.225]`, sin padding. La regla exacta de `keep_aspect_ratio` MUST ser la de `DPTImageProcessor` y quedar fijada por el test de paridad (se espera ≈518 en el lado largo al ampliar y en el lado corto al reducir: **sin verificar** hasta correr el test).

#### Escenario: Paridad con DPTImageProcessor
- **Dado** imágenes sintéticas de 300×200 (ampliación), 2048×1024 (reducción), 1024×1024 y 4096×200 (aspecto extremo)
- **Cuando** se preprocesan con el módulo propio y con `DPTImageProcessor`
- **Entonces** las formas de salida son idénticas y ambos lados son múltiplos de 14
- **Y** la diferencia absoluta máxima es ≤ 1e-3 (tolerancia ajustable en design con justificación)

### Requisito: Disparidad normalizada (RF-02)

El sistema MUST interpolar la salida del modelo al tamaño de la imagen de trabajo y normalizarla a [0, 1] por mín–máx sobre toda la imagen (mín → 0, máx → 1, mayor = más cerca). Si la disparidad es constante, MUST devolver todo 0 sin error.

#### Escenario: Normalización
- **Dado** una disparidad cruda con mínimo 2,5 y máximo 7,5
- **Cuando** se normaliza
- **Entonces** el mínimo vale 0, el máximo vale 1 y el orden relativo se conserva

#### Escenario: Disparidad constante
- **Dado** una disparidad cruda constante
- **Cuando** se normaliza
- **Entonces** todos los valores son 0, sin error ni NaN

### Requisito: PNG de profundidad (RF-02, RF-08)

El sistema MUST exportar el mapa como PNG en escala de grises de 16 bits, del mismo tamaño que la imagen de trabajo, con cercano = claro: `valor = round(disparidad_normalizada × 65535)`.

#### Escenario: Formato del PNG
- **Dado** una imagen de trabajo de 640×480
- **Cuando** se exporta la profundidad
- **Entonces** el PNG mide 640×480 y tiene 1 canal de 16 bits
- **Y** el píxel más cercano vale 65535 y el más lejano 0

#### Escenario: Entrada reducida
- **Dado** una entrada de 8000×6000 reducida a 4096×3072 (ver `entrada-imagen`)
- **Cuando** se exporta la profundidad
- **Entonces** el PNG mide 4096×3072

### Requisito: Carga local del modelo (RNF-01)

El sistema MUST cargar el modelo solo desde `models/depth-anything-v2-small/`, sin acceder a la red, y MUST funcionar en CPU (MAY usar CUDA si está disponible). Si falta un archivo del modelo, MUST fallar con un mensaje que nombre la ruta esperada, sin intentar descargarlo. El sistema MUST NOT escribir en `models/`.

#### Escenario: Modelo ausente
- **Dado** que la ruta configurada del modelo no contiene `model.safetensors`
- **Cuando** se pide estimar profundidad
- **Entonces** se informa la ruta faltante y no hay intento de descarga
