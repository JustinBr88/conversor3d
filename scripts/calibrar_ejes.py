"""Calibración de ejes de TripoSR (tarea 3.6, design §6.3; spec postproceso-utilizable, RF-06).

Busca la rotación que lleva el marco nativo de TripoSR al de glTF (Y arriba y el frente,
el lado visible en la foto, hacia +Z) entre las 24 rotaciones propias alineadas a los
ejes. Reconstruye cada foto de referencia **una sola vez** (en el i7, TripoSR tarda unos
2 min por foto), guarda la malla en una caché y puntúa las 24 rotaciones sobre esa malla
con dos criterios:

- **(a) eje largo**, con la botella de pie: ``|cos|`` del ángulo entre +Y y el eje
  principal de la malla ya rotada (el primer eje de PCA de sus vértices). Vale 1 si el
  eje largo queda sobre Y. No distingue arriba de abajo.
- **(b) silueta**, con la taza: IoU entre la silueta ortográfica de la malla vista desde
  +Z (la proyección XY, con +X a la derecha e +Y arriba, como la ve la cámara) y la
  máscara del objeto en la foto. Las dos se normalizan a su caja: se recortan a ella y su
  lado mayor se lleva a ``lado`` px, centradas y sin deformar. Con el asa de un lado,
  este criterio distingue el frente del dorso y detecta los espejos.

El puntaje total es el producto de los criterios disponibles. Si falta una foto, su
criterio queda pendiente y no cuenta.

Uso::

    CONVERSOR3D_MODELOS=<carpeta de modelos> uv run python scripts/calibrar_ejes.py

Imprime la tabla de las 24 rotaciones, de mejor a peor, y la mejor matriz lista para
copiar en ``conversor3d/reconstruccion.py`` (``ROTACION_TRIPOSR``). La caché de mallas
vive fuera del repo (``--cache``); su nombre lleva el SHA-256 de la foto y la resolución,
así que una foto nueva se reconstruye sola. Un cambio de código no se detecta: para eso
está ``--rehacer``.

Código de salida: 0 si puntuó, 1 si no hay ninguna foto y 2 si faltan los modelos.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import os
import sys
import tempfile
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from PIL import Image

from conversor3d.modelos import activar_offline, dir_modelos, estado_modelos
from conversor3d.postproceso import limpiar
from conversor3d.textura import rasterizar_uv
from conversor3d.tipos import Malla

RAIZ_REPO: Final = Path(__file__).resolve().parents[1]
FOTO_TAZA: Final = RAIZ_REPO / "tests" / "datos" / "taza.jpg"
FOTO_BOTELLA: Final = RAIZ_REPO / "tests" / "datos" / "botella.jpg"
CACHE_POR_DEFECTO: Final = Path(tempfile.gettempdir()) / "conversor3d-calibracion"

LADO_SILUETA: Final = 256
"""px del cuadrado donde se comparan las siluetas: la taza ocupa ≈ 800 px en la foto y la
malla tiene ≈ 150 vértices de lado a lado, así que 256 no pierde forma."""

RESOLUCION_RECONSTRUCCION: Final = 256
"""Celdas por eje de ``extraer_malla``: la ``mc_resolucion`` por defecto (RF-03)."""

MARGEN_EMPATE: Final = 0.01
"""Dos totales que difieren en menos que esto se informan como empate: el script no elige
entre ellos y lo dice."""

Mascara = npt.NDArray[np.bool_]
Rotacion = npt.NDArray[np.float64]

# --- Las 24 rotaciones ------------------------------------------------------------


def rotaciones_propias() -> tuple[Rotacion, ...]:
    """Las 24 rotaciones propias alineadas a los ejes: matrices de permutación con signo
    y det = +1 (el grupo de rotaciones del cubo).

    El orden es fijo (permutaciones de ``itertools`` y después signos), así que el número
    de cada rotación en la tabla no cambia entre corridas. Son de solo lectura.
    """
    rotaciones = []
    for permutacion in itertools.permutations(range(3)):
        for signos in itertools.product((1.0, -1.0), repeat=3):
            r = np.zeros((3, 3))
            for fila, (columna, signo) in enumerate(zip(permutacion, signos, strict=True)):
                r[fila, columna] = signo
            if np.linalg.det(r) > 0:
                r.flags.writeable = False
                rotaciones.append(r)
    return tuple(rotaciones)


def nombre_rotacion(r: npt.ArrayLike) -> str:
    """``(x', y', z')`` en función de ``(x, y, z)`` nativos; p. ej. ``(y, z, x)``.

    Es la notación de design §6.3: ``p' = R · p``. El signo menos es ASCII para que la
    salida se pueda redirigir en la consola de Windows (cp1252).
    """
    r = np.asarray(r)
    partes = []
    for fila in r:
        columna = int(np.flatnonzero(fila)[0])
        partes.append(("-" if fila[columna] < 0 else "") + "xyz"[columna])
    return "(" + ", ".join(partes) + ")"


# --- Criterio (a): eje largo --------------------------------------------------------


def eje_principal(vertices: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Vector unitario ``(3,)`` del eje de mayor varianza de los vértices (PCA)."""
    v = np.asarray(vertices, dtype=np.float64)
    if len(v) < 2:
        raise ValueError("el eje principal necesita al menos 2 vértices")
    _, _, vt = np.linalg.svd(v - v.mean(axis=0), full_matrices=False)
    return vt[0]


def puntaje_eje_largo(eje: npt.ArrayLike, r: npt.ArrayLike) -> float:
    """``|cos|`` del ángulo entre ``R · eje`` y +Y: 1 si el eje queda sobre Y."""
    return float(abs((np.asarray(r) @ np.asarray(eje, dtype=np.float64))[1]))


# --- Criterio (b): silueta ----------------------------------------------------------


def silueta_malla(m: Malla, r: npt.ArrayLike, lado: int = LADO_SILUETA) -> Mascara:
    """Silueta ortográfica de ``m`` rotada con ``r`` y vista desde +Z, en ``(lado, lado)``.

    Es la proyección XY con +X a la derecha e +Y arriba (fila 0 = la y mayor): como la
    ve una cámara sobre +Z que mira hacia −Z. La caja de la proyección se centra en el
    cuadrado y su lado mayor ocupa ``lado`` px. Un píxel es silueta si su centro cae en
    algún triángulo proyectado (``textura.rasterizar_uv``, con caras de las dos
    orientaciones): la unión de todas las caras es la sombra del objeto.
    """
    vertices = np.asarray(m.vertices, dtype=np.float64)
    caras = np.asarray(m.caras, dtype=np.int64)
    if len(caras) == 0:
        raise ValueError("la malla no tiene caras")
    xy = (vertices @ np.asarray(r, dtype=np.float64).T)[:, :2]
    usados = xy[caras.ravel()]
    minimo, maximo = usados.min(axis=0), usados.max(axis=0)
    medida = float((maximo - minimo).max())
    if not medida > 0:
        raise ValueError("la proyección de la malla no tiene extensión")
    centro = (minimo + maximo) / 2
    u = (xy[:, 0] - centro[0]) / medida + 0.5
    v = 0.5 - (xy[:, 1] - centro[1]) / medida  # rasterizar_uv: v crece hacia abajo
    cara, _ = rasterizar_uv(np.column_stack([u, v]), caras, lado)
    return cara >= 0


def silueta_mascara(mascara: npt.ArrayLike, lado: int = LADO_SILUETA) -> Mascara:
    """La máscara de la foto normalizada a su caja, como ``silueta_malla``.

    Recorta la caja de la máscara, la centra en un cuadrado de su lado mayor y lo reduce
    a ``(lado, lado)`` promediando áreas (``BOX``): un píxel es silueta si al menos la
    mitad de su área lo era.
    """
    mascara = np.asarray(mascara, dtype=bool)
    filas = np.flatnonzero(mascara.any(axis=1))
    columnas = np.flatnonzero(mascara.any(axis=0))
    if filas.size == 0:
        raise ValueError("la máscara está vacía")
    recorte = mascara[filas[0] : filas[-1] + 1, columnas[0] : columnas[-1] + 1]
    alto, ancho = recorte.shape
    medida = max(alto, ancho)
    lienzo = np.zeros((medida, medida), np.uint8)
    y0, x0 = (medida - alto) // 2, (medida - ancho) // 2
    lienzo[y0 : y0 + alto, x0 : x0 + ancho] = recorte * np.uint8(255)
    reducida = Image.fromarray(lienzo).resize((lado, lado), Image.Resampling.BOX)
    return np.asarray(reducida) >= 128


def iou(a: npt.ArrayLike, b: npt.ArrayLike) -> float:
    """Intersección sobre unión de dos máscaras de la misma forma (0 si las dos están vacías)."""
    a, b = np.asarray(a, dtype=bool), np.asarray(b, dtype=bool)
    if a.shape != b.shape:
        raise ValueError(f"las máscaras tienen formas distintas: {a.shape} y {b.shape}")
    union = int(np.count_nonzero(a | b))
    return int(np.count_nonzero(a & b)) / union if union else 0.0


# --- Puntajes -----------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Puntaje:
    """Los puntajes de una rotación; ``None`` es un criterio sin foto (pendiente)."""

    numero: int  # 1..24, en el orden de rotaciones_propias()
    rotacion: Rotacion
    eje_largo: float | None
    iou: float | None

    @property
    def nombre(self) -> str:
        return nombre_rotacion(self.rotacion)

    @property
    def total(self) -> float:
        """Producto de los criterios disponibles."""
        criterios = [c for c in (self.eje_largo, self.iou) if c is not None]
        if not criterios:
            raise ValueError("la rotación no tiene ningún criterio puntuado")
        return float(np.prod(criterios))


def puntuar(
    taza: tuple[Malla, Mascara] | None = None,
    botella: Malla | None = None,
    lado: int = LADO_SILUETA,
) -> list[Puntaje]:
    """Puntúa las 24 rotaciones, en el orden de ``rotaciones_propias()``.

    ``taza`` es la malla de la taza (en el marco nativo, ya limpia) y la máscara de su
    foto; ``botella``, la malla de la botella. Hace falta al menos una.
    """
    if taza is None and botella is None:
        raise ValueError("hace falta la taza, la botella o las dos")
    eje = eje_principal(botella.vertices) if botella is not None else None
    objetivo = silueta_mascara(taza[1], lado) if taza is not None else None
    puntajes = []
    for numero, r in enumerate(rotaciones_propias(), start=1):
        puntajes.append(
            Puntaje(
                numero,
                r,
                puntaje_eje_largo(eje, r) if eje is not None else None,
                iou(silueta_malla(taza[0], r, lado), objetivo) if taza is not None else None,
            )
        )
    return puntajes


def ordenar(puntajes: Sequence[Puntaje]) -> list[Puntaje]:
    """De mayor a menor total; los empates exactos conservan el orden de las rotaciones."""
    return sorted(puntajes, key=lambda p: -p.total)


def empatadas(puntajes: Sequence[Puntaje], margen: float = MARGEN_EMPATE) -> list[Puntaje]:
    """Las rotaciones a menos de ``margen`` del mejor total, de mejor a peor."""
    orden = ordenar(puntajes)
    return [p for p in orden if orden[0].total - p.total < margen]


# --- Reconstrucción con caché -------------------------------------------------------


def ruta_cache(cache: Path, foto: Path, resolucion: int) -> Path:
    """``<cache>/<nombre>-<12 hex del SHA-256 de la foto>-<resolución>.npz``."""
    with Path(foto).open("rb") as archivo:
        resumen = hashlib.file_digest(archivo, "sha256").hexdigest()[:12]
    return Path(cache) / f"{Path(foto).stem}-{resumen}-{resolucion}.npz"


def malla_en_cache(
    ruta: Path, producir: Callable[[], tuple[Malla, Mascara]], rehacer: bool = False
) -> tuple[Malla, Mascara, bool]:
    """La malla nativa y la máscara de ``ruta``; si no está (o ``rehacer``), las produce.

    La escritura es atómica (temporal y ``os.replace``): una corrida cortada no deja un
    ``.npz`` a medias. Un ``.npz`` que no se puede leer (dañado, o de otra versión sin
    alguna clave) se descarta y se vuelve a producir. Devuelve
    ``(malla, mascara, de_cache)``.
    """
    ruta = Path(ruta)
    if ruta.is_file() and not rehacer:
        try:
            with np.load(ruta) as datos:
                malla = Malla(
                    datos["vertices"].astype(np.float64), datos["caras"].astype(np.int64)
                )
                return malla, datos["mascara"].astype(bool), True
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
            print(f"cache ilegible ({ruta}: {error}); se vuelve a producir", file=sys.stderr)
    malla, mascara = producir()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(f".{ruta.stem}-{os.getpid()}.tmp.npz")
    try:
        np.savez_compressed(
            temporal, vertices=malla.vertices, caras=malla.caras, mascara=mascara
        )
        os.replace(temporal, ruta)
    finally:
        temporal.unlink(missing_ok=True)
    return malla, mascara, False


def reconstruir(foto: Path, modelos: Path, resolucion: int) -> tuple[Malla, Mascara]:
    """La malla de TripoSR (marco nativo, sin limpiar) y la máscara de la foto.

    Arma la imagen preparada como el pipeline (``cargar_imagen``, ``mascara_objeto`` con
    rembg y ``preparar_imagen``) y reconstruye con ``cargar_triposr``. Importa acá
    adentro lo que carga torch y rembg, así las pruebas del script no los cargan.
    """
    from conversor3d.entrada import cargar_imagen
    from conversor3d.reconstruccion import cargar_triposr, elegir_dispositivo
    from conversor3d.segmentacion import mascara_objeto, preparar_imagen, quitador_rembg

    imagen = cargar_imagen(foto)
    mascara, alfa_suave, _ = mascara_objeto(
        imagen, quitador_rembg(modelos / "rembg" / "u2net.onnx")
    )
    preparada = preparar_imagen(imagen.rgb, alfa_suave, mascara)
    dispositivo, _ = elegir_dispositivo()
    reconstructor = cargar_triposr(modelos, dispositivo)
    escena = reconstructor.codificar(preparada)
    try:
        malla = reconstructor.extraer_malla(escena, resolucion)
    finally:
        reconstructor.liberar(escena)
    return malla, mascara


# --- Salida -------------------------------------------------------------------------


def _celda(valor: float | None) -> str:
    return "pendiente" if valor is None else f"{valor:.4f}"


def tabla(puntajes: Sequence[Puntaje]) -> str:
    """Tabla de texto de las rotaciones, de mejor a peor."""
    lineas = [
        f"{'n.':>3}  {'rotacion (x, y, z)':<20} {'(a) eje largo':>13} {'(b) IoU':>9} {'total':>8}"
    ]
    for p in ordenar(puntajes):
        lineas.append(
            f"{p.numero:>3}  {p.nombre:<20} {_celda(p.eje_largo):>13} {_celda(p.iou):>9} "
            f"{p.total:>8.4f}"
        )
    return "\n".join(lineas)


def codigo_python(r: npt.ArrayLike) -> str:
    """La matriz como el literal de ``ROTACION_TRIPOSR`` en ``reconstruccion.py``."""
    filas = ",\n".join(
        "        [" + ", ".join(f"{float(x):.1f}" for x in fila) + "]" for fila in np.asarray(r)
    )
    return f"ROTACION_TRIPOSR = np.array(\n    [\n{filas},\n    ]\n)"


def _guardar_siluetas(
    carpeta: Path, puntajes: Sequence[Puntaje], taza: tuple[Malla, Mascara], lado: int
) -> None:
    """PNG de la máscara y de la silueta de cada rotación, al ``lado`` con que se puntuaron."""
    carpeta.mkdir(parents=True, exist_ok=True)
    mascara = silueta_mascara(taza[1], lado)
    Image.fromarray(mascara.astype(np.uint8) * 255).save(carpeta / "mascara.png")
    for p in puntajes:
        silueta = silueta_malla(taza[0], p.rotacion, lado)
        nombre = f"rotacion-{p.numero:02d}.png"
        Image.fromarray(silueta.astype(np.uint8) * 255).save(carpeta / nombre)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Calibra ROTACION_TRIPOSR con las fotos de referencia (tarea 3.6)."
    )
    parser.add_argument("--taza", type=Path, default=FOTO_TAZA, help="foto de la taza (b)")
    parser.add_argument("--botella", type=Path, default=FOTO_BOTELLA, help="foto de la botella (a)")
    parser.add_argument("--modelos", type=Path, default=None, help="carpeta de modelos")
    parser.add_argument("--cache", type=Path, default=CACHE_POR_DEFECTO, help="caché de mallas")
    parser.add_argument("--rehacer", action="store_true", help="reconstruye aunque haya caché")
    parser.add_argument("--resolucion", type=int, default=RESOLUCION_RECONSTRUCCION)
    parser.add_argument("--lado", type=int, default=LADO_SILUETA, help="px de las siluetas")
    parser.add_argument("--siluetas", type=Path, default=None, help="carpeta para los PNG")
    args = parser.parse_args(argv)

    activar_offline()
    fotos = {"taza": args.taza, "botella": args.botella}
    for nombre, foto in fotos.items():
        criterio = "(b) silueta" if nombre == "taza" else "(a) eje largo"
        if not foto.is_file():
            print(f"{nombre}: falta {foto}; el criterio {criterio} queda pendiente")
    presentes = {nombre: foto for nombre, foto in fotos.items() if foto.is_file()}
    if not presentes:
        print("no hay ninguna foto de referencia: nada que calibrar", file=sys.stderr)
        return 1

    modelos = args.modelos if args.modelos is not None else dir_modelos()
    estado = estado_modelos(modelos)
    if estado.faltantes:
        faltan = ", ".join(str(a.ruta) for a in estado.faltantes)
        print(f"faltan archivos de modelo: {faltan}", file=sys.stderr)
        return 2

    mallas: dict[str, tuple[Malla, Mascara]] = {}
    for nombre, foto in presentes.items():
        ruta = ruta_cache(args.cache, foto, args.resolucion)
        malla, mascara, de_cache = malla_en_cache(
            ruta,
            lambda foto=foto: reconstruir(foto, estado.dir_modelos, args.resolucion),
            args.rehacer,
        )
        limpia = limpiar(malla)
        origen = "de la cache" if de_cache else "reconstruida"
        print(
            f"{nombre}: {foto} -> malla {origen} ({ruta}); "
            f"{len(limpia.vertices)} vertices y {len(limpia.caras)} caras tras limpiar"
        )
        mallas[nombre] = (limpia, mascara)

    taza = mallas.get("taza")
    botella = mallas["botella"][0] if "botella" in mallas else None
    puntajes = puntuar(taza, botella, args.lado)
    print()
    print(tabla(puntajes))
    if args.siluetas is not None:
        if taza is None:
            print("\nsin la foto de la taza no hay siluetas que guardar")
        else:
            _guardar_siluetas(args.siluetas, puntajes, taza, args.lado)
            print(f"\nsiluetas en {args.siluetas}")

    mejores = empatadas(puntajes)
    print()
    if len(mejores) > 1:
        nombres = ", ".join(f"{p.numero} {p.nombre}" for p in mejores)
        print(f"EMPATE (a menos de {MARGEN_EMPATE}): {nombres}. El script no elige.")
    print(f"Mejor total: rotacion {mejores[0].numero} {mejores[0].nombre}")
    print(codigo_python(mejores[0].rotacion))
    return 0


if __name__ == "__main__":
    sys.exit(main())
