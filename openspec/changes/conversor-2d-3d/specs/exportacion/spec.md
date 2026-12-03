# Especificación: exportacion

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RF-07 (la validación final del `.glb` vive en `calidad`, RNF-07) · Fuente: `exploration.md` §3.5 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Escribir el modelo utilizable en `.glb` (formato principal) y en `.obj` + `.mtl` + `.png`, sin dejar archivos parciales.

## Requisitos

### Requisito: Conjunto de archivos (RF-07)

Para una entrada `<nombre>.<ext>`, el sistema MUST generar en la carpeta de salida (creándola si no existe):

| Archivo | Contenido |
|---------|-----------|
| `<nombre>.glb` | Malla, UV, normales y material con la textura embebida; sin referencias externas |
| `<nombre>.obj` | La misma malla con UV y normales; `mtllib <nombre>.mtl` |
| `<nombre>.mtl` | Material con `map_Kd <nombre>_textura.png` |
| `<nombre>_textura.png` | Textura horneada |

`<nombre>` es el nombre base de la entrada con los caracteres no válidos en nombres de archivo reemplazados por `_`. Las referencias entre archivos MUST ser relativas y sin directorios. Los archivos existentes con esos nombres MUST reemplazarse.

#### Escenario: Exportación por defecto
- **Dado** el modelo de `taza.jpg` con textura de 1024 px
- **Cuando** se exporta a `out/`
- **Entonces** `out/` contiene `taza.glb`, `taza.obj`, `taza.mtl` y `taza_textura.png` y ningún otro archivo nuevo

#### Escenario: Carpeta movida
- **Dado** esos cuatro archivos copiados a otra carpeta
- **Cuando** se abre `taza.obj`
- **Entonces** el material y la textura se resuelven sin editar rutas

### Requisito: Contenido del glb (RF-07)

El `.glb` MUST contener una sola malla con `POSITION` (metros), `NORMAL`, `TEXCOORD_0` e índices, y un material PBR con `baseColorTexture` (PNG embebido en el buffer binario), `metallicFactor` 0 y `roughnessFactor` 1.

#### Escenario: Inspección del glb
- **Dado** el `.glb` exportado de una malla sintética texturizada
- **Cuando** se lee con un lector glTF
- **Entonces** tiene esos atributos y ese material, la imagen está en un `bufferView` con `mimeType` `image/png` y ningún buffer ni imagen tiene `uri`

### Requisito: Equivalencia entre formatos (RF-07)

`.glb` y `.obj` MUST describir el mismo modelo: igual cantidad de triángulos, mismas posiciones (tolerancia 1e-6) y la misma textura píxel a píxel, con los UV en la convención de cada formato (v del OBJ = 1 − v de glTF).

#### Escenario: glb contra obj
- **Dado** los archivos exportados de una malla sintética texturizada
- **Cuando** se comparan
- **Entonces** coinciden en triángulos, posiciones, textura y color muestreado en el UV de cada vértice

### Requisito: Escritura atómica (RF-07)

Los archivos MUST escribirse primero en una carpeta temporal dentro de la carpeta de salida y publicarse con reemplazo atómico (`os.replace`) solo cuando los cuatro estén completos. Ante cualquier error, la carpeta de salida MUST quedar sin archivos truncados ni temporales y los archivos preexistentes MUST quedar intactos. Si la carpeta no se puede crear o escribir, MUST fallar con un mensaje que nombre la ruta.

#### Escenario: Falla a mitad de la escritura
- **Dado** un `out/taza.glb` preexistente y una falla simulada al escribir el `.obj`
- **Cuando** se exporta
- **Entonces** `out/taza.glb` conserva su contenido anterior y no queda ningún archivo nuevo ni temporal

#### Escenario: Carpeta no escribible
- **Dado** una carpeta de salida en la que escribir falla por permisos
- **Cuando** se exporta
- **Entonces** falla con un mensaje que nombra la ruta y no se crean archivos
