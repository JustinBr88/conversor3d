# conversor3d

Convierte el objeto principal de **una foto** en un **modelo 3D utilizable** (GLB y OBJ, con textura) para Blender, motores de juego, web y AR. Usa [TripoSR](https://github.com/VAST-AI-Research/TripoSR) y un post-proceso propio, tiene línea de comandos e interfaz web, y convierte en tu equipo.

Proyecto semestral de Tópicos Especiales II (UTP FISC 1GS-242).

## Qué hace y qué no

```
foto → quitar el fondo (rembg, U²-Net) → reconstruir (TripoSR) → malla (marching cubes)
     → limpiar, simplificar y escalar → UV (xatlas) y textura → GLB, OBJ, MTL y PNG
```

- **Sí:** un modelo texturizado, con tamaño en metros y la cantidad de triángulos que pidas (± 10 %; si la malla tiene menos, avisa).
- **No es para impresión 3D:** la malla no está garantizada como estanca.
- **No** reconstruye escenas: es un objeto por foto.
- **No** es un escaneo: lo que la foto no muestra, lo infiere el modelo (ver [Límites](#límites)).

## Requisitos

- [git](https://git-scm.com/) y [uv](https://docs.astral.sh/uv/). El proyecto usa Python 3.12 (lo fija `.python-version`; uv lo instala si falta).
- Unos 1,85 GB para los modelos, además del entorno de Python.
- La conversión llegó a usar 4,09 GiB de RAM: conviene tener 6 GB libres.
- La GPU CUDA es opcional: sin ella se usa la CPU y se avisa.
- Probado en Windows 11. El CI corre las pruebas en Ubuntu, sin los modelos.

## Instalación

```bash
git clone https://github.com/JustinBr88/conversor3d.git
cd conversor3d
uv sync --locked
uv run python scripts/obtener_modelos.py
uv run python -c "import rembg"
```

- `uv sync --locked` crea `.venv` con las versiones exactas de `uv.lock`.
- `scripts/obtener_modelos.py` descarga unos 1,85 GB (TripoSR y u2net) a `models/` y verifica tamaño y SHA-256. Si ya están, no descarga nada. Para guardarlos en otra carpeta, define la variable `CONVERSOR3D_MODELOS`.
- El último comando es un **calentamiento** y no imprime nada. La primera vez que se importa rembg, numba compila `pymatting` (tarda alrededor de un minuto). Sin este paso, la primera conversión de una instalación nueva llegó a 325,7 s, más que la meta de 5 minutos. Se paga una sola vez por instalación.

## Línea de comandos

```bash
uv run conversor3d foto.jpg
```

> **Si Windows bloquea el lanzador** (`os error 4551`, «Una directiva de Control de aplicaciones bloqueó este archivo»), ejecuta el mismo programa como módulo. Las opciones no cambian:
>
> ```bash
> uv run python -m conversor3d.cli foto.jpg
> ```

| Argumento | Por defecto | Valores válidos | Qué es |
|---|---|---|---|
| `imagen` | obligatorio | JPG, PNG o WebP | La foto |
| `--salida DIR` | `salida` | una carpeta | Dónde quedan los cuatro archivos; se crea al exportar |
| `--triangulos N` | `20000` | 1000–100000 | Triángulos objetivo |
| `--textura PX` | `1024` | 512, 1024 o 2048 | Lado de la textura, en píxeles |
| `--dimension-max M` | `1.0` | 0.01–100 (punto decimal) | Lado más largo del modelo, en metros |
| `--mc-resolucion N` | `256` | 64–512 | Avanzada, solo en la CLI: más celdas dan más detalle y usan más memoria |
| `--depurar` | no | — | Muestra la traza de un error interno |
| `-h`, `--help` | — | — | Ayuda |

Las opciones se escriben completas: no se aceptan abreviaturas.

```bash
uv run conversor3d foto.jpg --salida modelo --triangulos 10000 --textura 2048 --dimension-max 0.3
```

Sobre la foto:

- Si el lado largo pasa de 4096 px, se reduce y se avisa.
- Si ya trae fondo transparente, esa transparencia es el recorte y no se usa rembg.

**Qué imprime:**

- **stdout**, solo si termina bien: las rutas de los cuatro archivos, una por línea, y una línea de resumen.

  ```
  triangulos=<M> dimensiones_m=<x>,<y>,<z> dispositivo=<cuda o cpu> tiempo_s=<total>
  ```

- **stderr:** el progreso (`etapa: recorte`, `reconstruccion`, `simplificacion`, `horneado`, `exportacion`), los avisos (`aviso: …`) y los errores (`error: …`).

| Código de salida | Significado |
|---|---|
| 0 | Conversión correcta |
| 1 | Falló la conversión (foto, modelos, memoria, salida u otro error) |
| 2 | Argumentos inválidos o un valor fuera de rango |

## Interfaz web

```bash
uv run python app.py
```

Abre <http://127.0.0.1:7860>. Solo responde en tu equipo y no crea ningún enlace público. Se cierra con Ctrl+C.

1. Arrastra una foto a **Foto**.
2. Ajusta los **triángulos** (1000 a 100000), la **textura** (512, 1024 o 2048 px) y la **dimensión mayor** (0,01 a 100 m).
3. Pulsa **Convertir**: se ven el recorte, el avance por etapas, el modelo en 3D y el resumen, y se habilita la descarga de los cuatro archivos, que además quedan en `salida/`.

Convierte de a una foto. `--mc-resolucion` no está en la web. Si el puerto 7860 está ocupado, Gradio usa el siguiente libre y lo dice en la consola; para elegirlo, define `GRADIO_SERVER_PORT`.

> El servidor MCP (RF-11, opcional) **no está incluido**: se recortó del plan (decisión 0.9 a) y queda como mejora futura.

## Salidas

`<nombre>` es el nombre de la foto sin la extensión.

| Archivo | Contenido |
|---|---|
| `<nombre>.glb` | El modelo con la textura incluida, en un solo archivo |
| `<nombre>.obj` | La malla |
| `<nombre>.mtl` | El material del OBJ |
| `<nombre>_textura.png` | La textura |

El modelo está en metros, con Y hacia arriba, el frente de la foto hacia +Z y la base de su caja en y = 0. Los archivos que ya existan con el mismo nombre se reemplazan.

## Tiempos

Medidos el 9-dic-2026 en un Intel Core i7-1165G7 (15,4 GiB de RAM, sin GPU NVIDIA, Windows 11), con la foto de una taza de 643×1024 px y los valores por defecto. Mediana de 3 conversiones:

| | En frío (proceso nuevo, como la CLI) | En caliente (modelos ya cargados, como la web) |
|---|---|---|
| Conversión | 66,2 s | 56,0 s |
| Pico de RAM | 4,09 GiB | 3,20 GiB |

Cumple la meta de menos de 5 minutos en CPU. En GPU **todavía no hay mediciones**. Detalle y condiciones: [`docs/mediciones.md`](docs/mediciones.md#91--mediciones-en-cpu).

## Límites

- **La parte de atrás la infiere el modelo**, porque la foto no la muestra.
- **Los huecos y las estructuras finas pueden salir rellenos.** En la taza de prueba, la boca salió tapada. TripoSR describe la forma con triplanos de 64×64, que limitan el detalle.
- **Toma la foto a la altura del objeto.** Si es desde arriba, el modelo sale inclinado (la taza, de 20° a 25°). Que una foto a la altura del objeto lo deje derecho está sin verificar.
- **Objetos transparentes** (vidrio, plástico claro): no esperes un buen resultado. No se midió.
- **Un objeto por foto**, entero y que se distinga del fondo. Si hay varios, se tratan como uno solo y se avisa.
- **Impresión 3D:** el modelo exportado de la taza quedó con 6 aristas abiertas y 3 que no son variedad.
- **Cortes durante la escritura.** Ante un error, la carpeta de salida conserva los cuatro archivos anteriores o queda con los cuatro nuevos. Un corte de energía o un `kill` justo mientras se publican puede dejar una mezcla y una carpeta `.conversor3d-*`: bórrala y convierte de nuevo.

## Uso sin internet

La red hace falta para instalar (`git clone`, `uv sync` y `scripts/obtener_modelos.py`). Para convertir se usan los modelos locales: la CLI y la web activan el modo sin conexión de Hugging Face y apagan la analítica de Gradio.

Hay una prueba que bloquea la red dentro del proceso ([`test_cli_sin_red.py`](tests/integracion/test_cli_sin_red.py)). La comprobación con la red del equipo deshabilitada, de la CLI y de la web, está **pendiente**.

## Colab

[`docs/colab.ipynb`](docs/colab.ipynb) es una prueba de humo en GPU: instala el proyecto y hace una reconstrucción de TripoSR en `cuda`. No convierte de punta a punta ni mide rendimiento.

1. Abre el cuaderno en Google Colab.
2. Elige una GPU **T4** y la versión de entorno de ejecución **2026.07** (la que viene por defecto trae Python 3.13 y el proyecto pide 3.12).
3. **Ejecutar todo.** Descarga unos 1,9 GB de modelos.

**Sin verificar:** el cuaderno todavía no se ejecutó en una GPU.

## Pruebas

```bash
uv run pytest
```

No carga los pesos ni usa GPU. Es lo que corre el CI.

```bash
uv run pytest -m integracion
```

Usa los modelos reales. Necesita `models/` y las fotos de referencia en `tests/datos/`, que no están en el repositorio: sin ellas, las pruebas se saltan, y un `skipped` no es un resultado correcto.

## Cómo se hizo

Desarrollo guiado por especificaciones (SDD), con una persona que dirige y agentes de Claude Code que ejecutan.

- **Especificaciones:** [`openspec/changes/conversor-2d-3d/`](openspec/changes/conversor-2d-3d/) (exploración, propuesta, specs, diseño y tareas).
- **Roles:** Justin Barrios es el Director: decide el alcance y aprueba. Los agentes trabajan como Orquestador, Explorador, Analista, Arquitecto, Planificador, Desarrollador, Revisor, QA, Ingeniería inversa o Documentador. Ver [`CLAUDE.md`](CLAUDE.md).
- **Ramas y PR:** una rama por issue (`tipo/<nro>-<slug>`) y `main` solo cambia por PR, con el CI en verde. El merge lo hace el Director; durante la recta final, también el Orquestador, con la revisión del Revisor (decisión 0.9 g).
- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/). Los de un agente terminan con `Agente: <rol>` y `Co-Authored-By`; los humanos no llevan esas líneas. Para listarlos (vacío = humano, desde que la convención rige, el 3-dic):

  ```bash
  git log --no-merges --format="%h %s [%(trailers:key=Agente,valueonly,separator=)]"
  ```

- **Registro de IA:** [`docs/ai-log.md`](docs/ai-log.md).
- **Entregables:** [índice](docs/entregables/00-indice.md), [arquitectura final](docs/entregables/03-arquitectura-final.md) y [CHANGELOG](CHANGELOG.md).

## Licencia

El repositorio todavía **no declara una licencia propia**.

De terceros:

| Componente | Licencia |
|---|---|
| Código de TripoSR incluido en [`vendor/triposr/`](vendor/triposr/) | [MIT](vendor/triposr/LICENSE) |
| Pesos de TripoSR | MIT |
| Pesos de u2net (rembg) | Apache-2.0, la del repositorio U-2-Net; que cubra los pesos no está confirmado |
| Configuración de DINO | Apache-2.0 |

Las dependencias, y los dos puntos de licencias que siguen abiertos, están en [`docs/licencias.md`](docs/licencias.md).
