# Conversor de foto a modelo 3D utilizable

## Problema

Quien necesita el modelo 3D de un objeto real (para un videojuego, una escena en Blender o una página web con realidad aumentada) hoy tiene tres caminos, y los tres son caros:

- **Modelarlo a mano**: lleva horas y exige saber usar Blender u otra herramienta de modelado.
- **Fotogrametría**: exige muchas fotos del objeto desde todos los ángulos y una computadora potente.
- **Generadores con IA**: los modelos abiertos que reconstruyen un objeto desde una sola foto entregan una malla cruda, densa, sin escala real ni orientación estándar. Varios piden una GPU de 16 GB o tienen licencias que restringen su uso.

En resumen, el usuario no puede pasar de "tengo una foto" a "tengo un modelo que puedo usar" rápido, en su propia computadora y sin saber modelar.

## Usuario

Personas que necesitan modelos 3D de objetos reales pero no saben modelar ni tienen una GPU potente: desarrolladores de videojuegos independientes, diseñadores, desarrolladores web y de realidad aumentada, y estudiantes.

## Resultado que queremos conseguir (outcome)

> A partir de **una sola foto** de un objeto, el usuario obtiene en **minutos**, en **su propia computadora** y **sin saber modelar**, un **modelo 3D completo y listo para usar** en Blender, un motor de juego o la web.

"Listo para usar" significa que el usuario no tiene que retocarlo:

- **Completo**: el objeto entero en 360°, incluida la parte que no se ve en la foto.
- **Liviano**: unos 20.000 triángulos (configurable de 1.000 a 100.000).
- **Con textura**: coordenadas UV y una textura de 1024 px.
- **A escala y orientado**: en metros, con el eje Y hacia arriba y la base apoyada en el suelo.
- **En formatos estándar**: `.glb` (con la textura incluida) y `.obj`.
- **Sin errores**: el `.glb` pasa el glTF Validator y se importa en Blender.

## Cómo vamos a medir que lo logramos

| Indicador | Meta |
|---|---|
| Pasos para el usuario | Subir una foto y descargar el modelo, desde la web o la línea de comandos |
| Tiempo por foto | Menos de 5 min en una PC sin GPU dedicada y menos de 30 s con GPU (Google Colab); metas a validar |
| Calidad técnica | El glTF Validator no reporta errores y el modelo se importa en Blender de pie y a escala |
| Triángulos | El objetivo elegido, ± 10 % |
| Uso sin internet | Funciona sin conexión después de instalar |
| Licencias | Software y modelos con licencias permisivas (MIT, Apache-2.0, BSD-3-Clause o MIT-CMU) |

## Fuera de alcance

Impresión 3D, varios objetos en una misma foto, reconstrucción desde video o desde varias fotos, y animación.
