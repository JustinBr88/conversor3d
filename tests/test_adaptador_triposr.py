"""Adaptador de TripoSR sin pesos (tarea 3.5): ``cargar_triposr``, el respaldo de B12 y
``ReconstructorTripoSR`` sobre un modelo falso.

Specs: reconstruccion-3d (RF-03 "Pesos locales" y "Malla 360°", RNF-01, RNF-05); design
§3.2, §6.6 y B12. Ninguna prueba carga pesos: el modelo falso imita
``renderer.query_triplane`` con un campo analítico, y ``torch.load`` es un doble. La
corrida con los pesos reales está en ``tests/integracion/test_reconstruccion_real.py``.
"""

from __future__ import annotations

import hashlib
import pickle
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from conversor3d import reconstruccion
from conversor3d.errores import ErrorModelo
from conversor3d.isosuperficie import marching_cubes_skimage
from conversor3d.reconstruccion import (
    ROTACION_TRIPOSR,
    UMBRAL_DENSIDAD,
    Reconstructor,
    ReconstructorTripoSR,
    cargar_triposr,
)

ARCHIVOS_TRIPOSR = ("config.yaml", "model.ckpt", "dino-vitb16/config.json")

# NumPy 2.5 da por obsoleto un `ar.shape = …` de skimage 0.26.0, como en test_isosuperficie.
pytestmark = pytest.mark.filterwarnings(
    "ignore:Setting the shape on a NumPy array has been deprecated:DeprecationWarning"
)


@pytest.fixture(autouse=True)
def cache_limpia():
    """Cada prueba empieza y termina sin un modelo en la caché de ``cargar_triposr``."""
    cargar_triposr.cache_clear()
    yield
    cargar_triposr.cache_clear()


def _carpeta_modelos(base: Path, sin: str | None = None) -> Path:
    """``<base>/triposr/`` con los tres archivos de TripoSR vacíos, menos ``sin``."""
    for relativa in ARCHIVOS_TRIPOSR:
        if relativa != sin:
            ruta = base / "triposr" / relativa
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(b"")
    return base


# --- cargar_triposr: archivos y caché ----------------------------------------------


@pytest.mark.parametrize("faltante", ARCHIVOS_TRIPOSR)
def test_si_falta_un_archivo_falla_nombrando_la_ruta_sin_importar_torch(
    tmp_path, monkeypatch, faltante
):
    # Escenario "Pesos faltantes": falla antes de cargar nada, con la ruta esperada y el
    # comando para obtenerla. sys.modules["torch"] = None hace fallar "import torch".
    monkeypatch.setitem(sys.modules, "torch", None)
    base = _carpeta_modelos(tmp_path, sin=faltante)
    esperada = (base / "triposr" / faltante).resolve()

    with pytest.raises(ErrorModelo) as info:
        cargar_triposr(base, "cpu")

    assert str(info.value) == str(ErrorModelo.faltante(esperada))


def test_el_modelo_se_carga_una_sola_vez_por_carpeta_y_dispositivo(tmp_path, monkeypatch):
    construidos = []

    def construir_falso(base: Path, dispositivo: str) -> object:
        construidos.append((base, dispositivo))
        return SimpleNamespace(renderer=SimpleNamespace(cfg=SimpleNamespace(radius=0.87)))

    monkeypatch.setattr(reconstruccion, "_construir_tsr", construir_falso)
    base = _carpeta_modelos(tmp_path / "models")
    monkeypatch.chdir(tmp_path)

    primero = cargar_triposr(base, "cpu")
    segundo = cargar_triposr(Path("models"), "cpu")  # la misma carpeta, escrita relativa

    assert segundo is primero
    assert construidos == [(base.resolve(), "cpu")]
    assert isinstance(primero, Reconstructor)
    assert primero.dispositivo == "cpu"
    assert primero.rotacion_a_gltf is ROTACION_TRIPOSR


# --- Respaldo de B12: weights_only y SHA-256 ---------------------------------------


class _CargaFalsa:
    """Doble de ``torch.load``: registra cada llamada y falla con ``weights_only=True``
    si ``rechaza_weights_only``."""

    def __init__(self, rechaza_weights_only: bool) -> None:
        self.rechaza_weights_only = rechaza_weights_only
        self.llamadas: list[dict[str, Any]] = []

    def __call__(self, ruta: Path, **opciones: Any) -> dict[str, str]:
        self.llamadas.append({"ruta": ruta, **opciones})
        if opciones["weights_only"] and self.rechaza_weights_only:
            raise pickle.UnpicklingError("Weights only load failed")
        return {"peso": "valor"}


def _pesos_y_registro(tmp_path: Path, sha_registrado: str | None) -> tuple[Path, Path]:
    pesos = tmp_path / "model.ckpt"
    pesos.write_bytes(b"pesos de prueba")
    registro = tmp_path / "SHA256SUMS"
    lineas = ["0" * 64 + "  config.yaml"]
    if sha_registrado is not None:
        lineas.append(f"{sha_registrado}  model.ckpt")
    registro.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return pesos, registro


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def test_lee_los_pesos_con_weights_only_y_mmap_si_son_un_zip(tmp_path):
    # model.ckpt tiene el formato zip de torch.save: se mapea en lugar de copiarse.
    pesos, registro = _pesos_y_registro(tmp_path, sha_registrado=None)
    with zipfile.ZipFile(pesos, "w") as archivo:
        archivo.writestr("model/data.pkl", b"")
    cargar = _CargaFalsa(rechaza_weights_only=False)

    assert reconstruccion._leer_pesos(pesos, registro, cargar) == {"peso": "valor"}
    assert cargar.llamadas == [
        {"ruta": pesos, "map_location": "cpu", "weights_only": True, "mmap": True}
    ]


def test_con_el_formato_antiguo_de_torch_no_pide_mmap(tmp_path):
    # torch.load(mmap=True) lanza RuntimeError con el formato que no es zip.
    pesos, registro = _pesos_y_registro(tmp_path, sha_registrado=None)
    cargar = _CargaFalsa(rechaza_weights_only=False)

    reconstruccion._leer_pesos(pesos, registro, cargar)

    assert [llamada["mmap"] for llamada in cargar.llamadas] == [False]


def test_si_weights_only_falla_y_el_sha256_coincide_lee_sin_weights_only(tmp_path):
    pesos, registro = _pesos_y_registro(tmp_path, sha_registrado=None)
    registro.write_text(f"{_sha(pesos).upper()} *model.ckpt\n", encoding="utf-8")  # modo binario
    cargar = _CargaFalsa(rechaza_weights_only=True)

    assert reconstruccion._leer_pesos(pesos, registro, cargar) == {"peso": "valor"}
    assert [llamada["weights_only"] for llamada in cargar.llamadas] == [True, False]


@pytest.mark.parametrize(
    "registro_existe", [pytest.param(True, id="sha-distinto"), pytest.param(False, id="sin-registro")]
)
def test_si_weights_only_falla_y_el_sha256_no_coincide_no_ejecuta_el_pickle(
    tmp_path, registro_existe
):
    pesos, registro = _pesos_y_registro(tmp_path, sha_registrado="a" * 64)
    if not registro_existe:
        registro.unlink()
    cargar = _CargaFalsa(rechaza_weights_only=True)

    with pytest.raises(ErrorModelo) as info:
        reconstruccion._leer_pesos(pesos, registro, cargar)

    assert str(info.value) == str(ErrorModelo.sha256_distinto(pesos))
    assert [llamada["weights_only"] for llamada in cargar.llamadas] == [True]


def test_si_el_registro_no_nombra_el_archivo_no_ejecuta_el_pickle(tmp_path):
    pesos, registro = _pesos_y_registro(tmp_path, sha_registrado=None)  # solo config.yaml
    cargar = _CargaFalsa(rechaza_weights_only=True)

    with pytest.raises(ErrorModelo):
        reconstruccion._leer_pesos(pesos, registro, cargar)
    assert len(cargar.llamadas) == 1


def test_otros_errores_de_lectura_no_activan_el_respaldo(tmp_path):
    pesos, registro = _pesos_y_registro(tmp_path, sha_registrado=None)
    llamadas = []

    def cargar(ruta: Path, **opciones: Any) -> dict[str, str]:
        llamadas.append(opciones)
        raise RuntimeError("PytorchStreamReader failed reading zip archive")

    with pytest.raises(RuntimeError, match="zip archive"):
        reconstruccion._leer_pesos(pesos, registro, cargar)
    assert len(llamadas) == 1


def test_el_registro_versionado_tiene_el_sha256_de_model_ckpt():
    # El ancla del respaldo es el SHA256SUMS del repo (tarea 3.3), no uno junto a los pesos.
    sha = reconstruccion._sha256_registrado(reconstruccion.REGISTRO_SHA256_TRIPOSR, "model.ckpt")
    assert sha is not None and len(sha) == 64


# --- ReconstructorTripoSR sobre un modelo falso ------------------------------------

RADIO = 0.87
SEMIEJES = (0.6, 0.4, 0.25)  # elipsoide: cada eje con su medida, para detectar permutaciones


class _RendererFalso:
    """Imita ``TriplaneNeRFRenderer.query_triplane``: un campo analítico en vez de la red.

    Densidad: ``UMBRAL + 50·(1 − Σ (pᵢ/sᵢ)²)``, que supera el umbral dentro del elipsoide de
    ``SEMIEJES``. Color: la posición llevada de [−radio, radio] a [0, 1]. Como el real,
    devuelve cada salida con la forma ``(*entrada, canales)``.
    """

    def __init__(self) -> None:
        self.cfg = SimpleNamespace(radius=RADIO)
        self.consultas: list[tuple[int, ...]] = []

    def query_triplane(self, decoder: object, posiciones: Any, triplano: Any) -> dict[str, Any]:
        import torch

        self.consultas.append(tuple(posiciones.shape))
        semiejes = torch.tensor(SEMIEJES, dtype=posiciones.dtype)
        dentro = 1 - ((posiciones / semiejes) ** 2).sum(dim=-1, keepdim=True)
        return {
            "density_act": UMBRAL_DENSIDAD + 50 * dentro,
            "color": ((posiciones + RADIO) / (2 * RADIO)).clamp(0, 1),
        }


class _ModeloFalso:
    """Imita lo que el adaptador usa de ``TSR``: ``renderer``, ``decoder`` y la llamada."""

    def __init__(self) -> None:
        self.renderer = _RendererFalso()
        self.decoder = object()
        self.llamadas: list[tuple[list[np.ndarray], str]] = []

    def __call__(self, imagenes: list[np.ndarray], device: str) -> Any:
        import torch

        self.llamadas.append((imagenes, device))
        return torch.zeros(len(imagenes), 3, 2, 4, 4)  # (B, planos, canales, alto, ancho)


@pytest.fixture
def adaptador() -> ReconstructorTripoSR:
    return ReconstructorTripoSR(_ModeloFalso(), "cpu", marching_cubes_skimage)


def _imagen_preparada() -> np.ndarray:
    return np.full((512, 512, 3), 128, np.uint8)


def test_codificar_pasa_la_imagen_al_modelo_y_devuelve_una_escena(adaptador):
    imagen = _imagen_preparada()

    escena = adaptador.codificar(imagen)

    (imagenes, dispositivo), = adaptador._modelo.llamadas
    assert dispositivo == "cpu"
    assert len(imagenes) == 1 and imagenes[0] is imagen
    assert tuple(reconstruccion._triplanos(escena).shape) == (3, 2, 4, 4)


@pytest.mark.parametrize(
    "imagen",
    [
        pytest.param(np.zeros((256, 256, 3), np.uint8), id="otro-tamano"),
        pytest.param(np.zeros((512, 512, 4), np.uint8), id="con-alfa"),
        pytest.param(np.zeros((512, 512, 3), np.float32), id="float"),
    ],
)
def test_codificar_rechaza_una_imagen_que_no_es_la_preparada(adaptador, imagen):
    with pytest.raises(ValueError, match="512"):
        adaptador.codificar(imagen)
    assert adaptador._modelo.llamadas == []


def test_extraer_malla_respeta_los_ejes_y_el_tamano_del_objeto(adaptador):
    resolucion = 64
    paso = 2 * RADIO / (resolucion - 1)

    malla = adaptador.extraer_malla(adaptador.codificar(_imagen_preparada()), resolucion)

    assert malla.vertices.dtype == np.float64 and malla.caras.dtype == np.int64
    assert len(malla.caras) > 0
    extension = malla.vertices.max(axis=0) - malla.vertices.min(axis=0)
    np.testing.assert_allclose(extension, 2 * np.array(SEMIEJES), atol=2 * paso)
    np.testing.assert_allclose(malla.vertices.mean(axis=0), 0, atol=paso)


def test_extraer_malla_deja_las_caras_hacia_afuera(adaptador):
    malla = adaptador.extraer_malla(adaptador.codificar(_imagen_preparada()), 48)

    v0, v1, v2 = (malla.vertices[malla.caras[:, i]] for i in range(3))
    volumen_con_signo = np.einsum("ij,ij->i", v0, np.cross(v1, v2)).sum() / 6
    esperado = 4 / 3 * np.pi * np.prod(SEMIEJES)
    assert volumen_con_signo == pytest.approx(esperado, rel=0.05)


def test_extraer_malla_consulta_de_a_un_corte_en_x(adaptador):
    resolucion = 16

    adaptador.extraer_malla(adaptador.codificar(_imagen_preparada()), resolucion)

    assert adaptador._modelo.renderer.consultas == [(resolucion, resolucion, 3)] * resolucion


def test_extraer_malla_sin_superficie_devuelve_una_malla_vacia(adaptador, monkeypatch):
    # El pipeline la convierte en "la reconstrucción no produjo geometría" (spec).
    monkeypatch.setattr(reconstruccion, "UMBRAL_DENSIDAD", 1e9)

    malla = adaptador.extraer_malla(adaptador.codificar(_imagen_preparada()), 16)

    assert malla.vertices.shape == (0, 3) and malla.caras.shape == (0, 3)


def test_consultar_color_devuelve_el_campo_por_lotes(adaptador, monkeypatch):
    monkeypatch.setattr(reconstruccion, "PUNTOS_POR_CONSULTA_COLOR", 7)
    puntos = np.random.default_rng(0).uniform(-RADIO, RADIO, (20, 3))

    colores = adaptador.consultar_color(adaptador.codificar(_imagen_preparada()), puntos)

    assert colores.dtype == np.float32 and colores.shape == (20, 3)
    np.testing.assert_allclose(colores, (puntos + RADIO) / (2 * RADIO), atol=1e-6)
    assert [forma[0] for forma in adaptador._modelo.renderer.consultas] == [7, 7, 6]


def test_consultar_color_sin_puntos_no_consulta(adaptador):
    colores = adaptador.consultar_color(
        adaptador.codificar(_imagen_preparada()), np.empty((0, 3))
    )

    assert colores.shape == (0, 3) and colores.dtype == np.float32
    assert adaptador._modelo.renderer.consultas == []


def test_consultar_color_rechaza_puntos_mal_formados(adaptador):
    with pytest.raises(ValueError, match=r"\(K, 3\)"):
        adaptador.consultar_color(adaptador.codificar(_imagen_preparada()), np.zeros((4, 2)))


def test_liberar_suelta_la_escena_y_es_idempotente(adaptador):
    escena = adaptador.codificar(_imagen_preparada())

    adaptador.liberar(escena)
    adaptador.liberar(escena)

    with pytest.raises(ValueError, match="liberó"):
        adaptador.extraer_malla(escena, 16)
    with pytest.raises(ValueError, match="liberó"):
        adaptador.consultar_color(escena, np.zeros((1, 3)))


def test_una_escena_ajena_se_rechaza(adaptador):
    with pytest.raises(TypeError, match="TripoSR"):
        adaptador.extraer_malla(object(), 16)
    with pytest.raises(TypeError, match="TripoSR"):
        adaptador.liberar(object())


def test_el_adaptador_cumple_el_contrato(adaptador):
    assert isinstance(adaptador, Reconstructor)
    assert adaptador.rotacion_a_gltf is ROTACION_TRIPOSR
    assert adaptador.radio == pytest.approx(RADIO)
