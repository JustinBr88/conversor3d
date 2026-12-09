# Modelo de datos

> **Borrador del 2026-12-08** ([tarea 10.2](https://github.com/JustinBr88/conversor3d/issues/46)). Contrasta [design §2](../../openspec/changes/conversor-2d-3d/design.md#2-modelo-de-datos) y su [diagrama §2.7](../../openspec/changes/conversor-2d-3d/design.md#27-diagrama-del-modelo-de-datos) con el código de `main` en `96ff924`. Los números de línea son de ese commit.

El proyecto no tiene base de datos. El modelo de datos son los tipos que viajan entre las etapas, casi todos en [`conversor3d/tipos.py`](../../conversor3d/tipos.py), y los errores, en [`conversor3d/errores.py`](../../conversor3d/errores.py).

**Resultado del contraste:** los tipos, sus campos, los valores por defecto, los rangos y los textos de los avisos coinciden con el diseño. Las diferencias son agregados y precisiones; ningún campo diseñado falta.

## Diagrama

Es el de §2.7, completado con lo que ya existe en el código.

```mermaid
classDiagram
    direction LR
    class Parametros {
        +int triangulos
        +int textura
        +float dimension_max
        +int mc_resolucion
    }
    class ImagenCargada {
        +ndarray rgb
        +ndarray alfa
        +str nombre
        +tuple tamano_original
        +tuple avisos
    }
    class Preparacion {
        +ndarray imagen
        +ndarray mascara
        +str nombre
        +tuple avisos
        +float segundos
    }
    class Escena {
        <<opaco>>
    }
    class Malla {
        +ndarray vertices
        +ndarray caras
    }
    class Similitud {
        +ndarray rotacion
        +float escala
        +ndarray traslacion
    }
    class ModeloFinal {
        +ndarray vertices
        +ndarray normales
        +ndarray uv
        +ndarray caras
        +ndarray textura
    }
    class Archivos {
        +Path glb
        +Path obj
        +Path mtl
        +Path textura
    }
    class Resultado {
        +str nombre
        +Archivos archivos
        +int triangulos
        +tuple dimensiones
        +str dispositivo
        +Tiempos tiempos
        +tuple avisos
    }
    class Tiempos {
        +float recorte
        +float carga_modelo
        +float reconstruccion
        +float simplificacion
        +float horneado
        +float exportacion
        +float total
    }
    class Aviso {
        +str codigo
        +str texto
    }
    class Medicion {
        +str hardware
        +date fecha
        +str dispositivo
        +str modo
        +int repeticiones
        +Tiempos tiempos
        +int pico_ram_bytes
        +int pico_vram_bytes
        +Parametros parametros
        +bool cumple_meta
    }
    class EstadoModelos {
        +Path dir_modelos
        +tuple archivos
        +faltantes() tuple
    }
    class ArchivoModelo {
        +str componente
        +Path ruta
        +bool presente
    }
    class ErrorConversor {
        +str mensaje
    }
    ImagenCargada --> Preparacion : segmentacion
    Preparacion --> Escena : codificar
    Escena --> Malla : extraer_malla
    Malla --> ModeloFinal : postproceso y textura
    Similitud ..> ModeloFinal : normaliza
    Parametros ..> ModeloFinal : objetivo y escala
    ModeloFinal --> Archivos : exportar
    Resultado *-- Archivos
    Resultado *-- Tiempos
    Resultado o-- Aviso
    Preparacion o-- Aviso
    ImagenCargada o-- Aviso
    Medicion *-- Tiempos
    Medicion *-- Parametros
    EstadoModelos *-- ArchivoModelo
    ErrorConversor <|-- ErrorParametro
    ErrorConversor <|-- ErrorEntrada
    ErrorConversor <|-- ErrorSinObjeto
    ErrorConversor <|-- ErrorModelo
    ErrorConversor <|-- ErrorGeometriaVacia
    ErrorConversor <|-- ErrorMemoria
    ErrorConversor <|-- ErrorSalida
    ErrorConversor <|-- ErrorInterno
```

## Dónde está cada tipo y quién lo crea

| Tipo | Definido en | Hoy lo crea |
|---|---|---|
| `Parametros` | `tipos.py:32` | Todavía nadie: lo harán la CLI y la web (6.2, 7.3) |
| `Aviso` | `tipos.py:115` | Las fábricas de `errores.py:258` en adelante |
| `ImagenCargada` | `tipos.py:141` | `entrada.cargar_imagen` (`entrada.py:73`) |
| `Preparacion` | `tipos.py:156` | Todavía nadie: `pipeline.preparar` (6.1) |
| `Escena` | `tipos.py:124` | `ReconstructorTripoSR.codificar` (`reconstruccion.py:371`) |
| `Malla` | `tipos.py:170` | `extraer_malla` (`reconstruccion.py:413`), `limpiar` y `decimar` (`postproceso.py:103` y `216`) |
| `Similitud` | `tipos.py:181` | `normalizacion` e `inversa` (`postproceso.py:286` y `302`) |
| `ModeloFinal` | `tipos.py:193` | Todavía nadie: `pipeline.completar` (6.1) |
| `Archivos` | `tipos.py:222` | `exportacion.exportar` (`exportacion.py:451`) |
| `Tiempos`, `Resultado` | `tipos.py:232` y `248` | Todavía nadie: `pipeline.completar` (6.1) |
| `Medicion` | `tipos.py:261` | Todavía nadie: `scripts/medir.py` no existe (9.1) |
| `ArchivoModelo`, `EstadoModelos` | `tipos.py:285` y `294` | `modelos.estado_modelos` (`modelos.py:80`) |

## Design → código

| Design | En el código | Archivo y línea |
|---|---|---|
| §2: los tipos son dataclasses `frozen=True` | Los cinco que llevan arrays usan además `eq=False` y se comparan por identidad, porque `==` entre arrays no da un booleano | `tipos.py:140`, `155`, `169`, `180` y `192`; el motivo, en `tipos.py:9` |
| §2: los esquemas MCP viven en `mcp_herramientas.py` | Ese archivo no existe: el servidor MCP quedó fuera del plan (0.9 (a)) | |
| §2.1: `RANGOS` es un diccionario de tuplas | Es de solo lectura (`MappingProxyType`), y cada intervalo es un `Intervalo`, una `NamedTuple`, para distinguirlo de un conjunto | `tipos.py:47` a `65` |
| §2.1: no hay una función para escribir un rango | `texto_rango` lo escribe igual para todas las puertas | `tipos.py:83` |
| §2.2: `validar_final` revisa NaN e Inf, índices, normales y UV | Además revisa formas y dtypes, que haya tantas normales y UV como vértices, que exista al menos una cara, las caras degeneradas y los vértices sueltos | `postproceso.py:340` a `411`; motivos en `errores.py:75` a `83` |
| §2.3: `Medicion` es solo de `scripts/medir.py` | El tipo está en `tipos.py`; el script todavía no existe | `tipos.py:261` |
| §2.4: los códigos de aviso van escritos dentro de `Aviso` | Tienen nombre propio, `CodigoAviso`, y los avisos se crean con fábricas | `tipos.py:111`; `errores.py:258` a `280` |
| §2.4: la web pone el aviso de CPU en la cinta y los demás en `gr.Warning` y el resumen | `html_resumen` lista **todos** los avisos, también el de CPU. **Para confirmar en la 7.4** | `web.py:416` a `418` |
| §2.5: `ErrorConversor` lleva el atributo `mensaje` | Igual; además, cada subclase ofrece una fábrica por caso, que arma el mensaje con las plantillas del módulo | `errores.py:100` a `243` |
| §2.5: el mensaje de SHA-256 está abreviado con «…» | Completado: «el archivo de modelo {ruta} no coincide con SHA256SUMS; vuelve a descargarlo con: uv run python scripts/obtener_modelos.py» | `errores.py:38` a `43` |
| §2.5: `ErrorSalida` es para una carpeta que no se puede escribir o un archivo bloqueado | La causa puede sumar lo que no se pudo deshacer. También se lanza si los cuatro archivos se publicaron completos pero no se pudo borrar la carpeta temporal (**decisión del Director pendiente**, [PR #80](https://github.com/JustinBr88/conversor3d/pull/80)) | `errores.py:50` a `57`; `exportacion.py:445` a `448` |
| §2.5: `ErrorInterno` es para la validación final y la decimación fuera de rango | Cubre además las fallas de xatlas, un color no finito y un horneado vacío | `errores.py:64` a `72` y `210` a `238` |
| §6.6 (de §2.5, `ErrorMemoria`): `es_error_memoria` reconoce «out of memory» y «can't allocate memory» | Reconoce también «not enough memory» | `reconstruccion.py:145` y `167` |
| §2.7: el diagrama no muestra `ImagenCargada.avisos`, `Escena`, `ArchivoModelo`, `EstadoModelos` ni `Medicion` | Existen en el código; el diagrama de arriba los incluye | `tipos.py:152`, `124`, `285`, `294` y `261` |

## Tipos que §2 no describe

Son contratos de [§3](../../openspec/changes/conversor-2d-3d/design.md#3-api) o detalles internos de un módulo.

| Tipo | Para qué | Archivo y línea |
|---|---|---|
| `Intervalo`, `CodigoAviso`, `ComponenteModelo` | Nombres para valores que §2 escribe en línea | `tipos.py:47`, `111` y `281` |
| `Reconstructor` | Contrato del motor de reconstrucción (§3.2) | `reconstruccion.py:49` |
| `_Triplanos` | Lo que guarda por dentro una `Escena` de TripoSR | `reconstruccion.py:328` |
| `EventoRecorte`, `EventoEtapa`, `EventoAviso`, `EventoListo`, `EventoFallo` | Lo que la web recibe de una conversión (§3.5) | `web.py:40` a `68` |
| `FichaFoto` | Datos de la foto elegida, para mostrarlos antes de convertir | `web.py:106` |
| `_CaidaXatlas` | Señal interna de que el proceso de xatlas se cayó | `textura.py:67` |

## Falta por construir

De [§3.3](../../openspec/changes/conversor-2d-3d/design.md#33-pipeline-la-usan-las-tres-puertas), con la tarea 6.1: `Dependencias`, `Observador`, `validar_parametros`, `preparar`, `completar` y `convertir`. Hasta entonces nadie valida `Parametros` (la clase no valida por sí misma) ni arma un `Resultado`.
