# Diseño: conversor-2d-3d

> Entradas: [proposal.md](./proposal.md), [exploration.md](./exploration.md) (§10 observaciones, §11 preguntas), `openspec/config.yaml` y las specs de `specs/` (7 dominios), con las que este diseño está conciliado. Fecha: 2026-11-30.
> Nota de tamaño: supera el presupuesto habitual de 800 palabras porque el orquestador pidió cubrir firmas, algoritmo de malla, gestión de dependencias, offline y medición en un solo artefacto.

## 1. Enfoque técnico

Núcleo **puro** (NumPy/Pillow, sin E/S de disco ni modelo) en `preprocesamiento.py` y `malla.py`; **adaptadores** del modelo en `profundidad.py` (transformers) y `objeto360.py` (TripoSR); **orquestación** única en `pipeline.py`, que consumen `cli.py` y `app.py`. El modelo se inyecta por un `Protocol`, así toda la cadena se prueba con un estimador falso, sin pesos (RNF-05).

### Valores por defecto fijados (responden exploration §11)

| Parámetro | Valor |
|---|---|
| Umbral de corte de bordes | `0.08` en disparidad normalizada [0, 1] (rango del max − min por triángulo) |
| Escala / ejes | Lado largo = 1.0 unidad, XY centrado en el origen, glTF **Y-up**, relieve hacia **+Z**; `z = intensidad × disparidad_normalizada` |
| Intensidad | `0.3` |
| Resolución de malla | `256` vértices en el lado largo |
| PNG de profundidad | 16 bits, escala de grises, cerca = claro |
| Canal alfa | vértices con alfa < 0.5 quedan fuera de la malla (0.5 se conserva); textura RGBA si la entrada trae alfa |
| Entrada máxima | lado largo > 4096 px → se reduce a 4096 (LANCZOS, también el alfa) con aviso |
| Dominios (topes que la spec delega al diseño) | `intensidad` ∈ [0, 2]; `resolución` entero ∈ [2, 1024]; `umbral` ∈ [0, 1] |
| `--salida` por defecto | `./salida` |
| Respaldo 360° | notebook `docs/colab_objeto360.ipynb` |

## 2. Stack y política de versiones

| Componente | Restricción en `pyproject.toml` | Nota |
|---|---|---|
| Python | `>=3.11,<3.13`; `.python-version` = `3.12` | |
| torch | `>=2.4` (PyPI) | En Windows el wheel de PyPI es solo CPU: suficiente para el relieve |
| transformers | `>=4.45,<5` | El test de paridad usa la clase lenta `DPTImageProcessor`; v5 podría cambiarla (sin verificar) |
| safetensors / numpy / pillow / trimesh | `>=0.4` / `>=1.26` / `>=10.0` / `>=4.4` | numpy 2.x aceptado |
| gradio | `>=5.0,<6` | `Model3D` |
| pytest | grupo `dev`, `>=8.0` | |

Política: cotas en `pyproject.toml`, versiones exactas en `uv.lock` versionado (RNF-04); instalar con `uv sync --locked`; actualizar con `uv lock --upgrade-package <pkg>`.

## 3. Layout y responsabilidades

```
conversor3d/
  __init__.py           # versión; sin efectos secundarios
  preprocesamiento.py   # carga/validación (E/S fina) + resize/normalización DPT (pura)
  profundidad.py        # Protocol + adaptador transformers, post-proceso, PNG16
  malla.py              # grilla, triangulación, corte, UV (puro) + exportación trimesh
  objeto360.py          # detección GPU + adaptador TripoSR/rembg
  pipeline.py           # orquestación compartida CLI/Gradio, rutas de modelos
  cli.py                # argparse → pipeline
app.py                  # Gradio → pipeline
tests/  docs/  models/ (solo lectura)
```

### Firmas públicas

```python
# preprocesamiento.py
FORMATOS_ADMITIDOS = frozenset({"JPEG", "PNG", "WEBP"})  # por contenido (Image.format), no por extensión
LADO_MAXIMO = 4096
class FormatoNoAdmitidoError(ValueError): ...
class ImagenDegeneradaError(ValueError): ...
@dataclass(frozen=True)
class ParametrosDPT:            # defaults == preprocessor_config.json (test de consistencia)
    objetivo: int = 518; multiplo: int = 14
    media: tuple[float, float, float] = (0.485, 0.456, 0.406)
    desvio: tuple[float, float, float] = (0.229, 0.224, 0.225)
@dataclass(frozen=True)
class ImagenEntrada:            # "imagen de trabajo"
    rgb: np.ndarray             # (H, W, 3) uint8, canales de color tal cual (sin componer)
    alfa: np.ndarray            # (H, W) float32 [0,1]; todo 1.0 si la entrada no tiene alfa
    tiene_alfa: bool
    avisos: tuple[str, ...]
def cargar_imagen(origen: str | Path | bytes) -> ImagenEntrada
def tamano_salida_dpt(alto: int, ancho: int, p: ParametrosDPT = ParametrosDPT()) -> tuple[int, int]
def preprocesar_dpt(rgb: np.ndarray, p: ParametrosDPT = ParametrosDPT()) -> np.ndarray  # (1,3,h,w) float32

# profundidad.py
class EstimadorProfundidad(Protocol):
    def estimar(self, entrada: np.ndarray) -> np.ndarray: ...   # (1,3,h,w) → (h,w) float32, disparidad cruda
class ModeloNoEncontradoError(FileNotFoundError): ...          # nombra la ruta esperada; nunca descarga
class EstimadorDepthAnything:                                    # implementa el Protocol
    def __init__(self, ruta_modelo: Path, dispositivo: str | None = None, hilos: int | None = None) -> None
    # verifica config.json y model.safetensors; dispositivo None → "cuda" si hay, si no "cpu"
def redimensionar_disparidad(disp: np.ndarray, alto: int, ancho: int) -> np.ndarray  # bicúbica, (H,W) float32
def normalizar_disparidad(disp: np.ndarray) -> np.ndarray       # mín–máx sobre toda la imagen → [0,1]; constante → ceros
def disparidad_a_png16(d: np.ndarray) -> np.ndarray             # uint16 = round(d × 65535)
def guardar_png16(arr: np.ndarray, ruta: Path) -> Path

# malla.py
@dataclass(frozen=True)
class ParametrosMalla: intensidad: float = 0.3; resolucion: int = 256; umbral_bordes: float = 0.08
@dataclass(frozen=True)
class MallaRelieve:
    vertices: np.ndarray  # (N,3) float32
    caras: np.ndarray     # (M,3) int64, CCW vista desde +Z
    uv: np.ndarray        # (N,2) float32, convención trimesh (origen abajo-izquierda)
    colores: np.ndarray   # (N,4) uint8 RGBA
class MallaVaciaError(ValueError): ...
def posiciones_grilla(alto: int, ancho: int, resolucion: int) -> tuple[np.ndarray, np.ndarray]  # ys (ny,), xs (nx,) float
def triangular(ny: int, nx: int) -> np.ndarray                  # (2(ny-1)(nx-1), 3) int64
def mascara_caras(d_vert: np.ndarray, valido_vert: np.ndarray, caras: np.ndarray, umbral: float) -> np.ndarray  # bool (M,)
def validar_parametros(p: ParametrosMalla) -> None              # ValueError que nombra el dominio válido
def construir_malla(d: np.ndarray, rgb: np.ndarray, alfa: np.ndarray, p: ParametrosMalla) -> MallaRelieve
def exportar_glb(m: MallaRelieve, textura: np.ndarray, ruta: Path) -> Path  # textura (H,W,3|4) uint8
def exportar_ply(m: MallaRelieve, ruta: Path) -> Path

# objeto360.py
@dataclass(frozen=True)
class EstadoGPU: disponible: bool; motivo: str; nombre: str | None = None; vram_gb: float | None = None
@dataclass(frozen=True)
class ParametrosObjeto: resolucion_mc: int = 256; proporcion_primer_plano: float = 0.85; tamano_bloque: int = 8192  # sin verificar
def detectar_gpu() -> EstadoGPU
def reconstruir_objeto(rgb: np.ndarray, p: ParametrosObjeto, dir_modelos: Path) -> "trimesh.Trimesh"
def exportar_objeto(malla: "trimesh.Trimesh", salida: Path, nombre: str) -> tuple[Path, Path]  # .glb, .obj

# pipeline.py
def dir_modelos() -> Path        # env CONVERSOR3D_MODELOS o <raíz del proyecto>/models
def obtener_estimador(ruta: Path | None = None) -> EstimadorDepthAnything   # lru_cache: carga una vez
@dataclass(frozen=True)
class ResultadoRelieve: glb: Path; ply: Path; profundidad_png: Path; avisos: tuple[str, ...]; tiempos: dict[str, float]
@dataclass(frozen=True)
class ResultadoObjeto: glb: Path; obj: Path; avisos: tuple[str, ...]; tiempos: dict[str, float]; vram_pico_gb: float | None
def convertir_relieve(origen: Path | bytes, salida: Path, p: ParametrosMalla, estimador: EstimadorProfundidad) -> ResultadoRelieve
def convertir_objeto(origen: Path | bytes, salida: Path, p: ParametrosObjeto) -> ResultadoObjeto

# cli.py
def construir_parser() -> argparse.ArgumentParser
def main(argv: Sequence[str] | None = None) -> int   # 0 ok · 1 error de entrada/proceso · 2 argumentos · 3 modo 360° no disponible
```

Nombres de salida: `<stem>_relieve.glb`, `<stem>_relieve.ply`, `<stem>_profundidad.png`, `<stem>_objeto.glb`, `<stem>_objeto.obj`.

**Sin archivos parciales**: `pipeline` calcula todo en memoria y recién al final exporta a un directorio temporal dentro de `salida` (`tempfile.mkdtemp(dir=salida)`); si todo sale bien mueve cada archivo con `os.replace`, y ante cualquier excepción borra el temporal. CLI y web llaman a la misma `convertir_relieve`, lo que garantiza la paridad (RF-09).

### Tipos entre módulos

| Dato | Forma | dtype | Rango |
|---|---|---|---|
| `rgb` | (H, W, 3) | uint8 | 0–255, H, W ≤ 4096 |
| `alfa` | (H, W) | float32 | [0, 1] (1.0 si no hay alfa) |
| Tensor del modelo | (1, 3, h, w) | float32 | normalizado ImageNet; h, w múltiplos de 14 |
| Disparidad cruda | (h, w) → (H, W) | float32 | sin escala |
| Disparidad normalizada `d` | (H, W) | float32 | [0, 1], mayor = más cerca |
| PNG profundidad | (H, W) | uint16 | 0–65535 |

## 4. Diagramas de secuencia

### Pipeline relieve 2.5D

```mermaid
sequenceDiagram
    actor U as Usuario
    participant UI as app.py / cli.py
    participant P as pipeline
    participant Pre as preprocesamiento
    participant Prof as profundidad
    participant M as malla
    U->>UI: imagen + intensidad, resolución, umbral
    UI->>P: convertir_relieve(origen, salida, params, obtener_estimador())
    P->>M: validar_parametros(params)
    P->>Pre: cargar_imagen(origen)
    Pre-->>P: ImagenEntrada(rgb, alfa, tiene_alfa, avisos) o FormatoNoAdmitidoError
    P->>Pre: preprocesar_dpt(rgb)  [solo RGB]
    Pre-->>P: tensor (1,3,h,w) float32
    P->>Prof: estimador.estimar(tensor)
    Prof-->>P: disparidad (h,w)
    P->>Prof: redimensionar_disparidad(·, H, W) → normalizar_disparidad(·)
    P->>Prof: disparidad_a_png16(d)  [en memoria]
    P->>M: construir_malla(d, rgb, alfa, params)
    M-->>P: MallaRelieve o MallaVaciaError (no se escribió nada)
    P->>P: exportar a temporal: guardar_png16 · exportar_glb(malla, rgb|rgba) · exportar_ply → os.replace
    P-->>UI: ResultadoRelieve(rutas, avisos, tiempos)
    UI-->>U: visor Model3D + descargas (CLI: rutas y resumen)
```

### Pipeline objeto 360°

```mermaid
sequenceDiagram
    actor U as Usuario
    participant UI as app.py / cli.py
    participant P as pipeline
    participant O as objeto360
    participant R as rembg (U²-Net local)
    participant T as TripoSR (tsr)
    UI->>O: detectar_gpu()
    alt sin CUDA, sin extra objeto360 o sin pesos
        O-->>UI: EstadoGPU(disponible=False, motivo)
        UI-->>U: modo deshabilitado + referencia a docs/colab_objeto360.ipynb (CLI: código 3)
    else GPU disponible (Colab)
        U->>UI: imagen
        UI->>P: convertir_objeto(origen, salida, params)
        P->>O: reconstruir_objeto(rgb, params, dir_modelos())
        O->>R: quitar fondo (sesión u2net desde models/u2net)
        O->>O: escalar primer plano (0.85) y componer sobre gris
        O->>T: TSR.from_pretrained(models/triposr) [lazy, en caché]
        O->>T: scene_codes = modelo([img]) · extract_mesh(resolución MC 256)
        alt torch.cuda.OutOfMemoryError
            O-->>P: error claro + torch.cuda.empty_cache(), sin archivos
        else éxito
            T-->>O: trimesh con colores por vértice (torchmcubes)
            O->>O: rotar a Y-up (matriz a calibrar en Colab)
            O-->>P: trimesh
            P->>O: exportar_objeto → .glb, .obj (temporal + os.replace)
            P-->>UI: ResultadoObjeto(rutas, tiempos, vram_pico_gb)
        end
    end
```

## 5. Preprocesamiento (réplica de `DPTImageProcessor`)

1. `cargar_imagen`: Pillow abre y valida `Image.format ∈ {JPEG, PNG, WEBP}`; cualquier `OSError`/`UnidentifiedImageError` se traduce a `FormatoNoAdmitidoError("… JPG, PNG o WebP")`. Aplica `ImageOps.exif_transpose`. Los modos `L`/`P` pasan a `RGB`, o a `RGBA` si tienen transparencia (`RGBA`, `LA`, `P` con `transparency`): `alfa = A/255` y `rgb` = canales de color sin componer (el modelo recibe solo RGB). Si el lado largo > 4096: LANCZOS a 4096 (lado corto con `round`) para color y alfa, con aviso `"W×H → W'×H'"`.
2. `tamano_salida_dpt` replica `get_resize_output_image_size` de transformers: `sh = 518/H`, `sw = 518/W`; con `keep_aspect_ratio` "escala lo mínimo posible": si `|1−sw| < |1−sh|` se usa `sw` para ambos, si no `sh`. Cada lado: `round(lado × s / 14) × 14` con `round` de Python (mitad al par). Si algún lado < 14 → `ImagenDegeneradaError` (p. ej. 4096×10).
3. `preprocesar_dpt`: `PIL.Image.resize((w, h), BICUBIC)` sobre uint8; `x = (arr.astype(float64) × 1/255).astype(float32)`; `(x − media)/desvio`; transponer a (1, 3, h, w). Sin padding.
4. **Test de paridad** (`tests/test_paridad_dpt.py`): `DPTImageProcessor.from_pretrained("models/depth-anything-v2-small")` (clase lenta explícita, no `AutoImageProcessor`, que puede elegir la variante "fast"); imágenes sintéticas con semilla fija en ambas orientaciones (300×200, 2048×1024, 1024×1024, 4096×200 de la spec, más 37×53 y 1024×768); exige igualdad de forma, lados múltiplos de 14 y `assert_allclose(atol=1e-3)` (tolerancia de la spec). Como ambos caminos usan el mismo bicúbico de Pillow sobre uint8 y las mismas operaciones en coma flotante, se espera una diferencia ≤ 1e-5; el test la imprime para registrarla. Si la hipótesis de exploration §2 ("lado corto ≈ 518 al reducir") difiere, manda transformers.

## 6. Algoritmo de malla (`malla.py`)

1. **Grilla**: `L = max(H, W)`, `n_largo = min(resolucion, L)`, `e = (n_largo − 1)/(L − 1)`, `n_corto = max(2, round((S − 1)·e) + 1)`; posiciones `linspace(0, lado − 1, n)` en píxeles.
2. **Muestreo por vecino más cercano** (`round` de las posiciones) de `d`, `alfa` y `rgb`. No se promedia: un promedio convierte un salto en rampa y anula el corte de bordes.
3. **Vértices**: `X = (x − (W−1)/2)/(L−1)`, `Y = −(y − (H−1)/2)/(L−1)`, `Z = intensidad × d`. El lado largo mide exactamente 1.0.
4. **Triangulación**: por celda con `a=(i,j)`, `b=(i,j+1)`, `c=(i+1,j)`, `d=(i+1,j+1)` → caras `[a,c,b]` y `[b,c,d]` (CCW desde +Z, normal +Z en un plano).
5. **Corte**: se descarta la cara si `max(d_v) − min(d_v) > umbral` (sobre `d` normalizada, independiente de `intensidad`) o si algún vértice tiene `alfa < 0.5`. Con `umbral = 1` no se corta nada por profundidad, porque el rango nunca supera 1.
6. **Compactación** en NumPy: vértices no referenciados se eliminan y se reindexan caras, UV y colores. Sin caras → `MallaVaciaError`.
7. **UV** en centro de píxel: `u = (x + 0.5)/W`, `v = 1 − (y + 0.5)/H` (convención de trimesh; su exportador glTF invierte V al escribir).
8. **GLB**: `trimesh.Trimesh(process=False)` + `TextureVisuals(uv, PBRMaterial(baseColorTexture=imagen de trabajo completa, metallicFactor=0, roughnessFactor=1, doubleSided=True))`. Si `tiene_alfa`, la textura es RGBA con `alphaMode="MASK"` y `alphaCutoff=0.5`; si no, RGB y `OPAQUE`. **PLY** binario con colores RGBA por vértice: PLY no embebe imágenes, así que pierde detalle respecto del GLB (documentado).

## 7. Dependencias con uv

```toml
[project.optional-dependencies]
objeto360 = [                      # lista sin verificar contra requirements.txt de TripoSR
  "torch>=2.4", "rembg>=2.0", "onnxruntime>=1.17", "omegaconf>=2.3", "einops>=0.7",
  "huggingface-hub>=0.23", "torchmcubes @ git+https://github.com/tatsy/torchmcubes.git",
]

[[tool.uv.index]]
name = "pytorch-cu124"
url = "https://download.pytorch.org/whl/cu124"
explicit = true

[tool.uv.sources]
torch = [{ index = "pytorch-cu124", extra = "objeto360" }]

[tool.pytest.ini_options]
testpaths = ["tests"]
markers = ["modelo: requiere pesos reales", "paridad: compara contra transformers"]
addopts = "-m 'not modelo'"
```

- Relieve: `uv sync` (torch CPU de PyPI). Equipos con NVIDIA: `uv sync --extra objeto360`.
- **Sin verificar**: que uv acepte `torch` en la base (PyPI) y en el extra (índice CUDA). Si `uv lock` reporta conflicto, plan B: sacar `torch` de la base a dos extras `cpu`/`cuda` declarados en `[tool.uv] conflicts`, e instalar el relieve con `uv sync --extra cpu`.
- `README.md` en la raíz es obligatorio: `readme = "README.md"` hace fallar a hatchling si falta.
- **Colab**: `pip install -e ".[objeto360]"` (pip ignora `tool.uv.sources` y conserva el torch CUDA de Colab).

## 8. GPU, Colab y modo offline

- `detectar_gpu()`: importa torch; `torch.cuda.is_available()`; verifica con `importlib.util.find_spec` que estén `tsr`, `rembg` y `torchmcubes`, y que existan los pesos. En la máquina de desarrollo (Iris Xe) devuelve `disponible=False` con el motivo. Gradio: radio de modo con `interactive=False` y aviso; CLI: código 3.
- El orden de los chequeos importa: primero `torch.cuda.is_available()`. Si da `False`, se devuelve "requiere GPU CUDA" sin mirar TripoSR ni `torchmcubes`, lo que hace testeable el caso con CUDA parcheado. Luego, "instalá el extra `objeto360`" si falta un módulo. Por último, la ruta de pesos faltante.
- Salida del 360°: **colores por vértice** (comportamiento por defecto de TripoSR); la textura horneada (`--bake-texture`) queda fuera, sin verificar.
- `docs/colab_objeto360.ipynb`: (1) `nvidia-smi`; (2) subir el proyecto (zip o Drive; no es repo git); (3) clonar TripoSR oficial en un commit fijado y agregarlo a `sys.path` mediante `CONVERSOR3D_TRIPOSR_DIR` (no hay paquete PyPI: sin verificar); (4) instalar dependencias; (5) descargar pesos a `<copia del proyecto en Colab>/models/{triposr,u2net}` y registrar SHA-256; (6) activar offline y ejecutar la CLI con `--tiempos`; (7) medir VRAM y descargar resultados sin editar código.
- **Offline (RNF-01)**: `cli.main` y `app.py` hacen `os.environ.setdefault` de `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `GRADIO_ANALYTICS_ENABLED=False` y `U2NET_HOME=<models>/u2net` **antes** de importar transformers o gradio; `from_pretrained(..., local_files_only=True)`. Gradio usa `launch(server_name="127.0.0.1", share=False)` y un tema con fuentes del sistema (`font=["ui-sans-serif", "system-ui", "sans-serif"]`), para no depender de Google Fonts.
- Web: radio de modo, sliders con los dominios de §1, `gr.Model3D` (GLB), vista previa de profundidad a 8 bits (la descarga es de 16 bits), `gr.File` para descargas. Los errores se capturan y se muestran con `gr.Warning` o `gr.Error`, sin traza.
- Pesos del modo 360° (todo **sin verificar**): TripoSR `stabilityai/TripoSR` → `config.yaml` + `model.ckpt` (posible pickle, ~1,7 GB); `TSR.from_pretrained` con directorio local; posible descarga extra de config de `facebook/dino-vitb16`; rembg descarga `u2net.onnx` (~176 MB) en el primer uso salvo que `U2NET_HOME` ya lo tenga; flags de `run.py` (`--mc-resolution 256`, `--foreground-ratio 0.85`, `--chunk-size 8192`, `--bake-texture`). Si es `.ckpt` pickle: solo desde la fuente oficial, con hash registrado; con torch ≥ 2.6, `torch.load` usa `weights_only=True` por defecto y podría fallar.
- El `models/` local no se toca; los pesos 360° viven en el sistema de archivos de Colab.

## 9. Estrategia de pruebas y medición

| Archivo | Qué prueba | Sin modelo |
|---|---|---|
| `test_preprocesamiento.py` | tamaños (agrandar, reducir, vertical/horizontal, redondeo ×14, degenerada), dtype/forma, normalización, formatos rechazados, tope 4096 + aviso, alfa, `ParametrosDPT` == JSON | Sí |
| `test_paridad_dpt.py` | igualdad contra `DPTImageProcessor` (solo lee el JSON) | Sí |
| `test_profundidad.py` | normalización (plano → ceros, máscara), PNG16 cerca = claro con ida y vuelta en Pillow, interpolación de tamaño | Sí |
| `test_malla.py` | lado largo = 1.0 y centrado, Y-up, Z = intensidad·d, conteo de caras en un plano, sin caras sobre un escalón > umbral, alfa, winding +Z, UV en (0,1), compactación, resolución > imagen, malla vacía | Sí |
| `test_exportacion.py` | GLB recargado con trimesh conserva textura y UV; PLY con colores | Sí |
| `test_pipeline.py` | `convertir_relieve` con estimador falso (gradiente sintético); sin archivos parciales ante malla vacía; paridad CLI/web (misma malla, tolerancia 1e-6) | Sí |
| `test_cli.py` / `test_objeto360.py` | parseo y defaults, código 3 con `torch.cuda.is_available` parcheado | Sí |
| `test_modelo_real.py` (`@modelo`) | inferencia real + SHA-256 del safetensors | No (opt-in) |

- **RNF-02**: `--tiempos` imprime el desglose por etapa. Protocolo: imágenes 1024×768 y 1024×1024 con parámetros por defecto. **En frío**: proceso nuevo, incluye la carga del modelo. **En caliente**: desde la imagen cargada hasta los archivos exportados, con el modelo ya cargado; 1 calentamiento + 5 corridas, se reporta la mediana. Se registra en `docs/mediciones.md` con CPU (i7-1165G7), RAM, SO, versiones, hilos de torch y fecha.
- **RNF-03** (Colab): `torch.cuda.reset_peak_memory_stats()` + `max_memory_reserved()` y pico de `nvidia-smi --query-gpu=memory.used -lms 100` (incluye contexto CUDA y rembg); criterio ≤ 6 GB sobre el pico de `nvidia-smi`; se registran GPU, driver, CUDA, torch y fecha.

## 10. Decisiones de arquitectura

| Decisión | Elegida | Descartadas y motivo |
|---|---|---|
| Inferencia de profundidad | transformers `DepthAnythingForDepthEstimation` | ViT/DPT propio: alto riesgo y esfuerzo, sin beneficio funcional (REA ya documenta la arquitectura). Exportar a ONNX: paso extra; queda como plan B si no se cumple RNF-02 |
| Preprocesamiento | propio en NumPy/Pillow, con transformers como oráculo de paridad | `DPTImageProcessor` en ejecución: acopla el núcleo a internos de transformers y es menos didáctico |
| Inyección del modelo | `Protocol EstimadorProfundidad` | Llamar al modelo directo: impide probar sin pesos |
| Orquestación | `pipeline.py` compartido (desvío del layout de exploration) | Lógica en `cli.py` o en `app.py`: duplicación y riesgo de romper RF-09 |
| Apariencia de la malla | GLB con textura UV a resolución completa; PLY con colores por vértice | Solo colores por vértice: la calidad depende de la resolución de la malla |
| Submuestreo | vecino más cercano | Promedio por área: suaviza los saltos y anula el corte |
| Criterio de corte | rango de `d` normalizada por triángulo | Sobre Z escalado: depende de `intensidad`. Gradiente o razón de profundidad: más parámetros |
| UI | Gradio (`Model3D`, Apache-2.0) | Streamlit: sin visor 3D nativo. FastAPI + three.js: más tiempo |
| Modelo 360° | TripoSR (MIT, ~6 GB de VRAM) | SF3D: licencia comunitaria de Stability, no permisiva (sin verificar). TRELLIS: más VRAM y dependencias pesadas (sin verificar). InstantMesh: etapa multivista por difusión, más lenta (sin verificar) |
| Entorno 360° | extra `objeto360` + notebook de Colab | Entorno único: obliga a instalar dependencias CUDA en el relieve. 360° en CPU: fuera de alcance |

## 11. Cambios de archivos

| Archivo | Acción |
|---|---|
| `conversor3d/{__init__,preprocesamiento,profundidad,malla,objeto360,pipeline,cli}.py` | Crear |
| `app.py` | Crear |
| `tests/test_*.py` (tabla §9) y `tests/conftest.py` (imágenes sintéticas, estimador falso) | Crear |
| `docs/colab_objeto360.ipynb`, `docs/mediciones.md`, `docs/rea_hallazgos.md`, `docs/licencias.md` | Crear |
| `README.md`, `.python-version`, `uv.lock` | Crear |
| `pyproject.toml` | Modificar (§7; respaldo previo según proposal) |
| `models/` | Sin cambios |

## 12. Migración

No aplica (proyecto nuevo). Rollback según proposal.

## 13. Preguntas abiertas

- [ ] Resolución de uv con torch en la base y en el extra (validar con `uv lock`; plan B en §7).
- [ ] Detalles de TripoSR marcados como sin verificar (requirements, flags, formato de pesos, rotación a Y-up, descargas de `facebook/dino-vitb16`).
- [x] RNF-06: ampliado a Apache-2.0, MIT, BSD-3-Clause y MIT-CMU (decisión del usuario, 2026-11-30).
- [ ] Topes `intensidad ≤ 2` y `resolución ≤ 1024`: propuestos aquí; revisar tras medir RNF-02.
