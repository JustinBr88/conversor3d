"""UV y textura horneada: de la malla normalizada a la textura PNG (tarea 4.3).

Spec postproceso-utilizable (RF-05), design §3.2, §4 y §6.2, y la decisión B7 de §9:

- ``desplegar_uv`` despliega la malla con xatlas en un proceso hijo;
- ``rasterizar_uv`` dice qué cara cubre cada texel, con NumPy puro y determinista;
- ``hornear`` evalúa el campo de color en los texeles cubiertos, dilata los bordes de
  las islas y rellena el resto con el color medio.

Convención de UV (design §4): la de glTF. La columna de la textura sigue a u y la fila
a v, con la fila 0 en v = 0. El centro del texel (fila, columna) está en
``((columna + 0,5)/R, (fila + 0,5)/R)``. Se hornea y se exporta con el mismo mapeo, así
que no importa la convención interna de xatlas.

Núcleo puro: NumPy y la biblioteca estándar. xatlas solo se importa en el proceso hijo
(``_proceso_xatlas.py``). No importa torch, gradio, mcp, rembg ni transformers (RNF-05).
"""

from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from numpy.lib import format as formato_npy

from conversor3d._proceso_xatlas import CODIGO_EXCEPCION
from conversor3d.errores import ErrorGeometriaVacia, ErrorInterno
from conversor3d.tipos import CampoColor, Malla

__all__ = ["desplegar_uv", "hornear", "padding_texeles", "rasterizar_uv"]

CANDIDATOS_POR_LOTE: Final = 4 * 2**20
"""Pares (cara, texel) que ``rasterizar_uv`` evalúa a la vez, como mucho (≈ 4 M)."""
PUNTOS_POR_LOTE_CAMPO: Final = 2**16
"""Puntos por llamada al campo de color en ``hornear``."""
TOLERANCIA_BARICENTRICA: Final = 1e-6
"""Un texel está dentro de una cara si sus tres baricéntricas son ≥ −1e-6 (§6.2)."""
AREA_UV_MINIMA: Final = 1e-9
"""Área doble mínima, en píxeles², de una cara en UV; las más chicas no cubren texeles."""
SEGUNDOS_MAX_XATLAS: Final = 600.0
"""Tiempo máximo del proceso hijo de xatlas. Con 81 920 caras tarda ≈ 15–30 s en el i7."""
RUIDO_REINTENTO: Final = 1e-4
"""σ del ruido del reintento de xatlas, relativo a la diagonal de la caja de la malla."""
SEMILLA_REINTENTO: Final = 0

_SCRIPT_XATLAS = Path(__file__).with_name("_proceso_xatlas.py")
"""Script del proceso hijo; las pruebas lo reemplazan para simular caídas."""
_SIN_CARA: Final = np.iinfo(np.int64).max

Vertices = npt.NDArray[np.float64]  # (N, 3)
Caras = npt.NDArray[np.int64]  # (M, 3)


def padding_texeles(resolucion: int) -> int:
    """Padding de xatlas y pasos de la dilatación: ``max(2, R/256)`` texeles (B7)."""
    return max(2, resolucion // 256)


# --- Despliegue de UV (xatlas en un proceso hijo) ---------------------------------


class _CaidaXatlas(Exception):
    """El proceso hijo de xatlas terminó con un código distinto de 0."""

    def __init__(self, codigo: int) -> None:
        super().__init__(codigo)
        self.codigo = codigo


def desplegar_uv(
    m: Malla, resolucion: int
) -> tuple[npt.NDArray[np.int64], Caras, npt.NDArray[np.float32]]:
    """Despliega la malla en UV con xatlas, aislado en un proceso hijo (§6.2, B7).

    Returns:
        ``(vmapping, caras, uv)``:

        - ``vmapping`` (N',) int64: de qué vértice de ``m`` sale cada vértice nuevo.
          Las costuras duplican vértices, así que N' ≥ N.
        - ``caras`` (M, 3) int64: indexan los vértices nuevos, en el mismo orden y con
          el mismo giro que ``m.caras`` (``vmapping[caras] == m.caras``).
        - ``uv`` (N', 2) float32 en [0, 1], sin solapamiento.

    xatlas recibe ``PackOptions.resolution = R`` y ``padding = padding_texeles(R)``.
    Con ``texels_per_unit = 0``, la versión instalada (0.0.11) no da un atlas de R×R
    sino uno de tamaño aproximado (verificado: de 1,0 a 1,3 veces R por lado), con
    las UV normalizadas por su ancho y por su alto. Aquí se reescalan con un solo
    factor, para que entren en el cuadrado sin deformarse: el lado mayor ocupa
    [0, 1] y el otro un poco menos. Pedir R×R exacto exige un segundo ``generate``
    con ``texels_per_unit`` fijo, y eso duplica el tiempo de xatlas.

    **Mitigación de la caída** (``docs/compatibilidad.md``, sección 1.6): xatlas
    puede terminar el proceso con una violación de acceso que ``try/except`` no
    atrapa, y la web corre en un solo proceso. Por eso corre en un proceso hijo. Si
    el hijo termina mal, se reintenta una vez con las posiciones perturbadas por un
    ruido gaussiano determinista (σ = ``RUIDO_REINTENTO`` · diagonal, semilla fija).
    Ese ruido solo lo ve xatlas: ``vmapping`` apunta a los vértices originales, así
    que la geometría no cambia y las UV siguen siendo válidas.

    Raises:
        ErrorGeometriaVacia: si la malla no tiene caras.
        ErrorInterno: si xatlas se cae también en el reintento, si no termina en
            ``SEGUNDOS_MAX_XATLAS`` o si su salida no cumple este contrato.
        ValueError: si ``resolucion < 1``.
    """
    if resolucion < 1:
        raise ValueError(f"la resolución de la textura debe ser ≥ 1: {resolucion}")
    posiciones = np.asarray(m.vertices, dtype=np.float64)
    caras = np.asarray(m.caras, dtype=np.int64).reshape(-1, 3)
    if len(caras) == 0:
        raise ErrorGeometriaVacia()
    padding = padding_texeles(resolucion)
    try:
        salida = _desplegar_aislado(posiciones, caras, resolucion, padding)
    except _CaidaXatlas:
        try:
            salida = _desplegar_aislado(_perturbar(posiciones), caras, resolucion, padding)
        except _CaidaXatlas as caida:
            raise ErrorInterno.xatlas_caido(_describir_codigo(caida.codigo)) from None
    return _validar_y_escalar(salida, caras, len(posiciones))


def _desplegar_aislado(
    posiciones: Vertices, caras: Caras, resolucion: int, padding: int
) -> tuple[np.ndarray, ...]:
    """Corre ``_proceso_xatlas.py`` con ``python -I`` y lee sus cuatro arrays.

    Raises:
        _CaidaXatlas: si el hijo termina con un código distinto de 0.
        ErrorInterno: si no termina a tiempo (se lo mata) o su salida no se puede leer.
    """
    entrada = io.BytesIO()
    for arreglo in (
        np.ascontiguousarray(posiciones, dtype=np.float32),
        np.ascontiguousarray(caras, dtype=np.uint32),
        np.array([resolucion, padding], dtype=np.int64),
    ):
        formato_npy.write_array(entrada, arreglo, allow_pickle=False)
    try:
        proceso = subprocess.run(
            [sys.executable, "-I", str(_SCRIPT_XATLAS)],
            input=entrada.getvalue(),
            capture_output=True,
            timeout=SEGUNDOS_MAX_XATLAS,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise ErrorInterno.xatlas_sin_terminar(SEGUNDOS_MAX_XATLAS) from None
    if proceso.returncode == CODIGO_EXCEPCION:  # excepción de Python: reintentar no sirve
        lineas = proceso.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ErrorInterno.xatlas_excepcion(lineas[-1] if lineas else "sin detalle")
    if proceso.returncode != 0:
        raise _CaidaXatlas(proceso.returncode)
    salida = io.BytesIO(proceso.stdout)
    try:
        return tuple(formato_npy.read_array(salida, allow_pickle=False) for _ in range(4))
    except (ValueError, EOFError, OSError):
        raise ErrorInterno.xatlas_invalido("salida ilegible") from None


def _perturbar(posiciones: Vertices) -> Vertices:
    """Las posiciones más un ruido gaussiano de σ = ``RUIDO_REINTENTO`` · diagonal."""
    diagonal = float(np.linalg.norm(posiciones.max(axis=0) - posiciones.min(axis=0)))
    ruido = np.random.default_rng(SEMILLA_REINTENTO).normal(size=posiciones.shape)
    return posiciones + ruido * (RUIDO_REINTENTO * diagonal)


def _describir_codigo(codigo: int) -> str:
    """"señal 11" (POSIX), "código 0xC0000005" (Windows) o "código 1"."""
    if codigo < 0:
        return f"señal {-codigo}"
    if codigo > 0xFF:
        return f"código 0x{codigo & 0xFFFFFFFF:08X}"
    return f"código {codigo}"


def _validar_y_escalar(
    salida: tuple[np.ndarray, ...], caras: Caras, n_vertices: int
) -> tuple[npt.NDArray[np.int64], Caras, npt.NDArray[np.float32]]:
    """Verifica el contrato de ``desplegar_uv`` y lleva las UV al cuadrado sin deformar."""
    vmapping, nuevas, uv, atlas = salida
    if atlas.shape != (3,) or atlas[2] != 1:
        raise ErrorInterno.xatlas_invalido(f"se esperaba un atlas y no {atlas.tolist()}")
    ancho, alto = int(atlas[0]), int(atlas[1])
    if (
        vmapping.ndim != 1
        or nuevas.shape != caras.shape
        or uv.shape != (len(vmapping), 2)
        or min(ancho, alto) < 1
    ):
        raise ErrorInterno.xatlas_invalido("formas inesperadas")
    vmapping = vmapping.astype(np.int64)
    nuevas = nuevas.astype(np.int64)
    if (
        len(vmapping) == 0
        or vmapping.max() >= n_vertices
        or nuevas.max() >= len(vmapping)
        or not np.array_equal(vmapping[nuevas], caras)
    ):
        raise ErrorInterno.xatlas_invalido("las caras no corresponden a las de la malla")
    uv = uv.astype(np.float64)
    if not (np.isfinite(uv).all() and uv.min() >= 0 and uv.max() <= 1):
        raise ErrorInterno.xatlas_invalido("UV fuera de [0, 1]")
    escala = np.array([ancho, alto], dtype=np.float64) / max(ancho, alto)
    return vmapping, nuevas, (uv * escala).astype(np.float32)


# --- Rasterización en espacio UV --------------------------------------------------


def rasterizar_uv(
    uv: npt.ArrayLike, caras: npt.ArrayLike, resolucion: int
) -> tuple[npt.NDArray[np.int32], npt.NDArray[np.float32]]:
    """Qué cara cubre cada texel, y con qué baricéntricas (§6.2). NumPy, determinista.

    1. UV a píxeles: ``p = uv·R − 0,5``. Así el centro del texel (fila, columna) cae
       en ``p = (columna, fila)``.
    2. Caja entera de cada triángulo, recortada a ``[0, R − 1]``. Los triángulos se
       agrupan por el tamaño de su caja, redondeado a potencias de 2, y cada grupo se
       evalúa por broadcasting en lotes de hasta ``CANDIDATOS_POR_LOTE`` pares (cara,
       texel). Una caja que sola supera el lote se parte en franjas de filas.
    3. Funciones de arista: un texel está dentro si sus tres baricéntricas son
       ≥ −``TOLERANCIA_BARICENTRICA``. Si varias caras lo cubren (el texel de una
       arista compartida), gana la de menor índice.

    Las caras con UV no finitas o de área doble menor que ``AREA_UV_MINIMA`` px² no
    cubren texeles.

    Returns:
        ``(cara, bary)``: ``cara`` (R, R) int32, con el índice de la cara que cubre
        cada texel o −1 si está vacío; ``bary`` (R, R, 3) float32, con las
        baricéntricas del centro del texel respecto de ``caras[cara]`` (0 en los
        vacíos).
    """
    lado = int(resolucion)
    if lado < 1:
        raise ValueError(f"la resolución de la textura debe ser ≥ 1: {resolucion}")
    uv = np.asarray(uv, dtype=np.float64)
    caras = np.asarray(caras, dtype=np.int64)
    if uv.ndim != 2 or uv.shape[1] != 2 or caras.ndim != 2 or caras.shape[1] != 3:
        raise ValueError(f"se esperaban uv (N, 2) y caras (M, 3): {uv.shape}, {caras.shape}")

    triangulos = uv[caras] * lado - 0.5  # (M, 3, 2) en píxeles
    a, b, c = triangulos[:, 0], triangulos[:, 1], triangulos[:, 2]
    area2 = _cruz(b - a, c - a)
    with np.errstate(invalid="ignore"):
        x0 = np.maximum(np.ceil(triangulos[..., 0].min(axis=1)), 0)
        x1 = np.minimum(np.floor(triangulos[..., 0].max(axis=1)), lado - 1)
        y0 = np.maximum(np.ceil(triangulos[..., 1].min(axis=1)), 0)
        y1 = np.minimum(np.floor(triangulos[..., 1].max(axis=1)), lado - 1)
        validas = (
            np.isfinite(triangulos).all(axis=(1, 2))
            & (np.abs(area2) >= AREA_UV_MINIMA)
            & (x0 <= x1)
            & (y0 <= y1)
        )
    indices = np.flatnonzero(validas)  # en orden creciente
    ancho = x1[indices] - x0[indices] + 1
    alto = y1[indices] - y0[indices] + 1
    clave = _log2_techo(ancho) * 64 + _log2_techo(alto)
    mejor = np.full(lado * lado, _SIN_CARA, dtype=np.int64)
    for valor in np.unique(clave):
        en_grupo = np.flatnonzero(clave == valor)
        ancho_grupo, alto_grupo = 1 << int(valor // 64), 1 << int(valor % 64)
        filas = min(alto_grupo, max(1, CANDIDATOS_POR_LOTE // ancho_grupo))
        por_lote = max(1, CANDIDATOS_POR_LOTE // (ancho_grupo * filas))
        for inicio in range(0, len(en_grupo), por_lote):
            lote = en_grupo[inicio : inicio + por_lote]
            cara_lote = indices[lote]
            for fila0 in range(0, alto_grupo, filas):
                texeles, posicion = _cubrir(
                    triangulos[cara_lote],
                    area2[cara_lote],
                    (x0[cara_lote], y0[cara_lote] + fila0),
                    (ancho[lote], alto[lote] - fila0),
                    (filas, ancho_grupo),
                    lado,
                )
                np.minimum.at(mejor, texeles, cara_lote[posicion])

    cubiertos = np.flatnonzero(mejor != _SIN_CARA)
    cara = np.full(lado * lado, -1, dtype=np.int32)
    bary = np.zeros((lado * lado, 3), dtype=np.float32)
    if len(cubiertos):
        ganadoras = mejor[cubiertos]
        cara[cubiertos] = ganadoras
        bary[cubiertos] = _baricentricas(triangulos[ganadoras], area2[ganadoras], cubiertos, lado)
    return cara.reshape(lado, lado), bary.reshape(lado, lado, 3)


def _cruz(u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Producto cruz 2D de vectores (..., 2)."""
    return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]


def _log2_techo(n: np.ndarray) -> np.ndarray:
    """⌈log₂ n⌉ para enteros n ≥ 1 guardados como float64 (exacto en potencias de 2)."""
    return np.ceil(np.log2(n)).astype(np.int64)


def _cubrir(
    triangulos: np.ndarray,
    area2: np.ndarray,
    esquina: tuple[np.ndarray, np.ndarray],
    tamano: tuple[np.ndarray, np.ndarray],
    grilla: tuple[int, int],
    lado: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Texeles de una franja de la caja de cada triángulo que caen dentro de él.

    ``esquina`` es la esquina (x, y) de la franja en píxeles; ``tamano``, los texeles
    (ancho, alto) que le quedan a cada caja desde esa esquina; ``grilla``, las
    (filas, columnas) que se evalúan, iguales para todo el lote. Evalúa las tres
    funciones de arista sobre la grilla (lote, filas, columnas), con coordenadas
    locales a la esquina para no perder precisión, y compara
    ``signo(área) · E ≥ −tolerancia · |área|``: lo mismo que ``λ ≥ −tolerancia``
    sin dividir.

    Returns:
        ``(texeles, posicion)``: índice lineal (fila · R + columna) de cada texel
        cubierto y la posición, dentro del lote, del triángulo que lo cubre.
    """
    ox, oy = esquina
    ancho, alto = tamano
    filas, columnas = grilla
    dx = np.arange(columnas, dtype=np.float64)
    dy = np.arange(filas, dtype=np.float64)
    dentro = (dx[None, None, :] < ancho[:, None, None]) & (dy[None, :, None] < alto[:, None, None])
    signo = np.sign(area2)
    umbral = (-TOLERANCIA_BARICENTRICA * np.abs(area2))[:, None, None]
    locales = triangulos - np.stack([ox, oy], axis=1)[:, None, :]
    for p, q in ((1, 2), (2, 0), (0, 1)):  # arista opuesta al vértice 0, 1 y 2
        px, py = locales[:, p, 0], locales[:, p, 1]
        qx, qy = locales[:, q, 0], locales[:, q, 1]
        # E(d) = cruz(P − d, Q − d) = cruz(P, Q) + dx·(Py − Qy) + dy·(Qx − Px)
        base = (signo * (px * qy - py * qx))[:, None, None]
        paso_x = (signo * (py - qy))[:, None, None]
        paso_y = (signo * (qx - px))[:, None, None]
        dentro &= base + paso_x * dx[None, None, :] + paso_y * dy[None, :, None] >= umbral
    posicion, fila, columna = np.nonzero(dentro)
    texeles = (oy[posicion] + fila).astype(np.int64) * lado + (ox[posicion] + columna).astype(
        np.int64
    )
    return texeles, posicion


def _baricentricas(
    triangulos: np.ndarray, area2: np.ndarray, texeles: np.ndarray, lado: int
) -> np.ndarray:
    """Baricéntricas (K, 3) del centro de cada texel respecto de su triángulo."""
    centro = np.stack([texeles % lado, texeles // lado], axis=1).astype(np.float64)
    a, b, c = (triangulos[:, i] - centro for i in range(3))
    return np.stack([_cruz(b, c), _cruz(c, a), _cruz(a, b)], axis=1) / area2[:, None]


# --- Horneado ---------------------------------------------------------------------


def hornear(
    vertices: npt.ArrayLike,
    uv: npt.ArrayLike,
    caras: npt.ArrayLike,
    campo: CampoColor,
    resolucion: int,
) -> npt.NDArray[np.uint8]:
    """Hornea el campo de color en una textura (R, R, 3) uint8 (§6.2, B7).

    1. ``rasterizar_uv`` y, para cada texel cubierto, el punto 3D Σ λ·vértice.
    2. ``campo(puntos)`` en lotes de ``PUNTOS_POR_LOTE_CAMPO`` puntos float32. Cada
       color se recorta a [0, 1] y se guarda como ``round(c·255)``.
    3. Dilatación de ``padding_texeles(R)`` pasos: cada texel vacío con algún vecino
       lleno (de los 8) toma el promedio redondeado de esos vecinos.
    4. Los texeles que siguen vacíos reciben el color medio de los horneados.

    ``vertices`` (N', 3), ``uv`` (N', 2) y ``caras`` (M, 3) son los de
    ``desplegar_uv``, con los vértices ya en el marco final (design A9). Determinista:
    las mismas entradas dan los mismos bytes.

    Raises:
        ErrorInterno: si el campo devuelve NaN o infinitos, o si ninguna cara cubre
            el centro de un texel.
        ValueError: si el campo no devuelve un array (K, 3).
    """
    lado = int(resolucion)
    vertices = np.asarray(vertices, dtype=np.float64)
    caras = np.asarray(caras, dtype=np.int64)
    cara, bary = rasterizar_uv(uv, caras, lado)
    cara_plana = cara.reshape(-1)
    bary_plana = bary.reshape(-1, 3)
    cubiertos = np.flatnonzero(cara_plana >= 0)
    if len(cubiertos) == 0:
        raise ErrorInterno.horneado_vacio()

    colores = np.empty((len(cubiertos), 3), dtype=np.uint8)
    for inicio in range(0, len(cubiertos), PUNTOS_POR_LOTE_CAMPO):
        lote = cubiertos[inicio : inicio + PUNTOS_POR_LOTE_CAMPO]
        esquinas = vertices[caras[cara_plana[lote]]]  # (k, 3, 3)
        puntos = np.einsum("kj,kjd->kd", bary_plana[lote].astype(np.float64), esquinas)
        color = np.asarray(campo(puntos.astype(np.float32)), dtype=np.float64)
        if color.shape != (len(lote), 3):
            raise ValueError(f"el campo de color devolvió {color.shape}, no ({len(lote)}, 3)")
        if not np.isfinite(color).all():
            raise ErrorInterno.color_no_finito()
        colores[inicio : inicio + len(lote)] = np.rint(np.clip(color, 0, 1) * 255).astype(np.uint8)

    textura = np.zeros((lado * lado, 3), dtype=np.uint8)
    textura[cubiertos] = colores
    lleno = np.zeros(lado * lado, dtype=bool)
    lleno[cubiertos] = True
    textura, lleno = _dilatar(
        textura.reshape(lado, lado, 3), lleno.reshape(lado, lado), padding_texeles(lado)
    )
    textura[~lleno] = np.rint(colores.mean(axis=0)).astype(np.uint8)
    return textura


def _dilatar(
    textura: npt.NDArray[np.uint8], lleno: npt.NDArray[np.bool_], pasos: int
) -> tuple[npt.NDArray[np.uint8], npt.NDArray[np.bool_]]:
    """Extiende los bordes de las islas ``pasos`` texeles (B7).

    En cada paso, cada texel vacío con algún vecino lleno (de los 8) toma el promedio
    de esos vecinos, redondeado con aritmética entera (``(suma + n/2) // n``), y pasa
    a estar lleno. Solo se calcula el frente de cada paso, no la imagen entera. No
    modifica los argumentos.
    """
    alto, ancho = lleno.shape
    # Un borde vacío de 1 texel evita los casos especiales en los bordes de la imagen.
    color = np.pad(textura.astype(np.int32), ((1, 1), (1, 1), (0, 0)))
    ocupado = np.pad(lleno, 1)
    interior = (slice(1, alto + 1), slice(1, ancho + 1))
    for _ in range(pasos):
        con_vecino = np.zeros((alto, ancho), dtype=bool)
        for df, dc in _VECINOS:
            con_vecino |= ocupado[1 + df : 1 + df + alto, 1 + dc : 1 + dc + ancho]
        filas, columnas = np.nonzero(con_vecino & ~ocupado[interior])
        if len(filas) == 0:
            break
        filas += 1  # al marco con borde
        columnas += 1
        suma = np.zeros((len(filas), 3), dtype=np.int32)
        cuenta = np.zeros(len(filas), dtype=np.int32)
        for df, dc in _VECINOS:
            vecino_lleno = ocupado[filas + df, columnas + dc]
            suma += color[filas + df, columnas + dc] * vecino_lleno[:, None]
            cuenta += vecino_lleno
        color[filas, columnas] = (suma + (cuenta // 2)[:, None]) // cuenta[:, None]
        ocupado[filas, columnas] = True
    return color[interior].astype(np.uint8), ocupado[interior].copy()


_VECINOS: Final = tuple((df, dc) for df in (-1, 0, 1) for dc in (-1, 0, 1) if (df, dc) != (0, 0))
"""Los 8 desplazamientos (fila, columna) de los vecinos de un texel."""
