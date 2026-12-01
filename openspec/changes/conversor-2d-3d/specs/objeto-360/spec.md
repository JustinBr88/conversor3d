# Especificación: objeto-360

> Cambio `conversor-2d-3d` · dominio nuevo (spec completa; no hay spec principal previa).
> Trazabilidad: RF-06, RF-08, RF-10, RNF-01, RNF-03 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Reconstruir el objeto completo (360°) de una foto con TripoSR en GPU CUDA y deshabilitar el modo con aviso cuando no hay GPU. La máquina de desarrollo (Intel Iris Xe, i7-1165G7, 15,4 GB RAM, sin GPU NVIDIA) no puede ejecutarlo: se verifica en Google Colab con GPU.

> **Sin verificar** (repo oficial no consultado): `requirements.txt` de TripoSR; flags de `run.py` (`--mc-resolution`, `--foreground-ratio`, `--bake-texture`, `--texture-resolution`); uso de `rembg` y sus pesos U²-Net; soporte de CPU; nombre, formato y tamaño de los pesos. Design MUST confirmarlos o mantenerlos marcados.

## Requisitos

### Requisito: Disponibilidad según GPU (RF-10)

El sistema MUST habilitar el modo 360° solo si hay GPU CUDA disponible y las dependencias opcionales del modo están instaladas. En otro caso MUST deshabilitarlo con un aviso que indique la causa (sin GPU CUDA o extra no instalado) y la alternativa `docs/colab_objeto360.ipynb`. El modo relieve MUST seguir disponible.

#### Escenario: Máquina sin GPU NVIDIA
- **Dado** la máquina de desarrollo con Intel Iris Xe
- **Cuando** se consulta la disponibilidad del modo 360°
- **Entonces** figura deshabilitado con aviso "requiere GPU CUDA" y referencia al notebook de Colab

#### Escenario: Extra no instalado
- **Dado** un entorno con GPU CUDA sin las dependencias del modo 360°
- **Cuando** se consulta la disponibilidad
- **Entonces** figura deshabilitado con un aviso que indica instalar el extra

#### Escenario: Detección testeable sin GPU
- **Dado** la detección de CUDA simulada como ausente en pytest
- **Cuando** se evalúa la disponibilidad
- **Entonces** el resultado es "deshabilitado" sin importar TripoSR ni `torchmcubes`

### Requisito: Reconstrucción y exportación (RF-06, RF-08)

Con el modo habilitado, el sistema MUST quitar el fondo, reconstruir con TripoSR y exportar la malla completa en `.glb` y `.obj` en el directorio de salida. Color por vértice o textura horneada: a definir en design (**sin verificar**).

#### Escenario: Conversión en GPU
- **Dado** un runtime con GPU CUDA y una foto JPG de un objeto
- **Cuando** se ejecuta el modo 360°
- **Entonces** se generan `.glb` y `.obj` que trimesh recarga con vértices y caras

#### Escenario: VRAM insuficiente
- **Dado** una GPU sin memoria suficiente
- **Cuando** la reconstrucción falla por falta de memoria
- **Entonces** se informa un error claro, no quedan archivos parciales y la aplicación sigue operativa

### Requisito: Pesos locales (RNF-01)

Los pesos de TripoSR y del quitado de fondo MUST leerse de `models/` (precargados durante la instalación); el modo MUST NOT descargarlos en tiempo de ejecución. Si faltan, MUST fallar con un mensaje que nombre la ruta esperada.

#### Escenario: Pesos ausentes
- **Dado** GPU CUDA disponible y sin pesos de TripoSR en `models/`
- **Cuando** se ejecuta el modo 360°
- **Entonces** se informa la ruta faltante sin intentar descarga

### Requisito: Consumo de VRAM (RNF-03)

Con opciones por defecto, el pico de VRAM SHOULD ser ≤ 6 GB. La medición MUST registrarse en `docs/` con modelo de GPU, fecha y pico medido.

#### Escenario: Medición en Colab
- **Dado** el modo 360° con opciones por defecto en Colab
- **Cuando** se mide el pico de memoria CUDA de una conversión
- **Entonces** queda registrado con GPU y fecha, indicando si cumple ≤ 6 GB

### Requisito: Respaldo en Colab (RF-06, RF-10)

El proyecto MUST incluir `docs/colab_objeto360.ipynb`, que instala dependencias y ejecuta el modo 360° en GPU de Colab, con descarga de `.glb`/`.obj`. RNF-01 no aplica a Colab (requiere red para instalar).

#### Escenario: Notebook de punta a punta
- **Dado** un runtime nuevo de Colab con GPU
- **Cuando** se ejecutan todas las celdas en orden
- **Entonces** se obtienen `.glb` y `.obj` descargables sin editar código
