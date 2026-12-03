# Especificación: interfaz-web

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RF-08, RF-10 (y RF-02: muestra del recorte) · Palabras clave RFC 2119 en mayúsculas.

## Propósito

Interfaz Gradio local (`app.py`) para convertir una foto, revisar el recorte, ver el modelo en 3D y descargarlo. Usa la misma función de conversión que la CLI.

## Requisitos

### Requisito: Controles (RF-08)

La interfaz MUST ofrecer carga de imagen, triángulos objetivo (por defecto 20 000), resolución de textura (512, 1024 o 2048; por defecto 1024), dimensión mayor en metros (por defecto 1,0) y una acción "Convertir", con los rangos de `postproceso-utilizable`. MUST NOT exponer la resolución de marching cubes ni `foreground_ratio`.

#### Escenario: Valores por defecto
- **Dado** la interfaz recién abierta
- **Cuando** se inspeccionan los controles
- **Entonces** valen 20 000 triángulos, 1024 px y 1,0 m

### Requisito: Recorte antes de reconstruir (RF-02, RF-08)

Durante una conversión, la interfaz MUST mostrar la imagen preparada (objeto recortado sobre gris) antes de que empiece la reconstrucción, y SHOULD indicar la etapa en curso. No se exige confirmación del usuario para continuar.

#### Escenario: Vista del recorte
- **Dado** una foto válida
- **Cuando** se pulsa "Convertir"
- **Entonces** el recorte aparece antes que el modelo 3D

### Requisito: Visor y descargas (RF-08)

Al terminar, el `.glb` MUST mostrarse en un visor `Model3D` que permita rotar y hacer zoom, y MUST ofrecerse la descarga de los cuatro archivos de `exportacion`. La interfaz SHOULD mostrar un resumen: triángulos, dimensiones en metros, dispositivo y tiempo.

#### Escenario: Resultado
- **Dado** una conversión exitosa de `taza.jpg`
- **Cuando** termina
- **Entonces** el modelo se ve en el visor, se puede rotar y acercar, y se descargan `taza.glb`, `taza.obj`, `taza.mtl` y `taza_textura.png`

### Requisito: Dispositivo (RF-10)

La interfaz MUST indicar el dispositivo en uso. Sin CUDA, MUST mostrar el aviso de CPU (`reconstruccion-3d`) y permitir convertir igual.

#### Escenario: PC sin GPU
- **Dado** la PC con Intel Iris Xe
- **Cuando** se abre la interfaz y se convierte una foto
- **Entonces** se ve el aviso de CPU y la conversión termina

### Requisito: Errores y avisos legibles (RF-08, RF-10)

Los errores (formato no admitido, sin objeto, parámetro fuera de rango, pesos faltantes, memoria insuficiente, reconstrucción vacía) y los avisos (reducción a 4096 px, CPU, objetivo mayor que la malla, varios objetos) MUST mostrarse como mensajes legibles, sin traza, y la interfaz MUST seguir operativa. Si faltan pesos, la app MUST arrancar igual y mostrar el error con la ruta esperada. Las conversiones SHOULD procesarse de a una (cola).

#### Escenario: Sin objeto
- **Dado** que se sube un PNG totalmente transparente
- **Cuando** se pulsa "Convertir"
- **Entonces** se muestra "no se encontró un objeto en la foto" y se puede subir otra imagen

#### Escenario: Imagen muy grande
- **Dado** una foto de 6000×4000
- **Cuando** se convierte
- **Entonces** se muestra el aviso "6000×4000 → 4096×2731" y la conversión termina

#### Escenario: Pesos faltantes al arrancar
- **Dado** `models/` sin los pesos de TripoSR
- **Cuando** se inicia `app.py`
- **Entonces** la interfaz carga y muestra el error con la ruta esperada, sin traza
