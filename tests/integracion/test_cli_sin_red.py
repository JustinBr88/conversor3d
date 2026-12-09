"""Primera conversión real de punta a punta por la CLI (tarea 6.3, hito H3).

Escenario "CLI sin red" de la spec calidad (RNF-01) y, de paso, "Conversión por defecto" de
la spec cli (RF-09) con los pesos reales: ``conversor3d taza.jpg --salida out/`` termina con
código 0 y deja los cuatro archivos, sin errores de red. La fixture autouse ``sin_red``
(``tests/conftest.py``) sigue activa: si la conversión intentara salir de la máquina, fallaría
con ``ConexionBloqueada``. Como ``main`` atrapa cualquier excepción, y una biblioteca podría
tragarse esa y seguir, la fixture ``intentos_de_red`` anota cada intento antes de que se
propague, y la prueba exige que no haya ninguno.

Límite: ``sin_red`` es un parche de este proceso. No ve el proceso hijo de xatlas ni un socket
abierto desde código nativo; la prueba con la red deshabilitada de verdad es la 9.4.

Después recarga los cuatro archivos con trimesh y Pillow, lectores independientes del
exportador, y comprueba que el modelo queda de pie: base en y = 0, dimensión mayor de
``dimension_max`` (1,0 m), la altura es esa dimensión mayor (acostada no lo sería) y el interior
claro de la taza queda arriba (boca abajo no lo estaría). No comprueba que esté derecha: hoy
sale inclinada unos 20° hacia la cámara (``docs/compatibilidad.md``, sección 6.3).

Corre aparte del CI (``addopts`` excluye el marcador ``integracion``)::

    CONVERSOR3D_MODELOS=<carpeta de modelos> uv run pytest -m integracion -k cli_sin_red -s

En el i7 tarda de 1 a 4 min según la carga de la PC (``docs/mediciones.md``, sección 6.3),
con la carga de rembg y de TripoSR incluida, y usa ``dir_modelos()``. Si falta la foto
(``tests/datos/taza.jpg``, tarea 3.1) o algún archivo de modelo (tarea 3.3), se salta con un
mensaje que lo nombra: un "skipped" no es un verde. Con ``-s`` imprime lo que salió.
"""

from __future__ import annotations

import re
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Final

import numpy as np
import pytest
import trimesh
from PIL import Image

from conversor3d.cli import CODIGO_EXITO, main
from conversor3d.errores import COMANDO_OBTENER_MODELOS
from conversor3d.exportacion import SUFIJO_TEXTURA
from conversor3d.modelos import (
    VARIABLE_MODELOS,
    VARIABLE_REMBG,
    VARIABLES_OFFLINE,
    dir_modelos,
    estado_modelos,
)
from conversor3d.tipos import ETAPAS, Parametros

pytestmark = [
    pytest.mark.integracion,
    # NumPy 2.5 da por obsoleto un `ar.shape = …` de skimage 0.26.0, como en test_isosuperficie.
    pytest.mark.filterwarnings(
        "ignore:Setting the shape on a NumPy array has been deprecated:DeprecationWarning"
    ),
]

FOTO_TAZA: Final = Path(__file__).resolve().parents[1] / "datos" / "taza.jpg"

RESUMEN: Final = re.compile(
    r"triangulos=(\d+) dimensiones_m=([0-9.]+),([0-9.]+),([0-9.]+) "
    r"dispositivo=(cpu|cuda) tiempo_s=(\d+\.\d)"
)
"""La línea de resumen de stdout (design §3.4, B18)."""

TOLERANCIA: Final = 1e-5
"""Los glb guardan float32 y el resumen redondea al micrómetro."""


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch: pytest.MonkeyPatch) -> None:
    """``main`` llama a ``activar_offline``, que escribe ``os.environ``.

    ``setenv`` antes de ``delenv`` hace que ``monkeypatch`` anote cada variable aunque no
    exista: al terminar la prueba la borra o le devuelve su valor (como en ``test_cli.py``).
    """
    for nombre in (*VARIABLES_OFFLINE, VARIABLE_REMBG):
        monkeypatch.setenv(nombre, "temporal")
        monkeypatch.delenv(nombre)


@pytest.fixture
def intentos_de_red(sin_red: None, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Lista de las conexiones que ``sin_red`` bloqueó, aunque alguien capture la excepción.

    Envuelve las mismas seis funciones que ``sin_red`` vigila: si la de adentro lanza
    ``ConexionBloqueada``, anota el destino y la deja pasar. Depende de ``sin_red`` para
    quedar por encima de ella.
    """
    intentos: list[str] = []

    def vigilada(original: Callable[..., object]) -> Callable[..., object]:
        def llamar(*args: object, **kwargs: object) -> object:
            try:
                return original(*args, **kwargs)
            except RuntimeError as error:
                if type(error).__name__ == "ConexionBloqueada":  # la clase vive en conftest.py
                    intentos.append(str(error))
                raise

        return llamar

    for modulo, nombre in (
        (socket, "getaddrinfo"),
        (socket, "gethostbyname"),
        (socket, "gethostbyname_ex"),
        (socket.socket, "connect"),
        (socket.socket, "connect_ex"),
        (socket.socket, "sendto"),
    ):
        monkeypatch.setattr(modulo, nombre, vigilada(getattr(modulo, nombre)))
    return intentos


def _requisitos() -> None:
    """``pytest.skip`` si faltan la foto o algún archivo de modelo."""
    if not FOTO_TAZA.is_file():
        pytest.skip(
            f"falta la foto de referencia {FOTO_TAZA} (la sube la tarea 3.1): "
            "la conversión real de punta a punta queda sin probar"
        )
    estado = estado_modelos(dir_modelos())
    if estado.faltantes:
        faltan = ", ".join(str(archivo.ruta) for archivo in estado.faltantes)
        pytest.skip(
            f"faltan archivos de modelo: {faltan}; obténlos con {COMANDO_OBTENER_MODELOS} "
            f"o apunta {VARIABLE_MODELOS} a la carpeta que los tiene"
        )


def _malla(ruta: Path) -> tuple[trimesh.Scene, trimesh.Trimesh]:
    """La escena y su única malla, leídas con trimesh (resuelve ``mtllib`` y ``map_Kd``)."""
    escena = trimesh.load_scene(ruta, process=False)
    (malla,) = escena.geometry.values()
    return escena, malla


def test_cli_sin_red_convierte_la_taza_de_punta_a_punta(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], intentos_de_red: list[str]
) -> None:
    _requisitos()
    salida = tmp_path / "out"
    nombre = FOTO_TAZA.stem
    nombres = [f"{nombre}.glb", f"{nombre}.obj", f"{nombre}.mtl", f"{nombre}{SUFIJO_TEXTURA}"]
    por_defecto = Parametros()

    codigo = main([str(FOTO_TAZA), "--salida", str(salida)])
    captura = capsys.readouterr()

    # Código 0, sin errores y sin un solo intento de salir a la red.
    assert codigo == CODIGO_EXITO, f"código {codigo}; stderr:\n{captura.err}"
    lineas_err = captura.err.splitlines()
    assert not [linea for linea in lineas_err if linea.startswith("error")], captura.err
    assert intentos_de_red == [], f"intentos de conexión bloqueados: {intentos_de_red}"
    etapas = [linea.removeprefix("etapa: ") for linea in lineas_err if linea.startswith("etapa: ")]
    assert etapas == [*ETAPAS]

    # Los cuatro archivos, y solo esos, y stdout trae sus rutas y el resumen (B18).
    assert sorted(ruta.name for ruta in salida.iterdir()) == sorted(nombres)
    assert all((salida / archivo).stat().st_size > 0 for archivo in nombres)
    lineas_out = captura.out.splitlines()
    assert len(lineas_out) == 5, captura.out
    assert [Path(linea).resolve() for linea in lineas_out[:4]] == [
        (salida / archivo).resolve() for archivo in nombres
    ]
    resumen = RESUMEN.fullmatch(lineas_out[4])
    assert resumen, f"el resumen no tiene el formato de design §3.4: {lineas_out[4]!r}"
    triangulos = int(resumen[1])
    dimensiones = np.array([float(resumen[i]) for i in (2, 3, 4)])
    dispositivo, segundos = resumen[5], float(resumen[6])

    # El glb se recarga con trimesh: la malla de la CLI, de pie.
    escena, glb = _malla(salida / nombres[0])
    minimo, maximo = escena.bounds
    extension = maximo - minimo
    assert len(glb.faces) == triangulos, "el resumen y el glb cuentan distinto"
    assert abs(triangulos - por_defecto.triangulos) <= 0.1 * por_defecto.triangulos  # RF-04
    np.testing.assert_allclose(extension, dimensiones, rtol=0, atol=TOLERANCIA)
    assert minimo[1] == pytest.approx(0, abs=TOLERANCIA), f"la base está en y = {minimo[1]}"
    assert extension.max() == pytest.approx(por_defecto.dimension_max, abs=TOLERANCIA)
    assert extension[1] == extension.max(), (
        f"el modelo no está de pie: extensión (x, y, z) = {np.round(extension, 4)}, y la "
        "altura (Y) debería ser la dimensión mayor"
    )
    # La caja no distingue arriba de abajo. El color sí: lo claro de la foto es el interior,
    # que va arriba, y el ícono, que está a media altura.
    color = glb.visual.to_color().vertex_colors[:, :3].astype(np.int16)[glb.faces].mean(axis=1)
    claras = color[:, 0] > color[:, 2]  # más rojo que azul: la taza es azul
    altura_clara = np.average(glb.triangles_center[claras, 1], weights=glb.area_faces[claras])
    assert altura_clara > 0.6 * extension[1], (
        f"lo claro está a y = {altura_clara:.2f}: ¿boca abajo?"
    )

    # El obj, con su mtl y su png, se lee igual que el glb, y la textura es la del png.
    _, obj = _malla(salida / nombres[1])
    assert len(obj.faces) == len(glb.faces)
    np.testing.assert_allclose(obj.bounds, escena.bounds, rtol=0, atol=TOLERANCIA)
    with Image.open(salida / nombres[3]) as png:
        assert png.size == (por_defecto.textura, por_defecto.textura)
        textura = np.asarray(png.convert("RGB"))
    np.testing.assert_array_equal(np.asarray(obj.visual.material.image.convert("RGB")), textura)
    assert textura.reshape(-1, 3).std(axis=0).max() > 1, "la textura es un color liso"

    with capsys.disabled():
        print(f"\n[6.3] dispositivo {dispositivo}, {segundos} s, {triangulos} triángulos")
        print(f"[6.3] extensión (x, y, z): {np.round(extension, 4)}; base en y = {minimo[1]:.2e}")
        print(f"[6.3] textura {textura.shape[1]}×{textura.shape[0]}; salida en {salida}")
