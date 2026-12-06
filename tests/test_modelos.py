"""Modelos locales (tarea 2.2): ``dir_modelos``, ``estado_modelos``, ``activar_offline``
y la fixture ``sin_pesos`` de ``tests/conftest.py``.

Specs: reconstruccion-3d (RF-03, "Pesos locales" y "Pesos faltantes") y calidad
(RNF-01 "Operación sin internet", RNF-05 "Suite sin pesos"); design §2.6 y §6.8.
"""

import builtins
import io
import os
import subprocess
import sys
import textwrap
from pathlib import Path, PurePosixPath

import pytest

from conversor3d.errores import COMANDO_OBTENER_MODELOS, ErrorModelo
from conversor3d.modelos import (
    ARCHIVOS_OBLIGATORIOS,
    VARIABLE_MODELOS,
    VARIABLE_REMBG,
    VARIABLES_OFFLINE,
    activar_offline,
    dir_modelos,
    estado_modelos,
)

RAIZ_REPO = Path(__file__).resolve().parents[1]
PESADAS = ("torch", "gradio", "mcp", "rembg", "transformers", "onnxruntime", "huggingface_hub")
VARIABLES_DE_ENTORNO = (*VARIABLES_OFFLINE, VARIABLE_REMBG)

RUTAS_DE_LA_TABLA = (  # design §2.6, en orden
    ("triposr", "triposr/config.yaml"),
    ("triposr", "triposr/model.ckpt"),
    ("triposr", "triposr/dino-vitb16/config.json"),
    ("rembg", "rembg/u2net.onnx"),
)


def _crear_modelos(base: Path, *, sin: tuple[str, ...] = ()) -> None:
    """Crea los 4 archivos obligatorios bajo ``base`` (con unos bytes), salvo los de ``sin``."""
    for _, relativa in ARCHIVOS_OBLIGATORIOS:
        if str(relativa) in sin:
            continue
        ruta = base.joinpath(*relativa.parts)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(b"no son pesos")


def _sin_variables_offline(entorno: dict[str, str]) -> dict[str, str]:
    """Copia de ``entorno`` sin las variables que mira huggingface_hub para la red."""
    quitar = {*VARIABLES_DE_ENTORNO, "DISABLE_TELEMETRY", "DO_NOT_TRACK"}
    return {clave: valor for clave, valor in entorno.items() if clave.upper() not in quitar}


@pytest.fixture
def entorno_limpio(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Quita las variables de ``activar_offline``; ``monkeypatch`` las restaura al final."""
    for nombre in VARIABLES_DE_ENTORNO:
        monkeypatch.delenv(nombre, raising=False)
    return monkeypatch


# --- dir_modelos (B13) ------------------------------------------------------------


def test_dir_modelos_por_defecto_es_models_en_la_raiz_del_proyecto(monkeypatch):
    monkeypatch.delenv(VARIABLE_MODELOS, raising=False)
    assert dir_modelos() == RAIZ_REPO / "models"
    assert dir_modelos().is_absolute()


@pytest.mark.parametrize("valor", ["", "   "])
def test_dir_modelos_con_la_variable_vacia_usa_el_valor_por_defecto(monkeypatch, valor):
    monkeypatch.setenv(VARIABLE_MODELOS, valor)
    assert dir_modelos() == RAIZ_REPO / "models"


def test_dir_modelos_respeta_conversor3d_modelos(monkeypatch, tmp_path):
    otra = tmp_path / "mis modelos"
    monkeypatch.setenv(VARIABLE_MODELOS, str(otra))
    assert dir_modelos() == otra


def test_dir_modelos_resuelve_una_ruta_relativa_contra_el_directorio_de_trabajo(
    monkeypatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(VARIABLE_MODELOS, os.path.join("datos", "..", "pesos"))
    assert dir_modelos() == tmp_path / "pesos"
    assert dir_modelos().is_absolute()


def test_dir_modelos_expande_la_carpeta_del_usuario(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))  # POSIX
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Windows
    monkeypatch.setenv(VARIABLE_MODELOS, os.path.join("~", "pesos"))
    assert dir_modelos() == tmp_path / "pesos"


def test_dir_modelos_no_crea_la_carpeta(monkeypatch, tmp_path):
    monkeypatch.setenv(VARIABLE_MODELOS, str(tmp_path / "no-existe"))
    dir_modelos()
    assert not (tmp_path / "no-existe").exists()


# --- estado_modelos (design §2.6) -------------------------------------------------


def test_archivos_obligatorios_son_los_de_design_2_6():
    assert [(c, str(r)) for c, r in ARCHIVOS_OBLIGATORIOS] == list(RUTAS_DE_LA_TABLA)
    assert all(isinstance(r, PurePosixPath) for _, r in ARCHIVOS_OBLIGATORIOS)


def test_estado_modelos_con_todo_presente(tmp_path):
    _crear_modelos(tmp_path)
    estado = estado_modelos(tmp_path)
    assert estado.dir_modelos == tmp_path
    assert [(a.componente, a.ruta) for a in estado.archivos] == [
        (componente, tmp_path.joinpath(*relativa.split("/")))
        for componente, relativa in RUTAS_DE_LA_TABLA
    ]
    assert all(a.presente for a in estado.archivos)
    assert estado.faltantes == ()


def test_estado_modelos_lista_las_4_rutas_y_las_faltantes_sin_modelos(tmp_path):
    estado = estado_modelos(tmp_path / "models")  # la carpeta tampoco existe
    assert len(estado.archivos) == 4
    assert estado.faltantes == estado.archivos
    assert [a.ruta for a in estado.faltantes] == [
        tmp_path.joinpath("models", *relativa.split("/")) for _, relativa in RUTAS_DE_LA_TABLA
    ]
    assert not (tmp_path / "models").exists()  # mirar no crea nada


def test_estado_modelos_sin_model_ckpt(tmp_path):
    # Spec reconstruccion-3d, "Pesos faltantes": models/ sin model.ckpt.
    _crear_modelos(tmp_path, sin=("triposr/model.ckpt",))
    estado = estado_modelos(tmp_path)
    assert [a.ruta for a in estado.faltantes] == [tmp_path / "triposr" / "model.ckpt"]
    assert [a.componente for a in estado.faltantes] == ["triposr"]


def test_estado_modelos_sin_el_modelo_de_rembg(tmp_path):
    _crear_modelos(tmp_path, sin=("rembg/u2net.onnx",))
    faltantes = estado_modelos(tmp_path).faltantes
    assert [(a.componente, a.ruta) for a in faltantes] == [
        ("rembg", tmp_path / "rembg" / "u2net.onnx")
    ]


def test_estado_modelos_no_cuenta_un_directorio_como_archivo(tmp_path):
    _crear_modelos(tmp_path, sin=("triposr/model.ckpt",))
    (tmp_path / "triposr" / "model.ckpt").mkdir()
    assert [a.ruta.name for a in estado_modelos(tmp_path).faltantes] == ["model.ckpt"]


def test_estado_modelos_devuelve_rutas_absolutas_con_una_carpeta_relativa(
    monkeypatch, tmp_path
):
    _crear_modelos(tmp_path / "models")
    monkeypatch.chdir(tmp_path)
    estado = estado_modelos(Path("models"))
    assert estado.dir_modelos == tmp_path / "models"
    assert all(a.ruta.is_absolute() and a.presente for a in estado.archivos)


def test_estado_modelos_no_abre_ningun_archivo(monkeypatch, tmp_path):
    _crear_modelos(tmp_path)

    def prohibido(*args, **kwargs):
        raise AssertionError(f"estado_modelos abrió un archivo: {args[:1]}")

    with monkeypatch.context() as parche:
        for modulo, nombre in ((builtins, "open"), (io, "open"), (os, "open")):
            parche.setattr(modulo, nombre, prohibido)
        estado = estado_modelos(tmp_path)
    assert estado.faltantes == ()


def test_la_primera_faltante_da_el_mensaje_de_error_modelo(tmp_path):
    # pipeline.verificar_modelos (tarea 6.1) arma el error así: la ruta y cómo obtenerla.
    faltante = estado_modelos(tmp_path).faltantes[0]
    mensaje = str(ErrorModelo.faltante(faltante.ruta))
    assert str(tmp_path / "triposr" / "config.yaml") in mensaje
    assert mensaje.endswith(COMANDO_OBTENER_MODELOS)


# --- activar_offline (design §6.8) ------------------------------------------------


def test_activar_offline_define_las_variables(entorno_limpio, tmp_path):
    entorno_limpio.setenv(VARIABLE_MODELOS, str(tmp_path))
    activar_offline()
    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ["TRANSFORMERS_OFFLINE"] == "1"
    assert os.environ["HF_HUB_DISABLE_TELEMETRY"] == "1"
    assert os.environ["GRADIO_ANALYTICS_ENABLED"] == "False"
    assert os.environ["U2NET_HOME"] == str(tmp_path / "rembg")


def test_activar_offline_respeta_lo_que_el_usuario_ya_definio(entorno_limpio):
    entorno_limpio.setenv("HF_HUB_OFFLINE", "0")
    entorno_limpio.setenv("GRADIO_ANALYTICS_ENABLED", "True")
    activar_offline()
    assert os.environ["HF_HUB_OFFLINE"] == "0"
    assert os.environ["GRADIO_ANALYTICS_ENABLED"] == "True"
    assert os.environ["TRANSFORMERS_OFFLINE"] == "1"


def test_activar_offline_fija_u2net_home_aunque_ya_estuviera_definida(
    entorno_limpio, tmp_path
):
    # rembg solo acepta el model_path del adaptador bajo U2NET_HOME (base.py:200).
    entorno_limpio.setenv(VARIABLE_REMBG, str(tmp_path / "otra"))
    entorno_limpio.setenv(VARIABLE_MODELOS, str(tmp_path / "models"))
    activar_offline()
    assert os.environ[VARIABLE_REMBG] == str(tmp_path / "models" / "rembg")


def test_activar_offline_es_idempotente(entorno_limpio):
    activar_offline()
    antes = {nombre: os.environ[nombre] for nombre in VARIABLES_DE_ENTORNO}
    activar_offline()
    assert {nombre: os.environ[nombre] for nombre in VARIABLES_DE_ENTORNO} == antes


def test_activar_offline_no_crea_carpetas(entorno_limpio, tmp_path):
    entorno_limpio.setenv(VARIABLE_MODELOS, str(tmp_path / "models"))
    activar_offline()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("activar", "esperado"), [(True, "True True"), (False, "False False")])
def test_huggingface_hub_queda_sin_red_ni_telemetria(activar, esperado):
    # En un proceso aparte: huggingface_hub lee las variables al importarse.
    codigo = (
        ("from conversor3d.modelos import activar_offline; activar_offline(); " if activar else "")
        + "import huggingface_hub.constants as c; "
        + "print(c.HF_HUB_OFFLINE, c.HF_HUB_DISABLE_TELEMETRY)"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
        env=_sin_variables_offline(dict(os.environ)),
    )
    assert salida.stdout.strip() == esperado


def test_modelos_no_importa_dependencias_pesadas():
    # En un proceso aparte, para que no influyan los módulos que ya cargó pytest.
    codigo = (
        "import sys; from conversor3d import modelos; modelos.activar_offline(); "
        "modelos.estado_modelos(modelos.dir_modelos()); "
        f"print(','.join(m for m in {PESADAS!r} if m in sys.modules))"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, check=True, timeout=60
    )
    assert salida.stdout.strip() == ""


# --- sin_pesos (conftest) ---------------------------------------------------------


def test_sin_pesos_deja_dir_modelos_sin_pesos(sin_pesos):
    # Spec calidad, "Suite sin pesos": un entorno sin pesos en models/.
    assert sin_pesos is not None and dir_modelos() == sin_pesos
    assert not sin_pesos.exists()
    estado = estado_modelos(dir_modelos())
    assert len(estado.faltantes) == 4


def test_sin_pesos_da_una_carpeta_distinta_a_cada_prueba(sin_pesos):
    assert sin_pesos.name == "models"
    assert sin_pesos.parent.name.startswith("sin_pesos")


def test_sin_pesos_hace_fallar_toda_carga_real(tmp_path):
    # Corre en otro pytest, con este conftest, una prueba que intenta cargar pesos con
    # torch, safetensors y onnxruntime, y una de integración que sí puede.
    conftest = Path(__file__).with_name("conftest.py").read_text(encoding="utf-8")
    (tmp_path / "conftest.py").write_text(conftest, encoding="utf-8")
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\nmarkers =\n    integracion: requiere pesos en models/\n", encoding="utf-8"
    )
    (tmp_path / "test_cargas.py").write_text(
        textwrap.dedent(
            """
            import onnxruntime  # al recolectar: antes de que arranque la fixture
            import pytest

            from conversor3d.modelos import dir_modelos, estado_modelos


            def test_carga_bloqueada(sin_pesos, tmp_path):
                assert dir_modelos() == sin_pesos
                assert len(estado_modelos(dir_modelos()).faltantes) == 4
                import safetensors.numpy  # a mitad de la prueba, como un adaptador
                import torch

                ruta = tmp_path / "pesos.bin"
                ruta.write_bytes(b"no son pesos")
                cargas = {
                    "torch.load": lambda: torch.load(ruta),
                    "torch.serialization.load": lambda: torch.serialization.load(ruta),
                    "safetensors.numpy.load_file": lambda: safetensors.numpy.load_file(ruta),
                    "safetensors.safe_open": lambda: safetensors.safe_open(ruta, "np"),
                    "onnxruntime.InferenceSession": lambda: onnxruntime.InferenceSession(
                        str(ruta)
                    ),
                }
                for nombre, cargar in cargas.items():
                    with pytest.raises(RuntimeError, match="sin_pesos") as error:
                        cargar()
                    assert type(error.value).__name__ == "PesosBloqueados", nombre
                    assert not isinstance(error.value, OSError)
                # La clase de onnxruntime sigue siendo una clase: isinstance y subclases.
                assert isinstance(onnxruntime.InferenceSession, type)

                class Subclase(onnxruntime.InferenceSession):
                    pass

                with pytest.raises(RuntimeError, match="sin_pesos"):
                    Subclase(str(ruta))


            @pytest.mark.integracion
            def test_integracion_puede_cargar(sin_pesos, tmp_path):
                import numpy as np
                import safetensors.numpy
                import torch

                assert sin_pesos is None
                torch.save(torch.ones(3), tmp_path / "t.pt")
                assert torch.load(tmp_path / "t.pt", weights_only=True).sum().item() == 3
                safetensors.numpy.save_file({"a": np.ones(2)}, tmp_path / "a.safetensors")
                assert safetensors.numpy.load_file(tmp_path / "a.safetensors")["a"].sum() == 2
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
        timeout=600,
    )
    assert salida.returncode == 0, salida.stdout + salida.stderr
    assert "2 passed" in salida.stdout
