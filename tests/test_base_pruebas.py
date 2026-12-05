"""Base de pruebas de tests/conftest.py (tarea 2.1, design §7).

Verifica las mallas e imágenes sintéticas, el doble ``QuitadorFondoFalso`` y que
``sin_red`` haga fallar cualquier conexión fuera de la máquina.
"""

import asyncio
import os
import socket
import subprocess
import sys
import textwrap
import threading
import urllib.request
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

# --- Mallas -----------------------------------------------------------------------


def _normales_hacia_afuera(malla) -> np.ndarray:
    v0, v1, v2 = (malla.vertices[malla.caras[:, i]] for i in range(3))
    normales = np.cross(v1 - v0, v2 - v0)
    centro = malla.vertices.mean(axis=0)
    return np.einsum("ij,ij->i", normales, (v0 + v1 + v2) / 3 - centro) > 0


def _volumen_con_signo(malla) -> float:
    v0, v1, v2 = (malla.vertices[malla.caras[:, i]] for i in range(3))
    return float(np.einsum("ij,ij->i", v0, np.cross(v1, v2)).sum() / 6)


def _cerrada_y_orientada(malla) -> bool:
    """Cada arista dirigida aparece una sola vez y su opuesta también: 2-variedad cerrada."""
    c = malla.caras
    dirigidas = np.concatenate([c[:, [0, 1]], c[:, [1, 2]], c[:, [2, 0]]])
    unicas = {tuple(a) for a in dirigidas.tolist()}
    return len(unicas) == len(dirigidas) and all((b, a) in unicas for a, b in unicas)


@pytest.mark.parametrize(("k", "caras"), [(3, 1_280), (4, 5_120), (6, 81_920)])
def test_icosfera_tiene_las_caras_de_las_specs(icosfera, k, caras):
    malla = icosfera(k)
    assert malla.caras.shape == (caras, 3)
    assert malla.vertices.shape == (10 * 4**k + 2, 3)
    assert malla.vertices.dtype == np.float64
    assert malla.caras.dtype == np.int64
    assert malla.caras.min() == 0 and malla.caras.max() == len(malla.vertices) - 1
    np.testing.assert_allclose(np.linalg.norm(malla.vertices, axis=1), 1.0)
    assert _normales_hacia_afuera(malla).all()


def test_icosfera_es_cerrada_y_con_radio(icosfera):
    malla = icosfera(3, radio=2.5)
    assert _cerrada_y_orientada(malla)
    np.testing.assert_allclose(np.linalg.norm(malla.vertices, axis=1), 2.5)
    assert _volumen_con_signo(malla) > 0


def test_icosfera_devuelve_arrays_propios(icosfera):
    primera = icosfera(2)
    primera.vertices[:] = 0
    primera.caras[:] = 0
    segunda = icosfera(2)
    np.testing.assert_allclose(np.linalg.norm(segunda.vertices, axis=1), 1.0)
    assert len(np.unique(segunda.caras)) == len(segunda.vertices)


def test_caja_por_defecto_es_la_de_la_spec(caja):
    malla = caja()
    assert malla.vertices.shape == (8, 3) and malla.caras.shape == (12, 3)
    np.testing.assert_allclose(malla.vertices.max(0) - malla.vertices.min(0), [2.0, 4.0, 1.0])
    np.testing.assert_allclose(malla.vertices.mean(0), [0.0, 0.0, 0.0])
    assert _cerrada_y_orientada(malla)
    assert _normales_hacia_afuera(malla).all()
    assert _volumen_con_signo(malla) == pytest.approx(8.0)


def test_caja_desplazada(caja):
    malla = caja((1.0, 3.0, 2.0), centro=(5.0, -2.0, 0.5))
    np.testing.assert_allclose(malla.vertices.min(0), [4.5, -3.5, -0.5])
    np.testing.assert_allclose(malla.vertices.max(0), [5.5, -0.5, 1.5])
    assert _volumen_con_signo(malla) == pytest.approx(6.0)


# --- Imágenes y quita de fondo ----------------------------------------------------


def test_imagen_sintetica_rgb(imagen_sintetica, mascara_circulo):
    rgb = imagen_sintetica(800, 600)
    assert rgb.shape == (600, 800, 3) and rgb.dtype == np.uint8
    circulo = mascara_circulo(600, 800)
    assert 0 < circulo.mean() < 1
    assert (rgb[circulo] == (200, 60, 40)).all()
    assert (rgb[~circulo] == (60, 140, 200)).all()


@pytest.mark.parametrize(
    ("alfa", "esperado"),
    [("circulo", None), ("opaco", 255), ("transparente", 0)],
)
def test_imagen_sintetica_con_alfa(imagen_sintetica, mascara_circulo, alfa, esperado):
    rgba = imagen_sintetica(64, 48, alfa=alfa)
    assert rgba.shape == (48, 64, 4) and rgba.dtype == np.uint8
    if esperado is None:
        np.testing.assert_array_equal(rgba[..., 3], np.where(mascara_circulo(48, 64), 255, 0))
    else:
        assert (rgba[..., 3] == esperado).all()


def test_archivo_imagen_png_sin_perdida(archivo_imagen, imagen_sintetica):
    rgba = imagen_sintetica(64, 48, alfa="circulo")
    ruta = archivo_imagen(rgba, "taza.png")
    assert ruta.name == "taza.png" and ruta.is_file()
    with Image.open(ruta) as imagen:
        assert imagen.format == "PNG" and imagen.mode == "RGBA"
        np.testing.assert_array_equal(np.asarray(imagen), rgba)


def test_archivo_imagen_con_contenido_distinto_de_la_extension(archivo_imagen, imagen_sintetica):
    ruta = archivo_imagen(imagen_sintetica(64, 48), "falso.png", formato="JPEG")
    with Image.open(ruta) as imagen:
        assert imagen.format == "JPEG"


def test_quitador_fondo_falso_devuelve_el_circulo_y_cuenta(
    quitador_fondo_falso, imagen_sintetica, mascara_circulo
):
    quitar = quitador_fondo_falso()
    alfa = quitar(imagen_sintetica(80, 60))
    assert alfa.shape == (60, 80) and alfa.dtype == np.uint8
    np.testing.assert_array_equal(alfa, np.where(mascara_circulo(60, 80), 255, 0))
    assert quitar.llamadas == 1


def test_quitador_fondo_falso_vacio(quitador_fondo_falso, imagen_sintetica):
    quitar = quitador_fondo_falso(vacia=True)
    assert not quitar(imagen_sintetica(80, 60)).any()
    assert quitar.llamadas == 1


def test_quitador_fondo_falso_exige_rgb_uint8(quitador_fondo_falso, imagen_sintetica):
    with pytest.raises(AssertionError):
        quitador_fondo_falso()(imagen_sintetica(8, 8, alfa="opaco"))


# --- sin_red ----------------------------------------------------------------------


def test_sin_red_bloquea_la_resolucion_de_nombres():
    with pytest.raises(RuntimeError, match="sin_red") as error:
        socket.create_connection(("example.com", 80), timeout=5)
    assert type(error.value).__name__ == "ConexionBloqueada"
    assert not isinstance(error.value, OSError)


def test_sin_red_bloquea_un_socket_hacia_una_ip_externa():
    # 203.0.113.0/24 (TEST-NET-3) es de documentación: nunca se enruta.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as cliente:
        with pytest.raises(RuntimeError, match="sin_red"):
            cliente.connect(("203.0.113.1", 80))
        with pytest.raises(RuntimeError, match="sin_red"):
            cliente.connect_ex(("203.0.113.1", 80))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        with pytest.raises(RuntimeError, match="sin_red"):
            udp.sendto(b"x", ("203.0.113.1", 53))


def test_sin_red_bloquea_una_descarga_http():
    # Sin proxies: un proxy del sistema cambiaría a qué host se conecta urllib.
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with pytest.raises(RuntimeError, match="sin_red"):
        abridor.open("https://huggingface.co/stabilityai/TripoSR", timeout=5)


def test_sin_red_permite_el_loopback():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as servidor:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(1)
        aceptar = threading.Thread(target=lambda: servidor.accept()[0].close())
        aceptar.start()
        with socket.create_connection(servidor.getsockname(), timeout=5):
            pass
        aceptar.join(timeout=5)


def test_sin_red_permite_el_bucle_de_asyncio():
    # En Windows, asyncio crea su socketpair con una conexión a 127.0.0.1.
    async def sumar():
        await asyncio.sleep(0)
        return 1 + 1

    assert asyncio.run(sumar()) == 2


def test_una_prueba_que_intenta_conectarse_falla_por_sin_red(tmp_path):
    # Corre en otro pytest una prueba que no pide sin_red: la fixture autouse la hace fallar.
    conftest = Path(__file__).with_name("conftest.py").read_text(encoding="utf-8")
    (tmp_path / "conftest.py").write_text(conftest, encoding="utf-8")
    (tmp_path / "test_conecta.py").write_text(
        textwrap.dedent(
            """
            import socket

            def test_conecta():
                socket.create_connection(("example.com", 80), timeout=5).close()
            """
        ),
        encoding="utf-8",
    )
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    salida = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env=entorno,
        timeout=120,
    )
    assert salida.returncode == 1, salida.stdout + salida.stderr
    assert "1 failed" in salida.stdout
    assert "ConexionBloqueada" in salida.stdout
