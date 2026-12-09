"""Orquestación de la conversión: de la foto a los cuatro archivos (design §3.3 y §5).

La usan las tres puertas: ``convertir = completar ∘ preparar``. La CLI y el servidor MCP
llaman a ``convertir``; la web llama a ``preparar``, muestra el recorte y después llama a
``completar`` (A21). Como es el mismo código, las puertas no pueden divergir (RF-09).

Este módulo no hace nada propio: valida, llama a los módulos del paquete en orden,
anuncia las etapas, mide los tiempos y traduce el error de memoria. Solo importa el
paquete. torch, rembg y ``tsr`` se cargan recién cuando una conversión llama a las
fábricas de ``dependencias_reales`` (A11): los adaptadores los importan adentro de sus
funciones. Importar este módulo no carga torch, gradio ni mcp (RNF-05).

**Orden del post-proceso (desvío de design §5, hallazgo de la tarea 4.2).** Design §5
dice ``limpiar → decimar → normalizacion → aplicar → limpiar → normales``. Con ese orden,
la segunda limpieza puede borrar una pieza que la decimación dejó por debajo del 1 % de
las caras, *después* de medir la caja: con una esfera de 81 920 caras más una placa de
1 152 y objetivo 20 000, el modelo sale de 0,667 m en lugar de 1,0 m, y ``validar_final``
no lo detecta. Aquí el orden es::

    limpiar → decimar → limpiar → normalizacion → aplicar → float32 → limpiar → normales

y, si esa última limpieza todavía quita caras (caras que se vuelven degeneradas al
escalar o al redondear), se vuelve a normalizar sobre la malla limpia (``_normalizar``).
Después vienen UV, horneado con ``consultar_color ∘ T⁻¹``, ``validar_final``,
``liberar`` y la exportación.
"""

from __future__ import annotations

import gc
import numbers
import os
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

import numpy as np
import numpy.typing as npt

from conversor3d import modelos
from conversor3d.entrada import cargar_imagen
from conversor3d.errores import (
    ErrorGeometriaVacia,
    ErrorInterno,
    ErrorMemoria,
    ErrorModelo,
    ErrorParametro,
    aviso_pocos_triangulos,
)
from conversor3d.exportacion import exportar
from conversor3d.postproceso import (
    aplicar,
    decimar,
    en_tolerancia,
    inversa,
    limpiar,
    normales_vertice,
    normalizacion,
    validar_final,
)
from conversor3d.reconstruccion import (
    Reconstructor,
    cargar_triposr,
    dispositivo_sin_memoria,
    elegir_dispositivo,
    es_error_memoria,
)
from conversor3d.segmentacion import mascara_objeto, preparar_imagen, quitador_rembg
from conversor3d.textura import desplegar_uv, hornear
from conversor3d.tipos import (
    RANGOS,
    Aviso,
    Dispositivo,
    Escena,
    EstadoModelos,
    Etapa,
    Intervalo,
    Malla,
    ModeloFinal,
    Parametros,
    Preparacion,
    QuitadorFondo,
    Resultado,
    Similitud,
    Tiempos,
)

__all__ = [
    "OBSERVADOR_NULO",
    "Dependencias",
    "Observador",
    "completar",
    "convertir",
    "dependencias_reales",
    "preparar",
    "validar_parametros",
    "verificar_modelos",
]


# --- Dependencias y observador (design §3.3) --------------------------------------


@dataclass(frozen=True)
class Dependencias:
    """Lo que la conversión toma del entorno, como fábricas sin argumentos (RNF-05).

    El pipeline las llama recién cuando las necesita, así nada pesado se carga antes de
    tiempo: una foto o un parámetro inválidos fallan sin tocar el modelo. Las reales
    las arma ``dependencias_reales``; las pruebas usan ``deps_falsas``
    (``tests/conftest.py``).
    """

    estado_modelos: Callable[[], EstadoModelos]  # sin cargar nada
    dispositivo: Callable[[], tuple[Dispositivo, tuple[Aviso, ...]]]  # sin cargar el modelo
    quitador_fondo: Callable[[], QuitadorFondo]  # perezoso y cacheado
    reconstructor: Callable[[], Reconstructor]  # perezoso y cacheado (A11)


class Observador(Protocol):
    """Recibe el avance de una conversión, en el momento en que ocurre.

    Cada puerta lo muestra a su manera (design §2.4): la CLI escribe los avisos en
    stderr y la web pone eventos en una cola (A21). No debe lanzar excepciones.
    """

    def aviso(self, aviso: Aviso) -> None:
        """Un aviso no fatal, en orden de aparición (RF-10)."""
        ...

    def etapa(self, etapa: Etapa) -> None:
        """Empieza ``etapa``; llegan en el orden de ``ETAPAS``."""
        ...


class _ObservadorNulo:
    """Observador que no hace nada: el valor por defecto de ``preparar`` y ``completar``."""

    def aviso(self, aviso: Aviso) -> None:
        pass

    def etapa(self, etapa: Etapa) -> None:
        pass

    def __repr__(self) -> str:
        return "OBSERVADOR_NULO"


OBSERVADOR_NULO: Final[Observador] = _ObservadorNulo()


# --- Validaciones -----------------------------------------------------------------

_CAMPOS_ENTEROS: Final = frozenset(
    campo for campo in RANGOS if isinstance(getattr(Parametros(), campo), int)
)
"""Campos que deben ser enteros: los que valen un ``int`` en ``Parametros()``."""


def validar_parametros(p: Parametros) -> None:
    """Rechaza el primer campo de ``p`` fuera de ``RANGOS``, en ese orden (design §2.1).

    Un intervalo es cerrado; un conjunto se compara por pertenencia. ``triangulos``,
    ``textura`` y ``mc_resolucion`` tienen que ser enteros (``1500.5``, ``1024.0`` o
    ``True`` se rechazan: cada puerta convierte el tipo antes) y ``dimension_max``, un
    número finito. Es pura: no carga nada ni toca el disco.

    Raises:
        ErrorParametro: "{campo} fuera de rango: {valor}; valores válidos: {rango}".
    """
    for campo, rango in RANGOS.items():
        valor = getattr(p, campo)
        if not _en_rango(valor, rango, entero=campo in _CAMPOS_ENTEROS):
            raise ErrorParametro.fuera_de_rango(campo, valor)


def _en_rango(valor: object, rango: Intervalo | tuple[int, ...], *, entero: bool) -> bool:
    """``valor`` es del tipo del campo y cae en ``rango``. NaN e infinito nunca caen."""
    tipo = numbers.Integral if entero else numbers.Real
    if isinstance(valor, bool) or not isinstance(valor, tipo):
        return False
    if isinstance(rango, Intervalo):  # nunca isinstance(rango, tuple): Intervalo es una tupla
        return rango.minimo <= valor <= rango.maximo  # con NaN, las dos comparaciones dan False
    return valor in rango


def verificar_modelos(deps: Dependencias) -> None:
    """Comprueba que estén los 4 archivos de modelo (B12), sin abrirlos ni cargarlos.

    Raises:
        ErrorModelo: con la ruta del primer archivo que falta y cómo obtenerlo.
    """
    faltantes = deps.estado_modelos().faltantes
    if faltantes:
        raise ErrorModelo.faltante(faltantes[0].ruta)


# --- preparar: etapa "recorte" ----------------------------------------------------


def preparar(
    origen: Path,
    p: Parametros,
    deps: Dependencias,
    obs: Observador = OBSERVADOR_NULO,
) -> Preparacion:
    """Valida, carga la foto y arma la imagen preparada de 512 × 512 (etapa ``recorte``).

    En este orden (design §5): ``validar_parametros``, ``cargar_imagen``,
    ``verificar_modelos`` y la máscara con la imagen preparada. Cada falla sale antes de
    cargar el modelo de reconstrucción. La quita de fondo se pide a ``deps`` solo si la
    foto no trae un alfa útil.

    No crea archivos ni carpetas. Los avisos (``reduccion``, ``varios_objetos``) llegan al
    observador en el momento y quedan en ``Preparacion.avisos``.

    Si se agota la memoria (``es_error_memoria``), lanza ``ErrorMemoria`` en ``cpu``: la
    carga de la foto y la quita de fondo corren en la CPU, y ``preparar`` no pregunta por
    el dispositivo (eso carga torch).

    Raises:
        ErrorParametro, ErrorEntrada, ErrorModelo, ErrorSinObjeto, ErrorMemoria.
    """
    obs.etapa("recorte")
    inicio = time.perf_counter()
    try:
        return _preparacion(origen, p, deps, obs, inicio)
    except Exception as exc:
        if not es_error_memoria(exc):
            raise
    # Fuera del ``except``, como en ``completar``: el error nuevo no encadena la
    # excepción, y sus marcos (con la foto y la máscara) ya no tienen referencias.
    raise _error_memoria("cpu", vaciar_cuda=False)


def _preparacion(
    origen: Path, p: Parametros, deps: Dependencias, obs: Observador, inicio: float
) -> Preparacion:
    """El cuerpo de ``preparar``, sin la traducción del error de memoria."""
    validar_parametros(p)
    imagen = cargar_imagen(origen)
    _avisar(obs, imagen.avisos)
    verificar_modelos(deps)
    mascara, alfa_suave, avisos_mascara = mascara_objeto(imagen, _quitador_perezoso(deps))
    _avisar(obs, avisos_mascara)
    preparada = preparar_imagen(imagen.rgb, alfa_suave, mascara)
    return Preparacion(
        imagen=preparada,
        mascara=mascara,
        nombre=imagen.nombre,
        avisos=imagen.avisos + avisos_mascara,
        segundos=time.perf_counter() - inicio,
    )


def _quitador_perezoso(deps: Dependencias) -> QuitadorFondo:
    """``QuitadorFondo`` que pide el real a ``deps`` recién cuando se lo invoca."""

    def quitar(rgb: npt.NDArray[np.uint8]) -> npt.NDArray[np.uint8]:
        return deps.quitador_fondo()(rgb)

    return quitar


def _avisar(obs: Observador, avisos: Iterable[Aviso]) -> None:
    for aviso in avisos:
        obs.aviso(aviso)


# --- completar: reconstrucción, post-proceso, horneado y exportación --------------


class _Etapas:
    """Anuncia cada etapa al observador y mide cuánto dura, con ``time.perf_counter``."""

    def __init__(self, obs: Observador) -> None:
        self._obs = obs
        self._actual: Etapa | None = None
        self._inicio = 0.0
        self.segundos: dict[Etapa, float] = {}

    def empezar(self, etapa: Etapa) -> None:
        self.terminar()
        self._obs.etapa(etapa)
        self._actual = etapa
        self._inicio = time.perf_counter()

    def terminar(self) -> None:
        if self._actual is not None:
            self.segundos[self._actual] = time.perf_counter() - self._inicio
            self._actual = None


def completar(
    prep: Preparacion,
    p: Parametros,
    salida: Path,
    deps: Dependencias,
    obs: Observador = OBSERVADOR_NULO,
) -> Resultado:
    """Reconstruye, post-procesa, hornea y exporta la imagen preparada.

    Etapas, en el orden de ``ETAPAS``:

    - ``reconstruccion``: ``deps.dispositivo()`` (aviso de CPU), ``deps.reconstructor()``
      (la carga se mide aparte, en ``Tiempos.carga_modelo``), ``codificar`` y
      ``extraer_malla`` a ``p.mc_resolucion``; una malla sin caras es
      ``ErrorGeometriaVacia``;
    - ``simplificacion``: limpieza, decimación, normalización y normales, en el orden del
      docstring del módulo;
    - ``horneado``: UV, horneado con ``consultar_color ∘ T⁻¹`` y ``validar_final``;
    - ``exportacion``: ``exportar``, que publica los cuatro archivos de forma atómica.

    La escena se libera siempre (``finally``), antes de exportar. Si se agota la memoria
    (``es_error_memoria``) desde la carga del modelo hasta la exportación, se liberan la
    escena y la memoria y se lanza ``ErrorMemoria`` con el dispositivo que se quedó sin
    memoria (``dispositivo_sin_memoria``: la RAM es ``cpu`` aunque la sesión use CUDA).
    Sin reintento en otro dispositivo, sin archivos y con el modelo todavía cargado, así
    la conversión siguiente funciona (A12).

    ``Resultado.avisos`` lleva los de ``prep`` y después los de esta llamada, en orden;
    al observador solo llegan los nuevos (los de ``prep`` ya los anunció ``preparar``).

    Raises:
        ErrorParametro, ErrorModelo, ErrorGeometriaVacia, ErrorMemoria, ErrorSalida,
        ErrorInterno. Cualquier otra excepción se propaga sin cambios.
    """
    validar_parametros(p)
    avisos = list(prep.avisos)

    def avisar(nuevos: Iterable[Aviso]) -> None:
        for aviso in nuevos:
            obs.aviso(aviso)
            avisos.append(aviso)

    etapas = _Etapas(obs)
    etapas.empezar("reconstruccion")
    dispositivo, avisos_dispositivo = deps.dispositivo()
    avisar(avisos_dispositivo)

    agotado: Dispositivo | None = None
    try:
        modelo, carga = _modelo_final(prep, p, deps, etapas, avisar)
        etapas.empezar("exportacion")
        archivos = exportar(modelo, salida, prep.nombre)
        etapas.terminar()
    except Exception as exc:
        if not es_error_memoria(exc):
            raise
        agotado = dispositivo_sin_memoria(exc, dispositivo)
    if agotado is not None:
        # Fuera del ``except``: la excepción y sus marcos (con la escena, el volumen y la
        # malla densa) ya no tienen referencias, y el error nuevo no las encadena.
        raise _error_memoria(agotado, vaciar_cuda=dispositivo == "cuda")

    segundos = etapas.segundos
    tiempos = Tiempos(
        recorte=prep.segundos,
        carga_modelo=carga,
        reconstruccion=segundos["reconstruccion"] - carga,
        simplificacion=segundos["simplificacion"],
        horneado=segundos["horneado"],
        exportacion=segundos["exportacion"],
        total=prep.segundos + sum(segundos.values()),
    )
    vertices = modelo.vertices.astype(np.float64)
    ancho, alto, profundidad = (float(d) for d in vertices.max(axis=0) - vertices.min(axis=0))
    return Resultado(
        nombre=prep.nombre,
        archivos=archivos,
        triangulos=len(modelo.caras),
        dimensiones=(ancho, alto, profundidad),
        dispositivo=dispositivo,
        tiempos=tiempos,
        avisos=tuple(avisos),
    )


def _modelo_final(
    prep: Preparacion,
    p: Parametros,
    deps: Dependencias,
    etapas: _Etapas,
    avisar: Callable[[Iterable[Aviso]], None],
) -> tuple[ModeloFinal, float]:
    """Etapas ``reconstruccion``, ``simplificacion`` y ``horneado``; libera la escena siempre.

    Devuelve el modelo validado y los segundos de la carga del reconstructor.
    """
    inicio_carga = time.perf_counter()
    reconstructor = deps.reconstructor()
    carga = time.perf_counter() - inicio_carga

    escena = reconstructor.codificar(prep.imagen)
    try:
        densa = reconstructor.extraer_malla(escena, p.mc_resolucion)
        if np.asarray(densa.caras).size == 0:
            raise ErrorGeometriaVacia()

        etapas.empezar("simplificacion")
        malla = limpiar(densa)
        malla, avisos_decimacion = decimar(malla, p.triangulos)
        malla = limpiar(malla)  # la decimación puede dejar piezas bajo el 1 %: antes de medir
        malla, t = _normalizar(malla, reconstructor.rotacion_a_gltf, p.dimension_max)
        avisar(_controlar_triangulos(avisos_decimacion, len(malla.caras), p.triangulos))
        normales = normales_vertice(malla)

        etapas.empezar("horneado")
        modelo = _hornear(malla, normales, t, reconstructor, escena, p.textura)
        validar_final(modelo)
    finally:
        reconstructor.liberar(escena)
    return modelo, carga


def _controlar_triangulos(
    avisos: tuple[Aviso, ...], triangulos: int, objetivo: int
) -> tuple[Aviso, ...]:
    """Rehace el control de ``decimar`` con las caras finales (RF-04, B6).

    ``decimar`` cuenta antes de las limpiezas que la siguen, y esas limpiezas pueden
    quitar piezas chicas o caras degeneradas. Con ``triangulos``, las caras que quedan:

    - si no se decimó (``decimar`` dio el aviso ``pocos_triangulos``), el aviso se rehace
      con ese conteo, el mismo de ``Resultado.triangulos``;
    - si se decimó, el conteo tiene que seguir en objetivo ± 10 % (``en_tolerancia``);
      si no, ``ErrorInterno`` como en B6. Las limpiezas solo quitan caras, así que solo
      puede quedar por debajo.

    Devuelve los avisos de la decimación, con el de ``pocos_triangulos`` rehecho.
    """
    if any(aviso.codigo == "pocos_triangulos" for aviso in avisos):
        return tuple(
            aviso_pocos_triangulos(triangulos, objetivo)
            if aviso.codigo == "pocos_triangulos"
            else aviso
            for aviso in avisos
        )
    if not en_tolerancia(triangulos, objetivo):
        raise ErrorInterno.decimacion_fuera_de_rango(triangulos, objetivo)
    return avisos


def _normalizar(
    malla: Malla, rotacion: npt.NDArray[np.float64], dimension_max: float
) -> tuple[Malla, Similitud]:
    """Lleva la malla limpia al marco final y la redondea a float32 (RF-06, A9).

    ``normalizacion`` mide la caja con todos los vértices, así que la malla tiene que
    llegar limpia. Después de escalar y redondear a float32 se limpia otra vez: alguna
    cara chica puede quedar degenerada (área ≤ 1e-12 m²) y quitarla puede dejar sin caras
    a una pieza o achicar la caja. Si esa limpieza quita caras, se vuelve a normalizar
    sobre la malla limpia, llevada de vuelta al marco del motor con ``inversa``; si no
    quita ninguna, la caja medida sigue valiendo. Termina porque cada vuelta que no sale
    tiene menos caras que la anterior.

    Devuelve la malla final (vértices float64 con valores exactos en float32) y la
    similitud ``t`` que la produjo, para hornear con ``T⁻¹``.
    """
    while True:
        t = normalizacion(malla, rotacion, dimension_max)
        redondeados = aplicar(t, malla.vertices).astype(np.float32).astype(np.float64)
        final = limpiar(Malla(redondeados, malla.caras))
        if len(final.caras) == len(malla.caras):
            return final, t
        malla = Malla(aplicar(inversa(t), final.vertices), final.caras)


def _hornear(
    malla: Malla,
    normales: npt.NDArray[np.float64],
    t: Similitud,
    reconstructor: Reconstructor,
    escena: Escena,
    resolucion: int,
) -> ModeloFinal:
    """UV con xatlas y textura horneada desde el color del motor (design §6.2, A9).

    Los vértices ya están en metros del marco final; el motor responde en el suyo, así
    que cada punto se lleva de vuelta con ``T⁻¹`` antes de consultar el color. Las
    normales, calculadas sobre la malla soldada, se reindexan con ``vmapping``: las
    costuras de UV no se notan en el sombreado.
    """
    vmapping, caras, uv = desplegar_uv(malla, resolucion)
    vertices = malla.vertices[vmapping]
    hacia_el_motor = inversa(t)

    def campo(puntos: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
        return reconstructor.consultar_color(escena, aplicar(hacia_el_motor, puntos))

    textura = hornear(vertices, uv, caras, campo, resolucion)
    return ModeloFinal(
        vertices=vertices.astype(np.float32),
        normales=normales[vmapping].astype(np.float32),
        uv=np.asarray(uv, dtype=np.float32),
        caras=caras.astype(np.uint32),
        textura=textura,
    )


def _error_memoria(agotado: Dispositivo, *, vaciar_cuda: bool) -> ErrorMemoria:
    """Libera lo que se pueda y arma el ``ErrorMemoria`` de ``agotado`` (design §6.6).

    La escena ya se liberó en ``_modelo_final``. Aquí se recolectan los ciclos que dejó
    la excepción y, si la sesión usa CUDA (``vaciar_cuda``), se devuelve al driver la
    memoria que el asignador de torch tenía reservada, aunque la que se agotó haya sido
    la RAM. torch no se importa: si la sesión usa CUDA, ya está cargado.
    """
    gc.collect()
    if vaciar_cuda:
        cuda = getattr(sys.modules.get("torch"), "cuda", None)
        if cuda is not None and cuda.is_initialized():
            cuda.empty_cache()
    return ErrorMemoria.en(agotado)


# --- convertir y dependencias reales ----------------------------------------------


def convertir(
    origen: Path,
    p: Parametros,
    salida: Path,
    deps: Dependencias,
    obs: Observador = OBSERVADOR_NULO,
) -> Resultado:
    """``completar(preparar(origen, p, deps, obs), p, salida, deps, obs)``: la CLI y el MCP."""
    return completar(preparar(origen, p, deps, obs), p, salida, deps, obs)


_ONNX_REMBG: Final = next(
    relativa for componente, relativa in modelos.ARCHIVOS_OBLIGATORIOS if componente == "rembg"
)


def dependencias_reales(dir_modelos: Path | None = None) -> Dependencias:
    """Las dependencias de verdad, sobre ``dir_modelos`` o ``modelos.dir_modelos()`` (B13).

    Armarlas no importa torch ni rembg ni carga nada. Cada fábrica importa su motor
    recién al llamarla, y lo deja en caché para el resto del proceso (A11):

    - ``estado_modelos``: ``modelos.estado_modelos``; solo mira si existen los archivos;
    - ``dispositivo``: ``elegir_dispositivo``; importa torch para preguntar por CUDA;
    - ``quitador_fondo``: ``quitador_rembg`` con ``rembg/u2net.onnx``;
    - ``reconstructor``: ``cargar_triposr`` en el dispositivo elegido.

    Una ruta relativa se resuelve ahora, contra el directorio de trabajo. Las cachés no
    están pensadas para dos primeras cargas simultáneas: cada puerta convierte de a una
    (design §3.3).
    """
    base = modelos.dir_modelos() if dir_modelos is None else Path(os.path.abspath(dir_modelos))
    onnx = base.joinpath(*_ONNX_REMBG.parts)
    return Dependencias(
        estado_modelos=lambda: modelos.estado_modelos(base),
        dispositivo=elegir_dispositivo,
        quitador_fondo=lambda: quitador_rembg(onnx),
        reconstructor=lambda: cargar_triposr(base, elegir_dispositivo()[0]),
    )
