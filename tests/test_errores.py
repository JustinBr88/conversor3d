"""Errores y avisos: jerarquía y textos únicos (tarea 2.1, design §2.4 y §2.5).

Los textos esperados se copian literalmente de design §2.4–§2.5 y de las specs: si
alguien cambia una plantilla, esta prueba falla.
"""

import pickle
from pathlib import Path
from typing import get_args

import pytest

from conversor3d import errores
from conversor3d.errores import (
    ErrorConversor,
    ErrorEntrada,
    ErrorGeometriaVacia,
    ErrorInterno,
    ErrorMemoria,
    ErrorModelo,
    ErrorParametro,
    ErrorSalida,
    ErrorSinObjeto,
    aviso_cpu,
    aviso_pocos_triangulos,
    aviso_reduccion,
    aviso_varios_objetos,
    mensaje_error_inesperado,
)
from conversor3d.tipos import Aviso, CodigoAviso

RUTA = Path("models") / "triposr" / "model.ckpt"

# Un ejemplo de cada error de la tabla de design §2.5, con su mensaje esperado.
CASOS_ERROR = [
    (
        ErrorParametro.fuera_de_rango("triangulos", 500),
        ErrorParametro,
        "triangulos fuera de rango: 500; valores válidos: 1000–100000",
    ),
    (
        ErrorEntrada.no_existe(Path("fotos") / "taza.jpg"),
        ErrorEntrada,
        f"no existe la imagen: {Path('fotos') / 'taza.jpg'}",
    ),
    (
        ErrorEntrada.formato_no_admitido("dibujo"),
        ErrorEntrada,
        "dibujo: formato no admitido o archivo dañado; usa JPG, PNG o WebP",
    ),
    (
        ErrorEntrada.demasiado_grande("enorme"),
        ErrorEntrada,
        "enorme: imagen demasiado grande para abrirla de forma segura",
    ),
    (ErrorSinObjeto(), ErrorSinObjeto, "no se encontró un objeto en la foto"),
    (
        ErrorModelo.faltante(RUTA),
        ErrorModelo,
        f"falta el archivo de modelo {RUTA}; descárgalo con: "
        "uv run python scripts/obtener_modelos.py",
    ),
    (
        ErrorModelo.sha256_distinto(RUTA),
        ErrorModelo,
        f"el archivo de modelo {RUTA} no coincide con SHA256SUMS; vuelve a descargarlo con: "
        "uv run python scripts/obtener_modelos.py",
    ),
    (ErrorGeometriaVacia(), ErrorGeometriaVacia, "la reconstrucción no produjo geometría"),
    (
        ErrorMemoria.en("cuda"),
        ErrorMemoria,
        "memoria insuficiente en cuda: baja --mc-resolucion o la textura, "
        "o cierra otros programas",
    ),
    (
        ErrorSalida.no_escribible(Path("salida"), "acceso denegado"),
        ErrorSalida,
        f"no se puede escribir en {Path('salida')}: acceso denegado",
    ),
    (
        ErrorInterno.con_detalle("validación final"),
        ErrorInterno,
        "error interno (validación final)",
    ),
]
IDS_ERROR = [
    "parametro",
    "imagen_inexistente",
    "formato",
    "demasiado_grande",
    "sin_objeto",
    "modelo_faltante",
    "modelo_sha256",
    "geometria_vacia",
    "memoria",
    "salida",
    "interno",
]


@pytest.mark.parametrize(("error", "clase", "mensaje"), CASOS_ERROR, ids=IDS_ERROR)
def test_cada_error_es_un_error_conversor_y_str_es_su_mensaje(error, clase, mensaje):
    assert type(error) is clase
    assert isinstance(error, ErrorConversor)
    assert error.mensaje == mensaje
    assert str(error) == error.mensaje


@pytest.mark.parametrize(("error", "clase", "mensaje"), CASOS_ERROR, ids=IDS_ERROR)
def test_cada_error_sobrevive_a_pickle(error, clase, mensaje):
    copia = pickle.loads(pickle.dumps(error))
    assert type(copia) is clase
    assert str(copia) == copia.mensaje == mensaje


PLANTILLAS_DE_ERROR = [
    nombre
    for nombre in dir(errores)
    if nombre.startswith(("PLANTILLA_", "MENSAJE_")) and "AVISO" not in nombre
]


@pytest.mark.parametrize("constante", PLANTILLAS_DE_ERROR)
def test_las_plantillas_de_error_empiezan_en_minuscula(constante):
    # Cada puerta les antepone algo ("error: " en la CLI); la web pone la mayúscula.
    # Las que empiezan con "{nombre}: " siguen en minúscula después del nombre.
    texto = getattr(errores, constante).removeprefix("{nombre}: ")
    assert texto[0].islower() or texto.startswith("{")


def test_hay_once_plantillas_de_error():
    assert len(PLANTILLAS_DE_ERROR) == 11


def test_la_jerarquia_es_la_del_modelo_de_datos():
    subclases = {
        ErrorParametro,
        ErrorEntrada,
        ErrorSinObjeto,
        ErrorModelo,
        ErrorGeometriaVacia,
        ErrorMemoria,
        ErrorSalida,
        ErrorInterno,
    }
    assert set(ErrorConversor.__subclasses__()) == subclases
    assert issubclass(ErrorConversor, Exception)


@pytest.mark.parametrize("clase", ErrorConversor.__subclasses__())
def test_str_es_el_mensaje_con_cualquier_texto(clase):
    error = clase("un mensaje cualquiera")
    assert str(error) == error.mensaje == "un mensaje cualquiera"


@pytest.mark.parametrize(
    ("campo", "valor", "mensaje"),
    [
        ("triangulos", 500, "triangulos fuera de rango: 500; valores válidos: 1000–100000"),
        ("triangulos", 200_000, "triangulos fuera de rango: 200000; valores válidos: 1000–100000"),
        ("textura", 300, "textura fuera de rango: 300; valores válidos: 512, 1024 o 2048"),
        ("dimension_max", 0.0, "dimension_max fuera de rango: 0.0; valores válidos: 0.01–100"),
        ("mc_resolucion", 16, "mc_resolucion fuera de rango: 16; valores válidos: 64–512"),
    ],
)
def test_error_parametro_nombra_el_rango_valido(campo, valor, mensaje):
    # Casos de la spec cli ("Rango inválido") y de postproceso-utilizable.
    assert str(ErrorParametro.fuera_de_rango(campo, valor)) == mensaje


def test_formato_no_admitido_nombra_los_formatos():
    assert "JPG, PNG o WebP" in str(ErrorEntrada.formato_no_admitido("falso"))


def test_error_inesperado_da_error_interno_con_el_tipo():
    assert mensaje_error_inesperado(ValueError("detalle privado")) == "error interno (ValueError)"
    assert mensaje_error_inesperado(KeyError("x")) == "error interno (KeyError)"


@pytest.mark.parametrize(
    ("constante", "texto"),
    [
        ("PLANTILLA_PARAMETRO", "{campo} fuera de rango: {valor}; valores válidos: {rango}"),
        ("PLANTILLA_IMAGEN_INEXISTENTE", "no existe la imagen: {ruta}"),
        (
            "PLANTILLA_FORMATO_NO_ADMITIDO",
            "{nombre}: formato no admitido o archivo dañado; usa JPG, PNG o WebP",
        ),
        (
            "PLANTILLA_IMAGEN_DEMASIADO_GRANDE",
            "{nombre}: imagen demasiado grande para abrirla de forma segura",
        ),
        ("MENSAJE_SIN_OBJETO", "no se encontró un objeto en la foto"),
        (
            "PLANTILLA_MODELO_FALTANTE",
            "falta el archivo de modelo {ruta}; descárgalo con: "
            "uv run python scripts/obtener_modelos.py",
        ),
        ("MENSAJE_GEOMETRIA_VACIA", "la reconstrucción no produjo geometría"),
        (
            "PLANTILLA_MEMORIA",
            "memoria insuficiente en {dispositivo}: baja --mc-resolucion o la textura, "
            "o cierra otros programas",
        ),
        ("PLANTILLA_SALIDA", "no se puede escribir en {ruta}: {causa}"),
        ("PLANTILLA_INTERNO", "error interno ({detalle})"),
        (
            "TEXTO_AVISO_CPU",
            "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos",
        ),
        ("TEXTO_AVISO_VARIOS_OBJETOS", "varios objetos en la foto: se tratan como uno solo"),
    ],
)
def test_las_plantillas_coinciden_con_el_diseno(constante, texto):
    assert getattr(errores, constante) == texto


def test_aviso_cpu_es_literal_de_la_spec():
    # spec reconstruccion-3d, "Elección de dispositivo (RF-10)".
    aviso = aviso_cpu()
    assert aviso == Aviso(
        "cpu", "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos"
    )


@pytest.mark.parametrize(
    ("original", "nuevo", "texto"),
    [
        ((8000, 6000), (4096, 3072), "imagen reducida: 8000×6000 → 4096×3072"),
        ((6000, 4000), (4096, 2731), "imagen reducida: 6000×4000 → 4096×2731"),
    ],
)
def test_aviso_reduccion_informa_ambos_tamanos(original, nuevo, texto):
    # Escenarios "Imagen muy grande" (entrada-imagen e interfaz-web).
    assert aviso_reduccion(original, nuevo) == Aviso("reduccion", texto)


def test_aviso_varios_objetos():
    assert aviso_varios_objetos() == Aviso(
        "varios_objetos", "varios objetos en la foto: se tratan como uno solo"
    )


def test_aviso_pocos_triangulos_dice_la_cantidad_real():
    # Escenario "Objetivo mayor que la malla" (postproceso-utilizable).
    assert aviso_pocos_triangulos(5120, 20_000) == Aviso(
        "pocos_triangulos",
        "la malla tiene 5120 triángulos, menos que el objetivo (20000); no se simplifica",
    )


def test_hay_una_fabrica_por_codigo_de_aviso():
    avisos = [
        aviso_cpu(),
        aviso_reduccion((5000, 100), (4096, 82)),
        aviso_varios_objetos(),
        aviso_pocos_triangulos(10, 20),
    ]
    assert [aviso.codigo for aviso in avisos] == list(get_args(CodigoAviso))
