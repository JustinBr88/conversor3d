# Especificación: reconstruccion-3d

> Cambio `conversor-2d-3d` (v2) · spec completa (sin spec principal previa).
> Trazabilidad: RF-03, RF-10, RNF-02, RNF-03 · Fuente: `exploration.md` D1, D4, §2, §3.3.

## Propósito

Reconstruir con TripoSR (D1) la malla completa del objeto, elegir dispositivo y fallar de forma controlada.

## Requisitos

### Requisito: Malla 360° del objeto (RF-03)

A partir de la imagen preparada (`entrada-imagen`), el sistema MUST obtener con TripoSR una malla triangular del objeto completo, incluida la parte no visible, con marching cubes a resolución 256 por defecto (entero 64–512, configurable solo en la CLI). El resultado MUST permitir consultar el color del objeto en cualquier punto 3D, para hornear después de simplificar (`postproceso-utilizable`). El motor MUST poder sustituirse por un doble de prueba (RNF-05). Si la malla no tiene caras, MUST fallar con "la reconstrucción no produjo geometría".

#### Escenario: Objeto de referencia (integración, con pesos)
- **Dado** la foto de referencia de una taza y los pesos en `models/`
- **Cuando** se reconstruye con valores por defecto
- **Entonces** la malla tiene caras y su extensión sobre el eje de la cámara es ≥ 25 % de su dimensión mayor (no es un relieve)

#### Escenario: Malla vacía
- **Dado** un doble de prueba que devuelve una malla sin caras
- **Cuando** se convierte
- **Entonces** falla con "la reconstrucción no produjo geometría" y no se crean archivos

### Requisito: Elección de dispositivo (RF-10)

El sistema MUST usar GPU CUDA si está disponible; si no, CPU con el aviso "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos". El dispositivo usado MUST informarse en el resultado. La elección es automática (no se puede forzar).

#### Escenario: Con CUDA
- **Dado** que CUDA está disponible (Colab con GPU)
- **Cuando** se convierte una foto
- **Entonces** se usa `cuda` y no se emite el aviso

#### Escenario: Sin GPU
- **Dado** que CUDA no está disponible (PC con Intel Iris Xe)
- **Cuando** se convierte una foto
- **Entonces** se usa `cpu`, se emite el aviso y la conversión termina

### Requisito: Pesos locales (RF-03)

Los pesos de TripoSR (`model.ckpt`, `config.yaml`) MUST cargarse solo desde `models/`, sin descargas (RNF-01). Si falta un archivo de modelo (TripoSR o `rembg`), MUST fallar antes de procesar la imagen nombrando la ruta esperada y cómo obtenerla. El modelo SHOULD cargarse una vez por proceso.

#### Escenario: Pesos faltantes
- **Dado** `models/` sin `model.ckpt`
- **Cuando** se intenta convertir
- **Entonces** falla nombrando la ruta esperada, sin acceder a la red ni crear archivos

### Requisito: Memoria insuficiente (RNF-03)

Si se agota la memoria de GPU o RAM (error capturable), el sistema MUST fallar con "memoria insuficiente" y sugerencias (bajar `--mc-resolucion` o la textura, cerrar otros procesos), liberar memoria, no dejar archivos y seguir operativo. MUST NOT reintentar en otro dispositivo.

#### Escenario: Sin memoria en GPU
- **Dado** un doble de prueba que lanza un error de memoria de CUDA
- **Cuando** se convierte desde la web
- **Entonces** se muestra el mensaje con sugerencias, no se crean archivos y la conversión siguiente funciona

### Requisito: Rendimiento y memoria medidos (RNF-02, RNF-03)

Con valores por defecto y una foto de 1024 px de lado largo, el tiempo hasta los archivos exportados SHOULD ser < 5 min en CPU (i7-1165G7) y < 30 s en GPU (Colab), con pico de VRAM ≤ 6 GB (metas a validar). Las mediciones MUST registrarse en `docs/` con hardware, fecha, tiempo en frío y en caliente, por etapa, y picos de VRAM y RAM. Si una meta falla, MUST documentarse y MAY bajarse la resolución de marching cubes o de textura por defecto.

#### Escenario: Mediciones registradas
- **Dado** la foto de referencia y el modelo cargado
- **Cuando** se mide la mediana de 3 conversiones en el i7-1165G7 y en Colab
- **Entonces** `docs/` registra tiempos, picos de memoria, hardware, fecha y si se cumplen las metas
