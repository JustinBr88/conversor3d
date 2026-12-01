# Especificación: interfaz-web

> Cambio `conversor-2d-3d` · dominio nuevo (spec completa; no hay spec principal previa).
> Trazabilidad: RF-01, RF-05, RF-07, RF-08, RF-10, RNF-01 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Interfaz Gradio local (`app.py`) para convertir imágenes, ver el resultado en 3D y descargar los archivos.

## Requisitos

### Requisito: Controles de conversión (RF-05)

La interfaz MUST ofrecer carga de imagen, selector de modo (`relieve` / `objeto 360°`), `intensidad` (defecto 0.3), `resolución` (defecto 256) y `umbral de corte` (defecto 0.08), con los dominios válidos de `malla-relieve`, y una acción para convertir.

#### Escenario: Valores por defecto
- **Dado** la interfaz recién abierta
- **Cuando** se inspeccionan los controles
- **Entonces** el modo es `relieve` y los parámetros valen 0.3, 256 y 0.08

#### Escenario: Parámetros ajustados
- **Dado** un PNG cargado, `intensidad` 0.5 y `umbral` 0.2
- **Cuando** se convierte en modo relieve
- **Entonces** la malla mostrada y descargada corresponde a esos parámetros

### Requisito: Visor 3D (RF-07)

El resultado MUST mostrarse en un visor `Model3D` que permita rotar y hacer zoom.

#### Escenario: Ver el resultado
- **Dado** una conversión de relieve exitosa
- **Cuando** termina el procesamiento
- **Entonces** el `.glb` aparece en el visor y se puede rotar y acercar con el mouse

### Requisito: Descargas (RF-08)

La interfaz MUST ofrecer la descarga de `.glb`, `.ply` y PNG de profundidad en modo relieve, y de `.glb` y `.obj` en modo 360°. MAY mostrar una vista previa del mapa de profundidad.

#### Escenario: Descargar archivos de relieve
- **Dado** una conversión de relieve exitosa
- **Cuando** se usan las descargas
- **Entonces** se obtienen el `.glb`, el `.ply` y el PNG de profundidad de 16 bits

### Requisito: Errores y avisos legibles (RF-01, RF-10)

Errores (formato no admitido, parámetro fuera de dominio, malla vacía, modelo ausente) y avisos (reducción a 4096 px, modo 360° no disponible) MUST mostrarse como mensajes legibles, sin traza de excepción, y la interfaz MUST seguir operativa. Sin GPU CUDA, el modo 360° MUST aparecer deshabilitado o, si se selecciona, MUST impedir la ejecución y mostrar el aviso con la alternativa de Colab.

#### Escenario: Formato no admitido
- **Dado** que se sube un `.bmp`
- **Cuando** se intenta convertir
- **Entonces** se muestra el mensaje de formatos admitidos y se puede subir otra imagen

#### Escenario: 360° sin GPU
- **Dado** la máquina de desarrollo sin GPU NVIDIA
- **Cuando** se intenta usar el modo 360°
- **Entonces** no se ejecuta y se muestra el aviso con referencia a `docs/colab_objeto360.ipynb`

#### Escenario: Imagen muy grande
- **Dado** que se sube una imagen de 6000×4000
- **Cuando** se convierte en modo relieve
- **Entonces** se muestra el aviso de reducción a 4096×2731 y la conversión termina

### Requisito: Ejecución local (RNF-01)

La interfaz MUST servirse en `localhost` por defecto, MUST NOT crear un enlace público y MUST funcionar sin internet (sin recursos remotos obligatorios).

#### Escenario: Arranque sin red
- **Dado** el equipo sin conexión
- **Cuando** se inicia `app.py` y se convierte una imagen en modo relieve
- **Entonces** la interfaz carga en `localhost` y la conversión termina
- **Y** no se genera ningún enlace público `*.gradio.live`
