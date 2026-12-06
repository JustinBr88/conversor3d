"""Entrada de imagen: ``cargar_imagen`` (tarea 2.3, spec entrada-imagen RF-01; B2, B14).

Todas las imágenes se generan en ``tmp_path``: el repo no lleva archivos binarios.
Los mensajes esperados se comparan con las plantillas de ``errores.py`` y con los
textos literales de la spec.
"""

import subprocess
import sys
import warnings
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conversor3d.entrada import cargar_imagen
from conversor3d.errores import (
    PLANTILLA_FORMATO_NO_ADMITIDO,
    PLANTILLA_IMAGEN_DEMASIADO_GRANDE,
    PLANTILLA_IMAGEN_INEXISTENTE,
    ErrorEntrada,
    aviso_reduccion,
)
from conversor3d.tipos import LADO_MAX_ENTRADA, ImagenCargada

PESADAS = ("torch", "gradio", "mcp", "rembg", "transformers")
ROJO, VERDE, AZUL = (255, 0, 0), (0, 255, 0), (0, 0, 255)
ORIENTACION = 0x0112  # etiqueta EXIF Orientation

GuardarImagen = Callable[..., Path]


@pytest.fixture
def guardar(tmp_path: Path) -> GuardarImagen:
    """Fábrica ``guardar(imagen, nombre, formato=None, **opciones) -> Path``.

    Como ``archivo_imagen`` de ``conftest.py``, pero recibe una ``Image`` de Pillow,
    para los modos que no salen de un array (P, 1, CMYK) y para EXIF y animaciones.
    """

    def guardar_imagen(
        imagen: Image.Image, nombre: str, formato: str | None = None, **opciones
    ) -> Path:
        ruta = tmp_path / nombre
        imagen.save(ruta, format=formato, **opciones)
        return ruta

    return guardar_imagen


def _ruido(ancho: int, alto: int, semilla: int = 0) -> np.ndarray:
    """Píxeles RGB aleatorios: un JPEG de ruido tiene datos de sobra para truncarlo."""
    return np.random.default_rng(semilla).integers(0, 256, (alto, ancho, 3), dtype=np.uint8)


def _contenido(carpeta: Path) -> set[Path]:
    return set(carpeta.rglob("*"))


# --- Escenario "Imagen admitida" -------------------------------------------------


def test_imagen_admitida(archivo_imagen, imagen_sintetica):
    # Dado un foto.jpg JPEG válido de 800×600, se obtiene una imagen RGB de 800×600.
    ruta = archivo_imagen(imagen_sintetica(800, 600), "foto.jpg")

    cargada = cargar_imagen(ruta)

    assert isinstance(cargada, ImagenCargada)
    assert cargada.rgb.shape == (600, 800, 3)
    assert cargada.rgb.dtype == np.uint8
    assert cargada.alfa is None
    assert cargada.nombre == "foto"
    assert cargada.tamano_original == (800, 600)
    assert cargada.avisos == ()
    # El contenido es la foto: el centro es el círculo y la esquina, el fondo.
    np.testing.assert_allclose(cargada.rgb[300, 400], (200, 60, 40), atol=8)
    np.testing.assert_allclose(cargada.rgb[5, 5], (60, 140, 200), atol=8)


@pytest.mark.parametrize(
    ("nombre", "formato", "opciones"),
    [
        ("foto.png", "PNG", {}),
        ("foto.webp", "WEBP", {"lossless": True}),
        # Formato por contenido, no por extensión (spec): las extensiones mienten.
        ("foto.webp", "PNG", {}),
        ("foto.jpg", "PNG", {}),
        ("foto.png", "WEBP", {"lossless": True}),
        ("foto", "PNG", {}),
        ("foto.PNG", "PNG", {}),
    ],
)
def test_formatos_admitidos_por_contenido(archivo_imagen, nombre, formato, opciones):
    pixeles = _ruido(64, 48)
    ruta = archivo_imagen(pixeles, nombre, formato, **opciones)

    cargada = cargar_imagen(ruta)

    np.testing.assert_array_equal(cargada.rgb, pixeles)  # sin pérdida: PNG y WebP lossless
    assert cargada.alfa is None
    assert cargada.nombre == "foto"


def test_jpeg_con_extension_png(archivo_imagen, imagen_sintetica):
    ruta = archivo_imagen(imagen_sintetica(80, 60), "foto.png", "JPEG")

    cargada = cargar_imagen(ruta)

    assert cargada.rgb.shape == (60, 80, 3)
    np.testing.assert_allclose(cargada.rgb[30, 40], (200, 60, 40), atol=8)


def test_acepta_ruta_como_texto(archivo_imagen, imagen_sintetica):
    ruta = archivo_imagen(imagen_sintetica(80, 60), "foto.png")

    assert cargar_imagen(str(ruta)).rgb.shape == (60, 80, 3)


def test_el_nombre_pasa_por_nombre_seguro(archivo_imagen, imagen_sintetica):
    # ImagenCargada: "nombre ya pasó por nombre_seguro" (design §2.2, B4).
    ruta = archivo_imagen(imagen_sintetica(80, 60), "mi foto..png")

    assert cargar_imagen(ruta).nombre == "mi foto_"


# --- Escenario "Formato no admitido o archivo corrupto" --------------------------


def _bmp(tmp_path: Path) -> Path:
    ruta = tmp_path / "dibujo.bmp"
    Image.fromarray(_ruido(40, 30)).save(ruta, "BMP")
    return ruta


def _bmp_con_extension_jpg(tmp_path: Path) -> Path:
    ruta = tmp_path / "dibujo.jpg"
    Image.fromarray(_ruido(40, 30)).save(ruta, "BMP")
    return ruta


def _texto_renombrado(tmp_path: Path) -> Path:
    ruta = tmp_path / "falso.png"
    ruta.write_text("esto no es una imagen\n", encoding="utf-8")
    return ruta


def _truncado(formato: str, extension: str) -> Callable[[Path], Path]:
    def crear(tmp_path: Path) -> Path:
        ruta = tmp_path / f"truncado.{extension}"
        Image.fromarray(_ruido(800, 600)).save(ruta, formato)
        datos = ruta.read_bytes()
        ruta.write_bytes(datos[: len(datos) // 2])
        return ruta

    return crear


def _vacio(tmp_path: Path) -> Path:
    ruta = tmp_path / "vacio.jpg"
    ruta.write_bytes(b"")
    return ruta


def _gif(tmp_path: Path) -> Path:
    ruta = tmp_path / "animado.gif"
    Image.fromarray(_ruido(40, 30)).save(ruta, "GIF")
    return ruta


def _tiff(tmp_path: Path) -> Path:
    ruta = tmp_path / "escaneo.tiff"
    Image.fromarray(_ruido(40, 30)).save(ruta, "TIFF")
    return ruta


def _png_con_datos_rotos(tmp_path: Path) -> Path:
    ruta = tmp_path / "roto.png"
    Image.fromarray(_ruido(200, 150)).save(ruta, "PNG")
    datos = bytearray(ruta.read_bytes())
    mitad = len(datos) // 2
    datos[mitad : mitad + 100] = bytes(100)
    ruta.write_bytes(bytes(datos))
    return ruta


ARCHIVOS_RECHAZADOS = {
    # Los tres de la spec.
    "bmp": _bmp,
    "texto renombrado a png": _texto_renombrado,
    "jpg truncado": _truncado("JPEG", "jpg"),
    # Otros casos de la misma regla: vacío, corrupto u otro formato.
    "bmp con extension jpg": _bmp_con_extension_jpg,
    "png truncado": _truncado("PNG", "png"),
    "webp truncado": _truncado("WEBP", "webp"),
    "png con datos rotos": _png_con_datos_rotos,
    "vacio": _vacio,
    "gif": _gif,
    "tiff": _tiff,
}


@pytest.mark.parametrize(
    "crear", list(ARCHIVOS_RECHAZADOS.values()), ids=list(ARCHIVOS_RECHAZADOS)
)
def test_formato_no_admitido_o_archivo_corrupto(tmp_path, crear):
    ruta = crear(tmp_path)
    antes = _contenido(tmp_path)

    with pytest.raises(ErrorEntrada) as error:
        cargar_imagen(ruta)

    mensaje = str(error.value)
    assert mensaje == PLANTILLA_FORMATO_NO_ADMITIDO.format(nombre=ruta.name)
    assert mensaje == f"{ruta.name}: formato no admitido o archivo dañado; usa JPG, PNG o WebP"
    assert "JPG, PNG o WebP" in mensaje  # literal de la spec
    assert _contenido(tmp_path) == antes  # sin crear archivos
    ruta.unlink()  # el archivo quedó cerrado (en Windows, uno abierto no se borra)


# --- Imagen inexistente ----------------------------------------------------------


def test_imagen_inexistente_nombra_la_ruta(tmp_path):
    ruta = tmp_path / "fotos" / "no_esta.jpg"

    with pytest.raises(ErrorEntrada) as error:
        cargar_imagen(ruta)

    assert str(error.value) == PLANTILLA_IMAGEN_INEXISTENTE.format(ruta=ruta)
    assert str(ruta) in str(error.value)
    assert list(tmp_path.iterdir()) == []  # ni la carpeta ni el archivo


def test_una_carpeta_no_es_una_imagen(tmp_path):
    carpeta = tmp_path / "taza.jpg"
    carpeta.mkdir()

    with pytest.raises(ErrorEntrada) as error:
        cargar_imagen(carpeta)

    assert str(error.value) == PLANTILLA_IMAGEN_INEXISTENTE.format(ruta=carpeta)
    assert list(tmp_path.iterdir()) == [carpeta]


# --- Escenarios "Imagen muy grande" y "Límite exacto" ----------------------------


def test_imagen_muy_grande(guardar, tmp_path):
    # Dado una imagen de 8000×6000, queda de 4096×3072 y el aviso informa
    # "8000×6000 → 4096×3072".
    ruta = guardar(Image.new("RGB", (8000, 6000), (30, 120, 210)), "grande.jpg")
    antes = _contenido(tmp_path)

    cargada = cargar_imagen(ruta)

    assert cargada.rgb.shape == (3072, 4096, 3)
    assert cargada.tamano_original == (8000, 6000)
    assert cargada.avisos == (aviso_reduccion((8000, 6000), (4096, 3072)),)
    (aviso,) = cargada.avisos
    assert aviso.codigo == "reduccion"
    assert aviso.texto == "imagen reducida: 8000×6000 → 4096×3072"
    assert "8000×6000 → 4096×3072" in aviso.texto  # literal de la spec
    np.testing.assert_allclose(cargada.rgb[1536, 2048], (30, 120, 210), atol=4)
    assert _contenido(tmp_path) == antes


@pytest.mark.parametrize("tamano", [(4096, 2000), (2000, 4096), (4096, 4096), (4095, 10)])
def test_limite_exacto(archivo_imagen, tamano):
    # Dado una imagen de 4096×2000, no se redimensiona ni se emite aviso.
    ancho, alto = tamano
    pixeles = np.zeros((alto, ancho, 3), np.uint8)
    pixeles[::7, ::5] = (250, 10, 90)  # un patrón que un remuestreo alteraría
    ruta = archivo_imagen(pixeles, "limite.png")

    cargada = cargar_imagen(ruta)

    np.testing.assert_array_equal(cargada.rgb, pixeles)
    assert cargada.tamano_original == tamano
    assert cargada.avisos == ()


@pytest.mark.parametrize(
    ("tamano", "esperado"),
    [
        ((3000, 6000), (2048, 4096)),  # vertical
        ((4097, 10), (4096, 10)),  # 9,997… → 10
        ((5000, 3333), (4096, 2730)),  # 2730,3 → 2730
        ((8192, 5), (4096, 3)),  # 2,5 → 3: mitad hacia arriba, no al par como round()
        ((10000, 5), (4096, 2)),  # 2,048 → 2
        ((9000, 1), (4096, 1)),  # 0,46 → nunca menos de 1 px
        ((1, 9000), (1, 4096)),
    ],
)
def test_reduccion_conserva_la_relacion_de_aspecto(guardar, tamano, esperado):
    # Lado largo exactamente 4096 y lado corto redondeado (spec "Tamaño máximo").
    ruta = guardar(Image.new("RGB", tamano, (90, 90, 90)), "grande.png")

    cargada = cargar_imagen(ruta)

    ancho, alto = esperado
    assert cargada.rgb.shape == (alto, ancho, 3)
    assert max(ancho, alto) == LADO_MAX_ENTRADA
    assert cargada.tamano_original == tamano
    assert cargada.avisos == (aviso_reduccion(tamano, esperado),)


def test_la_reduccion_tambien_reduce_el_alfa(guardar):
    # "la imagen (y su alfa) MUST reducirse". Mitad izquierda roja y opaca, mitad
    # derecha verde y transparente: el verde no se mezcla en el borde, porque el
    # remuestreo se hace con el alfa premultiplicado.
    pixeles = np.zeros((100, 5000, 4), np.uint8)
    pixeles[:, :2500] = (*ROJO, 255)
    pixeles[:, 2500:] = (*VERDE, 0)
    ruta = guardar(Image.fromarray(pixeles), "recorte.png")

    cargada = cargar_imagen(ruta)

    assert cargada.rgb.shape == (82, 4096, 3)  # 100 · 4096 / 5000 = 81,92 → 82
    assert cargada.alfa is not None
    assert cargada.alfa.shape == (82, 4096)
    assert cargada.alfa.dtype == np.uint8
    assert (cargada.alfa[:, :2040] == 255).all()
    assert (cargada.alfa[:, 2056:] == 0).all()
    borde = cargada.alfa[0] > 0
    assert (cargada.rgb[0, borde, 1] == 0).all()  # ningún verde donde hay objeto
    assert cargada.avisos == (aviso_reduccion((5000, 100), (4096, 82)),)


# --- Modos de color: L y P → RGB o RGBA (spec "Formatos admitidos") --------------


def _paleta(colores: list[tuple[int, int, int]]) -> list[int]:
    plana = [canal for color in colores for canal in color]
    return plana + [0] * (768 - len(plana))


def _imagen_p(indices: np.ndarray, colores: list[tuple[int, int, int]]) -> Image.Image:
    imagen = Image.fromarray(indices.astype(np.uint8), "P")
    imagen.putpalette(_paleta(colores))
    return imagen


INDICES = np.array([[0, 1, 2], [2, 1, 0]])


def test_escala_de_grises_a_rgb(archivo_imagen):
    gris = np.array([[0, 100], [200, 255]], np.uint8)
    ruta = archivo_imagen(gris, "gris.png")

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is None
    np.testing.assert_array_equal(cargada.rgb, np.repeat(gris[..., None], 3, axis=2))


def test_escala_de_grises_con_transparencia_a_rgba(guardar):
    gris = np.array([[0, 100], [200, 255]], np.uint8)
    ruta = guardar(Image.fromarray(gris), "gris.png", transparency=100)

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is not None
    np.testing.assert_array_equal(cargada.alfa, [[255, 0], [255, 255]])
    np.testing.assert_array_equal(cargada.rgb[..., 0], gris)


def test_escala_de_grises_con_alfa_a_rgba(guardar):
    gris = np.array([[0, 100], [200, 255]], np.uint8)
    alfa = np.array([[255, 0], [128, 255]], np.uint8)
    ruta = guardar(Image.fromarray(np.dstack([gris, alfa]), "LA"), "gris_alfa.png")

    cargada = cargar_imagen(ruta)

    np.testing.assert_array_equal(cargada.alfa, alfa)
    np.testing.assert_array_equal(cargada.rgb[..., 1], gris)


def test_paleta_a_rgb(guardar):
    ruta = guardar(_imagen_p(INDICES, [ROJO, VERDE, AZUL]), "paleta.png")

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is None
    np.testing.assert_array_equal(cargada.rgb, np.array([ROJO, VERDE, AZUL])[INDICES])


def test_paleta_con_transparencia_a_rgba(guardar):
    ruta = guardar(_imagen_p(INDICES, [ROJO, VERDE, AZUL]), "paleta.png", transparency=1)

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is not None
    np.testing.assert_array_equal(cargada.alfa, np.where(INDICES == 1, 0, 255))
    np.testing.assert_array_equal(cargada.rgb, np.array([ROJO, VERDE, AZUL])[INDICES])


def test_rgba_opaco_conserva_el_alfa(archivo_imagen, imagen_sintetica):
    # Decidir si un alfa sin transparentes sirve es de segmentacion (RF-02), no de aquí.
    ruta = archivo_imagen(imagen_sintetica(80, 60, alfa="opaco"), "opaco.png")

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is not None
    assert (cargada.alfa == 255).all()


def test_rgba_con_circulo(archivo_imagen, imagen_sintetica):
    pixeles = imagen_sintetica(80, 60, alfa="circulo")
    ruta = archivo_imagen(pixeles, "circulo.webp", lossless=True)

    cargada = cargar_imagen(ruta)

    np.testing.assert_array_equal(cargada.alfa, pixeles[..., 3])
    visible = pixeles[..., 3] > 0
    np.testing.assert_array_equal(cargada.rgb[visible], pixeles[..., :3][visible])


def test_blanco_y_negro_a_rgb(guardar):
    bits = np.array([[True, False], [False, True]])
    ruta = guardar(Image.fromarray(bits), "bits.png")

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is None
    np.testing.assert_array_equal(cargada.rgb[..., 2], np.where(bits, 255, 0))


def test_cmyk_a_rgb(guardar):
    ruta = guardar(Image.new("CMYK", (8, 8), (0, 255, 255, 0)), "imprenta.jpg")

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is None
    np.testing.assert_allclose(cargada.rgb[4, 4], ROJO, atol=8)


def test_gris_de_16_bits_se_escala_y_no_se_recorta(guardar):
    # Pillow pasa I;16 a RGB recortando a 255: un gris medio quedaría blanco.
    niveles = np.array([[0, 257, 32896], [40000, 65278, 65535]], np.uint16)
    ruta = guardar(Image.fromarray(niveles), "gris16.png")

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is None
    np.testing.assert_array_equal(cargada.rgb[..., 0], [[0, 1, 128], [156, 254, 255]])


def test_gris_de_16_bits_con_transparencia(guardar):
    niveles = np.array([[0, 40000], [1000, 65535]], np.uint16)
    ruta = guardar(Image.fromarray(niveles), "gris16.png", transparency=40000)

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is not None
    np.testing.assert_array_equal(cargada.alfa, [[255, 0], [255, 255]])


# --- B2: orientación EXIF y primer cuadro ----------------------------------------


def _cuadrantes(ancho: int, alto: int) -> np.ndarray:
    """Arriba a la izquierda rojo; el resto, negro."""
    pixeles = np.zeros((alto, ancho, 3), np.uint8)
    pixeles[: alto // 2, : ancho // 2] = ROJO
    return pixeles


def _exif(orientacion: int) -> Image.Exif:
    exif = Image.Exif()
    exif[ORIENTACION] = orientacion
    return exif


@pytest.mark.parametrize(
    ("orientacion", "tamano", "esquina_roja"),
    [
        (1, (800, 600), "arriba_izquierda"),
        (3, (800, 600), "abajo_derecha"),  # girada 180°
        (6, (600, 800), "arriba_derecha"),  # girar 90° en sentido horario
        (8, (600, 800), "abajo_izquierda"),  # girar 90° en sentido antihorario
    ],
)
def test_aplica_la_orientacion_exif(guardar, orientacion, tamano, esquina_roja):
    ruta = guardar(
        Image.fromarray(_cuadrantes(800, 600)), "movil.jpg", exif=_exif(orientacion)
    )

    cargada = cargar_imagen(ruta)

    ancho, alto = tamano
    assert cargada.rgb.shape == (alto, ancho, 3)
    assert cargada.tamano_original == tamano
    fila = 10 if esquina_roja.startswith("arriba") else alto - 10
    columna = 10 if esquina_roja.endswith("izquierda") else ancho - 10
    np.testing.assert_allclose(cargada.rgb[fila, columna], ROJO, atol=8)
    np.testing.assert_allclose(cargada.rgb[alto - 1 - fila, ancho - 1 - columna], (0, 0, 0), atol=8)


def test_la_orientacion_va_antes_del_tope_de_tamano(guardar):
    # B2: se orienta antes de validar tamaños. Guardada en vertical (1000×5000) con
    # orientación 6, la foto es horizontal: 5000×1000 → 4096×819.
    ruta = guardar(Image.new("RGB", (1000, 5000), (90, 90, 90)), "movil.jpg", exif=_exif(6))

    cargada = cargar_imagen(ruta)

    assert cargada.rgb.shape == (819, 4096, 3)  # 1000 · 4096 / 5000 = 819,2 → 819
    assert cargada.tamano_original == (5000, 1000)
    assert cargada.avisos == (aviso_reduccion((5000, 1000), (4096, 819)),)


@pytest.mark.parametrize(
    ("nombre", "exif"),
    [
        ("exif_roto.webp", b"Exif\x00\x00no es TIFF"),  # Pillow: SyntaxError
        ("exif_roto.jpg", b"Exif\x00\x00no es TIFF"),
        ("exif_corto.jpg", b"Exif\x00\x00MM\x00*\x00\x00\x00\x08\xff\xff\x01"),
    ],
)
def test_exif_ilegible_no_rechaza_la_foto(guardar, nombre, exif):
    # Revisor: un EXIF dañado no invalida los píxeles; la foto queda sin rotar.
    ruta = guardar(Image.new("RGB", (40, 30), ROJO), nombre, exif=exif)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # Pillow: "Corrupt EXIF data"
        cargada = cargar_imagen(ruta)

    assert cargada.rgb.shape == (30, 40, 3)
    np.testing.assert_allclose(cargada.rgb[15, 20], ROJO, atol=8)


@pytest.mark.parametrize(
    ("nombre", "opciones"),
    [("animada.webp", {"lossless": True}), ("animada.png", {})],  # WebP animado y APNG
)
def test_imagen_animada_usa_el_primer_cuadro(guardar, nombre, opciones):
    primero = Image.new("RGB", (16, 12), ROJO)
    segundo = Image.new("RGB", (16, 12), AZUL)
    ruta = guardar(primero, nombre, save_all=True, append_images=[segundo], **opciones)

    cargada = cargar_imagen(ruta)

    assert cargada.rgb.shape == (12, 16, 3)
    assert (cargada.rgb == ROJO).all()


# --- B14: bombas de descompresión ------------------------------------------------


def test_bomba_de_descompresion_da_error_de_entrada(archivo_imagen, monkeypatch):
    # Pillow lanza DecompressionBombError por encima de 2 · MAX_IMAGE_PIXELS; se baja
    # el límite para no crear una imagen enorme.
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1_000)
    ruta = archivo_imagen(_ruido(100, 100), "bomba.png")  # 10 000 > 2 000 píxeles

    with pytest.raises(ErrorEntrada) as error:
        cargar_imagen(ruta)

    assert str(error.value) == PLANTILLA_IMAGEN_DEMASIADO_GRANDE.format(nombre="bomba.png")
    assert str(error.value) == "bomba.png: imagen demasiado grande para abrirla de forma segura"
    ruta.unlink()  # el archivo quedó cerrado


def test_la_advertencia_de_bomba_no_es_error(archivo_imagen, monkeypatch):
    # B14: entre MAX_IMAGE_PIXELS y el doble, Pillow solo advierte; se deja pasar.
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 4_000)
    ruta = archivo_imagen(_ruido(100, 50), "mediana.png")  # 5 000 píxeles

    with pytest.warns(Image.DecompressionBombWarning):
        cargada = cargar_imagen(ruta)

    assert cargada.rgb.shape == (50, 100, 3)


# --- Archivos y dependencias -----------------------------------------------------


def test_no_deja_el_archivo_abierto(archivo_imagen, imagen_sintetica):
    ruta = archivo_imagen(imagen_sintetica(80, 60), "foto.jpg")

    cargar_imagen(ruta)

    ruta.unlink()  # en Windows falla si quedó abierto


def test_rgb_y_alfa_son_arrays_contiguos_separados(archivo_imagen, imagen_sintetica):
    ruta = archivo_imagen(imagen_sintetica(80, 60, alfa="circulo"), "foto.png")

    cargada = cargar_imagen(ruta)

    assert cargada.alfa is not None
    assert cargada.rgb.flags.c_contiguous
    assert cargada.alfa.flags.c_contiguous
    assert not np.shares_memory(cargada.rgb, cargada.alfa)


def test_importar_entrada_no_carga_dependencias_pesadas():
    # En un proceso aparte, como tests/test_humo.py (RNF-05).
    codigo = (
        "import sys, conversor3d.entrada; "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == ""
