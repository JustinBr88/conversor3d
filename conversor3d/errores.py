"""Errores y avisos del conversor: jerarquía y textos únicos (design §2.4 y §2.5).

Todo texto de error o de aviso que ve el usuario sale de una plantilla de este
módulo, así la CLI, la web y el servidor MCP muestran exactamente lo mismo. Cada
puerta los presenta a su manera sin cambiar el texto.

Los mensajes de error empiezan en minúscula porque cada puerta les antepone algo
("error: " en la CLI, el nombre de la herramienta en MCP); la web les pone mayúscula
inicial. El aviso de CPU es literal de la spec reconstruccion-3d y empieza en
mayúscula.

Un ``ErrorConversor`` nunca se muestra con traza: ``str(e) == e.mensaje``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, Self

from conversor3d.tipos import TOLERANCIA_TRIANGULOS, Aviso, Dispositivo, texto_rango

# --- Plantillas de errores (§2.5) -------------------------------------------------

COMANDO_OBTENER_MODELOS: Final = "uv run python scripts/obtener_modelos.py"

PLANTILLA_PARAMETRO: Final = "{campo} fuera de rango: {valor}; valores válidos: {rango}"
PLANTILLA_IMAGEN_INEXISTENTE: Final = "no existe la imagen: {ruta}"
PLANTILLA_FORMATO_NO_ADMITIDO: Final = (
    "{nombre}: formato no admitido o archivo dañado; usa JPG, PNG o WebP"
)
PLANTILLA_IMAGEN_DEMASIADO_GRANDE: Final = (
    "{nombre}: imagen demasiado grande para abrirla de forma segura"
)
MENSAJE_SIN_OBJETO: Final = "no se encontró un objeto en la foto"
PLANTILLA_MODELO_FALTANTE: Final = (
    "falta el archivo de modelo {ruta}; descárgalo con: " + COMANDO_OBTENER_MODELOS
)
# design §2.5 abrevia este texto ("…no coincide con SHA256SUMS; vuelve a descargarlo
# con: …"); los "…" se completan como en el mensaje del archivo faltante.
PLANTILLA_MODELO_SHA256: Final = (
    "el archivo de modelo {ruta} no coincide con SHA256SUMS; vuelve a descargarlo con: "
    + COMANDO_OBTENER_MODELOS
)
MENSAJE_GEOMETRIA_VACIA: Final = "la reconstrucción no produjo geometría"
PLANTILLA_MEMORIA: Final = (
    "memoria insuficiente en {dispositivo}: baja --mc-resolucion o la textura, "
    "o cierra otros programas"
)
PLANTILLA_SALIDA: Final = "no se puede escribir en {ruta}: {causa}"
# Detalles que la exportación suma a la causa de ErrorSalida (tarea 5.2, design §6.1).
DETALLE_SALIDA_SIN_REVERTIR: Final = "no se pudo deshacer el cambio en {archivos}"
DETALLE_SALIDA_RESPALDO: Final = "los archivos anteriores quedaron en {ruta}"
DETALLE_SALIDA_TEMPORAL: Final = "quedó la carpeta temporal {ruta}, que se puede borrar"
DETALLE_SALIDA_PUBLICADA: Final = (
    "los cuatro archivos se exportaron completos, pero no se pudo borrar la carpeta "
    "temporal ({causa})"
)
PLANTILLA_INTERNO: Final = "error interno ({detalle})"
DETALLE_DECIMACION: Final = (
    "la decimación quedó fuera de ± {tolerancia} % tras el reintento: {triangulos} "
    "triángulos para un objetivo de {objetivo}"
)  # detalle de ErrorInterno.decimacion_fuera_de_rango (B6)
# Detalles del despliegue de UV y del horneado (tarea 4.3, design §6.2).
DETALLE_XATLAS_CAIDO: Final = (
    "xatlas se cerró al desplegar las UV ({codigo}), también al reintentar con la malla "
    "perturbada; prueba con otro número de triángulos"
)
DETALLE_XATLAS_EXCEPCION: Final = "xatlas falló al desplegar las UV: {causa}"
DETALLE_XATLAS_TIEMPO: Final = "xatlas no terminó de desplegar las UV en {segundos} s"
DETALLE_XATLAS_INVALIDO: Final = "xatlas devolvió un despliegue de UV inválido: {motivo}"
DETALLE_COLOR_NO_FINITO: Final = "el campo de color devolvió valores no finitos"
DETALLE_HORNEADO_VACIO: Final = "el horneado no cubrió ningún texel de la textura"
# Detalle y motivos de la validación final (tarea 4.2, design §2.2; RNF-07).
DETALLE_VALIDACION: Final = "la malla final no pasó la validación: {motivo}"
MOTIVO_FORMA: Final = "{campo} debe ser {esperado} y es {forma} {tipo}"
MOTIVO_SIN_CARAS: Final = "no tiene caras"
MOTIVO_FILAS: Final = "hay {vertices} vértices, {normales} normales y {uv} UV"
MOTIVO_NO_FINITOS: Final = "{campo} tiene valores NaN o infinitos"
MOTIVO_INDICES: Final = "hay índices de cara fuera de [0, {vertices})"
MOTIVO_CARAS_DEGENERADAS: Final = "caras degeneradas: {cantidad}"
MOTIVO_VERTICES_SUELTOS: Final = "vértices sin referenciar: {cantidad}"
MOTIVO_NORMALES: Final = "normales que no son unitarias: {cantidad}"
MOTIVO_UV: Final = "hay UV fuera de [0, 1]"

# --- Textos de avisos (§2.4) ------------------------------------------------------

TEXTO_AVISO_CPU: Final = "Sin GPU CUDA: se usa CPU; la conversión puede tardar varios minutos"
PLANTILLA_AVISO_REDUCCION: Final = (
    "imagen reducida: {ancho}×{alto} → {ancho_nuevo}×{alto_nuevo}"
)
TEXTO_AVISO_VARIOS_OBJETOS: Final = "varios objetos en la foto: se tratan como uno solo"
PLANTILLA_AVISO_POCOS_TRIANGULOS: Final = (
    "la malla tiene {triangulos} triángulos, menos que el objetivo ({objetivo}); "
    "no se simplifica"
)

# --- Jerarquía de errores (§2.5) --------------------------------------------------


class ErrorConversor(Exception):
    """Error previsto de una conversión: se muestra solo su mensaje, sin traza.

    Todas las subclases se construyen con un único argumento, el mensaje, para que
    se puedan copiar y serializar como cualquier excepción. Las fábricas de cada
    subclase arman ese mensaje desde las plantillas de este módulo.
    """

    def __init__(self, mensaje: str) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje

    def __str__(self) -> str:
        return self.mensaje


class ErrorParametro(ErrorConversor):
    """Un campo de ``Parametros`` fuera de ``RANGOS``. La CLI termina con código 2."""

    @classmethod
    def fuera_de_rango(cls, campo: str, valor: object) -> Self:
        """Ej.: "triangulos fuera de rango: 500; valores válidos: 1000–100000"."""
        return cls(
            PLANTILLA_PARAMETRO.format(campo=campo, valor=valor, rango=texto_rango(campo))
        )


class ErrorEntrada(ErrorConversor):
    """La foto no existe, no es un archivo o no se puede abrir de forma segura."""

    @classmethod
    def no_existe(cls, ruta: Path | str) -> Self:
        """La imagen no existe o no es un archivo regular."""
        return cls(PLANTILLA_IMAGEN_INEXISTENTE.format(ruta=ruta))

    @classmethod
    def formato_no_admitido(cls, nombre: str) -> Self:
        """Vacía, dañada o de un formato que no es JPG, PNG ni WebP."""
        return cls(PLANTILLA_FORMATO_NO_ADMITIDO.format(nombre=nombre))

    @classmethod
    def demasiado_grande(cls, nombre: str) -> Self:
        """Supera el límite de Pillow contra bombas de descompresión (B14)."""
        return cls(PLANTILLA_IMAGEN_DEMASIADO_GRANDE.format(nombre=nombre))


class ErrorSinObjeto(ErrorConversor):
    """La máscara del objeto cubre menos de ``AREA_MIN_OBJETO`` de la imagen."""

    def __init__(self, mensaje: str = MENSAJE_SIN_OBJETO) -> None:
        super().__init__(mensaje)


class ErrorModelo(ErrorConversor):
    """Falta un archivo de modelo de design §2.6, o su SHA-256 no coincide."""

    @classmethod
    def faltante(cls, ruta: Path | str) -> Self:
        """El archivo no está en ``models/``: nombra la ruta y cómo obtenerlo."""
        return cls(PLANTILLA_MODELO_FALTANTE.format(ruta=ruta))

    @classmethod
    def sha256_distinto(cls, ruta: Path | str) -> Self:
        """El archivo está, pero su SHA-256 no coincide con ``SHA256SUMS``."""
        return cls(PLANTILLA_MODELO_SHA256.format(ruta=ruta))


class ErrorGeometriaVacia(ErrorConversor):
    """La malla no tiene caras, antes o después de limpiar."""

    def __init__(self, mensaje: str = MENSAJE_GEOMETRIA_VACIA) -> None:
        super().__init__(mensaje)


class ErrorMemoria(ErrorConversor):
    """Se agotó la memoria de la GPU o la RAM (``es_error_memoria``). Sin reintento."""

    @classmethod
    def en(cls, dispositivo: Dispositivo) -> Self:
        """Nombra el dispositivo y sugiere cómo seguir."""
        return cls(PLANTILLA_MEMORIA.format(dispositivo=dispositivo))


class ErrorSalida(ErrorConversor):
    """La carpeta de salida no se puede crear o escribir, o un archivo está bloqueado."""

    @classmethod
    def no_escribible(cls, ruta: Path | str, causa: object) -> Self:
        """Nombra la ruta y la causa."""
        return cls(PLANTILLA_SALIDA.format(ruta=ruta, causa=causa))


class ErrorInterno(ErrorConversor):
    """Falló una verificación interna (validación final, decimación, UV u horneado)."""

    @classmethod
    def con_detalle(cls, detalle: str) -> Self:
        """Ej.: "error interno (la decimación quedó fuera de ± 10 %)"."""
        return cls(PLANTILLA_INTERNO.format(detalle=detalle))

    @classmethod
    def decimacion_fuera_de_rango(cls, triangulos: int, objetivo: int) -> Self:
        """La decimación siguió fuera de objetivo ± ``TOLERANCIA_TRIANGULOS`` (B6)."""
        detalle = DETALLE_DECIMACION.format(
            tolerancia=round(TOLERANCIA_TRIANGULOS * 100),
            triangulos=triangulos,
            objetivo=objetivo,
        )
        return cls.con_detalle(detalle)

    @classmethod
    def xatlas_caido(cls, codigo: str) -> Self:
        """El proceso de xatlas se cayó dos veces; ``codigo`` ya viene legible."""
        return cls.con_detalle(DETALLE_XATLAS_CAIDO.format(codigo=codigo))

    @classmethod
    def xatlas_excepcion(cls, causa: str) -> Self:
        """El proceso de xatlas terminó por una excepción de Python; ``causa`` la nombra."""
        return cls.con_detalle(DETALLE_XATLAS_EXCEPCION.format(causa=causa))

    @classmethod
    def xatlas_sin_terminar(cls, segundos: float) -> Self:
        """El proceso de xatlas superó el tiempo máximo y se cortó."""
        return cls.con_detalle(DETALLE_XATLAS_TIEMPO.format(segundos=f"{segundos:g}"))

    @classmethod
    def xatlas_invalido(cls, motivo: str) -> Self:
        """xatlas terminó, pero su salida no cumple el contrato de ``desplegar_uv``."""
        return cls.con_detalle(DETALLE_XATLAS_INVALIDO.format(motivo=motivo))

    @classmethod
    def color_no_finito(cls) -> Self:
        """El campo de color devolvió NaN o infinitos."""
        return cls.con_detalle(DETALLE_COLOR_NO_FINITO)

    @classmethod
    def horneado_vacio(cls) -> Self:
        """Ninguna cara cubrió el centro de un texel: no hay color que hornear."""
        return cls.con_detalle(DETALLE_HORNEADO_VACIO)

    @classmethod
    def modelo_invalido(cls, motivo: str) -> Self:
        """El modelo no pasó ``postproceso.validar_final``; ``motivo`` sale de un ``MOTIVO_*``."""
        return cls.con_detalle(DETALLE_VALIDACION.format(motivo=motivo))


def mensaje_error_inesperado(exc: BaseException) -> str:
    """Mensaje para una excepción no prevista: "error interno (Tipo)" (B11).

    La traza solo se muestra con ``--depurar`` o en el registro; eso lo decide cada
    puerta, no este módulo.
    """
    return PLANTILLA_INTERNO.format(detalle=type(exc).__name__)


# --- Fábricas de avisos (§2.4) ----------------------------------------------------


def aviso_cpu() -> Aviso:
    """Sin CUDA se usa la CPU (lo emite ``elegir_dispositivo``)."""
    return Aviso("cpu", TEXTO_AVISO_CPU)


def aviso_reduccion(original: tuple[int, int], nuevo: tuple[int, int]) -> Aviso:
    """La foto se redujo a 4096 px de lado largo; tamaños en (ancho, alto) px."""
    (ancho, alto), (ancho_nuevo, alto_nuevo) = original, nuevo
    texto = PLANTILLA_AVISO_REDUCCION.format(
        ancho=ancho, alto=alto, ancho_nuevo=ancho_nuevo, alto_nuevo=alto_nuevo
    )
    return Aviso("reduccion", texto)


def aviso_varios_objetos() -> Aviso:
    """Quedaron varias componentes en la máscara (lo emite ``mascara_objeto``)."""
    return Aviso("varios_objetos", TEXTO_AVISO_VARIOS_OBJETOS)


def aviso_pocos_triangulos(triangulos: int, objetivo: int) -> Aviso:
    """La malla ya tiene menos triángulos que el objetivo y no se simplifica."""
    texto = PLANTILLA_AVISO_POCOS_TRIANGULOS.format(triangulos=triangulos, objetivo=objetivo)
    return Aviso("pocos_triangulos", texto)
