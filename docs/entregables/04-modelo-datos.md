# Modelo de datos

> [Tarea 10.2](https://github.com/JustinBr88/conversor3d/issues/46), cerrada el 2026-12-12. Contrasta [design §2](../../openspec/changes/conversor-2d-3d/design.md#2-modelo-de-datos) y su [diagrama §2.7](../../openspec/changes/conversor-2d-3d/design.md#27-diagrama-del-modelo-de-datos) con el código de `main` en `8dce5ae`. Los números de línea son de ese commit.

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

| Tipo | Definido en | Lo crea |
|---|---|---|
| `Parametros` | `tipos.py:32` | La CLI (`cli.py:287`), la web (`web.py:222`) y `scripts/medir.py` |
| `Aviso` | `tipos.py:115` | Las fábricas de `errores.py:258` en adelante |
| `ImagenCargada` | `tipos.py:141` | `entrada.cargar_imagen` (`entrada.py:73`) |
| `Preparacion` | `tipos.py:156` | `pipeline.preparar` (`pipeline.py:250`) |
| `Escena` | `tipos.py:124` | `ReconstructorTripoSR.codificar` (`reconstruccion.py:404`) |
| `Malla` | `tipos.py:170` | `extraer_malla` (`reconstruccion.py:430`), `limpiar` y `decimar` (`postproceso.py:104` y `217`) |
| `Similitud` | `tipos.py:181` | `normalizacion` e `inversa` (`postproceso.py:296` y `312`) |
| `ModeloFinal` | `tipos.py:193` | `pipeline.completar`, al hornear (`pipeline.py:495`) |
| `Archivos` | `tipos.py:222` | `exportacion.exportar` (`exportacion.py:451`) |
| `Tiempos`, `Resultado` | `tipos.py:232` y `248` | `pipeline.completar` (`pipeline.py:360` y `371`) |
| `Medicion` | `tipos.py:261` | Solo las pruebas: `scripts/medir.py` usa una clase propia (ver abajo) |
| `ArchivoModelo`, `EstadoModelos` | `tipos.py:285` y `294` | `modelos.estado_modelos` (`modelos.py:94`) |

`Parametros` no valida por sí misma: lo hace `pipeline.validar_parametros` (`pipeline.py:163`), que llaman las dos puertas y otra vez `preparar` y `completar`.

## Design → código

| Design | En el código | Archivo y línea |
|---|---|---|
| §2: los tipos son dataclasses `frozen=True` | Los cinco que llevan arrays usan además `eq=False` y se comparan por identidad, porque `==` entre arrays no da un booleano | `tipos.py:140`, `155`, `169`, `180` y `192`; el motivo, en `tipos.py:9` |
| §2: los esquemas MCP viven en `mcp_herramientas.py` | Ese archivo no existe: el servidor MCP quedó fuera del plan (0.9 (a)) | |
| §2.1: `RANGOS` es un diccionario de tuplas | Es de solo lectura (`MappingProxyType`), y cada intervalo es un `Intervalo`, una `NamedTuple`, para distinguirlo de un conjunto | `tipos.py:47` a `65` |
| §2.1: no hay una función para escribir un rango | `texto_rango` lo escribe igual para todas las puertas | `tipos.py:83` |
| §2.2: `validar_final` revisa NaN e Inf, índices, normales y UV | Además revisa formas y dtypes, que haya tantas normales y UV como vértices, que exista al menos una cara, las caras degeneradas y los vértices sueltos | `postproceso.py:350` y `395`; motivos en `errores.py:75` a `83` |
| §2.3: `Medicion` es solo de `scripts/medir.py` | El tipo está en `tipos.py`, pero el script define **otra `Medicion` con los mismos campos** y es la que usa | `tipos.py:261`; `scripts/medir.py:120` |
| §2.4: los códigos de aviso van escritos dentro de `Aviso` | Tienen nombre propio, `CodigoAviso`, y los avisos se crean con fábricas | `tipos.py:111`; `errores.py:258` a `280` |
| §2.4: la web pone el aviso de CPU en la cinta y los demás en `gr.Warning` y el resumen | Así es durante la conversión. Al terminar, la cinta se quita y el resumen lista **todos** los avisos, también el de CPU | `app.py:364` a `367` y `382`; `web.py:580` a `582` |
| §2.5: `ErrorConversor` lleva el atributo `mensaje` | Igual; además, cada subclase ofrece una fábrica por caso, que arma el mensaje con las plantillas del módulo | `errores.py:100` a `243` |
| §2.5: el mensaje de SHA-256 está abreviado con «…» | Completado: «el archivo de modelo {ruta} no coincide con SHA256SUMS; vuelve a descargarlo con: uv run python scripts/obtener_modelos.py» | `errores.py:38` a `43` |
| §2.5: `ErrorSalida` es para una carpeta que no se puede escribir o un archivo bloqueado | La causa puede sumar lo que no se pudo deshacer. También se lanza si los cuatro archivos se publicaron completos pero no se pudo borrar la carpeta temporal; el mensaje lo aclara ([decisión del Director del 2026-12-08](../../openspec/changes/conversor-2d-3d/tasks.md), tarea 5.2) | `errores.py:50` a `57`; `exportacion.py:445` a `448` |
| §2.5: `ErrorInterno` es para la validación final y la decimación fuera de rango | Cubre además las fallas de xatlas, un color no finito y un horneado vacío | `errores.py:64` a `72` y `210` a `238` |
| §6.6 (de §2.5, `ErrorMemoria`): `es_error_memoria` reconoce «out of memory» y «can't allocate memory» | Reconoce también «not enough memory» | `reconstruccion.py:146` y `168` |
| §2.7: el diagrama no muestra `ImagenCargada.avisos`, `Escena`, `ArchivoModelo`, `EstadoModelos` ni `Medicion` | Existen en el código; el diagrama de arriba los incluye | `tipos.py:152`, `124`, `285`, `294` y `261` |

## Tipos que §2 no describe

Son contratos de [§3](../../openspec/changes/conversor-2d-3d/design.md#3-api) o detalles internos de un módulo.

| Tipo | Para qué | Archivo y línea |
|---|---|---|
| `Intervalo`, `CodigoAviso`, `ComponenteModelo` | Nombres para valores que §2 escribe en línea | `tipos.py:47`, `111` y `281` |
| `Reconstructor` | Contrato del motor de reconstrucción (§3.2) | `reconstruccion.py:49` |
| `Dependencias`, `Observador` | Lo que el pipeline toma del entorno y cómo avisa su avance (§3.3) | `pipeline.py:108` y `123` |
| `ObservadorConsola`, `ObservadorCola` | El `Observador` de la CLI y el de la web | `cli.py:93`; `web.py:119` |
| `EventoRecorte`, `EventoEtapa`, `EventoAviso`, `EventoListo`, `EventoFallo` | Lo que la web recibe de una conversión (§3.5) | `web.py:57` a `85` |
| `FichaFoto` | Datos de la foto elegida, para mostrarlos antes de convertir | `web.py:270` |
| `Estilo`, `Conversion`, `Cambios` | El tema y lo que cambia en la página por cada evento | `app.py:123`, `302` y `310` |
| `_Triplanos` | Lo que guarda por dentro una `Escena` de TripoSR | `reconstruccion.py:345` |
| `_CaidaXatlas` | Señal interna de que el proceso de xatlas se cayó | `textura.py:67` |
