# Especificación: calidad

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RNF-01, RNF-04, RNF-05, RNF-06, RNF-07 (RNF-02 y RNF-03 viven en `reconstruccion-3d`) · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Requisitos transversales: operación sin internet, entorno reproducible, pruebas sin modelo, licencias y compatibilidad del `.glb`.

## Requisitos

### Requisito: Operación sin internet (RNF-01)

Tras instalar, la CLI y la web MUST funcionar de punta a punta sin conexión, cargando los pesos de TripoSR y el modelo de `rembg` solo desde `models/` (solo lectura), y MUST NOT intentar descargas ni enviar telemetría. La web MUST servirse en `localhost` y MUST NOT crear un enlace público. Que el visor `Model3D` no use recursos remotos está **sin verificar**.

#### Escenario: CLI sin red
- **Dado** el entorno instalado, `models/` completo y la red deshabilitada
- **Cuando** se ejecuta `conversor3d foto.jpg --salida out/`
- **Entonces** termina con código 0 y genera los cuatro archivos, sin errores de red

#### Escenario: Web sin red
- **Dado** el equipo sin conexión
- **Cuando** se inicia `app.py` y se convierte una foto
- **Entonces** la interfaz carga en `localhost`, la conversión termina y no aparece ningún enlace `*.gradio.live`

### Requisito: Entorno reproducible (RNF-04)

El entorno MUST instalarse con uv desde `pyproject.toml` + `uv.lock` en Python 3.12, con TripoSR fijado a un commit. El notebook de Colab (en `docs/`) MUST instalar el mismo proyecto, con PyTorch CUDA.

#### Escenario: Instalación limpia
- **Dado** una copia limpia del proyecto con `uv.lock`
- **Cuando** se ejecuta `uv sync`
- **Entonces** termina sin errores y `uv run conversor3d --help` funciona

### Requisito: Pruebas sin modelo (RNF-05)

`uv run pytest` MUST cubrir validación de entrada, máscara y encuadre, limpieza, decimación, UV y horneado con campo de color sintético, normalización, exportación y escritura atómica, elección de dispositivo, errores de la CLI y paridad CLI/web, con imágenes y mallas sintéticas y dobles de prueba. MUST NOT cargar los pesos de TripoSR ni el modelo de `rembg`. Las pruebas de integración con pesos MUST marcarse y excluirse de la corrida por defecto.

#### Escenario: Suite sin pesos
- **Dado** un entorno sin pesos en `models/`, donde cargarlos falla si se invoca
- **Cuando** se ejecuta `uv run pytest`
- **Entonces** todas las pruebas pasan y ninguna carga pesos

### Requisito: Licencias permisivas (RNF-06)

Todo componente (código, dependencias directas y pesos) MUST tener licencia Apache-2.0, MIT, BSD-3-Clause o MIT-CMU (D6) y MUST listarse con su licencia en `docs/`. TripoSR (código y pesos) es MIT. Las licencias de `rembg` y su modelo, `xatlas`, `moderngl` y la librería de decimación estaban **sin verificar** al escribir la spec; si alguna queda fuera del criterio, MUST reemplazarse o consultarse al usuario antes de implementarla. El criterio se aplica a la licencia principal de cada componente, no al código de terceros que trae empaquetado (decisión del Director, 2026-12-12; ver `docs/licencias.md` §5).

#### Escenario: Inventario de licencias
- **Dado** el inventario de dependencias directas y modelos
- **Cuando** se revisa
- **Entonces** cada componente figura con su licencia y todas están en la lista permitida

### Requisito: Compatibilidad del glb (RNF-07)

Para cada foto de un conjunto de referencia (al menos 3), el `.glb` MUST pasar el glTF Validator de Khronos con 0 errores e importarse en Blender sin advertencias de geometría, con la textura visible, el objeto de pie y la dimensión mayor elegida. Los resultados MUST registrarse en `docs/` con fecha y versiones de las herramientas. La validación SHOULD automatizarse en pytest cuando el validador esté instalado.

#### Escenario: glTF Validator
- **Dado** los `.glb` del conjunto de referencia
- **Cuando** se validan con el glTF Validator
- **Entonces** el informe tiene 0 errores

#### Escenario: Importación en Blender
- **Dado** uno de esos `.glb` generado con dimensión mayor 1,0 m
- **Cuando** se importa en Blender
- **Entonces** aparece de pie sobre el suelo, texturizado y con dimensión mayor 1,0 m
