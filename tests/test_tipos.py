"""Modelo de datos: parámetros, rangos, constantes y tipos (tarea 2.1, design §2)."""

import dataclasses
import datetime as dt
import subprocess
import sys
from pathlib import Path
from typing import get_args

import numpy as np
import pytest

from conversor3d import tipos
from conversor3d.tipos import (
    ETAPAS,
    RANGOS,
    ArchivoModelo,
    Archivos,
    Dispositivo,
    EstadoModelos,
    Etapa,
    ImagenCargada,
    Intervalo,
    Malla,
    Medicion,
    ModeloFinal,
    Parametros,
    Preparacion,
    Resultado,
    Similitud,
    Tiempos,
    texto_rango,
)

PESADAS = ("torch", "gradio", "mcp", "rembg", "transformers")


def test_parametros_por_defecto():
    # tasks.md 2.1, "Hecho": 20 000 / 1024 / 1,0 / 256.
    p = Parametros()
    assert (p.triangulos, p.textura, p.dimension_max, p.mc_resolucion) == (20_000, 1024, 1.0, 256)
    assert isinstance(p.dimension_max, float)


def test_parametros_es_inmutable():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Parametros().triangulos = 500  # type: ignore[misc]


def test_rangos_cubren_cada_campo_en_el_orden_de_validacion():
    assert list(RANGOS) == [campo.name for campo in dataclasses.fields(Parametros)]


def test_rangos_como_en_el_diseno():
    assert RANGOS["triangulos"] == (1_000, 100_000)
    assert RANGOS["textura"] == (512, 1024, 2048)
    assert RANGOS["dimension_max"] == (0.01, 100.0)
    assert RANGOS["mc_resolucion"] == (64, 512)
    intervalos = [campo for campo, rango in RANGOS.items() if isinstance(rango, Intervalo)]
    assert intervalos == ["triangulos", "dimension_max", "mc_resolucion"]


def test_rangos_no_se_pueden_modificar():
    with pytest.raises(TypeError):
        RANGOS["triangulos"] = Intervalo(1, 2)  # type: ignore[index]


def test_los_valores_por_defecto_estan_dentro_de_los_rangos():
    p = Parametros()
    for campo, rango in RANGOS.items():
        valor = getattr(p, campo)
        if isinstance(rango, Intervalo):
            assert rango.minimo <= valor <= rango.maximo
        else:
            assert valor in rango


@pytest.mark.parametrize(
    ("campo", "texto"),
    [
        ("triangulos", "1000–100000"),
        ("textura", "512, 1024 o 2048"),
        ("dimension_max", "0.01–100"),
        ("mc_resolucion", "64–512"),
    ],
)
def test_texto_rango_con_punto_decimal_y_sin_separador_de_miles(campo, texto):
    assert texto_rango(campo) == texto


def test_constantes():
    assert tipos.LADO_MAX_ENTRADA == 4096
    assert tipos.LADO_PREPARADA == 512
    assert tipos.PROPORCION_OBJETO == 0.85
    assert tipos.GRIS_FONDO == 128
    assert tipos.UMBRAL_ALFA == 128
    assert tipos.AREA_MIN_OBJETO == 0.001
    assert tipos.AREA_MIN_COMPONENTE == 0.01
    assert tipos.CARAS_MIN_COMPONENTE == 0.01
    assert tipos.AREA_DEGENERADA == 1e-12
    assert tipos.TOLERANCIA_TRIANGULOS == 0.10


def test_etapas_en_orden_y_coinciden_con_el_literal():
    assert ETAPAS == ("recorte", "reconstruccion", "simplificacion", "horneado", "exportacion")
    assert ETAPAS == get_args(Etapa)
    assert get_args(Dispositivo) == ("cuda", "cpu")


def _arrays_de_ejemplo():
    vertices = np.zeros((3, 3), np.float64)
    caras = np.array([[0, 1, 2]], np.int64)
    return [
        ImagenCargada(np.zeros((4, 4, 3), np.uint8), None, "foto", (4, 4)),
        Preparacion(np.zeros((512, 512, 3), np.uint8), np.zeros((4, 4), bool), "foto", (), 0.1),
        Malla(vertices, caras),
        Similitud(np.eye(3), 1.0, np.zeros(3)),
        ModeloFinal(
            vertices.astype(np.float32),
            vertices.astype(np.float32),
            np.zeros((3, 2), np.float32),
            caras.astype(np.uint32),
            np.zeros((8, 8, 3), np.uint8),
        ),
    ]


@pytest.mark.parametrize("objeto", _arrays_de_ejemplo(), ids=lambda o: type(o).__name__)
def test_los_tipos_con_arrays_se_comparan_por_identidad(objeto):
    # Con la igualdad que genera dataclass, == entre arrays haría fallar la comparación.
    copia = dataclasses.replace(objeto)
    assert objeto == objeto
    assert objeto != copia
    assert isinstance(hash(objeto), int)
    with pytest.raises(dataclasses.FrozenInstanceError):
        objeto.nombre = "otro"  # type: ignore[misc]


def test_imagen_cargada_sin_avisos_por_defecto():
    imagen = ImagenCargada(np.zeros((2, 2, 3), np.uint8), None, "foto", (2, 2))
    assert imagen.avisos == ()


def test_resultado_se_compara_por_valor():
    def resultado():
        archivos = Archivos(*(Path(f"/salida/foto.{ext}") for ext in ("glb", "obj", "mtl", "png")))
        tiempos = Tiempos(1.0, 0.0, 2.0, 3.0, 4.0, 5.0, 15.0)
        return Resultado("foto", archivos, 20_000, (0.5, 1.0, 0.25), "cpu", tiempos, ())

    assert resultado() == resultado()
    assert hash(resultado()) == hash(resultado())


def test_medicion_guarda_parametros_y_tiempos():
    tiempos = Tiempos(1.0, 0.0, 2.0, 3.0, 4.0, 5.0, 15.0)
    medicion = Medicion(
        "i7-1165G7", dt.date(2026, 12, 5), "cpu", "frio", 3, tiempos, 1, None, Parametros(), True
    )
    assert medicion.parametros == Parametros()
    assert medicion.pico_vram_bytes is None


def test_estado_modelos_lista_los_faltantes_en_orden():
    base = Path("/modelos")
    archivos = (
        ArchivoModelo("triposr", base / "triposr" / "config.yaml", True),
        ArchivoModelo("triposr", base / "triposr" / "model.ckpt", False),
        ArchivoModelo("triposr", base / "triposr" / "dino-vitb16" / "config.json", True),
        ArchivoModelo("rembg", base / "rembg" / "u2net.onnx", False),
    )
    estado = EstadoModelos(base, archivos)
    assert estado.faltantes == (archivos[1], archivos[3])
    assert EstadoModelos(base, archivos[:1]).faltantes == ()


def test_importar_tipos_y_errores_no_carga_dependencias_pesadas():
    # En un proceso aparte, como tests/test_humo.py (RNF-05).
    codigo = (
        "import sys, conversor3d.tipos, conversor3d.errores; "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == ""
