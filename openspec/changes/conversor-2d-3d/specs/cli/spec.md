# Especificación: cli

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RF-09, RF-10 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Comando `conversor3d` equivalente a la interfaz web, apto para scripts y para Colab.

## Requisitos

### Requisito: Sintaxis (RF-09)

`conversor3d <imagen> [--salida DIR] [--triangulos N] [--textura PX] [--dimension-max M] [--mc-resolucion N]`

| Opción | Por defecto | Valores válidos |
|--------|-------------|-----------------|
| `--salida` | `salida/` (se crea al exportar) | ruta |
| `--triangulos` | 20000 | 1000–100000 |
| `--textura` | 1024 | 512, 1024, 2048 |
| `--dimension-max` | 1.0 | 0.01–100 (m) |
| `--mc-resolucion` | 256 | 64–512 (avanzada; no está en la web) |

Al terminar con éxito, MUST imprimir en stdout las rutas de los archivos y un resumen (triángulos, dimensiones, dispositivo, tiempo). `--help` MUST listar opciones, valores por defecto y rangos.

#### Escenario: Conversión por defecto
- **Dado** una `foto.jpg` válida
- **Cuando** se ejecuta `conversor3d foto.jpg --salida out/`
- **Entonces** el código de salida es 0, `out/` contiene `foto.glb`, `foto.obj`, `foto.mtl` y `foto_textura.png`, y se imprimen sus rutas

### Requisito: Paridad con la web (RF-09)

Con la misma imagen, parámetros y dispositivo, la CLI y la web MUST producir los mismos archivos: mismos nombres, igual cantidad de triángulos, posiciones iguales (tolerancia 1e-6) y textura idéntica píxel a píxel.

#### Escenario: Paridad con doble de prueba
- **Dado** un reconstructor de prueba determinista y la misma imagen
- **Cuando** se convierte por la CLI y por la función que usa la web
- **Entonces** los resultados coinciden según lo anterior

### Requisito: Avisos no fatales (RF-10)

Los avisos (CPU sin GPU, reducción a 4096 px, objetivo mayor que la malla, varios objetos) MUST escribirse en stderr sin cambiar el código de salida 0.

#### Escenario: Sin GPU
- **Dado** la PC sin CUDA
- **Cuando** se ejecuta `conversor3d foto.jpg`
- **Entonces** stderr muestra el aviso de CPU y el código de salida es 0

### Requisito: Errores con código de salida (RF-09)

Ante un error, la CLI MUST escribir un mensaje claro en stderr sin traza (MAY mostrarla con `--depurar`), terminar con código 2 si es un error de argumentos y 1 en otro caso, y no dejar archivos parciales.

| Caso | Código | El mensaje MUST indicar |
|------|--------|-------------------------|
| Opción fuera de rango (`--triangulos 500`, `--textura 300`, `--dimension-max 0`, `--mc-resolucion 16`) | 2 | el rango válido |
| Imagen inexistente | 1 | la ruta |
| Formato no admitido o archivo corrupto | 1 | "JPG, PNG o WebP" |
| Sin objeto en la foto | 1 | "no se encontró un objeto en la foto" |
| Pesos faltantes | 1 | la ruta esperada en `models/` |
| Memoria insuficiente | 1 | la causa y las sugerencias |
| Salida no escribible | 1 | la ruta |

#### Escenario: Formato no admitido
- **Dado** un `dibujo.bmp`
- **Cuando** se ejecuta `conversor3d dibujo.bmp`
- **Entonces** el código es 1, stderr nombra los formatos admitidos y no se crea ningún archivo

#### Escenario: Rango inválido
- **Dado** una `foto.jpg` válida
- **Cuando** se ejecuta `conversor3d foto.jpg --triangulos 500`
- **Entonces** el código es 2, stderr indica el rango 1000–100000 y no se carga ningún modelo
