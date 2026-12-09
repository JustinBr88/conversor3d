"""Pruebas del pipeline (tarea 6.1; design §3.3, §5 y §7).

Escenarios de las specs: "Parámetro inválido" (postproceso-utilizable), "Malla vacía",
"Pesos faltantes" y "Sin memoria en GPU" (reconstruccion-3d). Además: el orden de las
validaciones y de las etapas, los avisos en ``Resultado``, el horneado con
``consultar_color ∘ T⁻¹`` y el orden del post-proceso que propuso la tarea 4.2.

Corren con ``ReconstructorFalso`` y ``deps_falsas`` (``conftest.py``): sin pesos ni red
(RNF-05). Las conversiones completas usan xatlas de verdad, en su proceso hijo.
"""

from __future__ import annotations

import dataclasses
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from conversor3d import exportacion, pipeline, postproceso
from conversor3d.errores import (
    COMANDO_OBTENER_MODELOS,
    ErrorEntrada,
    ErrorGeometriaVacia,
    ErrorInterno,
    ErrorMemoria,
    ErrorModelo,
    ErrorParametro,
    ErrorSinObjeto,
    aviso_cpu,
    aviso_pocos_triangulos,
    aviso_varios_objetos,
)
from conversor3d.modelos import ARCHIVOS_OBLIGATORIOS
from conversor3d.pipeline import (
    OBSERVADOR_NULO,
    completar,
    convertir,
    dependencias_reales,
    preparar,
    validar_parametros,
    verificar_modelos,
)
from conversor3d.tipos import ETAPAS, Archivos, Aviso, Etapa, Malla, Parametros, texto_rango

RAPIDO = Parametros(triangulos=1_000, textura=512)
"""Con la icoesfera de 1 280 caras del doble: decima a ≈ 1 000 y hornea a 512 px."""

ARCHIVOS_DE_FOTO = ["foto.glb", "foto.mtl", "foto.obj", "foto_textura.png"]


class ObservadorRegistro:
    """Observador que anota cada evento, en orden: ``("etapa", e)`` o ``("aviso", codigo)``."""

    def __init__(self) -> None:
        self.eventos: list[tuple[str, str]] = []

    def aviso(self, aviso: Aviso) -> None:
        self.eventos.append(("aviso", aviso.codigo))

    def etapa(self, etapa: Etapa) -> None:
        self.eventos.append(("etapa", etapa))

    def etapas(self) -> list[str]:
        return [valor for tipo, valor in self.eventos if tipo == "etapa"]


@pytest.fixture
def foto(archivo_imagen, imagen_sintetica) -> Path:
    """Foto RGB de 800 × 600 con un círculo: sin alfa, así se usa la quita de fondo."""
    return archivo_imagen(imagen_sintetica(), "foto.png")


def _con(**cambios: object) -> Parametros:
    return dataclasses.replace(Parametros(), **cambios)


def _vertices_obj(ruta: Path) -> np.ndarray:
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    return np.array([linea.split()[1:4] for linea in lineas if linea.startswith("v ")], float)


# --- validar_parametros (design §2.1) ---------------------------------------------


def test_los_valores_por_defecto_son_validos():
    validar_parametros(Parametros())


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("triangulos", 1_000),
        ("triangulos", 100_000),
        ("triangulos", np.int64(5_000)),
        ("textura", 512),
        ("textura", 2048),
        ("dimension_max", 0.01),
        ("dimension_max", 100.0),
        ("dimension_max", 2),
        ("mc_resolucion", 64),
        ("mc_resolucion", 512),
    ],
)
def test_acepta_los_limites_de_cada_rango(campo, valor):
    validar_parametros(_con(**{campo: valor}))


@pytest.mark.parametrize(
    ("campo", "valor", "rango"),
    [
        ("triangulos", 500, "1000–100000"),  # los cuatro del escenario "Parámetro inválido"
        ("triangulos", 200_000, "1000–100000"),
        ("textura", 300, "512, 1024 o 2048"),
        ("dimension_max", 0, "0.01–100"),
        ("triangulos", 999, "1000–100000"),
        ("triangulos", 100_001, "1000–100000"),
        ("textura", 1000, "512, 1024 o 2048"),
        ("dimension_max", 0.009, "0.01–100"),
        ("dimension_max", 100.5, "0.01–100"),
        ("dimension_max", -1.0, "0.01–100"),
        ("dimension_max", float("nan"), "0.01–100"),
        ("dimension_max", float("inf"), "0.01–100"),
        ("mc_resolucion", 63, "64–512"),
        ("mc_resolucion", 513, "64–512"),
    ],
)
def test_rechaza_cada_rango_con_su_mensaje(campo, valor, rango):
    with pytest.raises(ErrorParametro) as error:
        validar_parametros(_con(**{campo: valor}))
    assert str(error.value) == f"{campo} fuera de rango: {valor}; valores válidos: {rango}"
    assert rango == texto_rango(campo)


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("triangulos", 1500.5),
        ("triangulos", 20_000.0),
        ("triangulos", True),
        ("triangulos", "20000"),
        ("textura", 1024.0),
        ("dimension_max", "1.0"),
        ("dimension_max", False),
        ("mc_resolucion", None),
    ],
)
def test_rechaza_valores_que_no_son_del_tipo_del_campo(campo, valor):
    with pytest.raises(ErrorParametro, match=f"^{campo} fuera de rango: "):
        validar_parametros(_con(**{campo: valor}))


def test_valida_los_campos_en_el_orden_de_rangos():
    invalidos = {"triangulos": 500, "textura": 300, "dimension_max": 0, "mc_resolucion": 1}
    for campo in list(invalidos):  # con todos inválidos, el error es el del primero
        with pytest.raises(ErrorParametro, match=f"^{campo} "):
            validar_parametros(_con(**invalidos))
        del invalidos[campo]


# --- Escenario "Parámetro inválido" -----------------------------------------------


@pytest.mark.parametrize(
    "cambio", [{"triangulos": 500}, {"triangulos": 200_000}, {"textura": 300}, {"dimension_max": 0}]
)
def test_parametro_invalido_se_rechaza_sin_reconstruir(cambio, foto, deps_falsas, tmp_path):
    falsas = deps_falsas()
    salida = tmp_path / "salida"
    with pytest.raises(ErrorParametro) as error:
        convertir(foto, _con(**cambio), salida, falsas.deps)
    (campo,) = cambio
    assert texto_rango(campo) in str(error.value)
    assert falsas.cargas == 0
    assert falsas.reconstructor.registro == []
    assert falsas.quitador.llamadas == 0
    assert not salida.exists()


def test_completar_tambien_valida_los_parametros(foto, deps_falsas, tmp_path):
    falsas = deps_falsas()
    prep = preparar(foto, RAPIDO, falsas.deps)
    with pytest.raises(ErrorParametro, match="^textura "):
        completar(prep, _con(textura=300), tmp_path / "salida", falsas.deps)
    assert falsas.cargas == 0
    assert not (tmp_path / "salida").exists()


# --- Orden de las validaciones (design §5) ----------------------------------------


def test_orden_de_las_validaciones(foto, deps_falsas, tmp_path):
    falsas = deps_falsas(faltantes=("triposr/model.ckpt",))
    inexistente = tmp_path / "no-existe.jpg"
    with pytest.raises(ErrorParametro):  # 1.º los parámetros…
        preparar(inexistente, _con(triangulos=500), falsas.deps)
    with pytest.raises(ErrorEntrada, match="no existe la imagen"):  # 2.º la imagen…
        preparar(inexistente, Parametros(), falsas.deps)
    with pytest.raises(ErrorModelo):  # 3.º los modelos, antes de la quita de fondo
        preparar(foto, Parametros(), falsas.deps)
    assert falsas.quitador.llamadas == 0
    assert falsas.cargas_quitador == 0
    assert falsas.cargas == 0


def test_sin_objeto_falla_antes_de_reconstruir(foto, deps_falsas, quitador_fondo_falso, tmp_path):
    falsas = deps_falsas(quitador=quitador_fondo_falso(vacia=True))
    with pytest.raises(ErrorSinObjeto):
        convertir(foto, RAPIDO, tmp_path / "salida", falsas.deps)
    assert falsas.cargas == 0
    assert not (tmp_path / "salida").exists()


# --- Escenario "Pesos faltantes" --------------------------------------------------


@pytest.mark.parametrize("relativa", [r for _, r in ARCHIVOS_OBLIGATORIOS], ids=str)
def test_pesos_faltantes_nombran_la_ruta(relativa, foto, deps_falsas, tmp_path):
    falsas = deps_falsas(faltantes=(str(relativa),))
    salida = tmp_path / "salida"
    with pytest.raises(ErrorModelo) as error:
        convertir(foto, Parametros(), salida, falsas.deps)
    ruta = falsas.estado.dir_modelos.joinpath(*relativa.parts)
    assert str(error.value) == str(ErrorModelo.faltante(ruta))
    assert str(error.value).endswith(COMANDO_OBTENER_MODELOS)
    assert falsas.cargas == 0
    assert falsas.quitador.llamadas == 0
    assert not salida.exists()


def test_verificar_modelos_nombra_el_primero_que_falta(deps_falsas):
    falsas = deps_falsas(faltantes=("rembg/u2net.onnx", "triposr/model.ckpt"))
    with pytest.raises(ErrorModelo, match="model.ckpt"):
        verificar_modelos(falsas.deps)
    verificar_modelos(deps_falsas().deps)


def test_pesos_faltantes_con_las_dependencias_reales(foto, tmp_path):
    carpeta = tmp_path / "models"
    for _, relativa in ARCHIVOS_OBLIGATORIOS:
        if relativa.name != "model.ckpt":
            archivo = carpeta.joinpath(*relativa.parts)
            archivo.parent.mkdir(parents=True, exist_ok=True)
            archivo.write_bytes(b"")
    antes = sorted(tmp_path.rglob("*"))
    with pytest.raises(ErrorModelo) as error:
        convertir(foto, Parametros(), tmp_path / "salida", dependencias_reales(carpeta))
    assert str(carpeta / "triposr" / "model.ckpt") in str(error.value)
    assert sorted(tmp_path.rglob("*")) == antes


# --- Escenario "Malla vacía" ------------------------------------------------------


def test_malla_vacia(foto, deps_falsas, reconstructor_falso, tmp_path):
    vacia = Malla(np.zeros((0, 3)), np.zeros((0, 3), np.int64))
    falsas = deps_falsas(reconstructor_falso(vacia))
    obs = ObservadorRegistro()
    salida = tmp_path / "salida"
    with pytest.raises(ErrorGeometriaVacia) as error:
        convertir(foto, RAPIDO, salida, falsas.deps, obs)
    assert str(error.value) == "la reconstrucción no produjo geometría"
    assert not salida.exists()
    assert falsas.reconstructor.metodos() == ["codificar", "extraer_malla", "liberar"]
    assert obs.etapas() == ["recorte", "reconstruccion"]


def test_malla_que_queda_vacia_al_limpiar(foto, deps_falsas, reconstructor_falso, tmp_path):
    plana = Malla(np.zeros((3, 3)), np.array([[0, 1, 2]]))  # una cara de área 0
    falsas = deps_falsas(reconstructor_falso(plana))
    with pytest.raises(ErrorGeometriaVacia):
        convertir(foto, RAPIDO, tmp_path / "salida", falsas.deps)
    assert falsas.reconstructor.vivas() == 0
    assert not (tmp_path / "salida").exists()


# --- Escenario "Sin memoria en GPU" (A12) -----------------------------------------


@pytest.mark.parametrize("falla_en", ["codificar", "extraer_malla", "consultar_color"])
def test_sin_memoria_en_gpu(falla_en, foto, deps_falsas, reconstructor_falso, tmp_path):
    reconstructor = reconstructor_falso(
        dispositivo="cuda", error=reconstructor_falso.error_memoria_cuda(), falla_en=falla_en
    )
    falsas = deps_falsas(reconstructor)
    salida = tmp_path / "salida"
    with pytest.raises(ErrorMemoria) as error:
        convertir(foto, RAPIDO, salida, falsas.deps)
    assert str(error.value) == (
        "memoria insuficiente en cuda: baja --mc-resolucion o la textura, o cierra otros programas"
    )
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert not salida.exists()
    assert reconstructor.vivas() == 0
    assert reconstructor.metodos().count("codificar") == 1  # sin reintento

    resultado = convertir(foto, RAPIDO, salida, falsas.deps)  # la siguiente funciona
    assert resultado.dispositivo == "cuda"
    assert falsas.cargas == 1  # con el modelo que ya estaba cargado
    assert sorted(p.name for p in salida.iterdir()) == ARCHIVOS_DE_FOTO


def test_sin_memoria_en_cpu(foto, deps_falsas, reconstructor_falso, tmp_path):
    falsas = deps_falsas(reconstructor_falso(error=MemoryError(), falla_en="extraer_malla"))
    with pytest.raises(ErrorMemoria, match="^memoria insuficiente en cpu: "):
        convertir(foto, RAPIDO, tmp_path / "salida", falsas.deps)
    assert falsas.reconstructor.vivas() == 0


def test_sin_memoria_al_cargar_el_modelo(foto, deps_falsas, tmp_path):
    falsas = deps_falsas(dispositivo="cuda")
    intentos = []

    def cargar_sin_memoria():
        intentos.append(1)
        if len(intentos) == 1:
            raise falsas.reconstructor.error_memoria_cuda()
        return falsas.reconstructor

    deps = dataclasses.replace(falsas.deps, reconstructor=cargar_sin_memoria)
    with pytest.raises(ErrorMemoria, match="en cuda"):
        convertir(foto, RAPIDO, tmp_path / "salida", deps)
    assert falsas.reconstructor.registro == []
    convertir(foto, RAPIDO, tmp_path / "salida", deps)
    assert len(intentos) == 2


def test_un_error_imprevisto_se_propaga_y_libera_la_escena(
    foto, deps_falsas, reconstructor_falso, tmp_path
):
    falsas = deps_falsas(reconstructor_falso(error=RuntimeError("falla del motor")))
    with pytest.raises(RuntimeError, match="^falla del motor$"):
        convertir(foto, RAPIDO, tmp_path / "salida", falsas.deps)
    assert falsas.reconstructor.vivas() == 0
    assert not (tmp_path / "salida").exists()


# --- Memoria: qué dispositivo se agotó y en qué etapa (revisión de la 6.1) --------

MENSAJE_ASIGNADOR_CPU = (
    "[enforce fail at alloc_cpu.cpp:117] data. DefaultCPUAllocator: not enough memory: "
    "you tried to allocate 17592186044416 bytes."
)


def test_sin_memoria_al_decimar_en_cuda_nombra_la_cpu(
    foto, deps_falsas, reconstructor_falso, monkeypatch, tmp_path
):
    # fast-simplification corre en la CPU: su MemoryError es de la RAM aunque la sesión
    # use CUDA, y el mensaje no debe mandar a bajar la resolución de la GPU.
    def simplificar_sin_memoria(vertices, caras, objetivo):
        raise MemoryError()

    monkeypatch.setattr(postproceso, "_simplificar", simplificar_sin_memoria)
    reconstructor = reconstructor_falso(dispositivo="cuda")
    salida = tmp_path / "salida"
    with pytest.raises(ErrorMemoria) as error:
        convertir(foto, RAPIDO, salida, deps_falsas(reconstructor).deps)
    assert str(error.value).startswith("memoria insuficiente en cpu: ")
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert reconstructor.vivas() == 0
    assert not salida.exists()


def test_sin_memoria_al_exportar_no_deja_archivos(
    foto, deps_falsas, reconstructor_falso, monkeypatch, tmp_path
):
    # El MemoryError llega con un archivo ya en el staging: exportar lo deshace y lo
    # relanza tal cual (solo OSError se vuelve ErrorSalida), y completar lo traduce.
    escritos = []
    escribir = exportacion._escribir

    def escribir_sin_memoria(ruta, datos):
        if escritos:
            raise MemoryError()
        escritos.append(ruta)
        escribir(ruta, datos)

    monkeypatch.setattr(exportacion, "_escribir", escribir_sin_memoria)
    reconstructor = reconstructor_falso(dispositivo="cuda")
    salida = tmp_path / "salida"
    with pytest.raises(ErrorMemoria, match="^memoria insuficiente en cpu: ") as error:
        convertir(foto, RAPIDO, salida, deps_falsas(reconstructor).deps)
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert len(escritos) == 1
    assert reconstructor.vivas() == 0
    assert not salida.exists()


class _CudaFalso:
    """``torch.cuda`` de mentira: dice si está inicializado y cuenta ``empty_cache``."""

    def __init__(self, inicializado: bool) -> None:
        self.inicializado = inicializado
        self.vaciados = 0

    def is_initialized(self) -> bool:
        return self.inicializado

    def empty_cache(self) -> None:
        self.vaciados += 1


@pytest.mark.parametrize(
    ("dispositivo", "error", "inicializado", "nombrado", "vaciados"),
    [
        pytest.param("cuda", "cuda", True, "cuda", 1, id="oom-de-cuda"),
        pytest.param("cuda", "ram", True, "cpu", 1, id="memoryerror-en-sesion-cuda"),
        pytest.param("cuda", "asignador", True, "cpu", 1, id="asignador-cpu-en-sesion-cuda"),
        pytest.param("cuda", "cuda", False, "cuda", 0, id="cuda-sin-inicializar"),
        pytest.param("cpu", "ram", True, "cpu", 0, id="sesion-cpu"),
    ],
)
def test_la_cache_de_cuda_se_vacia_en_una_sesion_cuda(
    dispositivo,
    error,
    inicializado,
    nombrado,
    vaciados,
    foto,
    deps_falsas,
    reconstructor_falso,
    monkeypatch,
    tmp_path,
):
    # La rama CUDA de _error_memoria, con un torch falso en sys.modules: no se carga el real.
    cuda = _CudaFalso(inicializado)
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(cuda=cuda))
    excepciones = {
        "cuda": reconstructor_falso.error_memoria_cuda(),
        "ram": MemoryError(),
        "asignador": RuntimeError(MENSAJE_ASIGNADOR_CPU),
    }
    reconstructor = reconstructor_falso(dispositivo=dispositivo, error=excepciones[error])
    with pytest.raises(ErrorMemoria, match=f"^memoria insuficiente en {nombrado}: "):
        convertir(foto, RAPIDO, tmp_path / "salida", deps_falsas(reconstructor).deps)
    assert cuda.vaciados == vaciados
    assert reconstructor.vivas() == 0


@pytest.mark.parametrize("falla_en", ["cargar_imagen", "quitador"])
def test_sin_memoria_al_preparar_nombra_la_cpu(
    falla_en, foto, deps_falsas, reconstructor_falso, monkeypatch, tmp_path
):
    # preparar no pregunta por el dispositivo (cargaría torch): la foto y la quita de
    # fondo son de la CPU, aunque la sesión vaya a usar CUDA.
    def sin_memoria(*args):
        raise MemoryError()

    if falla_en == "cargar_imagen":
        monkeypatch.setattr(pipeline, "cargar_imagen", sin_memoria)
        falsas = deps_falsas(reconstructor_falso(dispositivo="cuda"))
    else:
        falsas = deps_falsas(reconstructor_falso(dispositivo="cuda"), quitador=sin_memoria)
    with pytest.raises(ErrorMemoria) as error:
        preparar(foto, RAPIDO, falsas.deps)
    assert str(error.value).startswith("memoria insuficiente en cpu: ")
    assert error.value.__cause__ is None and error.value.__context__ is None
    assert falsas.cargas == 0
    assert falsas.reconstructor.registro == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["foto.png"]


# --- Etapas, avisos y resultado ---------------------------------------------------


def test_las_etapas_llegan_en_el_orden_de_etapas(foto, deps_falsas, tmp_path):
    obs = ObservadorRegistro()
    convertir(foto, RAPIDO, tmp_path / "salida", deps_falsas(dispositivo="cuda").deps, obs)
    assert obs.etapas() == list(ETAPAS)


def test_preparar_anuncia_el_recorte_y_completar_el_resto(foto, deps_falsas, tmp_path):
    falsas = deps_falsas()
    obs = ObservadorRegistro()
    prep = preparar(foto, RAPIDO, falsas.deps, obs)
    assert obs.etapas() == ["recorte"]
    assert falsas.cargas == 0  # la web muestra el recorte antes de cargar el modelo
    completar(prep, RAPIDO, tmp_path / "salida", falsas.deps, obs)
    assert obs.etapas() == list(ETAPAS)
    assert obs.eventos.count(("aviso", "cpu")) == 1


def test_avisos_en_orden_en_el_resultado_y_en_el_observador(
    archivo_imagen, imagen_sintetica, mascara_circulo, deps_falsas, tmp_path
):
    # Foto de 4200 × 300 con alfa y dos objetos: avisos "reduccion" y "varios_objetos".
    pixeles = imagen_sintetica(4200, 300, alfa="circulo", centro=(0.25, 0.5))
    pixeles[mascara_circulo(300, 4200, centro=(0.75, 0.5)), 3] = 255
    foto_grande = archivo_imagen(pixeles, "foto.png")
    falsas = deps_falsas()  # cpu: aviso "cpu"; 1 280 caras < 20 000: "pocos_triangulos"
    obs = ObservadorRegistro()

    resultado = convertir(foto_grande, _con(textura=512), tmp_path / "salida", falsas.deps, obs)

    codigos = [aviso.codigo for aviso in resultado.avisos]
    assert codigos == ["reduccion", "varios_objetos", "cpu", "pocos_triangulos"]
    assert resultado.avisos[0].texto.startswith("imagen reducida: 4200×300 → 4096×")
    assert resultado.avisos[1:] == (
        aviso_varios_objetos(),
        aviso_cpu(),
        aviso_pocos_triangulos(1_280, 20_000),
    )
    assert obs.eventos == [
        ("etapa", "recorte"),
        ("aviso", "reduccion"),
        ("aviso", "varios_objetos"),
        ("etapa", "reconstruccion"),
        ("aviso", "cpu"),
        ("etapa", "simplificacion"),
        ("aviso", "pocos_triangulos"),
        ("etapa", "horneado"),
        ("etapa", "exportacion"),
    ]
    assert falsas.cargas_quitador == 0  # con alfa útil no hace falta la quita de fondo
    assert resultado.triangulos == 1_280


def test_con_cuda_no_hay_aviso_de_cpu(foto, deps_falsas, tmp_path):
    resultado = convertir(foto, RAPIDO, tmp_path / "salida", deps_falsas(dispositivo="cuda").deps)
    assert resultado.dispositivo == "cuda"
    assert resultado.avisos == ()


def test_resultado_de_una_conversion(foto, deps_falsas, tmp_path):
    falsas = deps_falsas()
    salida = tmp_path / "salida"
    resultado = convertir(foto, RAPIDO, salida, falsas.deps)

    carpeta = salida.resolve()
    assert resultado.nombre == "foto"
    assert resultado.archivos == Archivos(
        glb=carpeta / "foto.glb",
        obj=carpeta / "foto.obj",
        mtl=carpeta / "foto.mtl",
        textura=carpeta / "foto_textura.png",
    )
    assert sorted(p.name for p in salida.iterdir()) == ARCHIVOS_DE_FOTO
    assert 900 <= resultado.triangulos <= 1_100
    assert resultado.dispositivo == "cpu"
    assert resultado.avisos == (aviso_cpu(),)

    # RF-06: dimensión mayor 1,0 m, base en y = 0 y centro de la caja en x = z = 0.
    vertices = _vertices_obj(resultado.archivos.obj)
    minimo, maximo = vertices.min(axis=0), vertices.max(axis=0)
    assert resultado.dimensiones == pytest.approx(tuple(maximo - minimo), abs=1e-6)
    assert max(resultado.dimensiones) == pytest.approx(1.0, rel=1e-6)
    assert minimo[1] == pytest.approx(0.0, abs=1e-7)
    assert ((minimo + maximo) / 2)[[0, 2]] == pytest.approx([0.0, 0.0], abs=1e-7)

    tiempos = dataclasses.asdict(resultado.tiempos)
    total = tiempos.pop("total")
    assert all(segundos >= 0 for segundos in tiempos.values())
    assert total == pytest.approx(sum(tiempos.values()))


def test_el_modelo_se_carga_una_vez_y_su_carga_se_mide_aparte(foto, deps_falsas, tmp_path):
    falsas = deps_falsas(demora_carga=0.2)
    primera = convertir(foto, RAPIDO, tmp_path / "a", falsas.deps)
    segunda = convertir(foto, RAPIDO, tmp_path / "b", falsas.deps)
    assert falsas.cargas == 1
    assert primera.tiempos.carga_modelo >= 0.2
    assert primera.tiempos.reconstruccion < 0.2  # la carga no se suma a la etapa
    assert segunda.tiempos.carga_modelo < 0.05  # ya estaba en caché: ≈ 0


def test_preparar_no_crea_archivos(foto, deps_falsas, tmp_path):
    falsas = deps_falsas()
    antes = sorted(tmp_path.rglob("*"))
    prep = preparar(foto, RAPIDO, falsas.deps)
    assert sorted(tmp_path.rglob("*")) == antes
    assert prep.imagen.shape == (512, 512, 3) and prep.imagen.dtype == np.uint8
    assert prep.nombre == "foto"
    assert prep.avisos == ()
    assert prep.segundos > 0
    assert falsas.quitador.llamadas == 1


def test_libera_la_escena_antes_de_exportar(foto, deps_falsas, monkeypatch, tmp_path):
    falsas = deps_falsas()
    vivas_al_exportar = []
    exportar = pipeline.exportar

    def exportar_espia(modelo, salida, nombre):
        vivas_al_exportar.append(falsas.reconstructor.vivas())
        return exportar(modelo, salida, nombre)

    monkeypatch.setattr(pipeline, "exportar", exportar_espia)
    convertir(foto, RAPIDO, tmp_path / "salida", falsas.deps)
    assert vivas_al_exportar == [0]
    metodos = falsas.reconstructor.metodos()
    assert metodos[:2] == ["codificar", "extraer_malla"]
    assert set(metodos[2:-1]) == {"consultar_color"}
    assert metodos[-1] == "liberar"


def test_observador_nulo_no_hace_nada():
    assert OBSERVADOR_NULO.etapa("recorte") is None
    assert OBSERVADOR_NULO.aviso(aviso_cpu()) is None
    assert repr(OBSERVADOR_NULO) == "OBSERVADOR_NULO"


# --- Horneado con consultar_color ∘ T⁻¹ (A9) --------------------------------------


def test_hornea_con_el_color_del_motor_en_su_marco(
    foto, deps_falsas, reconstructor_falso, monkeypatch, tmp_path
):
    # Rotación del motor ≠ identidad: si el horneado consultara el color en metros del
    # marco final, sin T⁻¹, los colores saldrían de otro lugar y otro eje.
    rotacion = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
    falsas = deps_falsas(reconstructor_falso(rotacion=rotacion))
    modelos = []
    exportar = pipeline.exportar

    def exportar_espia(modelo, salida, nombre):
        modelos.append(modelo)
        return exportar(modelo, salida, nombre)

    monkeypatch.setattr(pipeline, "exportar", exportar_espia)
    convertir(foto, _con(textura=512), tmp_path / "salida", falsas.deps)  # sin decimar
    (modelo,) = modelos

    # Sin decimar, la caja final es la del motor rotada, escalada y trasladada: la
    # posición normalizada de un punto en el marco del motor es la de ``q · R`` en la
    # caja de ``vertices · R``.
    en_el_motor = modelo.vertices.astype(np.float64) @ rotacion
    minimo, extension = en_el_motor.min(axis=0), np.ptp(en_el_motor, axis=0)
    caras = modelo.caras.astype(np.int64)
    esperado = (en_el_motor[caras].mean(axis=1) - minimo) / extension
    uv = modelo.uv[caras].mean(axis=1)
    lado = modelo.textura.shape[0]
    columna = np.clip((uv[:, 0] * lado).astype(int), 0, lado - 1)
    fila = np.clip((uv[:, 1] * lado).astype(int), 0, lado - 1)
    horneado = modelo.textura[fila, columna] / 255
    coinciden = np.abs(horneado - esperado).max(axis=1) <= 8 / 255
    assert coinciden.mean() >= 0.95


# --- Orden del post-proceso (hallazgo de la 4.2; desvío de design §5) -------------


def _placa(lado: int, altura: float) -> Malla:
    """Placa plana de ``lado`` × ``lado`` cuadrados (2·lado² caras) en y = ``altura``."""
    eje = np.linspace(-0.5, 0.5, lado + 1)
    x, z = np.meshgrid(eje, eje, indexing="ij")
    vertices = np.column_stack([x.ravel(), np.full(x.size, altura), z.ravel()])
    i, j = np.meshgrid(np.arange(lado), np.arange(lado), indexing="ij")
    a = (i * (lado + 1) + j).ravel()
    b, c, d = a + 1, a + lado + 1, a + lado + 2
    caras = np.concatenate([np.column_stack([a, b, d]), np.column_stack([a, d, c])])
    return Malla(vertices, caras)


def _juntar(*mallas: Malla) -> Malla:
    desplazamientos = np.cumsum([0] + [len(m.vertices) for m in mallas[:-1]])
    return Malla(
        np.concatenate([m.vertices for m in mallas]),
        np.concatenate([m.caras + d for m, d in zip(mallas, desplazamientos, strict=True)]),
    )


def test_una_pieza_que_la_decimacion_deja_bajo_el_1_por_ciento_no_achica_el_modelo(
    foto, deps_falsas, reconstructor_falso, icosfera, monkeypatch, tmp_path
):
    # El caso de la 4.2: esfera de 81 920 caras más una placa de 1 152 (1,4 %) que agranda
    # la caja a 3 de alto. La decimación deja la placa bajo el 1 %, y con el orden de
    # design §5 la limpieza la borraba después de medir la caja: 0,667 m en vez de 1,0.
    placa = _placa(24, altura=2.0)
    assert len(placa.caras) == 1_152
    falsas = deps_falsas(reconstructor_falso(_juntar(icosfera(6), placa)))
    normalizaciones = []
    normalizacion = pipeline.normalizacion

    def normalizacion_espia(malla, rotacion, dimension_max):
        normalizaciones.append(len(malla.caras))
        return normalizacion(malla, rotacion, dimension_max)

    monkeypatch.setattr(pipeline, "normalizacion", normalizacion_espia)
    resultado = convertir(foto, _con(textura=512), tmp_path / "salida", falsas.deps)
    assert 18_000 <= resultado.triangulos <= 22_000
    assert max(resultado.dimensiones) == pytest.approx(1.0, rel=1e-6)
    assert resultado.dimensiones[1] == pytest.approx(1.0, rel=0.02)  # la esfera, no la placa
    # La limpieza posterior a la decimación ya quitó la placa: la caja se mide una sola
    # vez, sin depender de la segunda normalización de ``_normalizar``.
    assert normalizaciones == [resultado.triangulos]


def test_si_la_ultima_limpieza_quita_una_pieza_se_vuelve_a_normalizar(
    foto, deps_falsas, reconstructor_falso, icosfera, tmp_path
):
    # Una pieza diminuta lejos de la esfera define la caja. A 0,01 m sus caras quedan
    # bajo 1e-12 m² y la limpieza posterior al escalado la quita: sin volver a normalizar,
    # el modelo mediría 0,0033 m en vez de 0,01.
    chica = icosfera(0, radio=1e-4)
    chica = Malla(chica.vertices + [5.0, 0.0, 0.0], chica.caras)
    falsas = deps_falsas(reconstructor_falso(_juntar(icosfera(3), chica)))
    resultado = convertir(foto, _con(textura=512, dimension_max=0.01), tmp_path / "s", falsas.deps)
    assert resultado.triangulos == 1_280
    assert max(resultado.dimensiones) == pytest.approx(0.01, rel=1e-6)


# --- El conteo de triángulos es el final (revisión de la 6.1, hallazgo 1) ---------


def _pieza_diminuta(icosfera, k: int, x: float) -> Malla:
    """Icoesfera de radio 1e-4 en (x, 0, 0): a 0,01 m sus caras quedan bajo 1e-12 m²."""
    chica = icosfera(k, radio=1e-4)
    return Malla(chica.vertices + [x, 0.0, 0.0], chica.caras)


def test_el_aviso_pocos_triangulos_cuenta_las_caras_finales(
    foto, deps_falsas, reconstructor_falso, icosfera, tmp_path
):
    # 1 300 caras llegan a decimar, que no simplifica y avisaba "1 300"; la última
    # limpieza quita la pieza diminuta y el modelo sale con 1 280.
    malla = _juntar(icosfera(3), _pieza_diminuta(icosfera, 0, 5.0))
    falsas = deps_falsas(reconstructor_falso(malla))
    p = _con(textura=512, dimension_max=0.01)
    resultado = convertir(foto, p, tmp_path / "salida", falsas.deps)
    assert resultado.triangulos == 1_280
    avisos = [aviso for aviso in resultado.avisos if aviso.codigo == "pocos_triangulos"]
    assert avisos == [aviso_pocos_triangulos(1_280, p.triangulos)]


def test_si_las_limpiezas_sacan_la_decimacion_del_rango_es_error_interno(
    foto, deps_falsas, reconstructor_falso, icosfera, monkeypatch, tmp_path
):
    # Una decimación que entrega justo el objetivo (2 240) con tres piezas diminutas de
    # 320 caras; a 0,01 m la última limpieza las quita y quedan 1 280, fuera de ± 10 %.
    malla = _juntar(icosfera(3), *(_pieza_diminuta(icosfera, 2, x) for x in (5.0, 7.0, 9.0)))
    objetivo = len(malla.caras)
    assert objetivo == 2_240
    monkeypatch.setattr(pipeline, "decimar", lambda m, objetivo: (m, ()))
    falsas = deps_falsas(reconstructor_falso(malla))
    salida = tmp_path / "salida"
    p = _con(triangulos=objetivo, textura=512, dimension_max=0.01)
    with pytest.raises(ErrorInterno) as error:
        convertir(foto, p, salida, falsas.deps)
    assert str(error.value) == str(ErrorInterno.decimacion_fuera_de_rango(1_280, objetivo))
    assert falsas.reconstructor.vivas() == 0
    assert not salida.exists()


# --- Dependencias reales e importaciones perezosas --------------------------------


def test_importar_pipeline_no_carga_torch_gradio_ni_mcp():
    codigo = (
        "import sys\n"
        "from conversor3d.pipeline import dependencias_reales\n"
        "dependencias_reales()\n"
        "pesados = ('torch', 'gradio', 'mcp', 'rembg', 'onnxruntime', 'tsr', 'transformers')\n"
        "print(sorted(m for m in pesados if m in sys.modules))\n"
    )
    salida = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, timeout=300, check=True
    )
    assert salida.stdout.strip() == "[]"


def test_dependencias_reales_usan_la_carpeta_dada(tmp_path):
    estado = dependencias_reales(tmp_path / "m").estado_modelos()
    assert estado.dir_modelos == tmp_path / "m"
    assert len(estado.faltantes) == len(ARCHIVOS_OBLIGATORIOS)


def test_dependencias_reales_por_defecto_usan_dir_modelos(sin_pesos):
    assert dependencias_reales().estado_modelos().dir_modelos == sin_pesos


def test_dependencias_reales_fijan_una_ruta_relativa_al_crearse(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    deps = dependencias_reales(Path("modelos"))
    monkeypatch.chdir(tmp_path.parent)
    assert deps.estado_modelos().dir_modelos == tmp_path / "modelos"


def test_la_quita_de_fondo_real_busca_su_onnx_en_la_carpeta(tmp_path):
    with pytest.raises(ErrorModelo) as error:
        dependencias_reales(tmp_path).quitador_fondo()
    assert str(tmp_path / "rembg" / "u2net.onnx") in str(error.value)
