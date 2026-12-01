# Especificación: cli

> Cambio `conversor-2d-3d` · dominio nuevo (spec completa; no hay spec principal previa).
> Trazabilidad: RF-01, RF-05, RF-08, RF-09, RF-10 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Comando `conversor3d` (punto de entrada `conversor3d.cli:main`) equivalente a la interfaz web: mismos modos y parámetros, apto para scripts.

## Requisitos

### Requisito: Sintaxis y valores por defecto (RF-05, RF-09)

El comando MUST ser `conversor3d <imagen> [--modo relieve|objeto] [--salida <dir>] [--intensidad F] [--resolucion N] [--umbral-bordes F]`, con defectos `relieve`, 0.3, 256 y 0.08 (iguales a la web) y los dominios válidos de `malla-relieve`. El directorio de `--salida` MUST crearse si no existe; su valor por defecto lo define design y MUST mostrarse en `--help`. Al terminar con éxito MUST imprimir las rutas de los archivos generados.

#### Escenario: Conversión por defecto
- **Dado** una imagen `foto.jpg` válida
- **Cuando** se ejecuta `conversor3d foto.jpg --salida out`
- **Entonces** el código de salida es 0
- **Y** `out/` contiene `.glb`, `.ply` y PNG de profundidad, y se imprimen sus rutas

#### Escenario: Ayuda
- **Dado** el paquete instalado
- **Cuando** se ejecuta `conversor3d --help`
- **Entonces** se listan modos, parámetros, valores por defecto y dominios válidos

### Requisito: Equivalencia con la web (RF-09)

Para la misma imagen y los mismos parámetros, la CLI y la web MUST producir la misma malla de relieve.

#### Escenario: Paridad CLI/web
- **Dado** la misma imagen, `intensidad` 0.4, `resolución` 128 y `umbral` 0.1
- **Cuando** se convierte por la CLI y por la función que usa la web
- **Entonces** las mallas tienen igual número de vértices y caras, y posiciones iguales (tolerancia 1e-6)

### Requisito: Errores con código de salida (RF-01, RF-10)

Ante un error, la CLI MUST escribir un mensaje claro en stderr (sin traza por defecto), terminar con código distinto de 0 y no dejar archivos parciales.

| Caso | El mensaje MUST indicar |
|------|-------------------------|
| Imagen inexistente | la ruta no encontrada |
| Formato no admitido | los formatos JPG, PNG o WebP |
| Parámetro fuera de dominio (`--umbral-bordes 1.5`, `--resolucion 1`, `--intensidad -1`) | el dominio válido |
| `--modo objeto` sin GPU CUDA o sin extra | la causa y la alternativa `docs/colab_objeto360.ipynb` |

#### Escenario: Formato no admitido
- **Dado** un archivo `dibujo.bmp`
- **Cuando** se ejecuta `conversor3d dibujo.bmp`
- **Entonces** el código de salida es distinto de 0 y stderr nombra los formatos admitidos

#### Escenario: Modo objeto sin GPU
- **Dado** la máquina de desarrollo sin GPU NVIDIA
- **Cuando** se ejecuta `conversor3d foto.jpg --modo objeto`
- **Entonces** el código de salida es distinto de 0 y el mensaje sugiere el notebook de Colab

### Requisito: Avisos no fatales (RF-01, RF-09)

Los avisos (p. ej. reducción a 4096 px) MUST escribirse en stderr sin alterar el código de salida 0.

#### Escenario: Imagen muy grande
- **Dado** una imagen de 8000×6000
- **Cuando** se convierte en modo relieve
- **Entonces** stderr informa la reducción a 4096×3072 y el código de salida es 0
