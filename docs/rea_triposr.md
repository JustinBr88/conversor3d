# REA de TripoSR: arquitectura observada

> Tarea 3.8, issue [#19](https://github.com/JustinBr88/conversor3d/issues/19) · design [§6.10](../openspec/changes/conversor-2d-3d/design.md#610-plan-rea-punto-12) y exploration [§7](../openspec/changes/conversor-2d-3d/exploration.md#7-rea) · Fecha: 2026-12-07 · Rol: Ingeniería inversa (agente)

**En pocas palabras.** Los pesos de TripoSR son **419 275 628 parámetros en float32** (1,68 GB), repartidos en **549 tensores** y en cuatro bloques con pesos:

1. el tokenizador de imagen (DINO ViT-B/16);
2. los tokens aprendidos del triplano;
3. el backbone del triplano;
4. el post-procesador y el decodificador NeRF.

Un quinto bloque, el renderizador, no tiene pesos. El backbone concentra el **78,6 %** de los parámetros y DINO el **20,6 %**. El decodificador NeRF, que se consulta en cada punto 3D, tiene apenas 41 284 parámetros: casi toda la información del objeto queda en los triplanos.

## 1. Método y fuentes

REA solo lee GGUF y safetensors, y `model.ckpt` es un pickle de `torch.save`. Por eso primero se convirtió el `state_dict` a `model.safetensors` con `scripts/ckpt_a_safetensors.py` (§1.1), y después se inspeccionó ese archivo con REA.

Cada dato del informe lleva su fuente entre corchetes:

| Fuente | Qué es |
|---|---|
| **[REA]** | `inspect_model_artifact` del plugin `rea` 6.10.1 (skill `rea`), con `hash: "full"`. Lee el encabezado y las declaraciones de los tensores; no interpreta los valores ni ejecuta el modelo. Evidence: `ev_7483396e36a40424de7019b2a6021c4ad743ae825688ec5097963063aad5b3ff` (inspección). De ella salen tres vistas: tipos (`ev_a56330764dc7557d3a20dfff80598f9f82ecefbf7c7da6bec7d85504102f8f91`), metadatos (`ev_9895b5e67abc283055cc2ec5d4a4484c622f2214e698d18066f50ceddb7f7a55`) y los 549 tensores (`ev_4b9e5c684559dddcb6e2f3ac729998f973ae4f2cf6738a64e8bfd427108f3308`). |
| **[ST]** | Lectura del mismo archivo con la biblioteca `safetensors` 0.8.0: `safe_open(...).get_slice(clave).get_shape()`, sin cargar los tensores. Sirve de contraste independiente de REA. |
| **[código]** | `vendor/triposr/tsr/...:línea`: la copia vendorizada de TripoSR (commit `107cefd`, ver `vendor/triposr/ORIGEN.md`). |
| **[cfg]** | `models/triposr/config.yaml` (987 bytes, SHA-256 `74ca708c…` en `models/triposr/SHA256SUMS`): la configuración que acompaña a los pesos, revisión `5b52193` de `stabilityai/TripoSR`. git no la versiona. |
| **[dino]** | `models/triposr/dino-vitb16/config.json` (454 bytes, SHA-256 `b87c0270…`), revisión `f205d5d` de `facebook/dino-vitb16`. |

Las etiquetas de la columna "Fuente" de cada tabla son esas. Lo que muestra REA es un dato del artefacto. En particular, los metadatos del archivo los escribió el conversor: el origen lo garantiza la verificación del hash (§1.1), no el texto de los metadatos.

### 1.1 Conversión (`scripts/ckpt_a_safetensors.py`)

| Dato | Valor | Fuente |
|---|---|---|
| Origen | `model.ckpt`, 1 677 246 742 bytes, SHA-256 `429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee`. Coincide con el `SHA256SUMS` versionado | salida del script |
| Carga | `torch.load(weights_only=True, mmap=True)`: no hizo falta `--confiar-pickle` | salida del script; metadato `carga` [REA] |
| Resultado | `model.safetensors`, **1 677 171 256 bytes**, SHA-256 **`d01ec297b6519fc04d8b2e713fdb9cc76b072ec9abe3b57d6ae4bb13e3fae5b8`** | salida del script; el mismo SHA-256 lo calcula REA [REA] |
| Relectura | 549 claves, con formas, dtypes y valores (`torch.equal`) iguales a los de `model.ckpt`, y metadatos iguales a los escritos | salida del script |
| Tensores clonados | ninguno: ningún tensor del checkpoint comparte almacenamiento con otro. Como pide design §6.10, el script clona solo los que comparten (safetensors no los acepta); clonar todos habría sumado 1,7 GB de RAM | salida del script |
| Metadatos | `format: pt`, `origen: model.ckpt`, `sha256_origen` (el de arriba), `registro_sha256: models/triposr/SHA256SUMS`, `carga: weights_only=True`, `fecha_utc: 2026-12-07T22:44:01+00:00`, `conversor` | [REA], vista de metadatos |
| Tiempo y memoria | 18,7 s en total. Pico del conjunto de trabajo, 3,32 GiB; pico de memoria comprometida, 5,13 GiB. Había otras sesiones abiertas en la PC y 0,64 GiB de RAM libre al empezar | `psutil` alrededor de `main()` |

`model.ckpt` quedó con el mismo SHA-256 y la misma fecha de modificación. El `.safetensors` lo ignora git (`.gitignore`, `models/triposr/*`) y no se versiona. La app no lo usa: sigue cargando `model.ckpt` (design §6.10).

Los tamaños cierran: 419 275 628 parámetros × 4 bytes = 1 677 102 512 bytes de tensores [REA]. El `.safetensors` agrega 68 744 bytes de encabezado (`tensor_data_offset` [REA]), y el `.ckpt` agrega 144 230 bytes de zip y pickle.

## 2. Flujo de datos con formas

Así recorre los bloques una imagen (lote `B`). Las formas intermedias salen del código y de la configuración; las de los pesos, de [REA].

```
imagen RGB, 512 × 512                         cond_image_size: 512 [cfg]; system.py:100
  │  normalización ImageNet (buffers no persistentes, no están en los pesos)  image.py:37-46
  ▼
DINO ViT-B/16 ── parches de 16 px: 32 × 32 = 1024 tokens + [CLS]           image.py:56-58
  │  salida: B × 768 × 1025 (local_features; el pooler se descarta)       image.py:59-67
  │  → B × 1025 × 768                                                      system.py:109-111
  ▼ (cross-attention)
backbone del triplano (Transformer1D, 16 bloques)                          system.py:115-118
  ▲  entrada: tokens aprendidos 3 × 32 × 32 = 3072 tokens de 1024 canales  triplane.py:29-33
  │  salida: B × 1024 × 3072 → B × 3 × 1024 × 32 × 32 (detokenize)         triplane.py:35-45
  ▼
post-procesador ConvTranspose2d(1024 → 40, k=2, s=2)                        network_utils.py:20-32
  │  triplanos (scene_codes): B × 3 × 40 × 64 × 64                          system.py:120
  ▼
decodificador NeRF (MLP por punto)                                          nerf_renderer.py:41-91
  │  punto (x, y, z) → muestreo bilineal en los planos xy, xz e yz          nerf_renderer.py:57-66
  │  → 3 × 40 = 120 rasgos concatenados → MLP → 4 salidas                   nerf_renderer.py:67-68
  │  densidad = exp(d − 1); color = sigmoid(rgb)                            nerf_renderer.py:82-87 y [cfg]
  ▼
renderizador / extracción de la malla (sin pesos): superficie en densidad 25  system.py:172-186
```

## 3. Parámetros por bloque

| Bloque | Prefijo en el archivo | Clase | Tensores | Parámetros | % | Bytes (F32) |
|---|---|---|---:|---:|---:|---:|
| Tokenizador de imagen (DINO ViT-B/16) | `image_tokenizer.` | `DINOSingleImageTokenizer` | 200 | 86 389 248 | 20,60 | 345 556 992 |
| Tokens del triplano | `tokenizer.` | `Triplane1DTokenizer` | 1 | 3 145 728 | 0,75 | 12 582 912 |
| Backbone del triplano | `backbone.` | `Transformer1D` | 326 | 329 535 488 | 78,60 | 1 318 141 952 |
| Post-procesador | `post_processor.` | `TriplaneUpsampleNetwork` | 2 | 163 880 | 0,04 | 655 520 |
| Decodificador NeRF | `decoder.` | `NeRFMLP` | 20 | 41 284 | 0,01 | 165 136 |
| Renderizador | (ninguno) | `TriplaneNeRFRenderer` | 0 | 0 | 0 | 0 |
| **Total** | | `TSR` | **549** | **419 275 628** | **100** | **1 677 102 512** |

Fuentes:
- **Tensores y parámetros:** [REA], vista de tensores, con las sumas agrupadas por el prefijo de la clave. [ST] da los mismos 549 tensores, con formas y parámetros idénticos (0 diferencias).
- **Clases:** [cfg], líneas 3, 7, 12, 20, 25 y 32, instanciadas en `system.py:74-84`.
- **Tipo:** un solo tipo, F32 [REA], vista de tipos.

## 4. Los bloques uno por uno

En las tablas, las formas de los pesos siguen la convención de torch:
- `nn.Linear`: `[salida, entrada]`;
- `nn.Conv2d`: `[salida, entrada, kH, kW]`;
- `nn.ConvTranspose2d`: `[entrada, salida, kH, kW]`.

### 4.1 Tokenizador de imagen: DINO ViT-B/16 (86 389 248 parámetros)

`DINOSingleImageTokenizer` arma un `ViTModel` de transformers a partir del `config.json` de DINO (`image.py:30-32`). Sus pesos **vienen dentro de `model.ckpt`**, como 200 tensores `image_tokenizer.model.*` [REA]. Así queda confirmado lo que `docs/licencias.md` §3 deducía del código: el proyecto no necesita los pesos de `facebook/dino-vitb16`.

| Parte | Tensor (capa 0 como muestra) | Forma [REA] | Parámetros [REA] |
|---|---|---|---:|
| Parches | `embeddings.patch_embeddings.projection.weight` / `.bias` | `[768, 3, 16, 16]` / `[768]` | 590 592 |
| Token de clase | `embeddings.cls_token` | `[1, 1, 768]` | 768 |
| Posiciones | `embeddings.position_embeddings` | `[1, 197, 768]` | 151 296 |
| Atención | `encoder.layer.0.attention.attention.{query,key,value}.weight` / `.bias` | `[768, 768]` / `[768]` cada uno | 1 771 776 |
| | `encoder.layer.0.attention.output.dense.weight` / `.bias` | `[768, 768]` / `[768]` | 590 592 |
| MLP | `encoder.layer.0.intermediate.dense.weight` / `.bias` | `[3072, 768]` / `[3072]` | 2 362 368 |
| | `encoder.layer.0.output.dense.weight` / `.bias` | `[768, 3072]` / `[768]` | 2 360 064 |
| Normas | `encoder.layer.0.layernorm_{before,after}.{weight,bias}` | `[768]` × 4 | 3 072 |
| **Una capa** | 16 tensores | | **7 087 872** |
| **12 capas** (`layer.0` a `layer.11`) | 192 tensores | | **85 054 464** |
| Norma final | `layernorm.{weight,bias}` | `[768]` × 2 | 1 536 |
| Pooler | `pooler.dense.weight` / `.bias` | `[768, 768]` / `[768]` | 590 592 |

Prefijo común: `image_tokenizer.model.`. Embeddings: 742 656 parámetros en 4 tensores [REA].

Qué dicen las formas:
- **Parches de 16 px y 3 canales**: lo dice `patch_embeddings` `[768, 3, 16, 16]` [REA], y coincide con `patch_size: 16` [dino].
- **12 capas de ancho 768 y MLP de 3072**: lo dicen los índices `layer.0` a `layer.11` y las formas [REA]. Coincide con `num_hidden_layers: 12`, `hidden_size: 768` e `intermediate_size: 3072` [dino].
- **197 posiciones = 14 × 14 + 1**: la tabla de posiciones corresponde a imágenes de 224 px (`image_size: 224` [dino]). TripoSR la usa con imágenes de 512 px (`cond_image_size: 512` [cfg]), que dan 32 × 32 = 1024 parches más el `[CLS]`. Para eso interpola las posiciones (`interpolate_pos_encoding=True`, `image.py:57`). La interpolación es lectura del código; esta tarea no la ejecutó.
- **El pooler no llega a la salida.** `forward` calcula `pooler_output`, pero devuelve solo `last_hidden_state` (`image.py:59-67`). Sus 590 592 parámetros (0,14 % del total) están en el archivo, pero no influyen en la malla. Es una inferencia por lectura del código.
- **La normalización de ImageNet no está en los pesos.** `image_mean` e `image_std` se registran con `persistent=False` (`image.py:37-46`), así que no aparecen entre los 549 tensores [REA].

### 4.2 Tokens del triplano (3 145 728 parámetros)

| Tensor | Forma [REA] | Parámetros [REA] | Código |
|---|---|---:|---|
| `tokenizer.embeddings` | `[3, 1024, 32, 32]` | 3 145 728 | `nn.Parameter` en `triplane.py:20-27` |

- Es un único tensor aprendido: **tres planos de 32 × 32 con 1024 canales**. Las dimensiones salen de `plane_size: 32` y `num_channels: 1024` [cfg].
- No depende de la imagen. `forward` lo repite para cada elemento del lote y lo aplana en **3072 tokens** de 1024 canales (`triplane.py:29-33`).
- El backbone transforma esos tokens según la imagen. Después, `detokenize` los vuelve a separar en tres planos (`triplane.py:35-45`).

### 4.3 Backbone del triplano: Transformer1D (329 535 488 parámetros)

| Parte | Tensores (prefijo `backbone.`) | Forma [REA] | Parámetros [REA] | Código |
|---|---|---|---:|---|
| Norma de entrada | `norm.{weight,bias}` | `[1024]` × 2 | 2 048 | `GroupNorm`, `transformer_1d.py:82-87` |
| Proyección de entrada | `proj_in.weight` / `.bias` | `[1024, 1024]` / `[1024]` | 1 049 600 | `transformer_1d.py:88` |
| **16 bloques** | `transformer_blocks.0` a `.15`, 320 tensores | | **327 434 240** | `transformer_1d.py:91-109` |
| Proyección de salida | `proj_out.weight` / `.bias` | `[1024, 1024]` / `[1024]` | 1 049 600 | `transformer_1d.py:118` |

Un bloque (`BasicTransformerBlock`, 20 tensores y **20 464 640 parámetros** [REA]):

| Parte | Tensores (bloque 0) | Forma [REA] | Parámetros [REA] | Código |
|---|---|---|---:|---|
| Normas | `norm1`, `norm2`, `norm3` (`weight`, `bias`) | `[1024]` × 6 | 6 144 | `basic_transformer_block.py:98, 114, 132` |
| Autoatención | `attn1.to_q`, `.to_k`, `.to_v` (`weight`) | `[1024, 1024]` cada uno | 3 145 728 | `attention.py:194, 198-199` |
| | `attn1.to_out.0.weight` / `.bias` | `[1024, 1024]` / `[1024]` | 1 049 600 | `attention.py:209` |
| Atención cruzada | `attn2.to_q.weight` | `[1024, 1024]` | 1 048 576 | `attention.py:194` |
| | `attn2.to_k.weight`, `attn2.to_v.weight` | **`[1024, 768]`** cada uno | 1 572 864 | `attention.py:198-199` |
| | `attn2.to_out.0.weight` / `.bias` | `[1024, 1024]` / `[1024]` | 1 049 600 | `attention.py:209` |
| Feed-forward (GEGLU) | `ff.net.0.proj.weight` / `.bias` | `[8192, 1024]` / `[8192]` | 8 396 800 | `basic_transformer_block.py:304` |
| | `ff.net.2.weight` / `.bias` | `[1024, 4096]` / `[1024]` | 4 195 328 | `basic_transformer_block.py:251` |

Qué dicen las formas:
- **La atención cruzada lee los tokens de DINO.** `attn2.to_k` y `attn2.to_v` reciben 768 canales (`[1024, 768]` [REA]): el ancho del ViT. Coincide con `cross_attention_dim: 768` [cfg] y con `system.py:115-118`, que pasa los tokens de la imagen como `encoder_hidden_states`. `attn1`, en cambio, es autoatención: sus `to_k` y `to_v` son `[1024, 1024]`, porque sin `cross_attention_dim` toman la dimensión de la consulta (`basic_transformer_block.py:105`, `attention.py:124-126`).
- **Las consultas, claves y valores no tienen sesgo.** No aparece `to_q.bias`, `to_k.bias` ni `to_v.bias` [REA]. En el código, `attention_bias: bool = False` (`transformer_1d.py:61`) frente a `out_bias=True` (`attention.py:111`), y por eso `to_out` sí lleva sesgo.
- **El feed-forward es GEGLU con un factor de 4.** La proyección de entrada sale a 8192 = 2 × 4096: una mitad es el valor y la otra la compuerta (`basic_transformer_block.py:300-315`, `mult=4` en la línea 232). La de salida vuelve de 4096 a 1024.
- **Hay 16 bloques**: los índices `transformer_blocks.0` a `.15` [REA], que coinciden con `num_layers: 16` [cfg].
- **Toda la pila suma una conexión residual** de entrada a salida (`transformer_1d.py:217`).

### 4.4 Post-procesador (163 880 parámetros)

| Tensor | Forma [REA] | Parámetros [REA] | Código |
|---|---|---:|---|
| `post_processor.upsample.weight` | `[1024, 40, 2, 2]` | 163 840 | `nn.ConvTranspose2d`, `network_utils.py:20-22` |
| `post_processor.upsample.bias` | `[40]` | 40 | |

- Es una convolución transpuesta con núcleo 2 × 2 y paso 2. Reduce los canales de 1024 a 40 (`in_channels: 1024`, `out_channels: 40` [cfg]) y duplica la resolución de cada plano, de 32 × 32 a 64 × 64.
- La misma red se aplica a los tres planos (`network_utils.py:24-32`). El resultado son los **triplanos de 3 × 40 × 64 × 64**: la "escena" que el proyecto guarda entre `codificar` y `extraer_malla`.

### 4.5 Decodificador NeRF (41 284 parámetros)

| Capa (`decoder.layers.N`) | Forma [REA] | Parámetros [REA] |
|---|---|---:|
| `0` (entrada) | `[64, 120]` + sesgo `[64]` | 7 744 |
| `2, 4, 6, 8, 10, 12, 14, 16` (ocultas) | `[64, 64]` + `[64]`, cada una | 4 160 × 8 = 33 280 |
| `18` (salida) | `[4, 64]` + `[4]` | 260 |

- **Hay 10 capas lineales** con índices pares en el `nn.Sequential`. Los impares son las activaciones, que no tienen pesos (`network_utils.py:48-79`). `n_hidden_layers: 9` [cfg] cuenta la primera lineal y las 8 ocultas; la de salida es aparte (`network_utils.py:70-78`). La activación es SiLU (`activation: silu` [cfg]).
- **La entrada de 120 = 3 planos × 40 canales.** Cada punto 3D se proyecta sobre los planos xy, xz e yz. En cada uno se muestrea un vector de 40 canales con `grid_sample` bilineal, y los tres vectores se concatenan (`nerf_renderer.py:57-68`, `feature_reduction: concat` [cfg]).
- **La salida de 4 = 1 de densidad y 3 de color** (`network_utils.py:73` y `:122`). La densidad pasa por `exp(d − 1)` y el color por una sigmoide (`density_activation: exp` y `density_bias: -1.0` [cfg]; `nerf_renderer.py:82-87`).
- **El decodificador pesa el 0,01 % del modelo.** Es el que se evalúa millones de veces (256³ puntos en la extracción de la malla), y por eso puede ser tan chico: lo que describe al objeto vive en los triplanos.

### 4.6 Renderizador (sin pesos)

- `TriplaneNeRFRenderer` no crea parámetros: su `configure` solo valida la configuración (`nerf_renderer.py:31-33`). Ninguna clave del archivo empieza con `renderer.` [REA].
- Su configuración define:
  - la caja de la escena, con `radius: 0.87` [cfg];
  - la reducción de los rasgos y las activaciones de §4.5.
- El proyecto no renderiza vistas. Usa `query_triplane` para consultar la densidad en una grilla y extraer la malla en el nivel 25 (`system.py:172-186`; design §6.6).

## 5. Contrastes

| Contraste | Resultado |
|---|---|
| [REA] contra [ST], tensor por tensor | 549 de 549 con el mismo nombre, la misma forma y los mismos parámetros: **0 diferencias**. REA da las dimensiones como texto (`["1024", "40", "2", "2"]`) y en el mismo orden que safetensors |
| [REA] contra la cuenta a mano desde [código] y [cfg] | Coinciden los cinco bloques y el total. Por ejemplo, una capa de DINO es 3·(768·768 + 768) + (768·768 + 768) + (768·3072 + 3072) + (3072·768 + 768) + 4·768 = 7 087 872 |
| Coherencia interna del archivo [REA] | Los 549 tensores tienen `storage_validation: consistent`: el rango de bytes declarado coincide con el tipo y la forma. Hay un solo tipo (F32) y 7 metadatos |
| Las claves contra el modelo de `tsr` | El adaptador carga `model.ckpt` con `load_state_dict` estricto (`conversor3d/reconstruccion.py:259`), y la prueba de integración de la 3.5 pasó con los pesos reales (PR #76). Entonces ninguna clave falta ni sobra respecto de `TSR`. Por la relectura, el `.safetensors` tiene las mismas claves que `model.ckpt` |
| Valores | REA no los lee (lo declara en sus `unknowns`). La igualdad de valores entre `model.ckpt` y el `.safetensors` la comprueba la relectura del script (`torch.equal`, §1.1) |

## 6. Sin verificar

- **Cabezas de atención.** Las 12 de DINO salen de `num_attention_heads: 12` [dino]. Las 16 del backbone, de 64 canales cada una, salen de `num_attention_heads: 16` y `attention_head_dim: 64` [cfg] (`transformer_1d.py:75`). Una proyección de 768 × 768 o de 1024 × 1024 no dice en cuántas cabezas se parte, así que los pesos no lo pueden confirmar.
- **Grupos de la `GroupNorm` del backbone (32).** Es el valor por defecto de `norm_num_groups` (`transformer_1d.py:59`) y no deja rastro en los pesos.
- **Funciones de activación.** GELU en DINO, GEGLU en el backbone, SiLU en el decodificador, y exp y sigmoide a la salida: salen del código y de la configuración, no de los pesos.
- **Que el pooler no influya en la salida**, y **que las posiciones se interpolen a 1025 tokens.** Ambas cosas salen de leer el código (§4.1); esta tarea no ejecutó el modelo para observarlas.
- **Si los pesos de DINO son los originales** de `facebook/dino-vitb16` o se ajustaron al entrenar TripoSR. Para saberlo habría que comparar los valores con los pesos de DINO, y esta tarea no descarga nada.
- **Por qué la memoria comprometida llegó a 5,13 GiB.** La hipótesis: en Windows, el mapeo copia-en-escritura de `mmap=True` reserva el tamaño entero de `model.ckpt`, aunque las páginas sean del archivo. No se midió por separado.

## 7. Cómo repetirlo

```powershell
$env:CONVERSOR3D_MODELOS = "<carpeta models con triposr/model.ckpt>"
uv run python scripts/ckpt_a_safetensors.py
```

Pasos:

1. El script verifica el SHA-256 contra `models/triposr/SHA256SUMS`, convierte, relee y deja `models/triposr/model.safetensors` (design §6.10). `--confiar-pickle` solo hace falta si `weights_only=True` rechaza el archivo, y con este `model.ckpt` no hizo falta.
2. Con REA (MCP), se llama a `inspect_model_artifact` con `path` igual a la ruta absoluta del `.safetensors`, `hash: "full"` y `detail: "summary"`.
3. Luego, `inspect_analysis_view` sobre el `parent_evidence_id` devuelto, con `view: {kind: "model-artifact", collection: "tensors" | "metadata" | "types"}`.

En otra máquina los IDs de Evidence pueden salir distintos: la Evidence guarda la ruta local del archivo, y no se comprobó si el ID depende de ella. Los datos (formas, parámetros y SHA-256) son los del archivo y no cambian.

## 8. Antecedente

El ejercicio preliminar con REA fue sobre Depth Anything V2 Small, leyendo la arquitectura desde su `.safetensors` (exploration §7). Está documentado en el documento de entrega, no en este repositorio, y este informe sigue el mismo método. La diferencia es el paso previo: TripoSR solo se publica como pickle, y hubo que convertirlo de forma verificable.
