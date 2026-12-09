"""Contratos de reconstrucción (tarea 3.4): ``Reconstructor``, ``ROTACION_TRIPOSR``,
``elegir_dispositivo`` y ``es_error_memoria``.

Specs: reconstruccion-3d (RF-03, RF-10 "Con CUDA" y "Sin GPU", RNF-03 "Sin memoria en
GPU"); design §3.2, §6.3 y §6.6. Ninguna prueba carga pesos: ``cargar_triposr`` es de la
tarea 3.5.
"""

import subprocess
import sys
import types
from typing import Final

import numpy as np
import pytest

from conversor3d.errores import aviso_cpu
from conversor3d.reconstruccion import (
    ROTACION_TRIPOSR,
    Reconstructor,
    dispositivo_sin_memoria,
    elegir_dispositivo,
    es_error_memoria,
)
from conversor3d.tipos import Aviso, Malla

PESADAS = ("torch", "tsr", "gradio", "mcp", "rembg", "transformers", "onnxruntime")

# Literal de la spec reconstruccion-3d, RF-10: la prueba lo fija a propósito, así un
# cambio en errores.py no puede mover el texto sin que alguien lo note.
TEXTO_CPU: Final = "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos"


# --- elegir_dispositivo (RF-10) ----------------------------------------------------


def test_con_cuda_se_usa_cuda_y_no_se_emite_el_aviso():
    # Escenario "Con CUDA" de la spec.
    dispositivo, avisos = elegir_dispositivo(lambda: True)

    assert dispositivo == "cuda"
    assert avisos == ()


def test_sin_gpu_se_usa_cpu_y_se_emite_el_aviso_literal():
    # Escenario "Sin GPU" de la spec.
    dispositivo, avisos = elegir_dispositivo(lambda: False)

    assert dispositivo == "cpu"
    assert avisos == (Aviso("cpu", TEXTO_CPU),)


def test_el_aviso_de_cpu_es_el_de_errores():
    # Un solo texto para las tres puertas: la fábrica de errores.py (design §2.4).
    _, avisos = elegir_dispositivo(lambda: False)

    assert avisos == (aviso_cpu(),)


def test_elegir_dispositivo_pregunta_una_sola_vez():
    llamadas = []

    def cuda_disponible() -> bool:
        llamadas.append(1)
        return True

    elegir_dispositivo(cuda_disponible)

    assert len(llamadas) == 1


def test_con_la_sonda_inyectada_no_hace_falta_torch(monkeypatch):
    # sys.modules["torch"] = None hace fallar cualquier "import torch" (como en
    # test_segmentacion). Con la sonda inyectada, elegir_dispositivo no debe ni intentarlo.
    monkeypatch.setitem(sys.modules, "torch", None)

    assert elegir_dispositivo(lambda: True) == ("cuda", ())
    assert elegir_dispositivo(lambda: False) == ("cpu", (aviso_cpu(),))


@pytest.mark.parametrize(
    ("hay_cuda", "esperado"),
    [(True, ("cuda", ())), (False, ("cpu", (aviso_cpu(),)))],
)
def test_sin_argumento_pregunta_a_torch_sin_importarlo_arriba(monkeypatch, hay_cuda, esperado):
    # El valor por defecto es torch.cuda.is_available (design §6.6), importado adentro de
    # la función. Se prueba con un torch falso en sys.modules: no se carga el real.
    torch_falso = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: hay_cuda))
    monkeypatch.setitem(sys.modules, "torch", torch_falso)

    assert elegir_dispositivo() == esperado


def test_la_eleccion_no_se_puede_forzar():
    # RF-10: "La elección es automática (no se puede forzar)". La firma solo admite la
    # sonda de CUDA, no un nombre de dispositivo.
    with pytest.raises(TypeError):
        elegir_dispositivo(lambda: False, dispositivo="cuda")  # type: ignore[call-arg]


# --- es_error_memoria (RNF-03, design §6.6) ----------------------------------------

# Mensajes de torch. El de CPU en Windows se verificó el 2026-12-06 con torch 2.15.0+cpu
# (torch.empty de 16 TiB): es un RuntimeError, no torch.OutOfMemoryError, y no dice
# "out of memory". Los demás salen de design §6.6; el de CPU en Linux sigue sin verificar.
MENSAJE_CUDA = "CUDA out of memory. Tried to allocate 2.00 GiB (GPU 0; 6.00 GiB total capacity)"
MENSAJE_CPU_WINDOWS = (
    "[enforce fail at alloc_cpu.cpp:117] data. DefaultCPUAllocator: not enough memory: "
    "you tried to allocate 17592186044416 bytes."
)
MENSAJE_CPU_LINUX = (
    "[enforce fail at alloc_cpu.cpp:114] data. DefaultCPUAllocator: can't allocate memory: "
    "you tried to allocate 17592186044416 bytes. Error code 12 (Cannot allocate memory)"
)


class _OOMFalso(Exception):
    """Doble de ``torch.cuda.OutOfMemoryError``: sin RuntimeError ni mensaje a propósito,
    para que solo lo pueda reconocer la clase."""


def test_reconoce_memoria_error():
    assert es_error_memoria(MemoryError())


def test_reconoce_una_subclase_de_memoria_error():
    # NumPy lanza una subclase de MemoryError cuando no puede reservar un arreglo.
    with pytest.raises(MemoryError) as info:
        np.empty(2**60, dtype=np.uint8)  # 1 EiB: ninguna máquina lo tiene

    assert es_error_memoria(info.value)


def test_reconoce_torch_cuda_out_of_memory_error_por_su_clase(monkeypatch):
    torch_falso = types.SimpleNamespace(cuda=types.SimpleNamespace(OutOfMemoryError=_OOMFalso))
    monkeypatch.setitem(sys.modules, "torch", torch_falso)

    assert es_error_memoria(_OOMFalso())  # sin mensaje: solo la clase lo delata


def test_la_clase_real_de_torch_existe_donde_la_busca_es_error_memoria():
    # Si una versión nueva de torch moviera OutOfMemoryError, la prueba de arriba (con un
    # torch falso) seguiría en verde y el reconocimiento por clase quedaría muerto.
    torch = pytest.importorskip("torch")

    assert es_error_memoria(torch.cuda.OutOfMemoryError())  # sin mensaje: solo la clase


@pytest.mark.parametrize(
    "mensaje",
    [
        pytest.param(MENSAJE_CUDA, id="cuda"),
        pytest.param(MENSAJE_CPU_WINDOWS, id="cpu-windows-verificado"),
        pytest.param(MENSAJE_CPU_LINUX, id="cpu-linux-sin-verificar"),
        pytest.param("CUDA OUT OF MEMORY", id="mayusculas"),
    ],
)
def test_reconoce_runtime_error_con_los_textos_de_memoria(mensaje):
    assert es_error_memoria(RuntimeError(mensaje))


@pytest.mark.parametrize(
    "exc",
    [
        pytest.param(RuntimeError("Expected tensors on the same device"), id="otro-runtime"),
        pytest.param(RuntimeError(), id="runtime-vacio"),
        pytest.param(ValueError("out of memory"), id="valueerror-con-el-texto"),
        pytest.param(OSError("not enough memory"), id="oserror-con-el-texto"),
        pytest.param(KeyError("out of memory"), id="keyerror-con-el-texto"),
        pytest.param(Exception("can't allocate memory"), id="exception-con-el-texto"),
        pytest.param(KeyboardInterrupt(), id="keyboardinterrupt"),
    ],
)
def test_no_confunde_otros_errores_con_falta_de_memoria(exc):
    # "completar" captura lo que es_error_memoria reconoce y lo vuelve ErrorMemoria: un
    # falso positivo escondería un error de programación detrás de "memoria insuficiente".
    assert not es_error_memoria(exc)


def test_sin_torch_cargado_la_clase_de_torch_no_se_busca_ni_se_importa(monkeypatch):
    # es_error_memoria corre con el error ya en la mano: si torch no está cargado, el error
    # no vino de torch y no hace falta importarlo (cargarlo cuesta segundos).
    monkeypatch.delitem(sys.modules, "torch", raising=False)

    assert not es_error_memoria(ValueError("x"))
    assert "torch" not in sys.modules


# --- dispositivo_sin_memoria (design §6.6; revisión de la 6.1) ---------------------


@pytest.mark.parametrize(
    ("exc", "esperado"),
    [
        pytest.param(RuntimeError(MENSAJE_CUDA), "cuda", id="oom-de-cuda"),
        pytest.param(MemoryError(), "cpu", id="memoryerror"),
        pytest.param(MemoryError("out of memory"), "cpu", id="memoryerror-con-el-texto-de-cuda"),
        pytest.param(RuntimeError(MENSAJE_CPU_WINDOWS), "cpu", id="cpu-windows"),
        pytest.param(RuntimeError(MENSAJE_CPU_LINUX), "cpu", id="cpu-linux"),
    ],
)
def test_en_una_sesion_cuda_solo_la_gpu_se_nombra_cuda(exc, esperado):
    assert es_error_memoria(exc)
    assert dispositivo_sin_memoria(exc, "cuda") == esperado


def test_el_memory_error_de_numpy_es_de_la_ram():
    with pytest.raises(MemoryError) as info:
        np.empty(2**60, dtype=np.uint8)  # 1 EiB: ninguna máquina lo tiene

    assert dispositivo_sin_memoria(info.value, "cuda") == "cpu"


def test_la_clase_oom_de_torch_es_de_la_gpu(monkeypatch):
    torch_falso = types.SimpleNamespace(cuda=types.SimpleNamespace(OutOfMemoryError=_OOMFalso))
    monkeypatch.setitem(sys.modules, "torch", torch_falso)

    assert dispositivo_sin_memoria(_OOMFalso(), "cuda") == "cuda"  # sin mensaje: la clase


@pytest.mark.parametrize("exc", [RuntimeError(MENSAJE_CUDA), MemoryError()])
def test_en_una_sesion_cpu_siempre_es_cpu(exc):
    assert dispositivo_sin_memoria(exc, "cpu") == "cpu"


# --- ROTACION_TRIPOSR (design §6.3) ------------------------------------------------


def test_la_rotacion_es_propia():
    assert ROTACION_TRIPOSR.shape == (3, 3)
    assert ROTACION_TRIPOSR.dtype == np.float64
    assert np.linalg.det(ROTACION_TRIPOSR) == pytest.approx(1.0)  # det = +1, sin reflejos


def test_la_rotacion_es_ortogonal():
    np.testing.assert_allclose(ROTACION_TRIPOSR @ ROTACION_TRIPOSR.T, np.eye(3), atol=1e-12)


def test_la_rotacion_es_una_de_las_24_alineadas_a_los_ejes():
    # El espacio que recorre scripts/calibrar_ejes.py (§6.3): cada fila y cada columna
    # tiene un único ±1. La tarea 3.6 cambia la matriz; esta prueba debe seguir valiendo.
    valores_absolutos = np.abs(ROTACION_TRIPOSR)
    assert set(np.unique(valores_absolutos)) <= {0.0, 1.0}
    assert (valores_absolutos.sum(axis=0) == 1).all()
    assert (valores_absolutos.sum(axis=1) == 1).all()


def test_la_constante_no_se_puede_modificar_por_accidente():
    # Es "el único lugar de la convención de ejes": nadie debe poder reescribirla.
    assert not ROTACION_TRIPOSR.flags.writeable
    with pytest.raises(ValueError):
        ROTACION_TRIPOSR[0, 0] = 5.0


# --- Reconstructor (design §3.2) ---------------------------------------------------


MIEMBROS_DEL_CONTRATO: Final = {  # design §3.2: los dos atributos y los cuatro métodos
    "dispositivo": "cpu",
    "rotacion_a_gltf": np.eye(3),
    "codificar": lambda self, imagen: object(),
    "extraer_malla": lambda self, escena, resolucion: Malla(
        np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    ),
    "consultar_color": lambda self, escena, puntos: np.zeros((len(puntos), 3), np.float32),
    "liberar": lambda self, escena: None,
}


def _doble(sin: str | None = None) -> object:
    """Instancia de una clase con los miembros del contrato, menos ``sin``."""
    miembros = {k: v for k, v in MIEMBROS_DEL_CONTRATO.items() if k != sin}
    return type("Doble", (), miembros)()


def test_un_doble_con_todo_el_contrato_es_un_reconstructor():
    assert isinstance(_doble(), Reconstructor)


@pytest.mark.parametrize("faltante", list(MIEMBROS_DEL_CONTRATO))
def test_un_doble_al_que_le_falta_algo_del_contrato_no_es_un_reconstructor(faltante):
    assert not isinstance(_doble(sin=faltante), Reconstructor)


# --- Sin torch a nivel de módulo (RNF-05) ------------------------------------------


def test_importar_reconstruccion_no_carga_dependencias_pesadas():
    # test_humo solo importa el paquete: no alcanza para vigilar este módulo, que es el
    # primero en el que alguien se va a tentar de escribir "import torch" arriba.
    codigo = (
        "import sys, conversor3d.reconstruccion; "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == ""
