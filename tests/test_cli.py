"""Pruebas de la CLI (tarea 6.2; design §3.4, B11 y B18; spec cli).

Escenarios de la spec cli: "Conversión por defecto", "Sin GPU", "Formato no admitido",
"Rango inválido" y cada fila de la tabla de errores. Además: ``--help`` lista las
opciones, los valores por defecto y los rangos, generados desde ``Parametros()`` y
``RANGOS``; stdout queda apto para scripts; los avisos llegan a stderr en el momento;
las opciones llegan al pipeline tal cual; y el entry point de ``pyproject.toml``.

Corren con ``main(argv, deps)`` y los dobles de ``conftest.py`` (``deps_falsas`` y
``reconstructor_falso``): sin pesos ni red (RNF-05). Las conversiones completas usan
xatlas de verdad, en su proceso hijo.
"""

from __future__ import annotations

import dataclasses
import io
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image

from conversor3d import cli, tipos
from conversor3d.cli import (
    CODIGO_ARGUMENTOS,
    CODIGO_ERROR,
    CODIGO_EXITO,
    SALIDA_POR_DEFECTO,
    ObservadorConsola,
    main,
)
from conversor3d.errores import (
    COMANDO_OBTENER_MODELOS,
    TEXTO_AVISO_CPU,
    aviso_cpu,
    aviso_varios_objetos,
)
from conversor3d.modelos import VARIABLE_REMBG, VARIABLES_OFFLINE
from conversor3d.pipeline import convertir
from conversor3d.tipos import ETAPAS, RANGOS, Intervalo, Malla, Parametros, texto_rango
from conversor3d.web import EventoAviso, EventoEtapa, EventoListo, convertir_web

RAIZ = Path(__file__).resolve().parents[1]

RAPIDO = ["--triangulos", "1000", "--textura", "512"]
"""Con la icoesfera de 1 280 caras del doble: decima a ≈ 1 000 y hornea a 512 px."""

ARCHIVOS_DE_FOTO = ["foto.glb", "foto.obj", "foto.mtl", "foto_textura.png"]
"""En el orden en que la CLI imprime sus rutas (design §3.4)."""

RESUMEN = re.compile(
    r"triangulos=(\d+) dimensiones_m=([0-9.]+),([0-9.]+),([0-9.]+) "
    r"dispositivo=(cpu|cuda) tiempo_s=(\d+\.\d)"
)
"""Línea de resumen (B18): punto decimal, sin separador de miles ni notación científica."""

LINEA_AVISO_CPU = f"aviso: {TEXTO_AVISO_CPU}"

RECORTE = "etapa: recorte\n"
"""Lo primero que anuncia ``preparar``: sale antes de un error de la foto o de los modelos."""


@pytest.fixture(autouse=True)
def entorno_limpio(monkeypatch: pytest.MonkeyPatch) -> None:
    """``main`` llama a ``activar_offline``, que escribe ``os.environ``.

    ``setenv`` antes de ``delenv`` hace que ``monkeypatch`` anote cada variable aunque
    no exista: al terminar la prueba la borra o le devuelve su valor.
    """
    for nombre in (*VARIABLES_OFFLINE, VARIABLE_REMBG):
        monkeypatch.setenv(nombre, "temporal")
        monkeypatch.delenv(nombre)


@pytest.fixture
def foto(archivo_imagen, imagen_sintetica) -> Path:
    """``foto.jpg``: RGB de 800 × 600 con un círculo, sin alfa (usa la quita de fondo)."""
    return archivo_imagen(imagen_sintetica(), "foto.jpg")


def _contenido(carpeta: Path) -> list[str]:
    """Todo lo que hay bajo ``carpeta``, para comprobar que no se creó nada."""
    return sorted(str(ruta.relative_to(carpeta)) for ruta in carpeta.rglob("*"))


def _modelo_faltante(ruta: Path) -> str:
    """stderr de "Pesos faltantes": la ruta esperada en models/ y cómo obtener el archivo."""
    return f"error: falta el archivo de modelo {ruta}; descárgalo con: {COMANDO_OBTENER_MODELOS}\n"


def _sin_cargas(falsas) -> bool:
    """No se cargó ningún modelo: ni la quita de fondo ni el reconstructor."""
    return falsas.cargas == 0 and falsas.cargas_quitador == 0 and not falsas.reconstructor.registro


# --- Escenario "Conversión por defecto" -------------------------------------------


def test_conversion_por_defecto(foto, deps_falsas, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)

    codigo = main(["foto.jpg", "--salida", "out/"], deps_falsas().deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_EXITO
    carpeta = tmp_path / "out"
    assert sorted(p.name for p in carpeta.iterdir()) == sorted(ARCHIVOS_DE_FOTO)
    *rutas, resumen = salida.out.splitlines()
    assert len(rutas) == 4
    for impresa, nombre in zip(rutas, ARCHIVOS_DE_FOTO, strict=True):
        assert Path(impresa).is_absolute()
        assert Path(impresa).samefile(carpeta / nombre)

    triangulos, *dimensiones, dispositivo, _ = RESUMEN.fullmatch(resumen).groups()
    malla = trimesh.load(carpeta / "foto.glb", force="mesh")
    assert int(triangulos) == len(malla.faces)
    np.testing.assert_allclose([float(d) for d in dimensiones], malla.extents, atol=2e-6)
    assert max(float(d) for d in dimensiones) == pytest.approx(Parametros().dimension_max)
    assert dispositivo == "cpu"
    assert "error:" not in salida.err


def test_stdout_lleva_solo_las_rutas_y_el_resumen(
    foto, deps_falsas, reconstructor_falso, icosfera, tmp_path, capsys
):
    esfera = icosfera(3)  # estirada con factores irracionales: ningún eje mide un número redondo
    elipsoide = Malla(esfera.vertices * (0.5**0.5, 1.0, np.pi / 10), esfera.caras)
    falsas = deps_falsas(reconstructor_falso(elipsoide))

    codigo = main([str(foto), "--salida", str(tmp_path / "out"), *RAPIDO], falsas.deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_EXITO
    lineas = salida.out.splitlines()
    assert len(lineas) == 5
    assert [Path(linea).name for linea in lineas[:4]] == ARCHIVOS_DE_FOTO
    triangulos, *dimensiones, _, tiempo = RESUMEN.fullmatch(lineas[4]).groups()
    malla = trimesh.load(Path(lineas[0]), force="mesh")
    assert int(triangulos) == len(malla.faces)
    np.testing.assert_allclose([float(d) for d in dimensiones], malla.extents, atol=1e-6)
    assert float(tiempo) >= 0
    assert "aviso" not in salida.out  # el progreso y los avisos van a stderr
    assert all(linea.startswith(("etapa: ", "aviso: ")) for linea in salida.err.splitlines())


def test_una_ruta_fuera_de_la_pagina_de_codigos_no_tira_la_conversion(
    archivo_imagen, imagen_sintetica, deps_falsas, monkeypatch, tmp_path
):
    """Windows, stdout redirigido: cp1252 estricto. La ruta sale con escapes y el código es 0."""
    foto = archivo_imagen(imagen_sintetica(), "杯子.jpg")
    crudo = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(crudo, encoding="cp1252"))

    codigo = main([str(foto), "--salida", str(tmp_path / "out"), *RAPIDO], deps_falsas().deps)

    lineas = crudo.getvalue().decode("cp1252").splitlines()
    assert codigo == CODIGO_EXITO
    assert lineas[0].endswith(r"\u676f\u5b50.glb")  # el escape, no el car\u00e1cter
    assert RESUMEN.fullmatch(lineas[4])


def test_una_tuberia_cerrada_no_cambia_el_codigo(foto, deps_falsas, monkeypatch, tmp_path):
    class TuberiaCerrada(io.StringIO):
        def write(self, texto):
            raise BrokenPipeError(32, "Broken pipe")

    monkeypatch.setattr(sys, "stdout", TuberiaCerrada())
    codigo = main([str(foto), "--salida", str(tmp_path / "out"), *RAPIDO], deps_falsas().deps)
    assert codigo == CODIGO_EXITO
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(ARCHIVOS_DE_FOTO)


def test_salida_por_defecto_en_el_directorio_de_trabajo(foto, deps_falsas, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert main(["foto.jpg", *RAPIDO], deps_falsas().deps) == CODIGO_EXITO
    carpeta = tmp_path / SALIDA_POR_DEFECTO
    assert sorted(p.name for p in carpeta.iterdir()) == sorted(ARCHIVOS_DE_FOTO)


# --- Escenario "Sin GPU" y avisos en el momento (RF-10, B11) ----------------------


def test_sin_gpu(foto, deps_falsas, tmp_path, capsys):
    codigo = main([str(foto), "--salida", str(tmp_path / "out"), *RAPIDO], deps_falsas().deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_EXITO
    assert salida.err.splitlines().count(LINEA_AVISO_CPU) == 1
    assert "dispositivo=cpu" in salida.out


def test_con_cuda_no_hay_aviso_de_cpu(foto, deps_falsas, tmp_path, capsys):
    falsas = deps_falsas(dispositivo="cuda")
    codigo = main([str(foto), "--salida", str(tmp_path / "out"), *RAPIDO], falsas.deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_EXITO
    assert TEXTO_AVISO_CPU not in salida.err
    assert "dispositivo=cuda" in salida.out


def test_etapas_en_stderr_en_el_orden_de_etapas(foto, deps_falsas, tmp_path, capsys):
    """Decisión del Director (9-dic): el progreso va a stderr; stdout no cambia."""
    codigo = main(
        [str(foto), "--salida", str(tmp_path / "out"), *RAPIDO],
        deps_falsas(dispositivo="cuda").deps,  # sin el aviso de CPU
    )

    salida = capsys.readouterr()
    assert codigo == CODIGO_EXITO
    assert salida.err.splitlines() == [f"etapa: {etapa}" for etapa in ETAPAS]
    lineas = salida.out.splitlines()
    assert len(lineas) == 5 and RESUMEN.fullmatch(lineas[4])
    assert "etapa: " not in salida.out  # la ruta temporal ya contiene "etapa"


def test_cada_aviso_y_cada_etapa_se_escriben_en_el_momento(
    foto, deps_falsas, reconstructor_falso, tmp_path, capsys
):
    stderr_al_codificar = []

    class Espia(reconstructor_falso):
        def codificar(self, imagen):
            stderr_al_codificar.append(capsys.readouterr().err)
            return super().codificar(imagen)

    codigo = main(
        [str(foto), "--salida", str(tmp_path / "out"), "--triangulos", "20000", "--textura", "512"],
        deps_falsas(Espia()).deps,
    )

    resto = capsys.readouterr().err
    assert codigo == CODIGO_EXITO
    # Antes de codificar ya salieron las dos primeras etapas y el aviso de CPU, que llega al
    # empezar la reconstrucción; el de pocos triángulos (20 000 contra la icoesfera de
    # 1 280 caras) sale después, durante la simplificación.
    assert stderr_al_codificar == [f"etapa: recorte\netapa: reconstruccion\n{LINEA_AVISO_CPU}\n"]
    assert resto.splitlines() == [
        "etapa: simplificacion",
        "aviso: la malla tiene 1280 triángulos, menos que el objetivo (20000); no se simplifica",
        "etapa: horneado",
        "etapa: exportacion",
    ]


class _FlujoRegistro:
    """Flujo de texto que anota cada ``write`` y cada ``flush``, en orden."""

    def __init__(self) -> None:
        self.eventos: list[tuple[str, str]] = []

    def write(self, texto: str) -> int:
        self.eventos.append(("write", texto))
        return len(texto)

    def flush(self) -> None:
        self.eventos.append(("flush", ""))


def test_observador_consola_escribe_cada_linea_y_vacia_el_buffer():
    flujo = _FlujoRegistro()
    obs = ObservadorConsola(flujo)

    obs.aviso(aviso_cpu())
    obs.etapa("reconstruccion")
    obs.aviso(aviso_varios_objetos())

    escrito = "".join(texto for evento, texto in flujo.eventos if evento == "write")
    assert escrito.splitlines() == [
        LINEA_AVISO_CPU,
        "etapa: reconstruccion",
        "aviso: varios objetos en la foto: se tratan como uno solo",
    ]
    assert [evento for evento, _ in flujo.eventos].count("flush") == 3
    assert flujo.eventos[-1] == ("flush", "")


def test_observador_consola_no_lanza_sin_donde_escribir(monkeypatch):
    cerrado = io.StringIO()
    cerrado.close()
    ObservadorConsola(cerrado).aviso(aviso_cpu())

    monkeypatch.setattr(sys, "stderr", None)  # pythonw: sin consola
    ObservadorConsola().aviso(aviso_cpu())


# --- Escenario "Rango inválido" (código 2) ----------------------------------------


@pytest.mark.parametrize(
    ("opcion", "valor", "campo"),
    [
        ("--triangulos", "500", "triangulos"),
        ("--textura", "300", "textura"),
        ("--dimension-max", "0", "dimension_max"),
        ("--mc-resolucion", "16", "mc_resolucion"),
        ("--triangulos", "100001", "triangulos"),
        ("--dimension-max", "nan", "dimension_max"),
        ("--dimension-max", "inf", "dimension_max"),
    ],
)
def test_rango_invalido(opcion, valor, campo, foto, deps_falsas, tmp_path, capsys):
    falsas = deps_falsas()
    antes = _contenido(tmp_path)

    codigo = main([str(foto), "--salida", str(tmp_path / "out"), opcion, valor], falsas.deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_ARGUMENTOS
    assert salida.err.startswith(f"error: {campo} fuera de rango: ")
    assert salida.err.endswith(f"; valores válidos: {texto_rango(campo)}\n")
    assert salida.err.count("\n") == 1  # una línea, sin traza
    assert salida.out == ""
    assert _sin_cargas(falsas)
    assert _contenido(tmp_path) == antes


def test_rango_invalido_como_en_la_spec(foto, deps_falsas, capsys):
    falsas = deps_falsas()
    assert main([str(foto), "--triangulos", "500"], falsas.deps) == 2
    assert capsys.readouterr().err == (
        "error: triangulos fuera de rango: 500; valores válidos: 1000–100000\n"
    )
    assert _sin_cargas(falsas)


# --- Errores de sintaxis (argparse, código 2) -------------------------------------


@pytest.mark.parametrize(
    ("argumentos", "mensaje"),
    [
        (["--triangulos", "1024.0"], "--triangulos: se esperaba un número entero: '1024.0'"),
        (["--textura", "mil"], "--textura: se esperaba un número entero: 'mil'"),
        (["--mc-resolucion", "True"], "--mc-resolucion: se esperaba un número entero: 'True'"),
        (
            ["--dimension-max", "1,5"],
            "--dimension-max: se esperaba un número con punto decimal: '1,5'",
        ),
        (["--mc-resolucion"], "la opción --mc-resolucion necesita un valor"),
        (["--colores", "3"], "argumentos desconocidos: --colores 3"),
        (["--tri", "1000"], "argumentos desconocidos: --tri 1000"),  # sin abreviaturas
        (None, "faltan argumentos: imagen"),
    ],
)  # fmt: skip
def test_error_de_sintaxis(argumentos, mensaje, foto, deps_falsas, capsys):
    """argparse termina con 2, el uso y el error en español; ``None``: sin argumentos."""
    falsas = deps_falsas()

    codigo = main([] if argumentos is None else [str(foto), *argumentos], falsas.deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_ARGUMENTOS
    assert salida.err.startswith("uso: conversor3d ")
    assert salida.err.splitlines()[-1] == f"error: {mensaje}"
    assert salida.out == ""
    assert _sin_cargas(falsas)


# --- Tabla de errores de la spec (código 1) ---------------------------------------


def test_imagen_inexistente(deps_falsas, tmp_path, capsys):
    ruta = tmp_path / "no_existe.jpg"
    falsas = deps_falsas()

    codigo = main([str(ruta), "--salida", str(tmp_path / "out")], falsas.deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_ERROR
    assert salida.err == f"{RECORTE}error: no existe la imagen: {ruta}\n"
    assert salida.out == ""
    assert _sin_cargas(falsas)
    assert _contenido(tmp_path) == []


@pytest.mark.parametrize("caso", ["bmp", "dañado"])
def test_formato_no_admitido(
    caso, archivo_imagen, imagen_sintetica, deps_falsas, monkeypatch, tmp_path, capsys
):
    if caso == "bmp":
        nombre = "dibujo.bmp"
        archivo_imagen(imagen_sintetica(), nombre)
    else:
        nombre = "foto.jpg"
        (tmp_path / nombre).write_bytes(b"esto no es una foto")
    monkeypatch.chdir(tmp_path)
    falsas = deps_falsas()
    antes = _contenido(tmp_path)

    codigo = main([nombre], falsas.deps)  # como en la spec: `conversor3d dibujo.bmp`

    salida = capsys.readouterr()
    assert codigo == CODIGO_ERROR
    assert salida.err == RECORTE + (
        f"error: {nombre}: formato no admitido o archivo dañado; usa JPG, PNG o WebP\n"
    )
    assert salida.out == ""
    assert _sin_cargas(falsas)
    assert _contenido(tmp_path) == antes  # tampoco se creó salida/


def test_sin_objeto_en_la_foto(foto, deps_falsas, quitador_fondo_falso, tmp_path, capsys):
    falsas = deps_falsas(quitador=quitador_fondo_falso(vacia=True))

    codigo = main([str(foto), "--salida", str(tmp_path / "out")], falsas.deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_ERROR
    assert salida.err == f"{RECORTE}error: no se encontró un objeto en la foto\n"
    assert falsas.cargas == 0  # el reconstructor no se cargó
    assert not (tmp_path / "out").exists()


def test_pesos_faltantes(foto, deps_falsas, tmp_path, capsys):
    falsas = deps_falsas(faltantes=("triposr/model.ckpt",))

    codigo = main([str(foto), "--salida", str(tmp_path / "out")], falsas.deps)

    salida = capsys.readouterr()
    ruta = falsas.estado.dir_modelos / "triposr" / "model.ckpt"
    assert codigo == CODIGO_ERROR
    assert salida.err == RECORTE + _modelo_faltante(ruta)
    assert _sin_cargas(falsas)
    assert not (tmp_path / "out").exists()


def test_pesos_faltantes_con_las_dependencias_reales(foto, sin_pesos, tmp_path, capsys):
    """Sin ``deps``, ``main`` usa ``dependencias_reales()`` sobre ``dir_modelos()``.

    ``sin_pesos`` apunta ``CONVERSOR3D_MODELOS`` a una carpeta vacía: falla al verificar
    los modelos, antes de importar rembg o torch. ``activar_offline`` ya corrió.
    """
    codigo = main([str(foto), "--salida", str(tmp_path / "out")])

    salida = capsys.readouterr()
    assert codigo == CODIGO_ERROR
    ruta = sin_pesos / "triposr" / "config.yaml"  # el primero de ARCHIVOS_OBLIGATORIOS
    assert salida.err == RECORTE + _modelo_faltante(ruta)
    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ[VARIABLE_REMBG] == str(sin_pesos / "rembg")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("dispositivo", "error", "falla_en"),
    [
        ("cpu", MemoryError(), "extraer_malla"),
        ("cuda", "cuda", "codificar"),
        ("cuda", "cuda", "consultar_color"),
    ],
)
def test_memoria_insuficiente(
    dispositivo, error, falla_en, foto, deps_falsas, reconstructor_falso, tmp_path, capsys
):
    if error == "cuda":
        error = reconstructor_falso.error_memoria_cuda()
    reconstructor = reconstructor_falso(dispositivo=dispositivo, error=error, falla_en=falla_en)

    codigo = main(
        [str(foto), "--salida", str(tmp_path / "out"), *RAPIDO], deps_falsas(reconstructor).deps
    )

    salida = capsys.readouterr()
    assert codigo == CODIGO_ERROR
    assert salida.err.splitlines()[-1] == (
        f"error: memoria insuficiente en {dispositivo}: baja --mc-resolucion o la textura, "
        "o cierra otros programas"
    )
    assert "Traceback" not in salida.err
    assert salida.out == ""
    assert reconstructor.vivas() == 0
    assert not (tmp_path / "out").exists()


def test_salida_no_escribible(foto, deps_falsas, tmp_path, capsys):
    ocupado = tmp_path / "ocupado"
    ocupado.write_bytes(b"un archivo, no una carpeta")
    antes = _contenido(tmp_path)

    codigo = main([str(foto), "--salida", str(ocupado / "out"), *RAPIDO], deps_falsas().deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_ERROR
    error = salida.err.splitlines()[-1]
    assert error.startswith(f"error: no se puede escribir en {ocupado / 'out'}: ")
    assert salida.out == ""
    assert _contenido(tmp_path) == antes
    assert ocupado.read_bytes() == b"un archivo, no una carpeta"


def test_malla_vacia(foto, deps_falsas, reconstructor_falso, tmp_path, capsys):
    vacia = Malla(np.zeros((0, 3)), np.zeros((0, 3), np.int64))

    codigo = main(
        [str(foto), "--salida", str(tmp_path / "out")], deps_falsas(reconstructor_falso(vacia)).deps
    )

    assert codigo == CODIGO_ERROR
    assert capsys.readouterr().err.splitlines()[-1] == (
        "error: la reconstrucción no produjo geometría"
    )
    assert not (tmp_path / "out").exists()


# --- Errores imprevistos y --depurar (B11) ----------------------------------------


def test_error_imprevisto_sin_traza(foto, deps_falsas, reconstructor_falso, tmp_path, capsys):
    falsas = deps_falsas(reconstructor_falso(error=RuntimeError("falla del motor")))

    codigo = main([str(foto), "--salida", str(tmp_path / "out")], falsas.deps)

    salida = capsys.readouterr()
    assert codigo == CODIGO_ERROR
    assert salida.err.splitlines()[-1] == "error: error interno (RuntimeError)"
    assert "Traceback" not in salida.err
    assert "falla del motor" not in salida.err
    assert falsas.reconstructor.vivas() == 0
    assert not (tmp_path / "out").exists()


def test_depurar_muestra_la_traza_de_un_error_imprevisto(
    foto, deps_falsas, reconstructor_falso, tmp_path, capsys
):
    falsas = deps_falsas(reconstructor_falso(error=RuntimeError("falla del motor")))

    codigo = main([str(foto), "--salida", str(tmp_path / "out"), "--depurar"], falsas.deps)

    err = capsys.readouterr().err
    assert codigo == CODIGO_ERROR
    assert "Traceback (most recent call last)" in err
    assert "RuntimeError: falla del motor" in err
    assert err.splitlines()[-1] == "error: error interno (RuntimeError)"  # el mensaje, al final


def test_depurar_no_agrega_traza_a_un_error_previsto(deps_falsas, tmp_path, capsys):
    ruta = tmp_path / "no_existe.jpg"
    assert main([str(ruta), "--depurar"], deps_falsas().deps) == CODIGO_ERROR
    assert capsys.readouterr().err == f"{RECORTE}error: no existe la imagen: {ruta}\n"


# --- --help (spec cli: opciones, valores por defecto y rangos) --------------------


@pytest.mark.parametrize("bandera", ["--help", "-h"])
def test_help_lista_opciones_valores_por_defecto_y_rangos(bandera, capsys):
    assert main([bandera]) == CODIGO_EXITO

    salida = capsys.readouterr()
    ayuda = " ".join(salida.out.split())  # sin los saltos de línea de argparse
    assert ayuda.startswith("uso: conversor3d ")
    assert "imagen" in ayuda
    assert "--salida DIR carpeta de los cuatro archivos; se crea al exportar" in ayuda
    assert f"(por defecto: {SALIDA_POR_DEFECTO}) --triangulos" in ayuda
    por_defecto = Parametros()
    for campo in RANGOS:
        opcion = "--" + campo.replace("_", "-")
        assert opcion in ayuda
        assert (
            f"(por defecto: {getattr(por_defecto, campo)}; válidos: {texto_rango(campo)})" in ayuda
        )
    assert "--depurar" in ayuda
    assert "(por defecto: 20000; válidos: 1000–100000)" in ayuda  # la tabla de la spec
    assert "(por defecto: 1.0; válidos: 0.01–100)" in ayuda
    assert salida.err == ""


def test_la_ayuda_sale_de_parametros_y_rangos(monkeypatch, capsys):
    @dataclasses.dataclass(frozen=True)
    class OtrosParametros:
        triangulos: int = 12_345
        textura: int = 4096
        dimension_max: float = 2.5
        mc_resolucion: int = 128

    monkeypatch.setattr(cli, "Parametros", OtrosParametros)
    monkeypatch.setattr(
        tipos,
        "RANGOS",
        {**RANGOS, "triangulos": Intervalo(10, 99_999), "textura": (256, 4096)},
    )

    assert main(["--help"]) == CODIGO_EXITO

    ayuda = " ".join(capsys.readouterr().out.split())
    assert "(por defecto: 12345; válidos: 10–99999)" in ayuda
    assert "(por defecto: 4096; válidos: 256 o 4096)" in ayuda
    assert "(por defecto: 2.5; válidos: 0.01–100)" in ayuda
    assert "(por defecto: 128; válidos: 64–512)" in ayuda


def test_cada_campo_de_parametros_tiene_su_opcion():
    opciones = {o for accion in cli._analizador()._actions for o in accion.option_strings}
    for campo in dataclasses.fields(Parametros):
        assert "--" + campo.name.replace("_", "-") in opciones


# --- Las opciones llegan al pipeline y el resultado es el del pipeline (RF-09) ----


def test_las_opciones_llegan_al_pipeline(foto, deps_falsas, monkeypatch, tmp_path):
    llamadas = []

    def espia(origen, p, salida, deps, obs):
        llamadas.append((origen, p, salida, obs))
        return convertir(origen, p, salida, deps, obs)

    monkeypatch.setattr(cli, "convertir", espia)
    salida = tmp_path / "out"
    argumentos = [
        str(foto), "--salida", str(salida), "--triangulos", "1000", "--textura", "512",
        "--dimension-max", "2.5", "--mc-resolucion", "64",
    ]  # fmt: skip

    assert main(argumentos, deps_falsas().deps) == CODIGO_EXITO

    [(origen, p, destino, obs)] = llamadas
    assert origen == foto
    assert destino == salida
    assert p == Parametros(triangulos=1000, textura=512, dimension_max=2.5, mc_resolucion=64)
    assert [type(getattr(p, c.name)) for c in dataclasses.fields(p)] == [int, int, float, int]
    assert isinstance(obs, ObservadorConsola)


def test_la_cli_produce_los_mismos_archivos_que_el_pipeline(foto, deps_falsas, tmp_path):
    """La CLI no agrega nada: mismos bytes que ``convertir`` con los mismos parámetros."""
    por_cli, por_pipeline = tmp_path / "cli", tmp_path / "pipeline"

    assert main([str(foto), "--salida", str(por_cli), *RAPIDO], deps_falsas().deps) == 0
    convertir(foto, Parametros(triangulos=1000, textura=512), por_pipeline, deps_falsas().deps)

    for nombre in ARCHIVOS_DE_FOTO:
        assert (por_cli / nombre).read_bytes() == (por_pipeline / nombre).read_bytes(), nombre


# --- Escenario "Paridad con doble de prueba" (RF-09, tarea 7.3) -------------------


def _vertices_obj(ruta: Path) -> np.ndarray:
    """Las posiciones ``v x y z`` de un ``.obj``, en orden."""
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    vertices = [linea.split()[1:4] for linea in lineas if linea.startswith("v ")]
    return np.array(vertices, dtype=np.float64)


def test_paridad_con_la_web(foto, deps_falsas, tmp_path):
    """Escenario "Paridad con doble de prueba": la CLI y la función que usa la web dan los
    mismos archivos con el mismo reconstructor determinista y la misma foto.

    Criterio de la spec cli: mismos nombres, igual cantidad de triángulos, posiciones
    iguales con tolerancia 1e-6 y textura idéntica píxel a píxel. La decisión 0.5
    (relajar la textura a ± 1/255) no se activó: xatlas es determinista
    (``docs/compatibilidad.md``, sección 1.6).
    """
    por_cli, por_web = tmp_path / "cli", tmp_path / "web"

    assert main([str(foto), "--salida", str(por_cli), *RAPIDO], deps_falsas().deps) == CODIGO_EXITO
    *_, final = convertir_web(str(foto), 1000, 512, 1.0, deps=deps_falsas().deps, salida=por_web)

    assert isinstance(final, EventoListo)
    nombres = sorted(p.name for p in por_cli.iterdir())
    assert nombres == sorted(p.name for p in por_web.iterdir()) == sorted(ARCHIVOS_DE_FOTO)

    cli_glb = trimesh.load(por_cli / "foto.glb", force="mesh", process=False)
    web_glb = trimesh.load(por_web / "foto.glb", force="mesh", process=False)
    assert len(web_glb.faces) == len(cli_glb.faces) == final.resultado.triangulos
    np.testing.assert_array_equal(web_glb.faces, cli_glb.faces)
    np.testing.assert_allclose(web_glb.vertices, cli_glb.vertices, rtol=0, atol=1e-6)
    cli_obj, web_obj = _vertices_obj(por_cli / "foto.obj"), _vertices_obj(por_web / "foto.obj")
    assert cli_obj.shape == web_obj.shape and len(cli_obj) > 0
    np.testing.assert_allclose(web_obj, cli_obj, rtol=0, atol=1e-6)

    with (
        Image.open(por_cli / "foto_textura.png") as cli_png,
        Image.open(por_web / "foto_textura.png") as web_png,
    ):
        assert cli_png.mode == web_png.mode and cli_png.size == web_png.size
        np.testing.assert_array_equal(np.asarray(web_png), np.asarray(cli_png))

    # Con el mismo doble, además, los mismos bytes: la web no agrega nada al pipeline.
    for nombre in ARCHIVOS_DE_FOTO:
        assert (por_web / nombre).read_bytes() == (por_cli / nombre).read_bytes(), nombre


def test_la_cli_y_la_web_anuncian_las_mismas_etapas_y_avisos(foto, deps_falsas, tmp_path, capsys):
    """El progreso y los avisos de la CLI (stderr) son los eventos de la web, en el mismo orden."""
    argumentos = [str(foto), "--salida", str(tmp_path / "cli"), "--triangulos", "20000"]
    assert main([*argumentos, "--textura", "512"], deps_falsas().deps) == CODIGO_EXITO
    eventos = list(
        convertir_web(str(foto), 20_000, 512, 1.0, deps=deps_falsas().deps, salida=tmp_path / "web")
    )

    por_cli = capsys.readouterr().err.splitlines()
    por_web = [
        f"etapa: {e.etapa}" if isinstance(e, EventoEtapa) else f"aviso: {e.aviso.texto}"
        for e in eventos
        if isinstance(e, (EventoEtapa, EventoAviso))
    ]
    assert por_web == por_cli
    assert LINEA_AVISO_CPU in por_cli  # sin CUDA y con 20 000 contra 1 280: hay avisos
    assert isinstance(eventos[-1], EventoListo)


# --- Entry point e importaciones perezosas (RNF-05) -------------------------------


def test_el_entry_point_apunta_a_main():
    proyecto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert proyecto["project"]["scripts"]["conversor3d"] == "conversor3d.cli:main"


def _python(*argumentos: str) -> subprocess.CompletedProcess[str]:
    """Corre un Python hijo con UTF-8 en stdout y stderr, sin heredar la captura."""
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(
        [sys.executable, *argumentos],
        capture_output=True,
        encoding="utf-8",
        env=entorno,
        timeout=300,
        check=False,
    )


def test_importar_la_cli_y_pedir_ayuda_no_carga_torch_gradio_ni_mcp():
    codigo = (
        "import contextlib, io, sys\n"
        "from conversor3d import cli\n"
        "with contextlib.redirect_stdout(io.StringIO()):\n"
        "    codigo = cli.main(['--help'])\n"
        "pesados = ('torch', 'gradio', 'mcp', 'rembg', 'onnxruntime', 'tsr', 'transformers')\n"
        "print(codigo, sorted(m for m in pesados if m in sys.modules))\n"
    )
    resultado = _python("-c", codigo)
    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout.strip() == "0 []"


def test_python_m_devuelve_el_codigo_de_main(tmp_path):
    ayuda = _python("-m", "conversor3d.cli", "--help")
    assert ayuda.returncode == CODIGO_EXITO
    assert ayuda.stdout.startswith("uso: conversor3d ")

    rango = _python("-m", "conversor3d.cli", str(tmp_path / "foto.jpg"), "--triangulos", "500")
    assert rango.returncode == CODIGO_ARGUMENTOS
    assert rango.stderr == "error: triangulos fuera de rango: 500; valores válidos: 1000–100000\n"
    assert rango.stdout == ""
