"""Línea de comandos ``conversor3d`` (design §3.4, B11 y B18; spec cli, RF-09 y RF-10).

::

    conversor3d <imagen> [--salida DIR] [--triangulos N] [--textura PX]
                [--dimension-max M] [--mc-resolucion N] [--depurar]

Es una puerta delgada sobre ``pipeline.convertir``: arma los ``Parametros``, muestra el
progreso, los avisos y los errores y elige el código de salida. No repite nada del pipeline, así que
no puede divergir de la web ni del servidor MCP (RF-09).

- La ayuda se genera desde ``Parametros()`` y ``RANGOS``: los valores por defecto y los
  rangos no se escriben a mano.
- argparse solo convierte tipos, y un entero no acepta ``1024.0`` (decisión del Director
  en la 6.1). Los rangos los valida ``validar_parametros``, con el mismo texto que en las
  otras puertas, y fallan con el código 2 sin anunciar etapas ni tocar los modelos.
- stdout, solo si la conversión termina bien, apto para scripts (B18): las rutas de los
  cuatro archivos, una por línea, y una línea ``clave=valor`` con el resumen.
- stderr: ``etapa: {etapa}`` al empezar cada etapa, en el orden de ``ETAPAS`` (decisión
  del Director, 9-dic); ``aviso: {texto}`` en el momento en que ocurre cada aviso (B11) y
  ``error: {mensaje}`` al fallar, sin traza. La traza de un error imprevisto se ve con
  ``--depurar``.
- Códigos de salida: 0 éxito, 1 error de la conversión y 2 error de argumentos.

Importar este módulo no carga torch, rembg, gradio ni mcp (RNF-05). Los carga la primera
conversión, con las fábricas de ``dependencias_reales``, después de ``activar_offline``.
"""

from __future__ import annotations

import argparse
import dataclasses
import re
import sys
import traceback
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Final, NoReturn, TextIO

from conversor3d.errores import ErrorConversor, ErrorParametro, mensaje_error_inesperado
from conversor3d.modelos import VARIABLE_MODELOS, activar_offline
from conversor3d.pipeline import Dependencias, convertir, dependencias_reales, validar_parametros
from conversor3d.tipos import Aviso, Etapa, Parametros, Resultado, texto_rango

__all__ = [
    "CODIGO_ARGUMENTOS",
    "CODIGO_ERROR",
    "CODIGO_EXITO",
    "SALIDA_POR_DEFECTO",
    "ObservadorConsola",
    "main",
]

CODIGO_EXITO: Final = 0
CODIGO_ERROR: Final = 1
"""Falló la conversión: foto, modelos, memoria, salida o un error imprevisto."""
CODIGO_ARGUMENTOS: Final = 2
"""Argumentos inválidos: sintaxis (argparse) o un parámetro fuera de ``RANGOS``."""

SALIDA_POR_DEFECTO: Final = Path("salida")
"""Carpeta de salida por defecto, relativa al directorio de trabajo; la crea ``exportar``."""

_AYUDAS: Final[Mapping[str, tuple[str, str]]] = MappingProxyType(
    {
        "triangulos": ("N", "triángulos objetivo del modelo"),
        "textura": ("PX", "lado de la textura horneada, en píxeles"),
        "dimension_max": ("M", "dimensión mayor del modelo, en metros"),
        "mc_resolucion": (
            "N",
            (
                "avanzada, no está en la web: celdas por eje de marching cubes; más celdas "
                "dan más detalle y usan más memoria"
            ),
        ),
    }
)
"""Por campo de ``Parametros``: el nombre del valor en la ayuda y qué es. Sin números."""

_EPILOGO: Final = f"""\
Al terminar bien, stdout trae las rutas de los cuatro archivos, una por línea, y
una línea de resumen:
  triangulos=<M> dimensiones_m=<x>,<y>,<z> dispositivo=<cuda o cpu> tiempo_s=<total>
El progreso (etapa: <nombre>), los avisos y los errores van a stderr. Códigos de
salida: 0 éxito, 1 error de la conversión y 2 argumentos inválidos.

Los modelos se leen de models/ (o de la carpeta de {VARIABLE_MODELOS}), sin usar la red."""


# --- Observador -------------------------------------------------------------------


class ObservadorConsola:
    """Observador de la CLI: progreso y avisos en stderr, en el momento (B11, RF-10).

    Escribe ``etapa: {etapa}`` al empezar cada etapa (con el nombre de ``ETAPAS``,
    decisión del Director del 9-dic: en CPU, la reconstrucción tarda casi un minuto) y
    ``aviso: {texto}`` por cada aviso. stdout no cambia. Por defecto escribe en el
    ``sys.stderr`` del momento; ``flujo`` lo reemplaza en las pruebas. Nunca lanza
    (contrato de ``Observador``): si no hay dónde escribir, la línea se pierde y la
    conversión sigue.
    """

    def __init__(self, flujo: TextIO | None = None) -> None:
        self._flujo = flujo

    def aviso(self, aviso: Aviso) -> None:
        self._escribir(f"aviso: {aviso.texto}")

    def etapa(self, etapa: Etapa) -> None:
        self._escribir(f"etapa: {etapa}")

    def _escribir(self, linea: str) -> None:
        flujo = self._flujo if self._flujo is not None else sys.stderr
        if flujo is None:  # pythonw: sin consola; print(file=None) iría a stdout
            return
        try:
            print(linea, file=flujo, flush=True)
        except (OSError, ValueError):  # stderr cerrado, tubería rota o sin codificación
            pass


# --- Argumentos -------------------------------------------------------------------


class _Formato(argparse.RawDescriptionHelpFormatter):
    """Ayuda de argparse con "uso:" en vez de "usage:"; el epílogo sale tal cual."""

    def add_usage(self, usage, actions, groups, prefix=None):  # type: ignore[no-untyped-def]
        super().add_usage(usage, actions, groups, "uso: " if prefix is None else prefix)


_MENSAJES_ARGPARSE: Final = (
    (re.compile(r"^the following arguments are required: "), "faltan argumentos: "),
    (re.compile(r"^unrecognized arguments: "), "argumentos desconocidos: "),
    (re.compile(r"^argument (\S+): expected one argument$"), r"la opción \1 necesita un valor"),
    (re.compile(r"^argument (\S+): "), r"\1: "),
)
"""Los mensajes de argparse (Python 3.12) que se traducen; los demás quedan en inglés."""


def _traducir(mensaje: str) -> str:
    for patron, reemplazo in _MENSAJES_ARGPARSE:
        traducido, cambios = patron.subn(reemplazo, mensaje, count=1)
        if cambios:
            return traducido
    return mensaje


class _Analizador(argparse.ArgumentParser):
    """``ArgumentParser`` que avisa los errores de sintaxis en español, con el código 2."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(CODIGO_ARGUMENTOS, f"error: {_traducir(message)}\n")


def _entero(texto: str) -> int:
    """Convierte un argumento con ``int``: ``1024.0`` no es un entero."""
    try:
        return int(texto)
    except ValueError:
        raise argparse.ArgumentTypeError(f"se esperaba un número entero: {texto!r}") from None


def _decimal(texto: str) -> float:
    """Convierte un argumento con ``float``; el separador decimal es el punto (B18)."""
    try:
        return float(texto)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"se esperaba un número con punto decimal: {texto!r}"
        ) from None


def _opcion(campo: str) -> str:
    """``dimension_max`` → ``--dimension-max``."""
    return "--" + campo.replace("_", "-")


def _analizador() -> argparse.ArgumentParser:
    """Las opciones de la spec cli, generadas desde ``Parametros()`` y ``RANGOS`` (§2.1)."""
    analizador = _Analizador(
        prog="conversor3d",
        description=(
            "Convierte el objeto principal de una foto en un modelo 3D utilizable: "
            "glb, obj, mtl y la textura en png."
        ),
        epilog=_EPILOGO,
        formatter_class=_Formato,
        add_help=False,
        allow_abbrev=False,  # sin abreviaturas: un script con --tri no cambia de sentido
    )
    argumentos = analizador.add_argument_group("argumentos")
    argumentos.add_argument("imagen", type=Path, help="foto del objeto en JPG, PNG o WebP")

    opciones = analizador.add_argument_group("opciones")
    opciones.add_argument(
        "--salida",
        type=Path,
        default=SALIDA_POR_DEFECTO,
        metavar="DIR",
        help=f"carpeta de los cuatro archivos; se crea al exportar (por defecto: "
        f"{SALIDA_POR_DEFECTO})",
    )
    por_defecto = Parametros()
    for campo in dataclasses.fields(por_defecto):
        valor = getattr(por_defecto, campo.name)
        nombre_valor, descripcion = _AYUDAS[campo.name]
        opciones.add_argument(
            _opcion(campo.name),
            type=_entero if isinstance(valor, int) else _decimal,
            default=valor,
            metavar=nombre_valor,
            help=f"{descripcion} (por defecto: {valor}; válidos: {texto_rango(campo.name)})",
        )
    opciones.add_argument(
        "--depurar",
        action="store_true",
        help="muestra la traza de un error interno, para informarlo",
    )
    opciones.add_argument("-h", "--help", action="help", help="muestra esta ayuda y termina")
    return analizador


# --- Salida -----------------------------------------------------------------------


def _numero(valor: float) -> str:
    """Punto decimal, sin separador de miles ni notación científica, hasta el µm (B18)."""
    return f"{valor:.6f}".rstrip("0").rstrip(".")


def _resumen(resultado: Resultado) -> str:
    """``triangulos=<M> dimensiones_m=<x>,<y>,<z> dispositivo=<d> tiempo_s=<total>``."""
    dimensiones = ",".join(_numero(d) for d in resultado.dimensiones)
    return (
        f"triangulos={resultado.triangulos} dimensiones_m={dimensiones} "
        f"dispositivo={resultado.dispositivo} tiempo_s={resultado.tiempos.total:.1f}"
    )


def _imprimir(resultado: Resultado) -> None:
    """stdout de una conversión exitosa (design §3.4): cuatro rutas y el resumen."""
    archivos = resultado.archivos
    for ruta in (archivos.glb, archivos.obj, archivos.mtl, archivos.textura):
        _linea(str(ruta))
    _linea(_resumen(resultado))
    sys.stdout.flush()


def _linea(texto: str) -> None:
    """Una línea de stdout. En Windows, redirigido, stdout usa la página de códigos local
    y es estricto: un carácter que no entra sale como escape, sin tirar la conversión."""
    try:
        print(texto)
    except UnicodeEncodeError:
        codificacion = sys.stdout.encoding or "utf-8"
        print(texto.encode(codificacion, "backslashreplace").decode(codificacion))


def _fallar(mensaje: str, codigo: int) -> int:
    print(f"error: {mensaje}", file=sys.stderr, flush=True)
    return codigo


# --- main -------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None, deps: Dependencias | None = None) -> int:
    """Corre la CLI y devuelve el código de salida: 0, 1 o 2 (spec cli).

    ``argv`` son los argumentos sin el programa (por defecto, ``sys.argv[1:]``). ``deps``
    reemplaza a ``dependencias_reales()``, que es lo que usan las pruebas con dobles.

    En este orden: argparse (``--help`` termina con 0 y un error de sintaxis, con 2),
    ``validar_parametros`` (2, sin anunciar etapas ni tocar los modelos),
    ``activar_offline`` y ``convertir`` con ``ObservadorConsola``. Un ``ErrorConversor``
    termina con 1 y su mensaje; cualquier otra excepción, con 1 y "error interno (Tipo)",
    con la traza solo con ``--depurar``. ``KeyboardInterrupt`` no se atrapa.
    """
    try:
        args = _analizador().parse_args(argv)
    except SystemExit as fin:  # --help o un error de sintaxis: argparse ya escribió
        return fin.code if isinstance(fin.code, int) else CODIGO_ARGUMENTOS

    p = Parametros(
        **{campo.name: getattr(args, campo.name) for campo in dataclasses.fields(Parametros)}
    )
    try:
        # preparar anuncia la etapa "recorte" antes de validar: aquí se valida primero.
        validar_parametros(p)
    except ErrorParametro as error:
        return _fallar(str(error), CODIGO_ARGUMENTOS)

    activar_offline()  # antes de las fábricas de dependencias_reales (rembg, transformers)
    try:
        resultado = convertir(
            args.imagen,
            p,
            args.salida,
            dependencias_reales() if deps is None else deps,
            ObservadorConsola(),
        )
    except ErrorParametro as error:  # completar vuelve a validar
        return _fallar(str(error), CODIGO_ARGUMENTOS)
    except ErrorConversor as error:
        return _fallar(str(error), CODIGO_ERROR)
    except Exception as error:  # noqa: BLE001 — imprevista: "error interno (Tipo)" (B11)
        if args.depurar:
            traceback.print_exc(file=sys.stderr)
        return _fallar(mensaje_error_inesperado(error), CODIGO_ERROR)

    try:
        _imprimir(resultado)
    except OSError:  # tubería cerrada (`| head`): los archivos ya están publicados
        pass
    return CODIGO_EXITO


if __name__ == "__main__":
    sys.exit(main())
