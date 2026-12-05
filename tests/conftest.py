"""Base de pruebas compartida (design §7).

Solo tocan este archivo las tareas 2.1, 2.2 y 6.1 (tasks.md, "Archivos compartidos");
las demás fixtures viven en su archivo de prueba.

Esta base (tarea 2.1) trae mallas sintéticas (icoesfera y caja), imágenes
sintéticas, el doble ``QuitadorFondoFalso`` y la fixture *autouse* ``sin_red``.
Las fixtures de mallas, imágenes y dobles son fábricas: devuelven una función (o la
clase del doble) que la prueba llama con los argumentos que necesita.
"""

from __future__ import annotations

import functools
import ipaddress
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Literal

import numpy as np
import pytest
from PIL import Image

from conversor3d.tipos import Malla

# --- Mallas sintéticas ------------------------------------------------------------

_PHI = (1 + 5**0.5) / 2
_ICOSAEDRO_VERTICES = np.array(
    [
        (-1, _PHI, 0), (1, _PHI, 0), (-1, -_PHI, 0), (1, -_PHI, 0),
        (0, -1, _PHI), (0, 1, _PHI), (0, -1, -_PHI), (0, 1, -_PHI),
        (_PHI, 0, -1), (_PHI, 0, 1), (-_PHI, 0, -1), (-_PHI, 0, 1),
    ],
    dtype=np.float64,
)  # fmt: skip
_ICOSAEDRO_CARAS = np.array(
    [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ],
    dtype=np.int64,
)  # fmt: skip
# Esquinas de la caja unidad centrada: índice = 4·ix + 2·iy + iz.
_CAJA_VERTICES = np.array(
    [(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)],
    dtype=np.float64,
)
_CAJA_CUADRILATEROS = np.array(
    [(0, 1, 3, 2), (4, 5, 7, 6), (0, 4, 5, 1), (2, 6, 7, 3), (0, 2, 6, 4), (1, 5, 7, 3)],
    dtype=np.int64,
)  # x−, x+, y−, y+, z−, z+; cada uno en orden cíclico


def _orientar_hacia_afuera(vertices: np.ndarray, caras: np.ndarray) -> np.ndarray:
    """Invierte las caras cuya normal apunta hacia el centro. Vale solo para mallas convexas."""
    v0, v1, v2 = (vertices[caras[:, i]] for i in range(3))
    normales = np.cross(v1 - v0, v2 - v0)
    hacia_adentro = np.einsum("ij,ij->i", normales, (v0 + v1 + v2) / 3 - vertices.mean(0)) < 0
    caras = caras.copy()
    caras[hacia_adentro] = caras[hacia_adentro][:, ::-1]
    return caras


def _subdividir(vertices: np.ndarray, caras: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Parte cada triángulo en 4 por los puntos medios de sus aristas, llevados a la esfera.

    Las cuatro caras nuevas conservan el sentido de giro de la original.
    """
    aristas = np.concatenate([caras[:, [0, 1]], caras[:, [1, 2]], caras[:, [2, 0]]])
    unicas, inversa = np.unique(np.sort(aristas, axis=1), axis=0, return_inverse=True)
    medios = (vertices[unicas[:, 0]] + vertices[unicas[:, 1]]) / 2
    medios /= np.linalg.norm(medios, axis=1, keepdims=True)
    m01, m12, m20 = inversa.reshape(3, -1) + len(vertices)
    a, b, c = caras.T
    nuevas = np.concatenate(
        [
            np.stack([a, m01, m20], axis=1),
            np.stack([m01, b, m12], axis=1),
            np.stack([m20, m12, c], axis=1),
            np.stack([m01, m12, m20], axis=1),
        ]
    )
    return np.concatenate([vertices, medios]), nuevas


@functools.cache
def _icosfera_unidad(k: int) -> tuple[np.ndarray, np.ndarray]:
    vertices = _ICOSAEDRO_VERTICES / np.linalg.norm(_ICOSAEDRO_VERTICES, axis=1, keepdims=True)
    caras = _orientar_hacia_afuera(vertices, _ICOSAEDRO_CARAS)
    for _ in range(k):
        vertices, caras = _subdividir(vertices, caras)
    vertices.flags.writeable = False  # la caché se comparte: nadie la modifica
    caras.flags.writeable = False
    return vertices, caras


def _icosfera(k: int, radio: float = 1.0) -> Malla:
    """Icoesfera centrada en el origen: 20·4ᵏ caras y 10·4ᵏ + 2 vértices.

    k = 3, 4 y 6 dan las mallas de las specs: 1 280, 5 120 y 81 920 caras. Caras en
    sentido antihorario vistas desde afuera. Cada llamada devuelve arrays propios.
    """
    if k < 0:
        raise ValueError(f"k debe ser ≥ 0: {k}")
    vertices, caras = _icosfera_unidad(k)
    return Malla(vertices * radio, caras.copy())


def _caja(
    tamano: tuple[float, float, float] = (2.0, 4.0, 1.0),
    centro: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Malla:
    """Caja alineada con los ejes de lados ``tamano`` (x, y, z): 8 vértices y 12 caras.

    Por defecto, la caja de 2 × 4 × 1 de la spec postproceso-utilizable; ``centro``
    la desplaza del origen. Caras en sentido antihorario vistas desde afuera.
    """
    vertices = _CAJA_VERTICES * np.asarray(tamano, np.float64) + np.asarray(centro, np.float64)
    a, b, c, d = _CAJA_CUADRILATEROS.T
    caras = np.concatenate([np.stack([a, b, c], axis=1), np.stack([a, c, d], axis=1)])
    return Malla(vertices, _orientar_hacia_afuera(vertices, caras))


@pytest.fixture
def icosfera() -> Callable[..., Malla]:
    """Fábrica ``icosfera(k, radio=1.0) -> Malla`` (design §7)."""
    return _icosfera


@pytest.fixture
def caja() -> Callable[..., Malla]:
    """Fábrica ``caja(tamano=(2, 4, 1), centro=(0, 0, 0)) -> Malla``."""
    return _caja


# --- Imágenes sintéticas ----------------------------------------------------------

AlfaSintetico = Literal["circulo", "opaco", "transparente"]


def _mascara_circulo(
    alto: int,
    ancho: int,
    radio: float = 0.3,
    centro: tuple[float, float] = (0.5, 0.5),
) -> np.ndarray:
    """Máscara booleana (alto, ancho) de un círculo.

    ``radio`` es relativo al lado menor y ``centro`` es (x, y) relativo al ancho y al
    alto. Un píxel es parte del círculo si su centro cae dentro.
    """
    filas, columnas = np.ogrid[:alto, :ancho]
    dx = columnas + 0.5 - centro[0] * ancho
    dy = filas + 0.5 - centro[1] * alto
    return dx**2 + dy**2 <= (radio * min(alto, ancho)) ** 2


def _imagen_sintetica(
    ancho: int = 800,
    alto: int = 600,
    *,
    alfa: AlfaSintetico | None = None,
    radio: float = 0.3,
    centro: tuple[float, float] = (0.5, 0.5),
    color_objeto: tuple[int, int, int] = (200, 60, 40),
    color_fondo: tuple[int, int, int] = (60, 140, 200),
) -> np.ndarray:
    """Foto sintética: un círculo de ``color_objeto`` sobre ``color_fondo``.

    Sin ``alfa`` devuelve (alto, ancho, 3) uint8. Con alfa devuelve (alto, ancho, 4)
    uint8: ``"circulo"`` (el círculo opaco sobre fondo transparente), ``"opaco"``
    (α = 255 en todos los píxeles) o ``"transparente"`` (α = 0 en todos).
    """
    circulo = _mascara_circulo(alto, ancho, radio, centro)
    rgb = np.empty((alto, ancho, 3), np.uint8)
    rgb[...] = color_fondo
    rgb[circulo] = color_objeto
    if alfa is None:
        return rgb
    valores = {
        "circulo": np.where(circulo, 255, 0),
        "opaco": np.full((alto, ancho), 255),
        "transparente": np.zeros((alto, ancho)),
    }
    return np.dstack([rgb, valores[alfa].astype(np.uint8)])


@pytest.fixture
def mascara_circulo() -> Callable[..., np.ndarray]:
    """Fábrica ``mascara_circulo(alto, ancho, radio=0.3, centro=(0.5, 0.5))``."""
    return _mascara_circulo


@pytest.fixture
def imagen_sintetica() -> Callable[..., np.ndarray]:
    """Fábrica ``imagen_sintetica(ancho=800, alto=600, *, alfa=None, ...)``."""
    return _imagen_sintetica


@pytest.fixture
def archivo_imagen(tmp_path: Path) -> Callable[..., Path]:
    """Fábrica ``archivo_imagen(pixeles, nombre="foto.png", formato=None, **opciones)``.

    Guarda los píxeles con Pillow en ``tmp_path`` y devuelve la ruta. Sin ``formato``,
    Pillow lo deduce de la extensión; con ``formato`` se puede escribir un contenido
    que no corresponde a la extensión (p. ej. un JPEG llamado ``falso.png``).
    """

    def guardar(
        pixeles: np.ndarray, nombre: str = "foto.png", formato: str | None = None, **opciones
    ) -> Path:
        ruta = tmp_path / nombre
        Image.fromarray(pixeles).save(ruta, format=formato, **opciones)
        return ruta

    return guardar


# --- Dobles de prueba -------------------------------------------------------------


class QuitadorFondoFalso:
    """Doble de ``QuitadorFondo`` (design §2.2): devuelve un círculo y cuenta las llamadas.

    Con ``vacia=True`` devuelve una máscara vacía, para "No se encuentra objeto". El
    círculo es ``mascara_circulo`` con el mismo ``radio`` y ``centro``.
    """

    def __init__(
        self, radio: float = 0.3, centro: tuple[float, float] = (0.5, 0.5), vacia: bool = False
    ) -> None:
        self.radio = radio
        self.centro = centro
        self.vacia = vacia
        self.llamadas = 0

    def __call__(self, rgb: np.ndarray) -> np.ndarray:
        assert rgb.ndim == 3 and rgb.shape[2] == 3 and rgb.dtype == np.uint8, (
            f"QuitadorFondo recibe rgb (H, W, 3) uint8, no {rgb.shape} {rgb.dtype}"
        )
        self.llamadas += 1
        alto, ancho = rgb.shape[:2]
        if self.vacia:
            return np.zeros((alto, ancho), np.uint8)
        circulo = _mascara_circulo(alto, ancho, self.radio, self.centro)
        return np.where(circulo, 255, 0).astype(np.uint8)


@pytest.fixture
def quitador_fondo_falso() -> type[QuitadorFondoFalso]:
    """La clase ``QuitadorFondoFalso``: ``quitador_fondo_falso(vacia=True)`` crea uno."""
    return QuitadorFondoFalso


# --- Sin red (autouse) ------------------------------------------------------------


class ConexionBloqueada(RuntimeError):
    """Una prueba intentó salir de la máquina (RNF-01, RNF-05).

    No hereda de ``OSError`` a propósito: las bibliotecas de red capturan ``OSError``
    y podrían reintentar o seguir en silencio; esta excepción las atraviesa y la
    prueba falla.
    """


def _host_local(host: object) -> bool:
    """True para la propia máquina: ``localhost``, 127.0.0.0/8, ::1 o un host vacío."""
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host is None or host == "":
        return True
    host = str(host).split("%", 1)[0]  # IPv6 con zona: "fe80::1%eth0"
    if host.lower() == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False  # otro nombre: resolverlo ya sería usar la red
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_loopback


def _destino_local(direccion: object) -> bool:
    if isinstance(direccion, (str, bytes)):  # socket AF_UNIX: una ruta local
        return True
    return isinstance(direccion, tuple) and len(direccion) >= 1 and _host_local(direccion[0])


def _bloquear(destino: object) -> ConexionBloqueada:
    return ConexionBloqueada(
        f"sin_red: la prueba intentó conectarse a {destino!r}; las pruebas no usan la red"
    )


@pytest.fixture(autouse=True)
def sin_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hace fallar cualquier conexión fuera de la máquina, en todas las pruebas.

    Bloquea la resolución de nombres (``getaddrinfo``, ``gethostbyname``) y
    ``connect``, ``connect_ex`` y ``sendto`` de los sockets hacia otra dirección
    que no sea la propia máquina. El loopback queda permitido: en Windows, asyncio
    (y por lo tanto anyio y el cliente MCP en memoria) crea su ``socketpair`` con
    una conexión a 127.0.0.1.

    Límites conocidos: un bucle de asyncio con Proactor (Windows) que conecta a una IP
    literal no pasa por ``socket.connect`` (por nombre sí falla, porque pasa por
    ``getaddrinfo``), y tampoco se vigilan los sockets creados con ``_socket.socket``
    directamente.
    """
    getaddrinfo = socket.getaddrinfo
    gethostbyname = socket.gethostbyname
    gethostbyname_ex = socket.gethostbyname_ex
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    sendto = socket.socket.sendto

    def getaddrinfo_local(host, *args, **kwargs):
        if not _host_local(host):
            raise _bloquear(host)
        return getaddrinfo(host, *args, **kwargs)

    def gethostbyname_local(host):
        if not _host_local(host):
            raise _bloquear(host)
        return gethostbyname(host)

    def gethostbyname_ex_local(host):
        if not _host_local(host):
            raise _bloquear(host)
        return gethostbyname_ex(host)

    def connect_local(self, direccion):
        if not _destino_local(direccion):
            raise _bloquear(direccion)
        return connect(self, direccion)

    def connect_ex_local(self, direccion):
        if not _destino_local(direccion):
            raise _bloquear(direccion)
        return connect_ex(self, direccion)

    def sendto_local(self, datos, *args):
        if not args:  # llamada mal formada: que la rechace el socket real
            return sendto(self, datos)
        direccion = args[-1]  # sendto(datos, direccion) o sendto(datos, flags, direccion)
        if not _destino_local(direccion):
            raise _bloquear(direccion)
        return sendto(self, datos, *args)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo_local)
    monkeypatch.setattr(socket, "gethostbyname", gethostbyname_local)
    monkeypatch.setattr(socket, "gethostbyname_ex", gethostbyname_ex_local)
    monkeypatch.setattr(socket.socket, "connect", connect_local)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex_local)
    monkeypatch.setattr(socket.socket, "sendto", sendto_local)
