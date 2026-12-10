"""Mediciones de tiempo y memoria de la conversión (tarea 9.1; spec reconstruccion-3d,
RNF-02 y RNF-03; design §2.3 ``Medicion`` y §7). La 9.2 lo corre igual en Colab.

Mide dos casos, cada uno con la mediana de ``--repeticiones`` conversiones (3):

- **en frío:** cada conversión en un proceso nuevo, que importa las bibliotecas y carga
  rembg y TripoSR. Es lo que paga la CLI. No se vacía la caché de disco del sistema.
- **en caliente:** en un solo proceso, después de una conversión de calentamiento que no
  cuenta. Los modelos ya están en memoria: es lo que paga la web desde la segunda foto.

De cada conversión toma:

- los segundos por etapa, con un observador del pipeline (``ObservadorMedicion``). La carga
  del modelo ocurre dentro de ``reconstruccion`` y el observador no la ve: la informa el
  pipeline (``Resultado.tiempos.carga_modelo``) y se resta de esa etapa;
- el pico de RAM: la memoria residente del proceso más la de sus hijos (xatlas),
  muestreada con psutil. En la primera conversión de un proceso cuenta además el pico que
  registra el sistema operativo, que no se pierde un salto entre dos muestras;
- el pico de VRAM con ``torch.cuda.max_memory_allocated``, si hay CUDA. Si además está
  ``nvidia-smi``, se anota la memoria máxima que informó la GPU durante cada caso;
- la carga de la PC: la RAM libre al empezar y la CPU que usaron otros procesos.

Anota además si Python guarda el bytecode: con ``PYTHONDONTWRITEBYTECODE`` cada proceso
nuevo recompila las bibliotecas que importa y el arranque en frío sale más lento.

Uso (con la carpeta de modelos en ``CONVERSOR3D_MODELOS`` si no es ``models/``)::

    uv run python scripts/medir.py foto.jpg --salida medicion

La foto se mide a 1024 px de lado largo (``--lado``), la condición de RNF-02: si tiene
otro tamaño, se usa una copia temporal redimensionada. En ``--salida`` quedan
``medicion.json`` (todos los datos) y ``medicion.md`` (las tablas para
``docs/mediciones.md``).

Código de salida: 0 si midió, 1 si una conversión falló y 2 si falta la foto o un modelo.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, fields, replace
from importlib import metadata
from pathlib import Path
from typing import Any, Final, Literal

import psutil
from PIL import Image, ImageOps

RAIZ_REPO: Final = Path(__file__).resolve().parents[1]
# El script mide el código de su propio repo, no el que tenga instalado el entorno.
for _carpeta in (RAIZ_REPO / "vendor" / "triposr", RAIZ_REPO):
    if str(_carpeta) not in sys.path:
        sys.path.insert(0, str(_carpeta))

from conversor3d.errores import ErrorConversor, ErrorModelo, ErrorParametro  # noqa: E402
from conversor3d.modelos import activar_offline, dir_modelos, estado_modelos  # noqa: E402
from conversor3d.pipeline import (  # noqa: E402
    Dependencias,
    convertir,
    dependencias_reales,
    validar_parametros,
)
from conversor3d.tipos import ETAPAS, Aviso, Dispositivo, Etapa, Parametros, Tiempos  # noqa: E402

LIMITE_S: Final[Mapping[Dispositivo, float]] = {"cpu": 300.0, "cuda": 30.0}
"""Metas de RNF-02: menos de 5 min en CPU y menos de 30 s en GPU."""

LIMITE_VRAM_BYTES: Final = 6 * 2**30
"""Meta de RNF-03: pico de VRAM de 6 GB o menos (6 GiB, lo que tiene una placa de "6 GB")."""

LADO_RNF: Final = 1024  # px de lado largo de la foto con la que se mide (RNF-02)
REPETICIONES: Final = 3
SALIDA_POR_DEFECTO: Final = Path(tempfile.gettempdir()) / "conversor3d-medicion"
FORMATO: Final = "conversor3d.medicion/1"

PAQUETES: Final = (
    "torch",
    "transformers",
    "numpy",
    "scikit-image",
    "rembg",
    "onnxruntime",
    "numba",
    "fast-simplification",
    "xatlas",
    "trimesh",
    "pillow",
    "psutil",
)

NOMBRE_ETAPA: Final = {
    "recorte": "Recorte",
    "carga_modelo": "Carga del modelo",
    "reconstruccion": "Reconstrucción",
    "simplificacion": "Simplificación",
    "horneado": "Horneado",
    "exportacion": "Exportación",
}

Modo = Literal["frio", "caliente"]


class ErrorMedicion(RuntimeError):
    """Una de las conversiones medidas falló."""


@dataclass(frozen=True)
class Medicion:
    """El resultado de un modo (design §2.3): la mediana de ``repeticiones`` conversiones."""

    hardware: str
    fecha: datetime.date
    dispositivo: Dispositivo
    modo: Modo
    repeticiones: int
    tiempos: Tiempos  # mediana de cada campo por separado
    pico_ram_bytes: int  # el mayor de las repeticiones
    pico_vram_bytes: int | None  # el mayor de las repeticiones; None sin CUDA
    parametros: Parametros
    cumple_meta: bool


@dataclass(frozen=True)
class Corrida:
    """Una conversión medida."""

    tiempos: Tiempos
    pico_ram_bytes: int
    ram_por_etapa: dict[str, int]  # pico muestreado mientras corría cada etapa
    pico_vram_bytes: int | None
    ram_libre_bytes: int  # RAM disponible en el equipo al empezar
    cpu_ajena_pct: float  # CPU de todo el equipo usada por otros procesos mientras tanto
    dispositivo: Dispositivo
    triangulos: int
    dimensiones: tuple[float, float, float]
    pico_comprometida_bytes: int | None = None  # solo Windows, primera del proceso
    proceso_s: float | None = None  # solo en frío: reloj del proceso completo


# --- Memoria y tiempos de una conversión ------------------------------------------


class MonitorMemoria:
    """Muestrea la memoria residente del proceso y de sus hijos mientras convierte.

    Un hilo la suma cada ``intervalo`` segundos y la atribuye a la etapa en curso. La
    lista de hijos se vuelve a pedir cada ``cada_hijos`` muestras, porque en Windows
    cuesta unos 25 ms y el proceso de xatlas vive varios segundos. De cada hijo guarda
    también su último tiempo de CPU, para no contarlo como carga ajena.
    """

    def __init__(
        self,
        proceso: Any = None,
        *,
        intervalo: float = 0.05,
        cada_hijos: int = 10,
    ) -> None:
        self._proceso = psutil.Process() if proceso is None else proceso
        self._intervalo = intervalo
        self._cada_hijos = cada_hijos
        self._hijos: list[Any] = []
        self._cpu_hijos: dict[int, float] = {}
        self._muestras = 0
        self._etapa: Etapa | None = None
        self._candado = threading.Lock()
        self._fin = threading.Event()
        self._hilo = threading.Thread(target=self._muestrear_en_bucle, daemon=True)
        self.pico_bytes = 0
        self.por_etapa: dict[str, int] = {}

    @property
    def cpu_hijos_s(self) -> float:
        return sum(self._cpu_hijos.values())

    def etapa(self, etapa: Etapa) -> None:
        """Las muestras desde ahora son de ``etapa``."""
        with self._candado:
            self._etapa = etapa
        self.muestrear()

    def muestrear(self) -> None:
        """Toma una muestra ahora."""
        with self._candado:
            if self._muestras % self._cada_hijos == 0:
                try:
                    self._hijos = self._proceso.children(recursive=True)
                except psutil.Error:
                    self._hijos = []
            self._muestras += 1
            total = self._proceso.memory_info().rss
            for hijo in self._hijos:
                try:
                    total += hijo.memory_info().rss
                    cpu = hijo.cpu_times()
                except psutil.Error:  # ya terminó
                    continue
                self._cpu_hijos[hijo.pid] = cpu.user + cpu.system
            self.pico_bytes = max(self.pico_bytes, total)
            if self._etapa is not None:
                self.por_etapa[self._etapa] = max(self.por_etapa.get(self._etapa, 0), total)

    def _muestrear_en_bucle(self) -> None:
        while not self._fin.wait(self._intervalo):
            self.muestrear()

    def __enter__(self) -> MonitorMemoria:
        self.muestrear()
        self._hilo.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._fin.set()
        self._hilo.join()
        self.muestrear()


class ObservadorMedicion:
    """Observador del pipeline (design §3.3): marca cuándo empieza cada etapa."""

    def __init__(
        self,
        al_empezar: Callable[[Etapa], None] = lambda etapa: None,
        reloj: Callable[[], float] = time.perf_counter,
    ) -> None:
        self._al_empezar = al_empezar
        self._reloj = reloj
        self.inicios: dict[Etapa, float] = {}

    def aviso(self, aviso: Aviso) -> None:
        """Los avisos no se miden."""

    def etapa(self, etapa: Etapa) -> None:
        self.inicios[etapa] = self._reloj()
        self._al_empezar(etapa)

    def tiempos(self, fin: float, carga_modelo: float) -> Tiempos:
        """Los ``Tiempos`` de la conversión que terminó en el instante ``fin``.

        Cada etapa dura hasta que empieza la siguiente. ``carga_modelo`` ocurre dentro de
        ``reconstruccion``, así que se informa aparte y se resta de esa etapa; ``total``
        es de la primera etapa a ``fin``.
        """
        inicios = [*self.inicios.values(), fin]
        segundos = {
            etapa: despues - antes
            for etapa, antes, despues in zip(self.inicios, inicios, inicios[1:])
        }
        total = sum(segundos.values())
        segundos["reconstruccion"] -= carga_modelo
        return Tiempos(carga_modelo=carga_modelo, total=total, **segundos)


def _torch_cuda() -> Any:
    """``torch.cuda`` si torch ya está cargado y hay CUDA; si no, ``None``.

    No importa torch: en la primera conversión del proceso lo carga el pipeline, y ese
    tiempo es parte de la medición.
    """
    torch = sys.modules.get("torch")
    if torch is None or not torch.cuda.is_available():
        return None
    return torch.cuda


def _pico_del_sistema(proceso: psutil.Process) -> int | None:
    """El pico de memoria residente del proceso, según el sistema operativo."""
    pico = getattr(proceso.memory_info(), "peak_wset", None)  # Windows
    if pico is not None:
        return pico
    try:
        import resource  # noqa: PLC0415 - no existe en Windows
    except ImportError:
        return None
    unidad = 1 if sys.platform == "darwin" else 1024  # Linux informa KiB; macOS, bytes
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unidad


def _cpu_s(proceso: psutil.Process) -> float:
    cpu = proceso.cpu_times()
    return cpu.user + cpu.system


def correr_una(
    foto: Path, p: Parametros, salida: Path, deps: Dependencias, *, primera: bool
) -> Corrida:
    """Convierte ``foto`` una vez y la mide. ``primera``: la primera del proceso."""
    cuda = _torch_cuda()
    if cuda is not None:
        cuda.reset_peak_memory_stats()
    proceso = psutil.Process()
    ram_libre = psutil.virtual_memory().available
    psutil.cpu_percent()  # abre la ventana de la CPU de todo el equipo
    cpu_antes = _cpu_s(proceso)

    with MonitorMemoria(proceso) as monitor:
        observador = ObservadorMedicion(monitor.etapa)
        resultado = convertir(foto, p, salida, deps, observador)
        fin = time.perf_counter()
    tiempos = observador.tiempos(fin, resultado.tiempos.carga_modelo)

    equipo_pct = psutil.cpu_percent()
    propia_s = _cpu_s(proceso) - cpu_antes + monitor.cpu_hijos_s
    propia_pct = 100 * propia_s / (tiempos.total * psutil.cpu_count())

    pico_ram, comprometida = monitor.pico_bytes, None
    if primera:
        pico_ram = max(pico_ram, _pico_del_sistema(proceso) or 0)
        comprometida = getattr(proceso.memory_info(), "peak_pagefile", None)
    cuda = _torch_cuda()
    vram = None
    if cuda is not None and resultado.dispositivo == "cuda":
        vram = cuda.max_memory_allocated()

    return Corrida(
        tiempos=tiempos,
        pico_ram_bytes=pico_ram,
        ram_por_etapa=monitor.por_etapa,
        pico_vram_bytes=vram,
        ram_libre_bytes=ram_libre,
        cpu_ajena_pct=max(0.0, equipo_pct - propia_pct),
        dispositivo=resultado.dispositivo,
        triangulos=resultado.triangulos,
        dimensiones=resultado.dimensiones,
        pico_comprometida_bytes=comprometida,
    )


def correr_conversiones(
    foto: Path, p: Parametros, corridas: int, deps: Dependencias
) -> list[Corrida]:
    """``corridas`` conversiones seguidas en este proceso; los archivos se descartan."""
    with tempfile.TemporaryDirectory(prefix="conversor3d-medir-") as carpeta:
        return [
            correr_una(foto, p, Path(carpeta) / str(i), deps, primera=i == 0)
            for i in range(corridas)
        ]


# --- Procesos ---------------------------------------------------------------------

Lanzador = Callable[[Path, Parametros, int], dict[str, Any]]
"""``(foto, parametros, corridas)`` -> lo que midió un proceso nuevo."""


def ejecutar_hijo(foto: Path, p: Parametros, corridas: int, informe: Path) -> int:
    """Lo que corre cada proceso medido: convierte y deja sus datos en ``informe``."""
    activar_offline()
    try:
        medidas = correr_conversiones(foto, p, corridas, dependencias_reales())
    except ErrorConversor as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    datos: dict[str, Any] = {"corridas": [asdict(c) for c in medidas], "torch": {}}
    torch = sys.modules.get("torch")
    if torch is not None:
        cuda = _torch_cuda()
        datos["torch"] = {
            "hilos": torch.get_num_threads(),
            "cuda": torch.version.cuda,
            "gpu": None if cuda is None else cuda.get_device_name(),
        }
    informe.write_text(json.dumps(datos), encoding="utf-8")
    return 0


def lanzar_proceso(foto: Path, p: Parametros, corridas: int) -> dict[str, Any]:
    """Corre ``corridas`` conversiones en un proceso nuevo y toma su reloj completo."""
    with tempfile.TemporaryDirectory(prefix="conversor3d-medir-") as carpeta:
        informe = Path(carpeta) / "hijo.json"
        orden = [
            *(sys.executable, "-X", "utf8", str(Path(__file__).resolve()), str(foto)),
            *("--hijo", str(informe), "--repeticiones", str(corridas)),
            *("--textura", str(p.textura), "--mc-resolucion", str(p.mc_resolucion)),
        ]
        inicio = time.perf_counter()
        hecho = subprocess.run(orden, capture_output=True, encoding="utf-8", errors="replace")
        reloj = time.perf_counter() - inicio
        if hecho.returncode != 0:
            raise ErrorMedicion(
                f"la conversión medida falló (código {hecho.returncode}):\n"
                f"{hecho.stderr.strip()[-2000:]}"
            )
        datos = json.loads(informe.read_text(encoding="utf-8"))
    datos["proceso_s"] = reloj
    return datos


def pico_de_smi(lineas: Sequence[str]) -> int | None:
    """El mayor ``memory.used`` (MiB) de la salida de nvidia-smi, en bytes."""
    valores = [int(linea) for linea in map(str.strip, lineas) if linea.isdigit()]
    return max(valores) * 2**20 if valores else None


class MonitorSmi:
    """Memoria de GPU que informa ``nvidia-smi`` mientras dura el bloque (si está)."""

    def __init__(self) -> None:
        self.pico_bytes: int | None = None
        self._proceso: subprocess.Popen[str] | None = None
        self._lineas: list[str] = []

    def __enter__(self) -> MonitorSmi:
        smi = shutil.which("nvidia-smi")
        if smi is not None:
            self._proceso = subprocess.Popen(
                [smi, "--query-gpu=memory.used", "--format=csv,noheader,nounits", "-lms", "200"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            self._hilo = threading.Thread(
                target=self._lineas.extend, args=(self._proceso.stdout,), daemon=True
            )
            self._hilo.start()
        return self

    def __exit__(self, *exc: object) -> None:
        if self._proceso is not None:
            self._proceso.terminate()
            self._proceso.wait()
            self._hilo.join(timeout=5)
            self.pico_bytes = pico_de_smi(self._lineas)


def _corrida(datos: Mapping[str, Any]) -> Corrida:
    return Corrida(
        **{
            **datos,
            "tiempos": Tiempos(**datos["tiempos"]),
            "dimensiones": tuple(datos["dimensiones"]),
        }
    )


def medir_modos(
    foto: Path,
    p: Parametros,
    repeticiones: int,
    lanzar: Lanzador,
    avisar: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Las corridas de los dos modos: ``repeticiones`` procesos nuevos y uno ya caliente."""
    frio: list[Corrida] = []
    with MonitorSmi() as smi_frio:
        for i in range(repeticiones):
            avisar(f"en frio {i + 1} de {repeticiones}...")
            datos = lanzar(foto, p, 1)
            frio.append(replace(_corrida(datos["corridas"][0]), proceso_s=datos["proceso_s"]))
    avisar(f"en caliente: calentamiento y {repeticiones} conversiones...")
    with MonitorSmi() as smi_caliente:
        datos = lanzar(foto, p, repeticiones + 1)
    calentamiento, *caliente = map(_corrida, datos["corridas"])
    return {
        "frio": frio,
        "caliente": caliente,
        "calentamiento": calentamiento,
        "torch": datos["torch"],
        "smi": {"frio": smi_frio.pico_bytes, "caliente": smi_caliente.pico_bytes},
    }


# --- Resumen ----------------------------------------------------------------------


def mediana_tiempos(tiempos: Sequence[Tiempos]) -> Tiempos:
    """La mediana de cada campo por separado (la suma de las etapas puede no dar ``total``)."""
    return Tiempos(
        **{
            campo.name: statistics.median(getattr(t, campo.name) for t in tiempos)
            for campo in fields(Tiempos)
        }
    )


def resumir(
    modo: Modo,
    corridas: Sequence[Corrida],
    p: Parametros,
    hardware: str,
    fecha: datetime.date,
) -> Medicion:
    """La ``Medicion`` de un modo: tiempos por la mediana y picos por el máximo.

    La meta de tiempo se compara con el total; en frío, con el mayor entre el total y el
    reloj del proceso completo, que suma arrancar Python e importar el paquete.
    """
    tiempos = mediana_tiempos([c.tiempos for c in corridas])
    dispositivo = corridas[0].dispositivo
    vram = max((c.pico_vram_bytes for c in corridas if c.pico_vram_bytes is not None), default=None)
    segundos = tiempos.total
    relojes = [c.proceso_s for c in corridas if c.proceso_s is not None]
    if relojes:
        segundos = max(segundos, statistics.median(relojes))
    return Medicion(
        hardware=hardware,
        fecha=fecha,
        dispositivo=dispositivo,
        modo=modo,
        repeticiones=len(corridas),
        tiempos=tiempos,
        pico_ram_bytes=max(c.pico_ram_bytes for c in corridas),
        pico_vram_bytes=vram,
        parametros=p,
        cumple_meta=segundos < LIMITE_S[dispositivo]
        and (vram is None or vram <= LIMITE_VRAM_BYTES),
    )


# --- Equipo, versiones y foto -----------------------------------------------------


def _salida_de(*orden: str) -> str | None:
    """La salida de ``orden`` sin espacios de más; ``None`` si no está o falla."""
    ejecutable = shutil.which(orden[0])
    if ejecutable is None:
        return None
    hecho = subprocess.run([ejecutable, *orden[1:]], capture_output=True, encoding="utf-8")
    return (hecho.stdout.strip() or None) if hecho.returncode == 0 else None


def nombre_cpu() -> str:
    try:
        if sys.platform == "win32":
            import winreg  # noqa: PLC0415 - solo Windows

            clave = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, clave) as abierta:
                return winreg.QueryValueEx(abierta, "ProcessorNameString")[0].strip()
        for linea in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if linea.startswith("model name"):
                return linea.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "CPU sin identificar"


def describir_hardware() -> str:
    gpu = _salida_de(
        "nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"
    )
    return "; ".join(
        (
            nombre_cpu(),
            f"{psutil.cpu_count(logical=False)} núcleos y {psutil.cpu_count()} hilos",
            f"{_numero(psutil.virtual_memory().total / 2**30, 1)} GiB de RAM",
            f"GPU (nombre, driver, memoria): {' + '.join(gpu.splitlines())}"
            if gpu
            else "sin GPU NVIDIA",
            platform.platform(),
        )
    )


def versiones() -> dict[str, str]:
    encontradas = {"python": platform.python_version()}
    for paquete in PAQUETES:
        try:
            encontradas[paquete] = metadata.version(paquete)
        except metadata.PackageNotFoundError:
            encontradas[paquete] = "no instalado"
    return encontradas


def preparar_foto(origen: Path, carpeta: Path, lado: int = LADO_RNF) -> tuple[Path, dict[str, Any]]:
    """La foto con ``lado`` px de lado largo: ``origen`` o una copia PNG en ``carpeta``."""
    with Image.open(origen) as abierta:
        imagen = ImageOps.exif_transpose(abierta)
        original = imagen.size
        destino, medida = origen, original
        if max(original) != lado:
            escala = lado / max(original)
            medida = tuple(max(1, round(largo * escala)) for largo in original)
            modo = "RGBA" if imagen.has_transparency_data else "RGB"
            destino = carpeta / f"{origen.stem}.png"
            imagen.convert(modo).resize(medida, Image.Resampling.LANCZOS).save(destino)
    return destino, {
        "nombre": origen.name,
        "sha256": hashlib.sha256(origen.read_bytes()).hexdigest(),
        "original_px": list(original),
        "medida_px": list(medida),
    }


# --- Informe ----------------------------------------------------------------------


def armar_informe(
    corridas: Mapping[str, Any], p: Parametros, foto: Mapping[str, Any], contexto: Mapping[str, Any]
) -> dict[str, Any]:
    """Todos los datos de la medición, listos para JSON.

    ``contexto``: ``hardware``, ``fecha`` (``date``), ``versiones``, ``commit``,
    ``bytecode`` y ``carga_previa``. ``corridas``: lo que devuelve ``medir_modos``.
    """
    mediciones = [
        resumir(modo, corridas[modo], p, contexto["hardware"], contexto["fecha"])
        for modo in ("frio", "caliente")
    ]
    fecha = contexto["fecha"].isoformat()
    return {
        "formato": FORMATO,
        **contexto,
        "fecha": fecha,
        "torch": corridas["torch"],
        "foto": dict(foto),
        "mediciones": [{**asdict(m), "fecha": fecha} for m in mediciones],
        "corridas": {
            "frio": [asdict(c) for c in corridas["frio"]],
            "calentamiento": [asdict(corridas["calentamiento"])],
            "caliente": [asdict(c) for c in corridas["caliente"]],
        },
        "pico_vram_smi_bytes": corridas["smi"],
    }


def _numero(valor: float, decimales: int) -> str:
    return f"{valor:.{decimales}f}".replace(".", ",")


def _gib(valor: int | None) -> str:
    return "sin CUDA" if valor is None else f"{_numero(valor / 2**30, 2)} GiB"


def _fila(*celdas: object) -> str:
    return "| " + " | ".join(str(c) for c in celdas) + " |"


def _detalle_torch(torch: Mapping[str, Any]) -> str:
    partes = []
    if torch.get("hilos"):
        partes.append(f"torch con {torch['hilos']} hilos")
    if torch.get("gpu"):
        partes.append(f"{torch['gpu']} con CUDA {torch['cuda']}")
    return "".join(f"; {parte}" for parte in partes)


def a_markdown(informe: Mapping[str, Any]) -> str:
    """El informe como las tablas de ``docs/mediciones.md``."""
    frio, caliente = informe["mediciones"]
    foto, p = informe["foto"], frio["parametros"]
    versiones_ = informe["versiones"]
    limite = LIMITE_S[frio["dispositivo"]]
    meta = f"{limite / 60:g} min" if limite >= 60 else f"{limite:g} s"
    relojes = [c["proceso_s"] for c in informe["corridas"]["frio"]]
    smi = informe["pico_vram_smi_bytes"]

    lineas = [
        f"- **Hardware:** {informe['hardware']}.",
        f"- **Fecha:** {informe['fecha']}. Código: `{informe['commit'] or 'sin git'}`.",
        "- **Versiones:** "
        + ", ".join(f"{nombre} {version}" for nombre, version in versiones_.items())
        + ".",
        f"- **Dispositivo:** `{frio['dispositivo']}`{_detalle_torch(informe['torch'])}.",
        f"- **Entrada:** `{foto['nombre']}`, de {foto['original_px'][0]}×{foto['original_px'][1]} px,"
        f" medida a {foto['medida_px'][0]}×{foto['medida_px'][1]} px.",
        f"- **Parámetros:** {p['triangulos']} triángulos, textura de {p['textura']} px,"
        f" {_numero(p['dimension_max'], 1)} m y marching cubes a {p['mc_resolucion']}.",
        "- **Bytecode de Python:** "
        + (
            "se guarda (`.pyc`), como por defecto."
            if informe["bytecode"]
            else "no se guarda (`PYTHONDONTWRITEBYTECODE`): en frío, cada proceso recompila."
        ),
        f"- **Antes de empezar:** CPU en uso {informe['carga_previa']['cpu_pct']:g} % y"
        f" {_gib(informe['carga_previa']['ram_libre_bytes'])} de RAM libre.",
        "",
        f"Mediana de {frio['repeticiones']} conversiones por modo, en segundos:",
        "",
        _fila("Etapa", "En frío", "En caliente"),
        _fila("---", "---", "---"),
    ]
    for campo, nombre in NOMBRE_ETAPA.items():
        lineas.append(
            _fila(nombre, *(f"{_numero(m['tiempos'][campo], 1)} s" for m in (frio, caliente)))
        )
    lineas += [
        _fila("**Total**", *(f"**{_numero(m['tiempos']['total'], 1)} s**" for m in (frio, caliente))),
        _fila("Proceso completo (reloj)", f"{_numero(statistics.median(relojes), 1)} s", "no aplica"),
        _fila("Pico de RAM", _gib(frio["pico_ram_bytes"]), _gib(caliente["pico_ram_bytes"])),
        _fila("Pico de VRAM", _gib(frio["pico_vram_bytes"]), _gib(caliente["pico_vram_bytes"])),
    ]
    if any(smi.values()):
        lineas.append(_fila("VRAM según nvidia-smi", _gib(smi["frio"]), _gib(smi["caliente"])))
    lineas += [
        _fila(
            f"**Cumple la meta (< {meta})**",
            *("**sí**" if m["cumple_meta"] else "**NO**" for m in (frio, caliente)),
        ),
        "",
    ]
    comprometida = [
        c["pico_comprometida_bytes"]
        for corridas in informe["corridas"].values()
        for c in corridas
        if c["pico_comprometida_bytes"]
    ]
    if comprometida:
        lineas += [
            "Memoria comprometida (en RAM o paginada; solo Windows): pico de "
            f"{_gib(max(comprometida))}.",
            "",
        ]
    lineas += [
        "Cada corrida:",
        "",
        _fila(
            "Corrida",
            "Total",
            "Proceso",
            "Pico de RAM",
            "RAM libre al empezar",
            "CPU de otros procesos",
        ),
        _fila(*["---"] * 6),
    ]
    nombres = {"frio": "frío", "calentamiento": "calentamiento (no cuenta)", "caliente": "caliente"}
    for modo, nombre in nombres.items():
        for i, c in enumerate(informe["corridas"][modo], start=1):
            lineas.append(
                _fila(
                    nombre if modo == "calentamiento" else f"{nombre} {i}",
                    f"{_numero(c['tiempos']['total'], 1)} s",
                    "no aplica" if c["proceso_s"] is None else f"{_numero(c['proceso_s'], 1)} s",
                    _gib(c["pico_ram_bytes"]),
                    _gib(c["ram_libre_bytes"]),
                    f"{c['cpu_ajena_pct']:.0f} %",
                )
            )
    lineas += [
        "",
        "Pico de RAM mientras corría cada etapa (el mayor de las corridas):",
        "",
        _fila("Etapa", "En frío", "En caliente"),
        _fila("---", "---", "---"),
    ]
    for etapa in ETAPAS:
        picos = (
            max(c["ram_por_etapa"].get(etapa, 0) for c in informe["corridas"][modo])
            for modo in ("frio", "caliente")
        )
        lineas.append(_fila(NOMBRE_ETAPA[etapa], *map(_gib, picos)))
    return "\n".join(lineas) + "\n"


# --- Línea de comandos ------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    por_defecto = Parametros()
    parser = argparse.ArgumentParser(
        description="Mide tiempo y memoria de la conversión en frío y en caliente (RNF-02/03)."
    )
    parser.add_argument("foto", type=Path, help="foto de referencia")
    parser.add_argument("--repeticiones", type=int, default=REPETICIONES)
    parser.add_argument("--salida", type=Path, default=SALIDA_POR_DEFECTO, help="carpeta")
    parser.add_argument("--lado", type=int, default=LADO_RNF, help="px del lado largo")
    parser.add_argument("--textura", type=int, default=por_defecto.textura)
    parser.add_argument("--mc-resolucion", type=int, default=por_defecto.mc_resolucion)
    parser.add_argument("--hijo", type=Path, help=argparse.SUPPRESS)  # un proceso medido
    return parser


def main(argv: Sequence[str] | None = None, *, lanzar: Lanzador = lanzar_proceso) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    p = Parametros(textura=args.textura, mc_resolucion=args.mc_resolucion)
    try:
        validar_parametros(p)
    except ErrorParametro as error:
        parser.error(str(error))
    if args.repeticiones < 1 or args.lado < 1:
        parser.error("--repeticiones y --lado deben ser al menos 1")
    if args.hijo is not None:
        return ejecutar_hijo(args.foto, p, args.repeticiones, args.hijo)

    if not args.foto.is_file():
        print(f"error: no existe la foto: {args.foto}", file=sys.stderr)
        return 2
    faltantes = estado_modelos(dir_modelos()).faltantes
    if faltantes:
        print(f"error: {ErrorModelo.faltante(faltantes[0].ruta)}", file=sys.stderr)
        return 2

    contexto = {
        "hardware": describir_hardware(),
        "fecha": datetime.date.today(),
        "versiones": versiones(),
        "commit": _salida_de("git", "-C", str(RAIZ_REPO), "describe", "--always", "--dirty"),
        "bytecode": not sys.dont_write_bytecode,  # los procesos hijos heredan la variable
        "carga_previa": {
            "cpu_pct": psutil.cpu_percent(interval=1),
            "ram_libre_bytes": psutil.virtual_memory().available,
        },
    }
    with tempfile.TemporaryDirectory(prefix="conversor3d-medir-") as carpeta:
        try:
            foto, datos_foto = preparar_foto(args.foto.resolve(), Path(carpeta), args.lado)
        except OSError as error:  # incluye UnidentifiedImageError
            print(f"error: no se pudo leer la foto {args.foto}: {error}", file=sys.stderr)
            return 2
        try:
            corridas = medir_modos(foto, p, args.repeticiones, lanzar)
        except ErrorMedicion as error:
            print(f"error: {error}", file=sys.stderr)
            return 1

    informe = armar_informe(corridas, p, datos_foto, contexto)
    args.salida.mkdir(parents=True, exist_ok=True)
    for nombre, texto in (
        ("medicion.json", json.dumps(informe, indent=2, ensure_ascii=False) + "\n"),
        ("medicion.md", a_markdown(informe)),
    ):
        (args.salida / nombre).write_text(texto, encoding="utf-8", newline="\n")
        print(args.salida / nombre)
    for m in informe["mediciones"]:
        print(
            f"{m['modo']}: total={m['tiempos']['total']:.1f}s "
            f"pico_ram={m['pico_ram_bytes'] / 2**30:.2f}GiB cumple_meta={m['cumple_meta']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
