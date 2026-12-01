# Especificación: calidad

> Cambio `conversor-2d-3d` · dominio nuevo (spec completa; no hay spec principal previa).
> Trazabilidad: RNF-01, RNF-02, RNF-04, RNF-05, RNF-06 (RNF-03 vive en `objeto-360`) · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Requisitos no funcionales transversales: operación sin internet, rendimiento en CPU, reproducibilidad, pruebas automáticas y licencias.

## Requisitos

### Requisito: Operación sin internet (RNF-01)

Tras la instalación, el modo relieve MUST funcionar de punta a punta (web y CLI) sin conexión, cargando modelos solo desde `models/`, y MUST NOT intentar descargas en tiempo de ejecución.

#### Escenario: Corrida offline por CLI
- **Dado** el entorno instalado y la red deshabilitada
- **Cuando** se ejecuta `conversor3d foto.jpg --salida out`
- **Entonces** termina con código 0 y genera `.glb`, `.ply` y PNG de profundidad, sin errores de red

### Requisito: Tiempo en CPU (RNF-02)

En el Intel Core i7-1165G7 (4 núcleos / 8 hilos, 15,4 GB RAM, sin GPU NVIDIA), el modo relieve SHOULD tardar < 10 s por imagen de 1024 px de lado largo con parámetros por defecto, medido desde la imagen cargada hasta los archivos exportados con el modelo ya cargado. La medición MUST registrarse en `docs/` con hardware, fecha, tiempo en frío (incluye carga del modelo) y en caliente. Si no se alcanza la meta, MUST documentarse y MAY ajustarse la resolución por defecto.

#### Escenario: Medición registrada
- **Dado** una imagen de 1024×768 y el modelo ya cargado en el i7-1165G7
- **Cuando** se mide la mediana de 5 conversiones en modo relieve
- **Entonces** queda registrada con hardware y fecha, indicando si cumple < 10 s

### Requisito: Entorno reproducible (RNF-04)

El entorno MUST instalarse con uv desde `pyproject.toml` + `uv.lock` (con `README.md` presente, requerido por hatchling). La instalación base MUST NOT incluir las dependencias del modo 360°, que van en un extra opcional con PyTorch CUDA.

#### Escenario: Instalación limpia
- **Dado** una copia limpia del proyecto con `uv.lock`
- **Cuando** se ejecuta `uv sync`
- **Entonces** termina sin errores y `uv run conversor3d --help` funciona
- **Y** TripoSR y `torchmcubes` no están instalados

### Requisito: Pruebas sin modelo (RNF-05)

`uv run pytest` MUST cubrir carga y validación de imagen, preprocesamiento, normalización, geometría, corte de bordes, alfa, exportación, detección de GPU y paridad CLI/web, sin cargar los pesos del modelo. El test de paridad contra `DPTImageProcessor` (ver `profundidad`) MUST formar parte de la suite; puede leer `preprocessor_config.json` pero no `model.safetensors`.

#### Escenario: Suite sin pesos
- **Dado** un entorno donde cargar los pesos del modelo falla si se invoca
- **Cuando** se ejecuta `uv run pytest`
- **Entonces** todas las pruebas pasan, incluida la paridad DPT, y ninguna invoca la carga de pesos

### Requisito: Licencias permisivas (RNF-06)

Todo componente (código, dependencias directas y pesos de modelos) MUST tener licencia permisiva y MUST listarse con su licencia en `docs/`; MUST NOT haber componentes copyleft (GPL/AGPL) ni de uso no comercial. Criterio vigente (decisión del usuario, 2026-11-30): Apache-2.0, MIT, BSD-3-Clause (PyTorch, NumPy) o MIT-CMU (Pillow). Licencias de las dependencias de TripoSR y de `rembg`/U²-Net: **sin verificar**.

#### Escenario: Inventario de licencias
- **Dado** el inventario de dependencias directas y modelos
- **Cuando** se revisa
- **Entonces** cada componente figura con su licencia y ninguno es copyleft ni no comercial
