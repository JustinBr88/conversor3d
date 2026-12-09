# Diseño: conversor-2d-3d (v2, objetos 3D utilizables)

> **Entradas:** [exploration.md](./exploration.md) (fuente de verdad, D1–D8), [proposal.md](./proposal.md), las 8 specs de `specs/`, `openspec/config.yaml` y la interfaz aprobada: [guía de estilo](../../../docs/diseno/estilo-porcelana-cuarzo.md), [maqueta](../../../docs/diseno/interfaz/index.html) y [`tokens.css`](../../../docs/diseno/interfaz/tokens.css). Reemplaza por completo el diseño v1 (relieve 2.5D + 360°, commit `2b1e5c2`), que queda solo como historia. Borrador: 2026-12-03. Cierre: 2026-12-04.
> **Tamaño:** supera a propósito el presupuesto de 800 palabras. El orquestador pidió resolver en un solo artefacto los puntos abiertos (escritura atómica, contrato, horneado, ejes, dependencias, decimación, dispositivo, web, offline, Colab, pruebas, REA y servidor MCP), y el profesor califica como entregables el modelo de datos (§2), la API (§3) y el diagrama de arquitectura (§1.1). Las decisiones van en tablas.
> **Convención:** se marca "sin verificar" todo dato externo que no está en el repo ni en exploration §2. Las firmas, flags y variables de entorno de bibliotecas de terceros quedan además sin verificar contra las versiones que fije `uv.lock`; apply las confirma. Lo que se verificó en documentación oficial durante el cierre indica la fuente y la fecha (2026-12-04).

## 1. Enfoque y arquitectura

Arquitectura hexagonal liviana: un núcleo puro, adaptadores reemplazables, una sola orquestación y tres puertas de entrada que solo traducen.

- **Núcleo puro** (NumPy y SciPy, sin E/S ni modelos): `postproceso`, `textura` (salvo la llamada a xatlas), la serialización de `exportacion` y el encuadre de `segmentacion`. No importan torch, rembg, gradio ni mcp.
- **Adaptadores**: TripoSR, rembg, scikit-image, xatlas y fast-simplification, cada uno detrás de una función o un `Protocol` que pytest reemplaza por un doble (RNF-05).
- **Orquestación** en `pipeline.py`: `convertir = completar ∘ preparar`. La CLI y el servidor MCP llaman a `convertir`. La web llama a `preparar`, muestra el recorte y después llama a `completar` (§6.7). Como es el mismo código, la paridad entre las tres puertas queda garantizada (RF-09, spec servidor-mcp).
- **Puertas de entrada**: la CLI (`cli.py`), la web (`app.py` con `web.py` y `tema.py`) y el servidor MCP opcional (`mcp_server.py` con `mcp_herramientas.py`). Traducen su entrada a `Parametros` (§2.1) y el `Resultado` o el `ErrorConversor` a su formato. Ninguna tiene lógica de conversión, valores por defecto ni rangos propios.
- **Importaciones perezosas**: `pipeline` no importa gradio ni mcp; torch, rembg y `tsr` se importan dentro de `dependencias_reales`. Así la suite corre sin pesos, y la CLI y la web funcionan sin el extra `[mcp]`.
- **Orden de validación**: parámetros → imagen (formato y tamaño, sin modelos) → existencia de los archivos de modelo → segmentación → reconstrucción. Así se cumplen a la vez "rechazar el formato antes de cargar modelos" (entrada-imagen) y "fallar por pesos faltantes antes de procesar la imagen" (reconstruccion-3d).

### 1.1 Diagrama de arquitectura

```mermaid
flowchart LR
    subgraph usuarios["Quién lo usa"]
        NAV(["Navegador en localhost"])
        TERM(["Terminal o Colab"])
        IA(["Cliente MCP: Claude Desktop, Claude Code u otro"])
    end
    subgraph puertas["Puertas de entrada: solo traducen"]
        WEB["app.py + web.py + tema.py<br/>Gradio, tema desde tokens.css"]
        CLI["cli.py<br/>comando conversor3d"]
        MCP["mcp_server.py + mcp_herramientas.py<br/>comando conversor3d-mcp, extra mcp"]
    end
    NAV --> WEB
    TERM --> CLI
    IA -- "stdio, sin puertos" --> MCP
    WEB & CLI & MCP --> PIPE["pipeline.py<br/>validar_parametros, preparar, completar, convertir"]
    subgraph nucleo["Núcleo puro: sin torch, gradio ni E/S"]
        POST["postproceso.py<br/>limpiar, decimar, normalizar, normales, validar"]
        TEX["textura.py<br/>UV con xatlas y horneado"]
        SER["exportacion.py<br/>GLB, OBJ, MTL y PNG en memoria"]
    end
    subgraph adaptadores["Adaptadores: pytest los cambia por dobles"]
        ENT["entrada.py<br/>Pillow"]
        SEG["segmentacion.py<br/>alfa o rembg"]
        REC["reconstruccion.py<br/>Protocol Reconstructor"]
        ISO["isosuperficie.py<br/>scikit-image"]
        PUB["exportacion.py<br/>publicación atómica"]
    end
    PIPE --> ENT & SEG & REC
    PIPE --> POST & TEX & SER
    REC --> ISO
    REC --> TSR["vendor/triposr/tsr<br/>TripoSR MIT sobre PyTorch, CPU o CUDA"]
    MOD[("models/ de solo lectura<br/>triposr/ y rembg/")] -.-> TSR & SEG
    SER --> PUB --> OUT[("salida/<br/>nombre.glb, nombre.obj, nombre.mtl, nombre_textura.png")]
    OUT --> USO(["Blender, motores de juego, web y AR"])
    COM["tipos.py, errores.py, modelos.py<br/>compartidos"] -.- PIPE
```

Las flechas llenas son llamadas; las punteadas, lectura de pesos o módulos compartidos. Solo `exportacion` escribe en disco, y solo dentro de la carpeta de salida. Las secuencias están en §5 (pipeline completo) y §6.11 (llamada MCP).

## 2. Modelo de datos

Los tipos viven en `tipos.py` como dataclasses `frozen=True`, sin dependencias fuera de NumPy. Los errores están en `errores.py` y los esquemas del protocolo MCP, en `mcp_herramientas.py` (§3.6). Unidades: metros, píxeles y segundos. Los arrays se describen por forma y dtype.

### 2.1 Parámetros de conversión

```python
@dataclass(frozen=True)
class Parametros:
    triangulos: int = 20_000
    textura: int = 1024
    dimension_max: float = 1.0
    mc_resolucion: int = 256

RANGOS: Final = {
    "triangulos": (1_000, 100_000),     # intervalo cerrado
    "textura": (512, 1024, 2048),       # conjunto
    "dimension_max": (0.01, 100.0),     # intervalo cerrado, valor finito
    "mc_resolucion": (64, 512),         # intervalo cerrado
}
```

| Campo | Tipo | Unidad | Por defecto | Válidos | Web | CLI | MCP | Spec |
|---|---|---|---|---|---|---|---|---|
| `triangulos` | `int` | triángulos | 20 000 | 1 000–100 000 | Sí | `--triangulos` | Sí | postproceso-utilizable · Parámetros |
| `textura` | `int` | px por lado | 1024 | 512, 1024 o 2048 | Sí | `--textura` | Sí | ídem |
| `dimension_max` | `float` | m | 1,0 | 0,01–100, finito | Sí | `--dimension-max` | Sí | ídem |
| `mc_resolucion` | `int` | celdas por eje | 256 | 64–512 | No | `--mc-resolucion` | No | reconstruccion-3d, cli |

`validar_parametros` revisa los campos en ese orden y lanza `ErrorParametro` con el primero inválido (§2.5). La ayuda de la CLI, las descripciones del esquema MCP y los límites de los controles web se generan desde `Parametros()` y `RANGOS`, así no pueden divergir.

Constantes (`tipos.py`):

| Constante | Valor | Origen |
|---|---|---|
| `LADO_MAX_ENTRADA` | 4096 px | entrada-imagen |
| `LADO_PREPARADA` | 512 px | B1 |
| `PROPORCION_OBJETO` | 0,85 (`foreground_ratio`) | entrada-imagen |
| `GRIS_FONDO` · `UMBRAL_ALFA` | 128 · 128 (sobre 255) | entrada-imagen |
| `AREA_MIN_OBJETO` · `AREA_MIN_COMPONENTE` | 0,1 % de la imagen · 1 % de la máscara | entrada-imagen |
| `CARAS_MIN_COMPONENTE` · `AREA_DEGENERADA` | 1 % de las caras · 1e-12 | postproceso-utilizable |
| `TOLERANCIA_TRIANGULOS` | 0,10 | postproceso-utilizable |

### 2.2 Tipos del pipeline

| Tipo | Campos (forma · dtype · unidad) | Invariantes | De → a |
|---|---|---|---|
| `ImagenCargada` | `rgb` (H,W,3) uint8 · `alfa` (H,W) uint8 o `None` · `nombre` str · `tamano_original` (ancho, alto) px · `avisos` tupla de `Aviso` | lado largo ≤ 4096; `nombre` ya pasó por `nombre_seguro` (B4) | entrada → segmentacion |
| `Preparacion` | `imagen` (512,512,3) uint8 · `mascara` (H,W) bool · `nombre` · `avisos` · `segundos` float (tiempo del recorte) | objeto al 85 % ± 1 px, centrado, fondo 128 ± 1 | segmentacion → web (recorte) y reconstrucción |
| `Escena` | opaco (`NewType`): triplanos en el dispositivo | se libera siempre, también al fallar | `codificar` → `extraer_malla`, `consultar_color` |
| `Malla` | `vertices` (N,3) float64 · `caras` (M,3) int64 | CCW visto desde afuera; índices en [0, N) | marco del motor antes de normalizar; metros después |
| `Similitud` | `rotacion` (3,3) float64 · `escala` float · `traslacion` (3,) float64 m | det R = +1 y escala > 0: sin reflejos (RF-06); p' = escala·R·p + t | postproceso → horneado (`T⁻¹`) |
| `ModeloFinal` | `vertices` (N',3) float32 m · `normales` (N',3) float32 · `uv` (N',2) float32 · `caras` (M,3) uint32 · `textura` (R,R,3) uint8 | pasa `validar_final` (RNF-07): sin NaN ni Inf, índices en rango, normales unitarias, UV en [0, 1] con la convención de glTF (§4) | textura → exportacion |
| `CampoColor` | `Callable`: puntos (K,3) float32 → colores (K,3) float32 en [0, 1] | puntos en metros del marco final | horneado |
| `QuitadorFondo` | `Callable`: rgb (H,W,3) uint8 → alfa (H,W) uint8 | | segmentacion |
| `ExtractorIsosuperficie` | `Callable`: (volumen, nivel) → (vértices en índices, caras) | | isosuperficie |

### 2.3 Resultado y métricas

```python
Dispositivo = Literal["cuda", "cpu"]
Etapa = Literal["recorte", "reconstruccion", "simplificacion", "horneado", "exportacion"]
ETAPAS: Final[tuple[Etapa, ...]] = ("recorte", "reconstruccion", "simplificacion", "horneado", "exportacion")

@dataclass(frozen=True)
class Archivos:              # rutas absolutas, exactamente estas cuatro (spec exportacion)
    glb: Path; obj: Path; mtl: Path; textura: Path

@dataclass(frozen=True)
class Tiempos:               # segundos, medidos con time.perf_counter
    recorte: float; carga_modelo: float; reconstruccion: float
    simplificacion: float; horneado: float; exportacion: float; total: float

@dataclass(frozen=True)
class Resultado:
    nombre: str
    archivos: Archivos
    triangulos: int
    dimensiones: tuple[float, float, float]
    dispositivo: Dispositivo
    tiempos: Tiempos
    avisos: tuple[Aviso, ...]
```

| Campo | Unidad o rango | Notas |
|---|---|---|
| `triangulos` | objetivo ± 10 %, o menos con el aviso `pocos_triangulos` | RF-04 |
| `dimensiones` | m: (x ancho, y alto, z profundidad); el máximo = `dimension_max` ± 1e-6 relativo | RF-06 |
| `tiempos` | `carga_modelo` = 0 si el modelo ya estaba en caché; `total` = etapas + carga | RNF-02 por etapa |
| `avisos` | en orden de aparición, de `preparar` y de `completar` | §2.4 |

| Etapa | Nombre en la web | Qué incluye |
|---|---|---|
| `recorte` | Recorte | validar, cargar la imagen, verificar modelos, máscara, imagen preparada |
| `reconstruccion` | Reconstrucción | dispositivo, carga del modelo (medida aparte), `codificar`, `extraer_malla` |
| `simplificacion` | Simplificación | limpiar, decimar, limpiar, normalizar, float32, limpiar, normales |
| `horneado` | Horneado de textura | UV, horneado, `validar_final` |
| `exportacion` | Exportación | serializar y publicar |

`Medicion` (solo `scripts/medir.py`; se vuelca en `docs/mediciones.md`, RNF-02/03): `hardware` str, `fecha` date, `dispositivo`, `modo` (`"frio"` o `"caliente"`), `repeticiones` int (3), `tiempos` (`Tiempos` con la mediana por etapa), `pico_ram_bytes` int (psutil), `pico_vram_bytes` int o `None` (`torch.cuda.max_memory_allocated`), `parametros` y `cumple_meta` bool.

### 2.4 Avisos

```python
@dataclass(frozen=True)
class Aviso:
    codigo: Literal["cpu", "reduccion", "varios_objetos", "pocos_triangulos"]
    texto: str
```

| `codigo` | Texto (`errores.py`) | Lo emite | Spec |
|---|---|---|---|
| `cpu` | "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos" (literal de la spec) | `elegir_dispositivo` | reconstruccion-3d |
| `reduccion` | "imagen reducida: {w}×{h} → {w'}×{h'}" | `cargar_imagen` | entrada-imagen |
| `varios_objetos` | "varios objetos en la foto: se tratan como uno solo" | `mascara_objeto` | entrada-imagen |
| `pocos_triangulos` | "la malla tiene {m} triángulos, menos que el objetivo ({objetivo}); no se simplifica" | `decimar`; el pipeline lo rehace con el conteo final | postproceso-utilizable |

Cada puerta los muestra a su manera, sin cambiar el texto: la CLI escribe `aviso: {texto}` en stderr en el momento en que ocurren; la web pone el de CPU en la cinta y los demás en `gr.Warning` y en el resumen; el servidor MCP los devuelve en `avisos`, sin convertir la llamada en error.

### 2.5 Errores

`ErrorConversor(Exception)` tiene el atributo `mensaje` (`str(e) == e.mensaje`) y nunca se muestra con traza. Los mensajes empiezan en minúscula porque cada puerta les antepone algo ("error: " en la CLI, el nombre de la herramienta en MCP); la web les pone mayúscula inicial al mostrarlos.

| Clase | Cuándo | CLI | Mensaje (plantilla en `errores.py`) | Spec |
|---|---|---|---|---|
| `ErrorParametro` | un campo fuera de `RANGOS` | 2 | "{campo} fuera de rango: {valor}; valores válidos: {rango}", p. ej. "triangulos fuera de rango: 500; valores válidos: 1000–100000" | postproceso-utilizable, cli, servidor-mcp |
| `ErrorEntrada` | la imagen no existe o no es un archivo | 1 | "no existe la imagen: {ruta}" | cli, servidor-mcp |
| `ErrorEntrada` | vacía, dañada o de otro formato | 1 | "{nombre}: formato no admitido o archivo dañado; usa JPG, PNG o WebP" | entrada-imagen |
| `ErrorEntrada` | supera el límite de Pillow (B14) | 1 | "{nombre}: imagen demasiado grande para abrirla de forma segura" | B14 |
| `ErrorSinObjeto` | máscara < 0,1 % | 1 | "no se encontró un objeto en la foto" | entrada-imagen |
| `ErrorModelo` | falta un archivo de §2.6, o su SHA-256 no coincide | 1 | "falta el archivo de modelo {ruta}; descárgalo con: uv run python scripts/obtener_modelos.py" (o "…no coincide con SHA256SUMS; vuelve a descargarlo con: …") | reconstruccion-3d |
| `ErrorGeometriaVacia` | malla sin caras, antes o después de limpiar | 1 | "la reconstrucción no produjo geometría" | reconstruccion-3d |
| `ErrorMemoria` | `es_error_memoria(exc)` | 1 | "memoria insuficiente en {dispositivo}: baja --mc-resolucion o la textura, o cierra otros programas" | reconstruccion-3d |
| `ErrorSalida` | carpeta que no se puede crear o escribir, archivo bloqueado | 1 | "no se puede escribir en {ruta}: {causa}" | exportacion |
| `ErrorInterno` | validación final o decimación fuera de rango (B6) | 1 | "error interno ({detalle})" | postproceso-utilizable |
| ninguna (excepción no prevista) | cualquier otra | 1 | "error interno ({Tipo})"; la traza solo con `--depurar` o en el registro | B11 |

### 2.6 Entorno y modelos

```python
@dataclass(frozen=True)
class ArchivoModelo:
    componente: Literal["triposr", "rembg"]
    ruta: Path              # absoluta, bajo dir_modelos()
    presente: bool

@dataclass(frozen=True)
class EstadoModelos:
    dir_modelos: Path
    archivos: tuple[ArchivoModelo, ...]
    @property
    def faltantes(self) -> tuple[ArchivoModelo, ...]: ...
```

| Componente | Archivo obligatorio (B12) | Para qué |
|---|---|---|
| `triposr` | `triposr/config.yaml` | configuración de TSR |
| `triposr` | `triposr/model.ckpt` | pesos (1 677 246 742 bytes, exploration §2) |
| `triposr` | `triposr/dino-vitb16/config.json` | tokenizador DINO sin red (P2, §6.4) |
| `rembg` | `rembg/u2net.onnx` | quita de fondo (A14) |

`dir_modelos()` es la variable `CONVERSOR3D_MODELOS` o `<raíz del proyecto>/models` (B13). Cada carpeta trae su `SHA256SUMS`. `estado_modelos` solo mira si los archivos existen; no los abre.

### 2.7 Diagrama del modelo de datos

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
    }
    class Preparacion {
        +ndarray imagen
        +ndarray mascara
        +str nombre
        +float segundos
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
    class Resultado {
        +str nombre
        +int triangulos
        +tuple dimensiones
        +str dispositivo
    }
    class Archivos {
        +Path glb
        +Path obj
        +Path mtl
        +Path textura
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
    class ErrorConversor {
        +str mensaje
    }
    ImagenCargada --> Preparacion : segmentacion
    Preparacion --> Malla : Reconstructor
    Malla --> ModeloFinal : postproceso y textura
    Similitud ..> ModeloFinal : normaliza
    Parametros ..> ModeloFinal : objetivo y escala
    ModeloFinal --> Archivos : exportacion
    Resultado *-- Archivos
    Resultado *-- Tiempos
    Resultado o-- Aviso
    Preparacion o-- Aviso
    ErrorConversor <|-- ErrorParametro
    ErrorConversor <|-- ErrorEntrada
    ErrorConversor <|-- ErrorSinObjeto
    ErrorConversor <|-- ErrorModelo
    ErrorConversor <|-- ErrorGeometriaVacia
    ErrorConversor <|-- ErrorMemoria
    ErrorConversor <|-- ErrorSalida
    ErrorConversor <|-- ErrorInterno
```

## 3. API

### 3.1 Módulos

| Módulo | Responsabilidad | Importa |
|---|---|---|
| `tipos.py` | Dataclasses, `RANGOS`, constantes y `ETAPAS` (§2) | NumPy |
| `errores.py` | Jerarquía `ErrorConversor`; textos únicos de errores y avisos (§2.4, §2.5) | — |
| `modelos.py` | `dir_modelos`, `estado_modelos`, `activar_offline` | — |
| `entrada.py` | Formato por contenido, conversión de modos, EXIF, tope de 4096 px | Pillow |
| `segmentacion.py` | Máscara (alfa o rembg), componentes, imagen preparada de 512×512 | scikit-image; rembg solo en el adaptador |
| `reconstruccion.py` | `Reconstructor`, adaptador TripoSR, dispositivo, memoria, `ROTACION_TRIPOSR` | torch y `tsr` solo en el adaptador |
| `isosuperficie.py` | Marching cubes sobre un volumen NumPy | scikit-image |
| `postproceso.py` | Limpieza, decimación, normalización, normales, validación final | NumPy, SciPy, fast-simplification |
| `textura.py` | UV con xatlas, rasterización UV, horneado, dilatación | NumPy, xatlas |
| `exportacion.py` | `nombre_seguro`, GLB/OBJ/MTL/PNG en memoria, publicación atómica | NumPy, Pillow |
| `pipeline.py` | `Dependencias`, `Observador`, `validar_parametros`, `preparar`, `completar`, `convertir`, tiempos | solo el paquete |
| `cli.py` | argparse → `convertir` → stdout y stderr | solo el paquete |
| `web.py`, `tema.py` | Conversión web como eventos, HTML de las regiones, tema desde `tokens.css` | sin gradio (`construir_tema` lo importa adentro) |
| `app.py` (raíz) | Componentes y eventos de Gradio; solo traduce | gradio |
| `mcp_server.py` | Punto de entrada `conversor3d-mcp`; avisa si falta el extra | solo stdlib y el paquete |
| `mcp_herramientas.py` | `MCPServer`, herramientas y esquemas | mcp, pydantic |

### 3.2 Contratos internos (núcleo y adaptadores)

```python
# reconstruccion.py
class Reconstructor(Protocol):
    dispositivo: Dispositivo
    rotacion_a_gltf: np.ndarray                     # adaptador real: ROTACION_TRIPOSR; doble: identidad
    def codificar(self, imagen: np.ndarray) -> Escena: ...                 # (512,512,3) uint8 → triplanos
    def extraer_malla(self, escena: Escena, resolucion: int) -> Malla: ... # marching cubes a `resolucion`
    def consultar_color(self, escena: Escena, puntos: np.ndarray) -> np.ndarray: ...  # marco del motor
    def liberar(self, escena: Escena) -> None: ...
ROTACION_TRIPOSR: Final[np.ndarray]                 # ÚNICO lugar de la convención de ejes (§6.3)
def elegir_dispositivo(cuda_disponible: Callable[[], bool]) -> tuple[Dispositivo, tuple[Aviso, ...]]
def es_error_memoria(exc: BaseException) -> bool
@lru_cache(maxsize=1)
def cargar_triposr(dir_modelos: Path, dispositivo: Dispositivo,
                   extractor: ExtractorIsosuperficie = marching_cubes_skimage) -> Reconstructor

# modelos.py
def dir_modelos() -> Path                                   # B13
def estado_modelos(dir_modelos: Path) -> EstadoModelos      # solo existencia; no abre pesos
def activar_offline() -> None                               # §6.8

# entrada.py · segmentacion.py
def cargar_imagen(origen: Path) -> ImagenCargada            # ErrorEntrada
def mascara_objeto(img: ImagenCargada, quitar: QuitadorFondo) -> tuple[np.ndarray, np.ndarray, tuple[Aviso, ...]]
    # (máscara binaria, alfa suave, avisos); ErrorSinObjeto
def preparar_imagen(rgb, alfa_suave, mascara, lado: int = LADO_PREPARADA,
                    proporcion: float = PROPORCION_OBJETO) -> np.ndarray
@lru_cache(maxsize=1)
def quitador_rembg(ruta_onnx: Path) -> QuitadorFondo

# postproceso.py (puro)
def limpiar(m: Malla) -> Malla          # fusiona duplicados exactos, quita caras degeneradas, vértices sin referenciar y componentes < 1 %; orienta las caras hacia afuera
def decimar(m: Malla, objetivo: int) -> tuple[Malla, tuple[Aviso, ...]]
def normalizacion(m: Malla, rotacion: np.ndarray, dimension_max: float) -> Similitud
def aplicar(t: Similitud, puntos: np.ndarray) -> np.ndarray ;  def inversa(t: Similitud) -> Similitud
def normales_vertice(m: Malla) -> np.ndarray            # ponderadas por área, unitarias
def validar_final(m: ModeloFinal) -> None               # ErrorInterno

# textura.py
def desplegar_uv(m: Malla, resolucion: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]  # vmapping, caras, uv
def rasterizar_uv(uv, caras, resolucion) -> tuple[np.ndarray, np.ndarray]                   # cara (R,R) int32 (−1 = vacío), bary (R,R,3)
def hornear(vertices, uv, caras, campo: CampoColor, resolucion: int) -> np.ndarray          # (R,R,3) uint8

# exportacion.py
def nombre_seguro(ruta: Path) -> str
def glb_bytes(m: ModeloFinal) -> bytes ;  def obj_texto(m, nombre) -> str ;  def mtl_texto(nombre) -> str ;  def png_bytes(t) -> bytes
def exportar(m: ModeloFinal, salida: Path, nombre: str) -> Archivos                         # rutas absolutas; ErrorSalida
```

### 3.3 Pipeline (la usan las tres puertas)

```python
@dataclass(frozen=True)
class Dependencias:
    estado_modelos: Callable[[], EstadoModelos]                       # sin cargar nada
    dispositivo: Callable[[], tuple[Dispositivo, tuple[Aviso, ...]]]  # sin cargar el modelo
    quitador_fondo: Callable[[], QuitadorFondo]                       # perezoso y cacheado
    reconstructor: Callable[[], Reconstructor]                        # perezoso y cacheado (A11)

class Observador(Protocol):
    def aviso(self, aviso: Aviso) -> None: ...
    def etapa(self, etapa: Etapa) -> None: ...      # al empezar cada etapa, en el orden de ETAPAS
OBSERVADOR_NULO: Final[Observador]

def validar_parametros(p: Parametros) -> None       # ErrorParametro; puro
def verificar_modelos(deps: Dependencias) -> None   # ErrorModelo con la primera ruta faltante
def preparar(origen: Path, p: Parametros, deps: Dependencias, obs: Observador = OBSERVADOR_NULO) -> Preparacion
def completar(prep: Preparacion, p: Parametros, salida: Path, deps: Dependencias,
              obs: Observador = OBSERVADOR_NULO) -> Resultado
def convertir(origen: Path, p: Parametros, salida: Path, deps: Dependencias,
              obs: Observador = OBSERVADOR_NULO) -> Resultado          # completar(preparar(...))
def dependencias_reales(dir_modelos: Path | None = None) -> Dependencias
```

Contrato:
- Solo lanza subclases de `ErrorConversor`; cualquier otra excepción se propaga y cada puerta la convierte en "error interno (Tipo)".
- `preparar` no crea archivos ni carpetas. Ante cualquier excepción no quedan archivos nuevos, porque la exportación es el último paso y es atómica (§6.1).
- `completar` libera la `Escena` siempre y emite el aviso de CPU por el observador y en `Resultado.avisos`.
- Las funciones no guardan estado entre llamadas. Las cachés de `dependencias_reales` no están pensadas para dos primeras cargas simultáneas, así que cada puerta procesa de a una conversión: la web por su cola, el MCP por su ejecutor de un hilo (A18) y la CLI por ser un solo proceso.

### 3.4 CLI

```python
def main(argv: Sequence[str] | None = None, deps: Dependencias | None = None) -> int   # 0 · 1 · 2
# pyproject: [project.scripts] conversor3d = "conversor3d.cli:main"
```

- Opciones y rangos de la spec cli (§2.1), más `--depurar` (B11). argparse solo convierte tipos; los rangos los valida `validar_parametros`, que devuelve el código 2 con el mismo texto que las otras puertas. Los errores de sintaxis los maneja argparse (`SystemExit` con código 2).
- Llama a `modelos.activar_offline()` y después a `convertir` con `ObservadorConsola` (avisos a stderr en el momento).
- stdout al terminar con éxito, apto para scripts (B18):

```
C:\...\salida\foto.glb
C:\...\salida\foto.obj
C:\...\salida\foto.mtl
C:\...\salida\foto_textura.png
triangulos=<M> dimensiones_m=<x>,<y>,<z> dispositivo=<cuda o cpu> tiempo_s=<total>
```

- stderr: `aviso: {texto}` por aviso y `error: {mensaje}` al fallar (§2.5).

**Decisión del Director (2026-12-09, 6.2, #85):**
1. `ObservadorConsola` también escribe el progreso en stderr: `etapa: {etapa}` al empezar cada etapa, con el nombre y en el orden de `ETAPAS`. En CPU, la reconstrucción tarda casi un minuto sin otra salida. stdout no cambia.
2. Los mensajes comunes de argparse salen en español (`uso:`, tipo inválido, falta un valor, argumentos que faltan o sobran), y no se aceptan abreviaturas de opciones (`allow_abbrev=False`): `--tri` no vale por `--triangulos`.
3. En el resumen, las dimensiones van con hasta 6 decimales y sin ceros de más (`0.94449,1,0.877243`), y el tiempo, con 1 decimal (`tiempo_s=70.3`).

### 3.5 Interfaz web

```python
# conversor3d/web.py (sin gradio: se prueba sin navegador)
@dataclass(frozen=True) class EventoRecorte: imagen: np.ndarray           # (512,512,3) uint8
@dataclass(frozen=True) class EventoEtapa: etapa: Etapa
@dataclass(frozen=True) class EventoAviso: aviso: Aviso
@dataclass(frozen=True) class EventoListo: resultado: Resultado
@dataclass(frozen=True) class EventoFallo: mensaje: str; etapa: Etapa | None
EventoWeb = EventoRecorte | EventoEtapa | EventoAviso | EventoListo | EventoFallo
MENSAJE_SIN_FOTO: Final = "Primero elige una foto"
def convertir_web(ruta: str | None, triangulos: int, textura: int, dimension_max: float, *,
                  deps: Dependencias, salida: Path) -> Iterator[EventoWeb]
    # termina siempre en EventoListo o EventoFallo; nunca lanza ErrorConversor
@dataclass(frozen=True) class FichaFoto: nombre: str; ancho: int; alto: int; formato: str
def ficha_foto(ruta: Path) -> FichaFoto | None       # para la copia del cuenco; no valida (eso es de entrada)
def html_entorno(dispositivo: Dispositivo, estado: EstadoModelos) -> str
def html_etapas(actual: Etapa | None, fallida: Etapa | None = None) -> str   # veta + estado de cada etapa en texto
def html_resumen(r: Resultado | None) -> str
def html_cinta(tipo: Literal["aviso", "error"], texto: str) -> str

# conversor3d/tema.py (A20)
def leer_tokens(css: str) -> dict[str, str]                 # "--cobalto" → "#23407A", con var() resueltas
def familias(valor: str) -> list[str]                       # lista de fuentes de un token --font-*
def variables_tema(t: dict[str, str]) -> dict[str, str]     # variable de Gradio → valor, más su versión _dark
def construir_tema(t: dict[str, str]) -> "gr.themes.Base"  # importa gradio adentro

# app.py (raíz; importa gradio)
RUTA_TOKENS: Final = Path(__file__).parent / "docs/diseno/interfaz/tokens.css"
def construir_interfaz(deps: Dependencias, salida: Path, ruta_tokens: Path = RUTA_TOKENS) -> "gr.Blocks"
def main() -> None                                          # §6.7
```

La paridad CLI/web se prueba sobre `convertir_web` (§7). Componentes, regiones y verificaciones de Gradio: §6.7.

### 3.6 Servidor MCP (opcional, RF-11)

```python
# conversor3d/mcp_server.py: solo stdlib; [project.scripts] conversor3d-mcp = "conversor3d.mcp_server:main"
def main() -> int            # 0 al cerrarse stdin; 1 si falta el extra [mcp]

# conversor3d/mcp_herramientas.py: importa mcp y pydantic
class ArchivosMCP(BaseModel):   glb: str; obj: str; mtl: str; textura: str     # rutas absolutas
class DimensionesMCP(BaseModel): x: float; y: float; z: float                  # metros: ancho, alto, profundidad
class ResultadoMCP(BaseModel):
    archivos: ArchivosMCP
    triangulos: int
    dimensiones_m: DimensionesMCP
    dispositivo: Literal["cuda", "cpu"]
    tiempo_s: float                     # Tiempos.total
    avisos: list[str]                   # textos de Aviso, en orden
class ModeloMCP(BaseModel):      componente: Literal["triposr", "rembg"]; ruta: str; presente: bool
class InfoEntornoMCP(BaseModel):
    dispositivo: Literal["cuda", "cpu"]
    modelos_completos: bool
    modelos: list[ModeloMCP]            # rutas esperadas, absolutas
    versiones: dict[str, str]           # conversor3d, torch, mcp ("no instalado" si falta)

def crear_servidor(deps: Dependencias | None = None, ejecutor: Executor | None = None) -> "MCPServer"
def a_resultado_mcp(r: Resultado) -> ResultadoMCP          # puro
```

Herramienta `convertir_imagen` (nombre de la función; descripción del docstring). Esquema de entrada:

| Parámetro | Tipo JSON | Obligatorio | Por defecto | Validación |
|---|---|---|---|---|
| `ruta_imagen` | string | Sí | — | `entrada`: existencia y formato por contenido |
| `carpeta_salida` | string o null | No | `<carpeta de la imagen>/salida` | `exportacion`: se crea si falta |
| `triangulos` | integer | No | 20000 | `validar_parametros`: 1000–100000 |
| `textura` | integer | No | 1024 | `validar_parametros`: 512, 1024 o 2048 |
| `dimension_max` | number | No | 1.0 | `validar_parametros`: 0.01–100 |

Cada parámetro lleva `Annotated[..., Field(description=...)]` con el rango escrito desde `RANGOS`, sin `ge`/`le` ni `Literal` (A19). `mc_resolucion` no se expone: usa 256. Salida: `ResultadoMCP` como `structuredContent` con su `outputSchema`. Error: `ToolError` con el mensaje de §2.5 (C3).

Herramienta `info_entorno` (SHOULD de la spec): sin parámetros; devuelve `InfoEntornoMCP` sin cargar el modelo. Comportamiento, límites y pruebas: §6.11 y §7.

## 4. Flujo de datos

| Etapa | Tipo | Forma / dtype | Notas |
|---|---|---|---|
| `entrada` | `ImagenCargada` | rgb (H,W,3) uint8, alfa uint8 o `None`, lado largo ≤ 4096 | aviso de reducción |
| `segmentacion` | `Preparacion` | imagen (512,512,3) uint8 | objeto al 85 %, gris 128 |
| `codificar` | `Escena` | opaco (triplanos en el dispositivo) | se libera al terminar o al fallar |
| `extraer_malla` | `Malla` | float64 / int64 | marco del motor |
| post-proceso | `Malla` + `Similitud` | metros, Y arriba | M ≈ objetivo ± 10 % |
| `textura` | `ModeloFinal` | uv float32, textura (R,R,3) uint8 | N' ≥ N por las costuras |
| `exportacion` | `Archivos` | 4 rutas absolutas | publicación atómica |
| `pipeline` | `Resultado` | §2.3 | |

**Convención única de UV**: la de glTF (origen arriba a la izquierda; fila 0 de la textura = v 0). Se hornea y se exporta con el mismo mapeo, así que no importa la convención interna de xatlas. El OBJ escribe `vt u (1−v)`. La geometría se procesa en float64 y se convierte a float32 una sola vez, al armar `ModeloFinal`. GLB y OBJ escriben el mismo array; el OBJ usa 9 cifras significativas, de modo que las posiciones coinciden sin pérdida.

## 5. Secuencia del pipeline completo

```mermaid
sequenceDiagram
    actor U as Usuario
    participant UI as cli.py / web.py / mcp_herramientas.py
    participant P as pipeline
    participant E as entrada
    participant S as segmentacion
    participant R as Reconstructor (TripoSR)
    participant PP as postproceso
    participant T as textura
    participant X as exportacion
    U->>UI: foto + parámetros
    UI->>P: preparar(origen, params, deps, obs)
    P->>P: validar_parametros (ErrorParametro, CLI 2)
    P->>E: cargar_imagen(origen)
    E-->>P: ImagenCargada (+ aviso 4096)
    P->>P: verificar_modelos(deps) (ErrorModelo con la ruta)
    P->>S: mascara_objeto(alfa o rembg) y preparar_imagen
    S-->>P: Preparacion 512×512 (+ aviso varios objetos)
    P-->>UI: Preparacion (la web muestra el recorte)
    UI->>P: completar(prep, params, salida, deps, obs)
    P->>R: deps.dispositivo() y deps.reconstructor() en caché (+ aviso CPU)
    P->>R: codificar(imagen)
    R-->>P: Escena (triplanos)
    P->>R: extraer_malla(escena, mc_resolucion)
    R-->>P: Malla densa (sin caras: ErrorGeometriaVacia)
    P->>PP: limpiar, decimar(objetivo), limpiar, normalizacion(rotacion_a_gltf, dim), aplicar, float32, limpiar, normales
    P->>T: desplegar_uv (xatlas) y hornear(campo = consultar_color ∘ T⁻¹)
    T->>R: consultar_color(escena, puntos)
    P->>PP: validar_final
    P->>R: liberar(escena)
    P->>X: exportar(modelo, salida, nombre)
    X-->>P: Archivos (staging, respaldo y publicación)
    P-->>UI: Resultado
    UI-->>U: visor Model3D + descargas / stdout + stderr / ResultadoMCP
    Note over P,R: MemoryError u OutOfMemoryError → liberar(escena), gc, empty_cache → ErrorMemoria, sin reintento ni archivos
```

**Decisión del Director (2026-12-08, hallazgo de la 4.2):** el post-proceso va `limpiar → decimar → limpiar → normalizacion → aplicar → float32 → limpiar → normales`. Con el orden anterior (`limpiar → decimar → normalizacion → aplicar → limpiar`), la segunda limpieza podía borrar una pieza que la decimación dejó bajo el 1 %: el modelo salía de 0,667 m en vez de 1,0 m, y `validar_final` no lo veía. Si la última limpieza todavía quita caras, se vuelve a normalizar sobre la malla limpia (6.1, #83).

## 6. Decisiones de arquitectura

| # | Tema | Elegida | Descartadas (motivo) |
|---|---|---|---|
| A1 | Contrato del motor | `Protocol Reconstructor`: `codificar` → `extraer_malla(resolución)` → `consultar_color(puntos)` | Llamar a `tsr` desde el pipeline (no se puede probar sin pesos). `extract_mesh` + `bake_texture` de TripoSR: hornea sobre la malla densa (la spec exige hornear después de decimar) y requiere moderngl |
| A2 | Integración de `tsr` | Copia vendorizada en `vendor/triposr/tsr/`, fijada a un commit, con `LICENSE` MIT, `ORIGEN.md` (SHA, fecha, parches) y empaquetada en el mismo wheel | Dependencia git: el repo no trae `pyproject`/`setup.py` (sin verificar) y exige red al instalar. Submódulo + parches al instalar: frágil en Windows y Colab. Reimplementar la red: riesgo alto |
| A3 | Marching cubes | Grilla de densidad propia + `skimage.measure.marching_cubes` detrás de `ExtractorIsosuperficie` | `torchmcubes`: compila desde git con Build Tools de C++; queda como implementación opcional. PyMCubes: respaldo si scikit-image no sirve |
| A4 | Horneado | Rasterización en espacio UV con NumPy (§6.2) | moderngl: contexto OpenGL, EGL en Colab sin verificar, no corre en pytest sin GPU; queda como respaldo opcional con el mismo contrato. Colores por vértice: incumplen RF-05 |
| A5 | Decimación | `fast-simplification` directo (§6.5) | trimesh, open3d, QEM propio |
| A6 | Escritura | Staging + respaldo + publicación con reversión (§6.1) | `os.replace` por archivo, subcarpeta por conversión, enlaces |
| A7 | Escritor GLB | Propio (`struct` + `json`, ~100 líneas) | Exportador de trimesh: control parcial de atributos y material, y su comportamiento cambia entre versiones. `pygltflib`: una dependencia más, licencia sin verificar |
| A8 | Ejes | `ROTACION_TRIPOSR` en `reconstruccion.py`, expuesta como `rotacion_a_gltf`, calibrada por script y fijada por una prueba de integración (§6.3) | Rotación en post-proceso o exportación (dos lugares). PCA en tiempo de ejecución: no distingue frente de dorso |
| A9 | Orden | Normalizar antes de UV; hornear con `consultar_color ∘ T⁻¹` | Hornear y después normalizar: la limpieza usa un área absoluta (1e-12), y con 0,01 m de dimensión las áreas se achican 10⁴ veces; la malla final tendría caras "degeneradas" sin limpiar |
| A10 | Versiones | Rangos en `pyproject.toml` + versiones exactas en `uv.lock` (§6.4) | Pins exactos de TripoSR |
| A11 | Carga del modelo | Perezosa, `lru_cache` por `(dir_modelos, dispositivo)`; la paga la primera conversión, en la web y en el MCP | Cargar al arrancar la web o el servidor MCP: bloquea el inicio, falla si faltan pesos (contra interfaz-web) y la spec servidor-mcp lo prohíbe |
| A12 | Memoria agotada | `ErrorMemoria`, liberar memoria, conservar el modelo cargado (§6.6) | Reintentar en CPU (la spec lo prohíbe). Descargar el modelo (la conversión siguiente pagaría la carga) |
| A13 | Entrada web (cuenco) | `gr.File(file_count="single", file_types=["image"])` + copia propia (`gr.Image` de solo lectura y ficha con Pillow). La documentación de `gr.File` (consultada el 2026-12-04) dice que el temporal conserva el nombre base del archivo subido; que lo haga con `type="filepath"` y sin recodificar se confirma en V1 (§6.7) | `gr.Image(type="filepath")` de la guía §10: según su documentación (2026-12-04), `image_mode` vale `"RGB"` por defecto (perdería el alfa que usa entrada-imagen), `format` vale `"webp"` y su ejemplo de `filepath` es un temporal renombrado. Con `image_mode=None` conserva el alfa, pero nada garantiza el nombre ni los bytes: romperían los nombres de salida y la paridad. **Desvío de la guía §10**: lo confirma el Director |
| A14 | rembg | `new_session("u2net_custom", model_path=models/rembg/u2net.onnx)` (sin verificar) | `U2NET_HOME` + `new_session("u2net")`: vuelve a descargar si el hash no coincide (sin verificar); queda como respaldo |
| A15 | Componentes conexas | Máscara: `skimage.measure.label` 8-conexa. Malla: `scipy.sparse.csgraph.connected_components` | Código propio: más superficie para errores sin ningún beneficio |
| A16 | Python | `>=3.12,<3.13` | `>=3.11`: la spec calidad fija 3.12, y un rango más chico deja menos combinaciones en el lock |
| A17 | SDK MCP | `mcp>=2.3,<3` con `MCPServer` (`mcp.server.mcpserver`), `@servidor.tool()`, `ToolError` y `run()` sin argumentos (stdio). Todo el uso del SDK queda en `mcp_herramientas.py` (§6.11) | `FastMCP` (`mcp.server.fastmcp`): es la API de la 1.x; en la 2.x importar ese módulo da `ModuleNotFoundError` (verificado). `Server` de bajo nivel con `stdio_server`: más código para lo mismo. `streamable-http`: abre un puerto, y la spec lo prohíbe |
| A18 | Concurrencia MCP | Herramientas `def` + `ThreadPoolExecutor(max_workers=1)` propio: su cola atiende en orden de llegada y el modelo se usa siempre desde el mismo hilo | `threading.Lock`: no garantiza el orden de llegada. Herramienta `async` con `asyncio.Lock`: ata el diseño al backend de anyio (sin verificar) y el trabajo de CPU igual tiene que salir del bucle |
| A19 | Rangos en MCP | Rango en la descripción del parámetro + `validar_parametros` antes de encolar | `Field(ge=, le=)` o `Literal`: el SDK rechaza antes de llamar a la función con el texto de Pydantic (verificado), no con el de la CLI, como pide la spec |
| A20 | Tema web | `tema.py` lee `tokens.css`, resuelve `var()` y arma `gr.themes.Base(...).set(...)` con cada valor repetido en su variable `_dark`; el CSS propio (`app.css`) usa solo `var(--…)` y se sirve junto con `tokens.css` (§6.7) | Copiar los valores a mano en Python: dos fuentes que divergen. Forzar el claro con `?__theme=light`: depende de la URL con que se abra (guía §11) |
| A21 | Etapas en la web | `completar` corre en un hilo; un `Observador` pone eventos en una `queue.SimpleQueue` y el generador de Gradio los emite con `yield` por etapa | `gr.Progress`: barra genérica en lugar de la veta de la maqueta, y su uso dentro de generadores está sin verificar. Partir `completar` en pasos solo para la web: dos orquestaciones, riesgo para la paridad |

### 6.1 Escritura atómica (punto 1)

El layout de la spec se mantiene: los cuatro archivos van directamente en `salida/`. Pasos de `exportacion.exportar`:

1. Serializar los cuatro archivos en memoria (`glb_bytes`, `obj_texto`, `mtl_texto`, `png_bytes`). Un error en este paso no toca el disco.
2. `salida.mkdir(parents=True, exist_ok=True)` y `tmp = tempfile.mkdtemp(prefix=".conversor3d-", dir=salida)`. Un error de permisos se convierte en `ErrorSalida(ruta)`.
3. Escribir cada archivo en `tmp` (`write`, `flush`, `os.fsync`).
4. **Respaldo**: copiar con `shutil.copy2` a `tmp/respaldo/` los destinos que ya existen. Los originales no se tocan.
5. **Publicación**: `os.replace(tmp/n, salida/n)` para cada archivo, anotando cuáles se publicaron.
6. Si falla el paso 5: restaurar con `os.replace` el respaldo de cada archivo publicado, o borrarlo si no existía antes, y relanzar como `ErrorSalida` con la ruta. En Windows el caso típico es un archivo abierto en otro programa.
7. `finally`: `shutil.rmtree(tmp)`. Si esta llamada creó la carpeta de salida y quedó vacía, también se borra.

Devuelve `Archivos` con rutas absolutas (`salida.resolve() / n`). Garantía: ante cualquier excepción, la carpeta queda con el conjunto anterior completo o con el nuevo completo, y sin temporales. Límite: un corte de energía o un `kill` durante el paso 5 (milisegundos) puede dejar un conjunto mezclado y la carpeta `.conversor3d-*` (ver C1). Descartadas: `os.replace` por archivo sin respaldo (no es atómico como conjunto). Subcarpeta por conversión publicada con un solo `rename`: cambia el layout de la spec y, en Windows, `os.replace` no reemplaza directorios con contenido. Enlace simbólico `actual → vN`: en Windows requiere privilegios. Hard links como respaldo: no existen en FAT/exFAT (pendrives).

### 6.2 Horneado (punto 3)

- `desplegar_uv`: xatlas con `PackOptions.resolution = R` y `padding = max(2, R/256)` texeles (API sin verificar). Devuelve `vmapping`, caras y UV. Las normales se calculan antes, sobre la malla soldada, y se reindexan con `vmapping`, así las costuras no se notan en el sombreado.
- `rasterizar_uv` (NumPy puro y determinista):
  1. UV a píxeles: `p = uv·R − 0,5` (centro de texel).
  2. Caja entera de cada triángulo, recortada a `[0, R−1]`. Los triángulos se agrupan por tamaño de caja (potencias de 2) y cada grupo se evalúa por broadcasting, en lotes de hasta 4 M candidatos.
  3. Coordenadas baricéntricas con funciones de arista. Un texel está dentro si todas son ≥ −1e-6; si dos triángulos comparten un texel de arista, gana el de menor índice.
- `hornear`: para cada texel cubierto, punto 3D = Σ λ·vértice → `campo(puntos)` en lotes → `round(c·255)` en uint8 → `dilatar` (`pasos = padding`, promedio de los 8 vecinos cubiertos). Los texeles que siguen vacíos reciben el color medio.
- Costo: O(texeles cubiertos + Σ áreas de caja). A 1024 px son unas 0,7 M consultas de color, muy por debajo de los 16,7 M puntos de la grilla de densidad a 256³. El tiempo real se mide en RNF-02.
- **Respaldo**: si a 2048 px tarda más de 10 s en el i7 (umbral provisional), se agrega una implementación de `rasterizar_uv` con moderngl (extra opcional `horneado-gl`) sin tocar `hornear`.
- Por qué NumPy y no moderngl: no necesita contexto OpenGL (ni EGL en Colab), da el mismo resultado en CPU y en GPU, se prueba en pytest con un campo sintético y hay una licencia menos que verificar (RNF-06).

### 6.3 Convención de ejes (punto 4)

- **Único lugar**: `reconstruccion.ROTACION_TRIPOSR` (3×3, det = +1), expuesta como `rotacion_a_gltf`. El doble de prueba usa la identidad. `postproceso.normalizacion` la recibe como parámetro y no conoce el motor.
- **Valor inicial (hipótesis, sin verificar)**: marco nativo con Z arriba y la cámara de entrada sobre +X (según `get_spherical_cameras` de TripoSR, recordado y sin verificar). Eso da la permutación cíclica `(x, y, z) → (y, z, x)`. Al vendorizar hay que revisar también `to_gradio_3d_orientation` de TripoSR (sin verificar).
- **Calibración**: `scripts/calibrar_ejes.py` reconstruye las fotos de referencia y puntúa las 24 rotaciones propias alineadas a los ejes con dos criterios:
  - (a) el eje largo de la botella de pie queda sobre Y;
  - (b) IoU entre la silueta ortográfica de la malla vista desde +Z (proyección XY) y la máscara de la imagen preparada, ambas normalizadas a su caja. Con un objeto asimétrico (una taza con el asa de un lado), este criterio distingue frente de dorso y detecta espejos.
  El script imprime la mejor matriz, que se copia en la constante.
- **Fijación**: `tests/integracion/test_orientacion.py` (marcador `integracion`) repite (a) y (b) con IoU ≥ 0,8 (umbral provisional). El escenario de la spec ("la etiqueta mira hacia +Z") se revisa a mano en Blender y se registra en `docs/compatibilidad.md`.

### 6.4 Dependencias y versiones (punto 5)

| Paquete | TripoSR pide | Diseño | Motivo / estado |
|---|---|---|---|
| torch | (aparte) | `>=2.4` | En Windows, PyPI trae solo CPU (sin verificar); Colab conserva su torch CUDA |
| transformers | `==4.35.0` | `>=4.40,<5` | `tsr` solo usa `ViTModel`/`ViTConfig`. Compatibilidad sin verificar; la prueba de integración la confirma. Si falla, fijar `4.35.0` si tiene ruedas para 3.12 (sin verificar) |
| trimesh | `==4.0.5` | `>=4.4` | Lo importa `tsr`; las pruebas lo usan como lector independiente. 4.0.5 con NumPy 2: sin verificar |
| Pillow / omegaconf / einops | `10.1.0` / `2.3.0` / `0.7.0` | `>=10.1` / `>=2.3,<2.4` / `>=0.7` | |
| xatlas | `==0.0.9` | `>=0.0.9` | Ruedas cp312 para Windows: sin verificar |
| moderngl | `==5.10.0` | Solo en el extra `horneado-gl` | A4 |
| torchmcubes | git | No se instala | A3 |
| imageio | sí | Se quita del vendor | Su licencia sería BSD-2-Clause (sin verificar), fuera de RNF-06, y el pipeline no lo usa |
| mcp | — | `>=2.3,<3`, solo en el extra `[mcp]` y en el grupo dev | A17. Versión 2.3.0 y Python ≥ 3.10 verificados en la spec servidor-mcp (2026-12-03) |
| pydantic | — | `>=2`, en el extra `[mcp]` | Lo importa `mcp_herramientas.py`; también llega con mcp y con gradio |
| Nuevas | — | `numpy>=1.26`, `scipy>=1.11`, `scikit-image>=0.22`, `fast-simplification>=0.1.7`, `rembg>=2.0.50`, `onnxruntime>=1.17`, `safetensors>=0.4`, `gradio>=5.0` | |

**Licencias**: TripoSR (MIT), PyTorch y NumPy (BSD-3-Clause) y Pillow (MIT-CMU) ya están aceptadas desde el 2026-11-30, y el SDK `mcp` (MIT) se verificó para la spec servidor-mcp el 2026-12-03. Las demás están **sin verificar**: scikit-image y scipy (BSD-3-Clause), fast-simplification, xatlas, rembg, onnxruntime, trimesh, einops y pydantic (MIT), modelo u2net, transformers, safetensors y gradio (Apache-2.0), omegaconf (BSD-3-Clause). Apply verifica cada una antes de instalarla (spec calidad).

**Parches del vendor** (cada uno con su diff en `ORIGEN.md`; `bake_texture.py` no se copia):
- **P1**: el import de `torchmcubes` pasa a ser opcional.
- **P2**: el tokenizador DINO lee `config.json` de una carpeta local en lugar de llamar a `hf_hub_download("facebook/dino-vitb16")`. Que esa descarga exista en el código está sin verificar; se confirma al vendorizar.
- **P3**: se quitan los imports que el pipeline no usa (`imageio` y los que aparezcan al vendorizar).

Cambios en `pyproject.toml` para apply:

```toml
[project]
description = "Convierte el objeto principal de una foto en un modelo 3D utilizable (TripoSR + post-proceso propio)"
requires-python = ">=3.12,<3.13"
dependencies = [
  "torch>=2.4", "transformers>=4.40,<5", "omegaconf>=2.3,<2.4", "einops>=0.7",
  "numpy>=1.26", "pillow>=10.1", "scipy>=1.11", "scikit-image>=0.22",
  "fast-simplification>=0.1.7", "xatlas>=0.0.9", "trimesh>=4.4",
  "rembg>=2.0.50", "onnxruntime>=1.17", "safetensors>=0.4", "gradio>=5.0",
]   # sale "transformers>=4.45"; "safetensors" se mantiene
[project.optional-dependencies]
horneado-gl = ["moderngl>=5.10"]                     # respaldo de A4, solo si se activa
mcp = ["mcp>=2.3,<3", "pydantic>=2"]                 # servidor MCP opcional (RF-11, A17)
[project.scripts]
conversor3d = "conversor3d.cli:main"
conversor3d-mcp = "conversor3d.mcp_server:main"
[dependency-groups]
dev = ["pytest>=8.0", "psutil>=5.9", "mcp>=2.3,<3"]  # la suite prueba el servidor MCP; anyio trae su plugin de pytest
[tool.hatch.build.targets.wheel]
packages = ["conversor3d", "vendor/triposr/tsr"]     # tsr se instala como paquete de primer nivel
dev-mode-dirs = [".", "vendor/triposr"]              # editable: hace importable `tsr` (sin verificar)
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]                                   # para importar app.py desde las pruebas
markers = ["integracion: requiere pesos en models/", "validador: requiere gltf_validator"]
addopts = "-m 'not integracion'"
```

Si hatch no expone `tsr` en modo editable, el plan B es `vendor/triposr/pyproject.toml` propio más `[tool.uv.sources]` con `path` y `editable = true`. Que gradio y `mcp` 2.x resuelvan juntos en `uv lock` está sin verificar (comparten dependencias web); si no resuelven, plan B: `mcp` 1.x con `FastMCP`, cambio limitado a `mcp_herramientas.py` (§12).

### 6.5 Decimación (punto 6)

| Opción | Licencia | A favor | En contra |
|---|---|---|---|
| **`fast-simplification`** (elegida) | MIT, sin verificar | QEM en C++ con ruedas (sin verificar); API NumPy `simplify(puntos, caras, target_reduction)` (sin verificar); liviana | El conteo final es aproximado: el ± 10 % se asegura con un reintento |
| `trimesh.simplify_quadric_decimation` | MIT, sin verificar | API cómoda | En trimesh 4.x delega en `fast-simplification` (sin verificar): misma calidad con una capa más, y su firma cambió entre versiones (sin verificar) |
| `open3d` | MIT, sin verificar | Conteo exacto | Rueda de cientos de MB; soporte de 3.12 sin verificar |
| QEM propio | — | Didáctico | Días de trabajo y lento en Python |

Uso: con `M ≤ objetivo` la malla no se toca y se emite el aviso `pocos_triangulos`. Si no, `r = 1 − objetivo/M`. Si el resultado cae fuera de `[0,9; 1,1]·objetivo`, se hace un reintento con `r` corregido; si sigue afuera, `ErrorInterno`.

Después de las limpiezas finales, el pipeline vuelve a contar los triángulos (`_controlar_triangulos`). Si no se decimó, rehace el aviso `pocos_triangulos` con el conteo final. Si se decimó y el conteo quedó fuera de `[0,9; 1,1]·objetivo`, lanza `ErrorInterno`, como en B6.

**Decisión del Director (2026-12-09, revisión de la 6.1):** una malla decimada que las limpiezas dejan fuera del rango da `ErrorInterno` (B6), no un modelo con aviso; el aviso `pocos_triangulos` lo da `decimar` y el pipeline lo rehace con el conteo final (#86).

### 6.6 Dispositivo, carga única y memoria (punto 7)

- `elegir_dispositivo(cuda_disponible=torch.cuda.is_available)` devuelve `("cuda", ())`, o `("cpu", (aviso cpu,))` con el texto literal de la spec. La función es inyectable en pytest y `Dependencias.dispositivo` la envuelve sin cargar el modelo.
- `cargar_triposr`, una vez por proceso:
  1. `OmegaConf.load(config.yaml)` y apuntar el tokenizador a `models/triposr/dino-vitb16/`;
  2. `TSR(cfg)` y `torch.load(model.ckpt, map_location="cpu", weights_only=True)` → `load_state_dict` → `.to(dispositivo).eval()`;
  3. `renderer.set_chunk_size(8192)`.
  Las APIs de `tsr` están sin verificar. Si `weights_only=True` falla, se compara el SHA-256 con `models/triposr/SHA256SUMS` (registrado al descargar desde la fuente oficial). Solo si coincide se carga con `weights_only=False`; si no, `ErrorModelo`.
- `extraer_malla`:
  1. grilla `linspace(−radio, radio, R)` (radio = `renderer.cfg.radius`, 0,87 sin verificar);
  2. densidad por cortes en X con `query_triplane(...)["density_act"]`, bajo `torch.no_grad()`;
  3. isosuperficie en el umbral de TripoSR (25,0, sin verificar) y paso de índices a coordenadas.
  Con la grilla propia no hace falta el reordenamiento de ejes de `MarchingCubeHelper`.
- `es_error_memoria(exc)` reconoce `MemoryError`, `torch.cuda.OutOfMemoryError` y `RuntimeError` con "out of memory" o "can't allocate memory" (textos de CPU sin verificar). `completar` captura el error y:
  - llama a `liberar(escena)` y `gc.collect()`, más `torch.cuda.empty_cache()` si corre en CUDA;
  - lanza `ErrorMemoria` con sugerencias: bajar `--mc-resolucion` o la textura, cerrar otros procesos.
  El modelo queda cargado y nunca se reintenta en otro dispositivo.

### 6.7 Web con Gradio (punto 8)

La interfaz sigue la maqueta y la guía aprobadas (`docs/diseno/`). `tokens.css` es la fuente única de colores, tipos y medidas; la app no repite valores.

**Arranque de `app.py`**, en este orden:
1. `modelos.activar_offline()` antes de importar gradio.
2. `tokens = tema.leer_tokens(tokens.css)`, `tema.construir_tema(tokens)` y `css = tokens.css + app.css` (A20). Si falta `tokens.css`, la app arranca con `gr.themes.Base()` y lo registra en la consola.
3. `gr.Blocks(analytics_enabled=False)`, con el tema y el CSS donde los pida la versión fijada (V8).
4. `demo.queue(default_concurrency_limit=1)` y `boton.click(..., concurrency_limit=1)`, para procesar de a una conversión.
5. `demo.launch(server_name="127.0.0.1", share=False, allowed_paths=[salida])`.
Los nombres de API que no verificó la guía §10 están **sin verificar** contra la versión que fije el lock (Gradio 5 o 6).

**Tema** (`tema.py`, A20): `font` y `font_mono` salen de `--font-body` y `--font-outlier` como nombres de texto, que Gradio carga como fuentes del sistema (`GoogleFont` las bajaría de internet; guía §10). Variables, con los nombres del boceto de la guía §10 y el resto sin verificar:

| Variable de Gradio | Token de `tokens.css` |
|---|---|
| `body_background_fill` · `block_background_fill` | `--porcelana-honda` · `--porcelana` |
| `block_border_width` · `block_radius` | `0px` · `--radius-card` |
| `button_primary_background_fill` · `button_primary_text_color` | `--esmalte-cobalto` (con sus `var()` resueltas) · `--porcelana` |
| `slider_color` · `color_accent` | `--cobalto` |
| `body_text_color` · `body_text_color_subdued` | `--grafito` · `--grafito-3` |
| `input_background_fill` · `input_border_color` · `input_radius` | `--porcelana-honda` · `--borde-campo` · `--radius-campo` |

Cada variable se repite en su versión `_dark` con el mismo valor, y `app.css` declara `color-scheme: light`: así la página queda clara aunque el sistema esté en modo oscuro (guía §11; se elige este camino). Losas, junta, vetas, veta de oro, bizcocho, azulejos y cintas van en `app.css`, solo con `var(--…)`.

**Regiones** (guía §10, con el cuenco de A13):

| Maqueta | Componente | Se actualiza con |
|---|---|---|
| Pared y losas | `gr.Row`/`gr.Column(elem_classes="losa")`; la junta es el `gap` sobre `--junta` | — |
| Marca | `gr.HTML` | — |
| Entorno (dispositivo, conexión, motor) | `gr.HTML(html_entorno(...))` | `demo.load`: `deps.dispositivo()` y `deps.estado_modelos()`, sin cargar nada. Pesos faltantes → cinta de error con la ruta, sin traza |
| Cuenco | `gr.File(file_count="single", file_types=["image"], elem_id="cuenco")` + copia (`gr.Image(interactive=False)`) y ficha de `ficha_foto` | `.upload` y `.clear` → estados `foto` e `inicio` |
| Triángulos · Textura · Dimensión | `gr.Slider(1000, 100000, step=1000, value=20000)` · `gr.Radio([512, 1024, 2048], value=1024)` · `gr.Number(value=1.0, minimum=0.01, maximum=100)` (V5) | `.change` en `listo` → Convertir vuelve a primario |
| Convertir | `gr.Button(variant="primary", elem_id="convertir")`, siempre interactivo; sin foto lleva la clase `bizcocho` (B17) | generador `convertir_web` |
| Recorte (medallón) | `gr.Image(interactive=False)` | `EventoRecorte`, antes que el modelo (RF-02) |
| Visor | `gr.Model3D(clear_color=(0, 0, 0, 0), camera_position=..., zoom_speed=..., height=...)`; las vetas son el `background-image` del contenedor | `EventoListo` → `archivos.glb` |
| Controles de la vista | Fila de `gr.Button`: girar a cada lado, acercar, alejar, vista inicial (WCAG 2.5.7) | cambian `camera_position` (V2) |
| Etapas y veta | `gr.HTML(html_etapas(...))` con el SVG de la veta y el estado de cada etapa en texto | `EventoEtapa`, `EventoFallo` |
| Aviso de CPU y error | Cinta `gr.HTML(html_cinta(...))` en la losa del modelo; los demás avisos, `gr.Warning` y el resumen | `EventoAviso`, `EventoFallo` |
| Resumen | `gr.HTML(html_resumen(...))`: triángulos, dimensiones, dispositivo, tiempo | `EventoListo` |
| Archivos | Cuatro `gr.DownloadButton`; el del `.glb` pasa a `variant="primary"` (V4) | `EventoListo` |
| Anuncio | `gr.HTML` con `aria-live="polite"` | cada evento (V10) |

**Convertir** (`web.convertir_web`, A21):
1. Sin foto → `EventoFallo("Primero elige una foto")` (B17).
2. `preparar(...)` en el hilo del generador, con un `ObservadorCola`; se emiten la etapa `recorte`, sus avisos y `EventoRecorte`.
3. `completar` corre en un `threading.Thread` con el mismo observador, que pone `EventoEtapa` y `EventoAviso` en una `queue.SimpleQueue`; el hilo termina poniendo `EventoListo` o `EventoFallo`.
4. El generador emite cada evento con `yield` hasta el último, y `app.py` traduce cada uno en actualizaciones de componentes.
Un `ErrorConversor` se convierte en `EventoFallo(mensaje, etapa)`: el mensaje ocupa el lugar del título, el nodo de esa etapa falla en rojo y aparece "Elegir otra foto". Otra excepción → "error interno (Tipo)", con la traza solo en la consola. La interfaz sigue operativa (interfaz-web) y la salida se escribe en `salida/`.

**Verificaciones de apply** (guía §11 y propias). Cada una se anota con su resultado y la versión de Gradio en `docs/compatibilidad.md`:

| # | Verificación | Si falla |
|---|---|---|
| V1 | `gr.File` entrega el archivo con el nombre base y los bytes del original (mismo SHA-256) | Tomar el nombre de `orig_name` del `FileData` (sin verificar) |
| V2 | `gr.Model3D` acepta un `camera_position` nuevo desde un evento sin recargar el modelo | Botones con JavaScript propio (`js=`) sobre el visor |
| V3 | Un evento puede devolver `gr.Button(variant="secondary")` (Convertir en `listo`) y después volver a `"primary"` | Cambiar `elem_classes` y resolver el aspecto en `app.css` |
| V4 | `gr.DownloadButton` acepta `variant="primary"` | Clase propia en `app.css` |
| V5 | Cómo avisa `gr.Number` fuera de rango. Nunca debe corregir el valor a escondidas (guía §8) | Quitar `minimum`/`maximum`, validar en la función y mostrar "Escribe un valor entre 0,01 y 100." junto al campo |
| V6 | Con el sistema en modo oscuro, la página se ve clara (A20) | Redirigir a `?__theme=light` con `js` al cargar (sin verificar) |
| V7 | Selectores internos del contenedor de `Model3D` y de `File` | Fijarlos en `app.css` para la versión del lock |
| V8 | Dónde van `theme` y `css`: `gr.Blocks` (Gradio 5) o `launch` (Gradio 6), según la guía §10 | — |
| V9 | `Model3D` funciona sin red (spec calidad, sin verificar) | Documentar el límite y consultar al Director |
| V10 | Convertir sin `disabled`: el foco queda en el botón, al fallar pasa a "Elegir otra foto", y el `aria-live` anuncia etapas y resultado (guía §8) | `js=` para mover el foco |

Los demás puntos de la guía §11 (medallón en el teléfono, capturas del panel, familias fuera de Windows) son de la maqueta y no cambian el diseño.

### 6.8 Operación sin internet (punto 9)

```
models/
  depth-anything-v2-small/   existente, sin uso (v1), solo lectura
  triposr/                   NUEVA: config.yaml, model.ckpt, dino-vitb16/config.json, SHA256SUMS
  rembg/                     NUEVA: u2net.onnx, SHA256SUMS
```

- `modelos.dir_modelos()`: la variable `CONVERSOR3D_MODELOS` o `<raíz del proyecto>/models`.
- **Garantías estructurales**, que no dependen de variables de entorno: el adaptador carga por rutas explícitas, P2 elimina la única descarga conocida de `tsr` y rembg recibe `model_path`.
- **Variables de entorno**: `activar_offline()` las define con `os.environ.setdefault`, antes de importar transformers, rembg, gradio o el SDK `mcp`. La llaman `app.py`, `cli.main` y `mcp_server.main`. Los nombres están **sin verificar**: `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`, `GRADIO_ANALYTICS_ENABLED=False`, `U2NET_HOME=<models>/rembg`.
- `scripts/obtener_modelos.py` es lo único que usa la red, y solo cuando el usuario lo ejecuta al instalar. Descarga a las carpetas nuevas, verifica el SHA-256 y nunca escribe en carpetas existentes.
- La fixture `sin_red` (bloquea `socket.socket.connect`) se aplica a toda la suite, incluidas las pruebas del servidor MCP en memoria, y a las pruebas de integración de punta a punta.

### 6.9 Notebook de Colab (punto 10)

`docs/colab.ipynb`:
1. `nvidia-smi`.
2. Obtener el proyecto: zip, Drive o `git clone` del repo.
3. Instalar con las versiones del lock salvo torch, que queda el CUDA de Colab (el `uv export` se probó en local en la 3.7; los `pip` se comprueban al correr el notebook):
   - `pip install uv`;
   - `uv export --frozen --no-dev --no-hashes --no-emit-project --prune torch -o req.txt`. Es `--prune` y no `--no-emit-package`: este último deja 22 paquetes que solo trae torch (`nvidia-*` de CUDA 13 y `triton`, entre otros), que se instalarían encima del CUDA de Colab;
   - `pip install -r req.txt`;
   - `pip install --no-deps -e .`.
4. Verificar `torch.cuda.is_available()`.
5. `python scripts/obtener_modelos.py`.
6. `conversor3d` sobre las fotos de referencia.
7. `python scripts/medir.py`.
8. Descargar los resultados.

El servidor MCP no se usa en Colab: es para conectar el conversor local a otra IA.

### 6.10 Plan REA (punto 12)

`scripts/ckpt_a_safetensors.py`:
1. Verificar el SHA-256 de `model.ckpt` contra `SHA256SUMS`.
2. `torch.load(..., map_location="cpu", weights_only=True)`. Si falla, abortar con una explicación; solo con `--confiar-pickle` y el hash correcto se usa `weights_only=False`.
3. Extraer el `state_dict`, comprobar que todo sea tensor, aplicar `contiguous()` y clonar los tensores que comparten almacenamiento.
4. `safetensors.torch.save_file` a un temporal → `os.replace` a `models/triposr/model.safetensors`, con metadatos de origen y hash.
5. Releer y comparar claves, formas, dtypes y `torch.equal`.
6. Inspeccionar con REA (`inspect_model_artifact`) y documentar en `docs/rea_triposr.md`.

La app no lee ese `.safetensors`: carga `model.ckpt`, como dice la spec.

### 6.11 Servidor MCP (punto 13, RF-11 opcional)

**Verificado** en la documentación oficial del SDK `mcp` v2.3.0 (repositorio `modelcontextprotocol/python-sdk`, carpeta `docs/` de la etiqueta `v2.3.0`, y py.sdk.modelcontextprotocol.io; consultada con Context7 el 2026-12-04):
- `FastMCP` pasó a llamarse `MCPServer`: `from mcp.server.mcpserver import MCPServer` (también se exporta en `mcp.server`). Importar `mcp.server.fastmcp` da `ModuleNotFoundError`. `ToolError` está en `mcp.server.mcpserver.exceptions`.
- `@servidor.tool()` toma el nombre de la función y la descripción del docstring. Los type hints son el esquema de entrada; `Annotated[..., Field(description=...)]` agrega descripciones; los parámetros con valor por defecto son opcionales.
- Devolver un `BaseModel`, un `TypedDict` o una dataclass genera el `outputSchema` y el `structuredContent`.
- Una herramienta `def` corre en un hilo de trabajo y no bloquea el bucle. Si el cliente cancela, sigue hasta el final salvo que llame a `anyio.from_thread.check_cancelled()` entre pasos.
- `ToolError` vuelve como resultado con `isError = true` y su mensaje, con el nombre de la herramienta antepuesto. Cualquier otra excepción llega al modelo solo como "Error executing tool <nombre>", con la traza en el registro.
- Las restricciones `Field(ge=, le=)` y los `Literal` se validan antes de llamar a la función, con el mensaje de Pydantic.
- `run()` sin argumentos usa stdio, bloquea y no abre puertos.
- Construir `MCPServer` configura `logging` hacia stderr (`log_level`, "INFO" por defecto). Mientras sirve, el SDK mueve el protocolo a un descriptor propio y desvía a stderr lo que se vacíe en stdout; un `print` que queda en el búfer hasta la salida del proceso sí puede ensuciar el protocolo.
- Pruebas: `Client(servidor)` (`from mcp import Client`) se conecta en memoria, sin subproceso, con `@pytest.mark.anyio`. `Client` también acepta `StdioServerParameters` para lanzar el comando real.

**Sin verificar**: que el SDK agregue también el JSON del resultado en `content`; que una herramienta de `@servidor.tool()` pueda devolver un `CallToolResult` propio (alternativa de C3); que el SDK no envíe telemetría (la documentación no la menciona). La licencia se tomó de la spec servidor-mcp; apply la vuelve a mirar al fijar `uv.lock`.

**Arranque** (`conversor3d-mcp` → `mcp_server.main`):
1. `modelos.activar_offline()`.
2. Importar `mcp_herramientas`. Si falla con `ModuleNotFoundError` de `mcp` o de `pydantic`, escribir en stderr "el servidor MCP necesita el extra [mcp]: uv sync --extra mcp" y devolver 1 (escenario "Sin el extra instalado"). Cualquier otro error de importación se propaga.
3. `crear_servidor(dependencias_reales())`: crea `MCPServer("conversor3d", version=...)` y registra las dos herramientas. No carga modelos ni importa torch.
4. `servidor.run()`. Al cerrarse stdin devuelve 0.

**`convertir_imagen`**, en el hilo de trabajo del SDK:
1. Resolver rutas: las relativas, contra `Path.cwd()` del servidor; sin `carpeta_salida`, `<carpeta de la imagen>/salida`; ambas con `.resolve()`. No toca el disco (B15).
2. `validar_parametros(Parametros(...))`: un rango inválido sale como `ToolError` sin esperar la cola ni cargar el modelo.
3. `ejecutor.submit(pipeline.convertir, origen, p, salida, deps, ObservadorRegistro())`. El ejecutor de un hilo es la cola y atiende en orden de llegada (A18).
4. Esperar el `Future` en tramos de 0,5 s, llamando a `anyio.from_thread.check_cancelled()` entre tramos. Si el cliente cancela y la conversión no empezó, `future.cancel()` la saca de la cola; si ya empezó, termina y publica sus cuatro archivos completos, y el SDK descarta el resultado (B16).
5. Éxito → `a_resultado_mcp(resultado)`. `ErrorConversor` → `ToolError(e.mensaje)`. Otra excepción → `logger.exception` (traza en stderr) y `ToolError("error interno (Tipo)")`. El ejecutor sobrevive a las excepciones, así que el servidor sigue atendiendo.

**`info_entorno`**: devuelve `deps.dispositivo()`, `deps.estado_modelos()` y `importlib.metadata.version` de `conversor3d`, `torch` y `mcp`. Nunca llama a `deps.reconstructor` ni a `deps.quitador_fondo`. Con pesos faltantes responde `presente: false` y la ruta esperada, sin error.

**Reutilización sin duplicar**: la herramienta llama a `pipeline.convertir`, la misma función que la CLI. Los valores por defecto y los rangos salen de `Parametros` y `RANGOS`, y los mensajes, de `errores.py`. `mcp_herramientas.py` solo traduce.

**Carga perezosa**: `crear_servidor` guarda las fábricas de `Dependencias` sin llamarlas. La primera conversión carga TripoSR y rembg (`lru_cache`) y las siguientes los reutilizan. Como todas pasan por el mismo hilo, no puede haber dos cargas simultáneas. El proceso MCP es independiente de la web: si los dos corren a la vez, cada uno carga su propia copia del modelo (§12).

**Límites de tamaño y rutas**:
- Entrada: los mismos de `entrada` (formato por contenido, 4096 px con aviso, protección de Pillow contra bombas de descompresión, B14). Una ruta que no es un archivo regular → `ErrorEntrada` con la ruta.
- Salida: solo los cuatro archivos de `Archivos` más la carpeta temporal `.conversor3d-*`, que se borra siempre (§6.1). Si `carpeta_salida` es un archivo o no se puede crear → `ErrorSalida` con la ruta. Los demás archivos de la carpeta no se tocan.
- El resultado lleva rutas, nunca el contenido de los archivos: un `.glb` de varios MB no viaja por el protocolo.
- Alcance: el servidor llega a lo que puede el usuario del sistema operativo. La spec no pide restringir rutas a una carpeta; hacerlo es decisión del Director (§12).

**Salida estándar**: el código propio no usa `print`; los registros van por `logging` a stderr, y `ObservadorRegistro` anota cada etapa en INFO. Las pruebas comprueban que stdout queda vacío.

```mermaid
sequenceDiagram
    participant C as Cliente MCP
    participant S as SDK mcp (MCPServer, stdio)
    participant H as convertir_imagen (hilo del SDK)
    participant X as Ejecutor de un hilo
    participant P as pipeline.convertir
    C->>S: tools/call convertir_imagen
    S->>S: valida tipos con el esquema de entrada
    S->>H: llama a la función en un hilo de trabajo
    H->>H: resuelve rutas y validar_parametros
    alt parámetro fuera de rango
        H-->>S: ToolError con el mensaje de la CLI
        S-->>C: isError true, sin cargar el modelo
    else parámetros válidos
        H->>X: submit, espera en orden de llegada
        X->>P: convertir(origen, p, salida, deps, obs)
        P-->>X: Resultado o ErrorConversor
        X-->>H: Future resuelto
        H-->>S: ResultadoMCP o ToolError
        S-->>C: structuredContent o isError true
    end
```

## 7. Estrategia de pruebas (punto 11)

| Archivo | Cubre (escenarios de las specs) | Dobles / datos |
|---|---|---|
| `conftest.py` | `icosfera(k)` (20·4ᵏ caras: 1 280, 5 120, 81 920), caja, imágenes sintéticas, `ReconstructorFalso` (malla configurable, campo = posición normalizada, demora opcional, registro de inicio y fin; puede lanzar OOM de CUDA o devolver una malla vacía), `QuitadorFondoFalso` (círculo), `deps_falsas` (cuentan las cargas; dispositivo `cpu` con aviso o `cuda`); *autouse*: `sin_red` y `sin_pesos` (cargar pesos reales falla) | — |
| `test_entrada.py` | Formato por contenido, corruptos, 4096 y límite exacto, modos L/P, imagen inexistente con la ruta | Pillow en memoria |
| `test_segmentacion.py` | Alfa contra quita de fondo, 1 % y "varios objetos", sin objeto, encuadre 85 % ± 1 px y gris | Máscaras sintéticas |
| `test_isosuperficie.py` | Esfera de distancia con signo → radio ± 1 vóxel, normales hacia afuera | Volumen NumPy |
| `test_postproceso.py` | Limpieza, 81 920 → 18 000–22 000 con caja ≤ 2 %, 5 120 sin cambios + aviso, caja 2×4×1, validación final | Icosferas |
| `test_textura.py` | UV en [0,1] sin solapamiento (ningún texel reclamado por dos caras con prueba estricta), campo sintético a 1024 (≥ 95 % de caras ± 8/255), dilatación | xatlas real |
| `test_exportacion.py` | 4 archivos y ninguno más, contenido del glb (parser propio + trimesh), equivalencia glb/obj, carpeta movida, falla al escribir el `.obj`, falla al publicar el 3.er archivo (reversión), carpeta no escribible, `nombre_seguro`, rutas absolutas en `Archivos` | monkeypatch de escritura y de `os.replace` |
| `test_reconstruccion.py` | `elegir_dispositivo` con y sin CUDA, `es_error_memoria`, `estado_modelos` y `verificar_modelos` nombran la ruta | Sin cargar pesos |
| `test_pipeline.py` | `validar_parametros` (cada rango y su mensaje), malla vacía, OOM de CUDA (mensaje, sin archivos, la conversión siguiente funciona), orden de validaciones, orden de etapas y avisos en `Resultado` | `ReconstructorFalso` |
| `test_cli.py` | Códigos 0/1/2, formato de stdout y stderr, `--help` con rangos, paridad CLI/web/MCP (nombres, triángulos, posiciones 1e-6, PNG idéntico; la parte MCP se omite sin el paquete `mcp`) | `main(argv, deps)`, `convertir_web` y `Client(servidor)` |
| `test_web.py` | `convertir_web`: `EventoRecorte` antes que la etapa `reconstruccion` y que `EventoListo`; etapas en el orden de `ETAPAS`; error → `EventoFallo` con mensaje y etapa, sin lanzar; sin foto → "Primero elige una foto"; `html_etapas` dice el estado de cada etapa en texto | `deps_falsas`, sin Gradio |
| `test_tema.py` | `leer_tokens` resuelve `var()` encadenadas; `variables_tema` toma los valores de `tokens.css` (p. ej. el texto del botón primario = `--porcelana`) y repite cada uno en `_dark`; `app.css` no tiene colores literales | `tokens.css` real del repo |
| `test_app.py` | Valores por defecto 20 000 / 1024 / 1,0; no expone `mc_resolucion` ni `foreground_ratio`; arranque sin pesos muestra la ruta sin traza; argumentos de `launch` | Sin `launch` real |
| `test_mcp_herramientas.py` (`importorskip("mcp")`) | Herramientas listadas y esquema de entrada (5 parámetros con sus valores por defecto, sin `mc_resolucion`); conversión con rutas absolutas y carpeta por defecto junto a la imagen; rutas relativas contra el directorio de trabajo; `triangulos=500` → `isError` con "1000–100000" y sin cargar el modelo; imagen inexistente → la ruta y ninguna carpeta; un error y después una llamada válida; OOM y después una conversión; el modelo se carga una vez en dos llamadas; dos llamadas simultáneas no se solapan y respetan el orden; aviso de CPU en `avisos` sin `isError`; `notas.txt` intacto; stdout vacío (`capsys`); `info_entorno` sin pesos, sin cargar nada | `Client(servidor)` en memoria, `deps_falsas`, `@pytest.mark.anyio` |
| `test_mcp_sin_extra.py` | Con `sys.modules["mcp"] = None`, `main()` devuelve 1 y stderr nombra el extra `[mcp]`; la CLI sigue funcionando | monkeypatch |
| `test_gltf_validator.py` (`validador`) | 0 errores en un glb sintético | Se omite si no hay `gltf_validator` en el PATH ni en `GLTF_VALIDATOR` |
| `integracion/` (`integracion`) | Taza (extensión ≥ 25 %), orientación (§6.3), CLI sin red de punta a punta, 3 fotos de referencia con el validador, `conversor3d-mcp` real por stdio (`Client(StdioServerParameters(...))`) | Pesos en `models/`, fotos propias en `tests/datos/` |

- `uv run pytest` excluye `integracion` por `addopts`; se ejecutan con `uv run pytest -m integracion`. La importación en Blender y la prueba con un cliente MCP real (Claude Desktop o Claude Code) son manuales y quedan en `docs/compatibilidad.md` con fecha y versiones.
- RNF-02/03: `scripts/medir.py` mide en frío y en caliente, mediana de 3, por etapa (`Medicion`, §2.3). VRAM con `torch.cuda.max_memory_allocated` (y `nvidia-smi` en Colab); pico de RAM por muestreo con `psutil`.

## 8. Cambios de archivos

| Archivo | Acción | Descripción |
|---|---|---|
| `conversor3d/{__init__,tipos,errores,modelos,entrada,segmentacion,reconstruccion,isosuperficie,postproceso,textura,exportacion,pipeline,cli,web,tema}.py` | Crear | §2 y §3 |
| `conversor3d/{mcp_server,mcp_herramientas}.py` | Crear (opcional, RF-11) | §3.6 y §6.11 |
| `app.py`, `app.css` | Crear | Gradio y CSS propio con `var(--…)` (§6.7) |
| `docs/diseno/interfaz/tokens.css` | Sin cambios | Fuente única del tema; la lee `tema.py` |
| `vendor/triposr/{tsr/,LICENSE,ORIGEN.md}` | Crear | `tsr` en un commit fijado + parches P1–P3 |
| `scripts/{obtener_modelos,calibrar_ejes,ckpt_a_safetensors,medir}.py` | Crear | Instalación, ejes, REA, mediciones |
| `tests/` (tabla §7) y `tests/datos/` | Crear | Al menos 3 fotos propias: taza con asa, botella de pie y una más |
| `docs/{colab.ipynb,mediciones.md,licencias.md,compatibilidad.md,rea_triposr.md}` | Crear | RNF-02/03/06/07, Colab, REA, verificaciones V1–V10 |
| `README.md`, `.python-version` (`3.12`), `uv.lock` | Crear | El README va antes de `uv sync` (hatchling lo exige por `readme`) e incluye cómo instalar el extra `[mcp]` y conectar un cliente MCP |
| `pyproject.toml` | Modificar | §6.4 |
| `models/triposr/`, `models/rembg/` | Crear (por script, fuera de git) | Carpetas nuevas |
| `models/depth-anything-v2-small/`, `.gitignore` | Sin cambios | Solo lectura; `.gitignore` ya excluye `*.ckpt`, `*.onnx` y `*.safetensors` |
| `tasks.md` | Reescribir en sdd-tasks | Sigue en v1 |

## 9. Decisiones de comportamiento añadidas a las specs

| # | Decisión |
|---|---|
| B1 | Imagen preparada fija de 512×512 px, remuestreo LANCZOS |
| B2 | Se aplica la orientación EXIF antes de validar tamaños; en imágenes animadas (WebP/APNG) se usa el primer cuadro |
| B3 | Componentes de la máscara 8-conexas; el mínimo de 0,1 % se mide después de filtrar; el alfa suave se conserva a ≤ 2 px de las componentes que quedan |
| B4 | `nombre_seguro`: nombres reservados de Windows (`CON`, `NUL`, …) → sufijo `_`; puntos o espacios finales → `_`; nombre vacío → `modelo` |
| B5 | La limpieza también fusiona vértices duplicados exactos y orienta las caras hacia afuera (volumen con signo); se repite después de normalizar; una malla vacía tras la limpieza → "la reconstrucción no produjo geometría" |
| B6 | Decimación con un reintento correctivo (§6.5); si sigue fuera de rango, `ErrorInterno` |
| B7 | Se normaliza antes de hornear (A9); padding de xatlas y dilatación = `max(2, R/256)` texeles; los texeles que siguen vacíos reciben el color medio |
| B8 | GLB: índices uint32, `doubleSided: false`, `asset.generator = "conversor3d <versión>"` |
| B9 | Si la exportación falla, se borra la carpeta de salida cuando esta misma exportación la creó y quedó vacía; un archivo bloqueado en Windows → `ErrorSalida` con la ruta |
| B10 | La web escribe en `salida/` (el mismo valor por defecto que la CLI), muestra al abrir el dispositivo y el estado de los pesos sin cargar nada, y carga el modelo en la primera conversión |
| B11 | La CLI escribe cada aviso en stderr en el momento en que ocurre; las excepciones inesperadas muestran "error interno (Tipo)", con la traza solo con `--depurar` |
| B12 | Archivos de modelo obligatorios: además de `config.yaml` y `model.ckpt`, `models/triposr/dino-vitb16/config.json` y `models/rembg/u2net.onnx`; `weights_only=False` solo si el SHA-256 coincide (§6.6) |
| B13 | La variable `CONVERSOR3D_MODELOS` permite cambiar la carpeta de modelos |
| B14 | Se mantiene la protección de Pillow contra bombas de descompresión (`Image.MAX_IMAGE_PIXELS` por defecto; su valor está sin verificar). `DecompressionBombError` → `ErrorEntrada`; la advertencia sin error se deja pasar, porque la imagen se reduce a 4096 px igual |
| B15 | MCP: las rutas relativas se resuelven contra el directorio de trabajo del servidor en el momento de la llamada; sin `carpeta_salida`, se usa `<carpeta de la imagen>/salida`; una ruta de imagen que no es un archivo regular → `ErrorEntrada` con la ruta |
| B16 | MCP: una llamada cancelada que sigue en la cola se descarta; una que ya empezó termina y publica sus archivos completos, y el SDK descarta el resultado |
| B17 | Web: Convertir nunca se deshabilita (la guía pide `aria-disabled`); sin foto se ve como bizcocho y responde "Primero elige una foto" |
| B18 | Números: la CLI y el MCP usan punto decimal y ningún separador de miles (aptos para scripts); la web, coma decimal y espacio de miles, como la maqueta |

## 10. Conflictos con las specs

- **C1 (aclaración, exportacion · Escritura atómica)**: "ante cualquier error, los preexistentes quedan intactos". Con el layout fijo (4 archivos sueltos en la carpeta), ningún mecanismo portable publica 4 nombres de forma atómica como conjunto frente a la muerte del proceso; `os.replace` es atómico solo por archivo. **Propuesta**: interpretar "error" como una excepción que el proceso puede capturar, lo que §6.1 cumple con respaldo y reversión, y documentar el límite en el README. La alternativa que lo cumple siempre es una subcarpeta por conversión, pero cambia el layout de la spec y requiere decisión del Director. El comportamiento no cambia.
- **C2 (potencial, cli · Paridad píxel a píxel)**: exige que xatlas sea determinista (misma malla, mismos UV). Esto está **sin verificar**: xatlas podría usar varios hilos (sin verificar). Si no es determinista, la paridad bit a bit es imposible aun con el mismo código. **Propuesta**: una tarea temprana de apply que ejecute `desplegar_uv` 20 veces sobre la misma malla. Si los resultados difieren, primero buscar una opción determinista o de un solo hilo (sin verificar); si no existe, escalar al Director para relajar la paridad a "mismas posiciones y triángulos, y color muestreado en los vértices ± 1/255".
- **C3 (aclaración, servidor-mcp · Errores de herramienta)**: la spec pide "el mismo mensaje que da la CLI". Con `ToolError`, el SDK antepone el nombre de la herramienta ("Error executing tool convertir_imagen: …", verificado), así que el mensaje llega completo pero no solo. **Propuesta**: interpretar "mismo mensaje" como "contiene, sin cambios, el mensaje de la CLI"; las pruebas comprueban la inclusión. Alternativa: devolver un `CallToolResult` con `is_error` armado a mano, si `@servidor.tool()` lo admite (sin verificar). El comportamiento no cambia.

## 11. Migración y despliegue

No hay datos que migrar: el proyecto no tiene código. Orden recomendado para apply:
1. Verificar licencias (RNF-06) y ruedas cp312.
2. `uv lock` con el extra `[mcp]` y el grupo dev: confirmar que gradio y `mcp` 2.x resuelven juntos (§6.4).
3. Determinismo de xatlas (C2).
4. Vendorizar `tsr` y el README.
5. `uv sync`.
6. Núcleo puro con pruebas.
7. Adaptadores.
8. CLI, web (con las verificaciones V1–V10) y servidor MCP.
9. Integración con pesos y calibración de ejes.
10. Colab y mediciones.

Rollback según la propuesta. El servidor MCP es opcional: si apply no llega, se omite sin afectar la CLI ni la web (RF-11 es MAY).

## 12. Preguntas abiertas

- [x] Commit de TripoSR a vendorizar (`main` a la fecha de apply), y confirmar en ese código el umbral de densidad 25,0, el radio 0,87 y la descarga del config DINO. **Resuelto en la 3.2 (2026-12-06)**, con el detalle en `vendor/triposr/ORIGEN.md`:
  - se fijó el commit `107cefd` de `main` (2026-06-04);
  - umbral 25,0: confirmado, en `TSR.extract_mesh`;
  - descarga de `facebook/dino-vitb16`: confirmada. Apareció una segunda, en `TSR.from_pretrained`, y P2 quita las dos, así la garantía de §6.8 se cumple;
  - `get_spherical_cameras`: confirma Z arriba y la vista de azimut 0 en +X, con la derecha en +Y, como supone §6.3. Que la foto de entrada sea el azimut 0 lo fija la calibración;
  - `to_gradio_3d_orientation`: da `(x, y, z) → (−y, z, −x)`. Es la hipótesis de §6.3 más un giro de 180° sobre Y, que deja el frente hacia −Z. Decide la calibración;
  - el radio 0,87 no está en el código: queda en el punto siguiente.
- [x] Radio 0,87 y activación de la densidad. No están en el código de `tsr`: `renderer.radius` no tiene valor por defecto, y el `"trunc_exp"` por defecto de `density_activation` no existe en torch (lanza `ValueError`). **Confirmados en la 3.2** con el `config.yaml` que descargó la 3.3: `radius: 0.87`, `density_activation: exp` y `density_bias: -1.0`. Con ese config y el `dino-vitb16` local, `TSR(cfg)` se arma sin red ni pesos (419 M de parámetros).
- [x] Compatibilidad de `tsr` con transformers ≥ 4.40, NumPy 2 y torch ≥ 2.6 (`weights_only`); si falla, fijar las versiones de TripoSR. **Resuelto en la 3.5 (2026-12-07):** con las versiones del lock (transformers 4.57.6, NumPy 2.5.5 y torch 2.15.0), `model.ckpt` carga con `weights_only=True` y la taza se reconstruye en CPU sin ningún respaldo. El respaldo por SHA-256 de B12 queda implementado, pero no se usó.
- [ ] Determinismo de xatlas (C2).
- [x] Versión de Python de Colab frente a `<3.13`; si es 3.13, relajar a `<3.14` si hay ruedas. **Decisión del Director (2026-12-08):** runtime 2026.07; no se relaja `requires-python`. Lo verificado en la 3.7:
  - el runtime por defecto trae **Python 3.13.18** ([`os-info-gpu.txt` de `googlecolab/backend-info`](https://github.com/googlecolab/backend-info/blob/0bd27fcc86cb9b0934d1414bf5a2b5c1f020c119/os-info-gpu.txt));
  - hay ruedas, según los metadatos de PyPI: de las 82 dependencias que se instalan en Linux, 81 tienen rueda para 3.13 y la otra, `antlr4-python3-runtime`, es solo sdist (Python puro; pip la compila). Que el código corra en 3.13 y que `uv lock` resuelva las mismas versiones está sin verificar;
  - relajar el límite choca con RNF-04, que pide Python 3.12;
  - el notebook pide elegir en Colab la versión de runtime **2026.07** (Python 3.12.13 y PyTorch 2.11.0), sin tocar el proyecto. Cada versión pasada está disponible 1 año ([FAQ de Colab](https://research.google.com/colaboratory/runtime-version-faq.html)).
- [ ] Gradio 5 o 6: `concurrency_limit`, `allowed_paths`, `demo.load` y las verificaciones V1–V10 de §6.7.
- [ ] rembg: existencia de `u2net_custom` + `model_path` en la versión del lock y licencia del modelo u2net.
- [ ] Licencias de las dependencias directas nuevas (§6.4), incluida pydantic; si alguna queda fuera, cambiar fast-simplification por open3d o scikit-image por PyMCubes, o consultar al Director.
- [ ] Rendimiento del rasterizador NumPy a 2048 px en CPU (respaldo moderngl, §6.2).
- [x] Empaquetado editable de `tsr` con hatch (`dev-mode-dirs`) o plan B por `tool.uv.sources`. **Resuelto en la 3.2:** funciona el plan A (`packages` + `dev-mode-dirs`), y `uv.lock` no cambia.
- [ ] Resolución conjunta de gradio y `mcp` 2.x en `uv lock`; si falla, `mcp` 1.x con `FastMCP`, cambio limitado a `mcp_herramientas.py`.
- [ ] RAM con la web y el servidor MCP abiertos a la vez (dos copias del modelo): medir con RNF-03 o documentar que se use uno por vez.

**Decisiones del Director:**
- [ ] C1 y C3: aceptar las interpretaciones propuestas.
- [ ] A13: cuenco con `gr.File` y copia propia en lugar del `gr.Image` de la guía §10.
- [ ] Servidor MCP: ¿restringir las rutas a una carpeta raíz (p. ej. con una variable `CONVERSOR3D_MCP_RAIZ`)? La spec no lo pide. Sin restricción, una IA conectada puede leer cualquier imagen y escribir los cuatro archivos donde el usuario tenga permiso.
- [ ] C2, solo si xatlas no resulta determinista.
