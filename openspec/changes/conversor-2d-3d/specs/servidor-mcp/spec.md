# Especificación: servidor-mcp

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RF-11 (opcional), RNF-01, RNF-06 · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Servidor [MCP](https://modelcontextprotocol.io) **opcional** que expone el conversor como herramienta, para que el usuario lo conecte a otras IA (Claude Desktop, Claude Code u otro cliente MCP) y les pida convertir una foto. Es una tercera puerta al mismo pipeline que usan la web y la CLI; no agrega lógica de conversión propia.

## Requisitos

### Requisito: Opcional e instalable aparte (RF-11)

El servidor MAY implementarse; si se implementa, MUST cumplir esta spec. El núcleo (web y CLI) MUST funcionar sin el paquete `mcp` instalado. El servidor MUST instalarse con el extra `[mcp]`, MUST iniciarse con el comando `conversor3d-mcp` y MUST usar solo el transporte stdio, sin abrir puertos de red. Usa el SDK oficial `mcp` para Python (MIT, verificado el 2026-12-03 en GitHub y PyPI, versión 2.3.0, Python ≥ 3.10).

#### Escenario: Sin el extra instalado
- **Dado** una instalación sin el extra `[mcp]`
- **Cuando** se ejecuta `conversor3d foto.jpg` y luego `conversor3d-mcp`
- **Entonces** la CLI convierte con normalidad, y `conversor3d-mcp` termina con código 1 y un mensaje en stderr que indica instalar el extra `[mcp]`

### Requisito: Herramienta `convertir_imagen` (RF-11)

El servidor MUST exponer la herramienta `convertir_imagen` con estos parámetros, que tienen los mismos valores por defecto y rangos que la CLI:

| Parámetro | Por defecto | Valores válidos |
|-----------|-------------|-----------------|
| `ruta_imagen` | obligatorio | ruta a un JPG, PNG o WebP |
| `carpeta_salida` | carpeta `salida/` junto a la imagen | ruta |
| `triangulos` | 20000 | 1000–100000 |
| `textura` | 1024 | 512, 1024, 2048 |
| `dimension_max` | 1.0 | 0.01–100 (m) |

La herramienta MUST llamar a la misma función del pipeline que usan la CLI y la web. Al terminar con éxito, MUST devolver datos estructurados: rutas absolutas de los cuatro archivos, triángulos, dimensiones en metros, dispositivo, tiempo en segundos y la lista de avisos. Las rutas relativas se resuelven contra el directorio de trabajo del servidor. El valor por defecto de `carpeta_salida` difiere del de la CLI porque el directorio de trabajo de un servidor MCP lo decide el cliente y no es predecible.

#### Escenario: Conversión desde un cliente MCP
- **Dado** el servidor conectado a un cliente MCP y una `C:/fotos/taza.jpg` válida
- **Cuando** el cliente llama a `convertir_imagen` con `ruta_imagen="C:/fotos/taza.jpg"`
- **Entonces** `C:/fotos/salida/` contiene `taza.glb`, `taza.obj`, `taza.mtl` y `taza_textura.png`, y el resultado trae sus rutas absolutas, los triángulos, las dimensiones, el dispositivo y el tiempo

#### Escenario: Paridad con la CLI
- **Dado** un reconstructor de prueba determinista y la misma imagen y parámetros
- **Cuando** se convierte con `convertir_imagen` y con la CLI
- **Entonces** los archivos coinciden con los criterios de paridad de la spec `cli`

### Requisito: Avisos y salida estándar (RF-10, RF-11)

Con el transporte stdio, stdout transporta el protocolo. El servidor MUST NOT escribir en stdout nada fuera del protocolo; los registros MUST ir a stderr. Los avisos no fatales (CPU sin GPU, reducción a 4096 px, objetivo mayor que la malla, varios objetos) MUST devolverse en la lista de avisos del resultado, sin convertir la llamada en error.

#### Escenario: Sin GPU
- **Dado** la PC sin CUDA
- **Cuando** el cliente llama a `convertir_imagen` con una foto válida
- **Entonces** la llamada termina con éxito, el resultado incluye el aviso de CPU y stdout solo contiene mensajes del protocolo

### Requisito: Errores de herramienta (RF-11)

Ante un error, la herramienta MUST devolver un error de herramienta MCP con el mismo mensaje que da la CLI para ese caso (tabla de la spec `cli`), sin traza y sin dejar archivos parciales. El servidor MUST seguir atendiendo llamadas después de un error. Los parámetros fuera de rango MUST rechazarse antes de cargar el modelo.

#### Escenario: Rango inválido
- **Dado** el servidor recién iniciado
- **Cuando** el cliente llama a `convertir_imagen` con `triangulos=500`
- **Entonces** recibe un error que indica el rango 1000–100000, no se carga ningún modelo y la siguiente llamada válida funciona

#### Escenario: Imagen inexistente
- **Dado** una ruta que no existe
- **Cuando** el cliente llama a `convertir_imagen` con esa ruta
- **Entonces** recibe un error que nombra la ruta y no se crea ninguna carpeta ni archivo

### Requisito: Modelo cargado una vez y una conversión a la vez (RF-11, RNF-03)

El servidor MUST cargar el modelo en la primera conversión, no al iniciar, y MUST reutilizarlo en las siguientes. Las llamadas simultáneas MUST procesarse de a una, en orden de llegada, para no superar la memoria de RNF-03.

#### Escenario: Dos conversiones seguidas
- **Dado** el servidor ya hizo una conversión
- **Cuando** el cliente pide una segunda conversión
- **Entonces** el modelo no se vuelve a cargar

### Requisito: Alcance de lectura y escritura (RF-11)

La herramienta MUST leer solo la imagen indicada y MUST escribir solo los cuatro archivos de la exportación dentro de `carpeta_salida`, creando la carpeta si falta. Los homónimos se reemplazan según la spec `exportacion`; ningún otro archivo del usuario MUST borrarse ni modificarse.

#### Escenario: Carpeta con otros archivos
- **Dado** una carpeta de salida que ya contiene `notas.txt`
- **Cuando** se convierte una foto hacia esa carpeta
- **Entonces** `notas.txt` queda intacto y solo aparecen o se reemplazan los cuatro archivos del modelo

### Requisito: Sin internet (RNF-01)

Después de instalar, el servidor MUST funcionar sin conexión, con los mismos pesos locales de `models/` y sin telemetría.

#### Escenario: Sin red
- **Dado** la PC sin conexión y los pesos en `models/`
- **Cuando** el cliente llama a `convertir_imagen` con una foto válida
- **Entonces** la conversión termina con éxito y no hay intentos de conexión a la red

### Requisito: Herramienta `info_entorno` (RF-11)

El servidor SHOULD exponer `info_entorno`, que devuelve el dispositivo que se usaría (CUDA o CPU), si los pesos de TripoSR y de `rembg` están en `models/` (con la ruta esperada si faltan) y las versiones de `conversor3d`, `torch` y `mcp`. MUST responder sin cargar el modelo.

#### Escenario: Pesos faltantes
- **Dado** `models/triposr/` vacío
- **Cuando** el cliente llama a `info_entorno`
- **Entonces** la respuesta indica que faltan los pesos y la ruta esperada, sin error
