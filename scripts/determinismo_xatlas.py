"""Determinismo de xatlas (tarea 1.6, conclusión C2 de design §10).

Despliega varias veces la misma malla con ``xatlas.parametrize`` y compara
``vmapping``, caras y UV bit a bit contra la primera corrida, en dos escenarios:
todas las corridas en un mismo proceso y una corrida por proceso, porque la
paridad CLI/web compara procesos distintos. Los dos escenarios corren en
procesos hijos, así una caída de xatlas se informa en vez de cortar el script.

Uso::

    uv run python scripts/determinismo_xatlas.py [--malla icoesfera] [--corridas 20]

Código de salida: 0 si todas las corridas coinciden, 1 si alguna difiere y 2 si
xatlas se cae o no termina.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import xatlas

SUBDIVISIONES = 6
CARAS_ICOESFERA = 81_920  # 20 · 4⁶
RUIDO = 1e-4  # desvío del ruido de "perturbada"; la arista mide ≈ 0,012
CARAS_DECIMADA = 20_000  # triángulos objetivo por defecto (postproceso-utilizable)
CORRIDAS = 20
SEGUNDOS_MAXIMOS_POR_CORRIDA = 300
ARREGLOS = ("vmapping", "caras", "uv")
VIOLACION_DE_ACCESO = 0xC0000005  # código de salida de Windows

MALLAS = {
    "icoesfera": "icoesfera regular de subdivisión 6 (la de la tarea)",
    "perturbada": f"icoesfera de subdivisión 6 con ruido gaussiano de {RUIDO:g} (semilla 0)",
    "decimada": f"icoesfera de subdivisión 6 decimada a {CARAS_DECIMADA} caras con fast-simplification",
}


def crear_malla(nombre: str) -> tuple[np.ndarray, np.ndarray]:
    """Malla de entrada en los tipos que pide xatlas: float32 y uint32."""
    import trimesh  # solo el proceso principal arma la malla

    icoesfera = trimesh.creation.icosphere(subdivisions=SUBDIVISIONES)
    if len(icoesfera.faces) != CARAS_ICOESFERA:
        raise SystemExit(f"La icoesfera tiene {len(icoesfera.faces)} caras y no {CARAS_ICOESFERA}.")
    vertices, caras = np.asarray(icoesfera.vertices), np.asarray(icoesfera.faces)
    if nombre == "perturbada":
        ruido = np.random.default_rng(0).normal(scale=RUIDO, size=vertices.shape)
        vertices = vertices + ruido
    elif nombre == "decimada":
        import fast_simplification

        reduccion = 1 - CARAS_DECIMADA / len(caras)
        vertices, caras = fast_simplification.simplify(vertices, caras, target_reduction=reduccion)
    return (
        np.ascontiguousarray(vertices, dtype=np.float32),
        np.ascontiguousarray(caras, dtype=np.uint32),
    )


def desplegar_en_hijo(entrada: Path, salidas: list[Path]) -> None:
    """Proceso hijo: despliega la malla una vez por salida y guarda cada resultado al terminar."""
    with np.load(entrada) as datos:
        vertices, caras = datos["vertices"], datos["caras"]
    for salida in salidas:
        inicio = time.perf_counter()
        vmapping, indices, uv = xatlas.parametrize(vertices, caras)
        segundos = time.perf_counter() - inicio
        np.savez(salida, vmapping=vmapping, caras=indices, uv=uv, segundos=segundos)


def lanzar_hijo(entrada: Path, salidas: list[Path]) -> tuple[subprocess.CompletedProcess | None, float]:
    """Corre un proceso hijo; devuelve el proceso (None si no terminó a tiempo) y su duración."""
    orden = [sys.executable, str(Path(__file__).resolve()), "--hijo", str(entrada), *map(str, salidas)]
    inicio = time.perf_counter()
    try:
        proceso = subprocess.run(
            orden,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=SEGUNDOS_MAXIMOS_POR_CORRIDA * len(salidas),
        )
    except subprocess.TimeoutExpired:
        proceso = None
    return proceso, time.perf_counter() - inicio


def describir_fallo(proceso: subprocess.CompletedProcess | None) -> str | None:
    """Texto del fallo de un hijo, o None si terminó bien."""
    if proceso is None:
        return f"no terminó en {SEGUNDOS_MAXIMOS_POR_CORRIDA} s por corrida"
    if proceso.returncode == 0:
        return None
    if proceso.returncode == VIOLACION_DE_ACCESO:
        return f"se cayó con access violation (0x{VIOLACION_DE_ACCESO:08X})"
    if proceso.returncode < 0:
        return f"se cayó con la señal {-proceso.returncode}"
    ultima = proceso.stderr.strip().splitlines()[-1:] or ["sin mensaje"]
    return f"terminó con el código {proceso.returncode}: {ultima[0]}"


def cargar(ruta: Path) -> dict[str, np.ndarray] | None:
    """Resultado guardado por un hijo, o None si el hijo no llegó a guardarlo."""
    if not ruta.exists():
        return None
    with np.load(ruta) as datos:
        return {nombre: datos[nombre] for nombre in (*ARREGLOS, "segundos")}


def diferencias(referencia: dict[str, np.ndarray], resultado: dict[str, np.ndarray]) -> list[str]:
    """En qué difiere ``resultado`` de ``referencia``, comparando los bits de cada valor."""
    problemas = []
    for nombre in ARREGLOS:
        a, b = referencia[nombre], resultado[nombre]
        if a.dtype != b.dtype or a.shape != b.shape:
            problemas.append(f"{nombre}: {b.dtype}{b.shape} en vez de {a.dtype}{a.shape}")
            continue
        entero = np.dtype(f"u{a.itemsize}")  # mismo ancho, para comparar bits y no valores
        distintos = np.count_nonzero(a.view(entero) != b.view(entero))
        if distintos:
            problemas.append(f"{nombre}: {distintos} de {a.size} valores distintos")
    return problemas


def huella(arreglo: np.ndarray) -> str:
    """Primeros 16 dígitos del SHA-256 de los bytes, para comparar con otras máquinas."""
    return hashlib.sha256(arreglo.tobytes()).hexdigest()[:16]


def resumir_tiempos(segundos: list[float]) -> str:
    if not segundos:
        return "sin datos"
    return (
        f"mediana {statistics.median(segundos):.2f} s "
        f"(mín. {min(segundos):.2f}, máx. {max(segundos):.2f}, n = {len(segundos)})"
    )


def nombre_cpu() -> str:
    """Nombre comercial del procesador, si el sistema lo expone."""
    if sys.platform == "win32":
        import winreg

        try:
            ruta = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta) as clave:
                return str(winreg.QueryValueEx(clave, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    elif Path("/proc/cpuinfo").exists():
        for linea in Path("/proc/cpuinfo").read_text().splitlines():
            if linea.startswith("model name"):
                return linea.split(":", 1)[1].strip()
    return platform.processor() or "desconocido"


def imprimir_entorno(malla: str, vertices: np.ndarray, caras: np.ndarray) -> None:
    version = importlib.metadata.version
    print(
        f"xatlas {version('xatlas')} · numpy {version('numpy')} · trimesh {version('trimesh')}"
        f" · Python {platform.python_version()} · {platform.platform()}"
    )
    print(f"CPU: {nombre_cpu()} ({os.cpu_count()} hilos lógicos)")
    print(f"Malla '{malla}': {MALLAS[malla]}; {len(caras)} caras y {len(vertices)} vértices")


def comparar_escenario(
    nombre: str,
    resultados: list[dict[str, np.ndarray] | None],
    referencia: dict[str, np.ndarray] | None,
) -> tuple[int, int, int]:
    """Imprime el escenario y devuelve (idénticas, distintas, faltantes)."""
    identicas = distintas = faltantes = 0
    for numero, resultado in enumerate(resultados, start=1):
        if resultado is None:
            faltantes += 1
            continue
        problemas = diferencias(referencia, resultado)
        if problemas:
            distintas += 1
            print(f"  {nombre}, corrida {numero}: " + "; ".join(problemas))
        else:
            identicas += 1
    print(f"{nombre}: {identicas}/{len(resultados)} idénticas, {distintas} distintas, {faltantes} sin resultado")
    return identicas, distintas, faltantes


def leer_argumentos(argv: list[str] | None) -> argparse.Namespace:
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument("--malla", choices=MALLAS, default="icoesfera", help="malla a desplegar")
    analizador.add_argument("--corridas", type=int, default=CORRIDAS, help="corridas por escenario")
    analizador.add_argument("--hijo", nargs="+", metavar="RUTA", help=argparse.SUPPRESS)
    argumentos = analizador.parse_args(argv)
    if argumentos.corridas < 2:
        analizador.error("--corridas debe ser al menos 2")
    return argumentos


def main(argv: list[str] | None = None) -> int:
    argumentos = leer_argumentos(argv)
    if argumentos.hijo:
        entrada, *salidas = map(Path, argumentos.hijo)
        desplegar_en_hijo(entrada, salidas)
        return 0

    corridas = argumentos.corridas
    vertices, caras = crear_malla(argumentos.malla)
    imprimir_entorno(argumentos.malla, vertices, caras)

    with tempfile.TemporaryDirectory(prefix="determinismo_xatlas_") as temporal:
        carpeta = Path(temporal)
        entrada = carpeta / "entrada.npz"
        np.savez(entrada, vertices=vertices, caras=caras)
        fallos = []

        # Escenario 1: todas las corridas en un solo proceso.
        rutas_mismo = [carpeta / f"mismo_{i:02d}.npz" for i in range(1, corridas + 1)]
        proceso, duracion_mismo = lanzar_hijo(entrada, rutas_mismo)
        if fallo := describir_fallo(proceso):
            fallos.append(f"mismo proceso: {fallo}")

        # Escenario 2: una corrida por proceso.
        rutas_separados = [carpeta / f"separado_{i:02d}.npz" for i in range(1, corridas + 1)]
        duraciones_procesos = []
        for numero, ruta in enumerate(rutas_separados, start=1):
            proceso, duracion = lanzar_hijo(entrada, [ruta])
            duraciones_procesos.append(duracion)
            if fallo := describir_fallo(proceso):
                fallos.append(f"proceso {numero}: {fallo}")

        mismo = [cargar(ruta) for ruta in rutas_mismo]
        separados = [cargar(ruta) for ruta in rutas_separados]

    print()
    for fallo in fallos:
        print(f"Fallo: {fallo}")
    referencia = next((r for r in mismo + separados if r is not None), None)
    if referencia is None:
        print("Ninguna corrida terminó: no hay resultados que comparar.")
        print("Veredicto: xatlas se cae con esta malla; no se puede afirmar el determinismo.")
        return 2

    print(
        "Referencia (primera corrida que terminó): "
        + ", ".join(f"{n} {referencia[n].dtype}{referencia[n].shape} {huella(referencia[n])}" for n in ARREGLOS)
    )
    _, distintas_mismo, faltantes_mismo = comparar_escenario("Mismo proceso", mismo, referencia)
    _, distintas_separados, faltantes_separados = comparar_escenario("Procesos separados", separados, referencia)

    tiempos_xatlas = [float(r["segundos"]) for r in mismo + separados if r is not None]
    print()
    print(f"Tiempo de xatlas.parametrize: {resumir_tiempos(tiempos_xatlas)}")
    print(f"Proceso con {corridas} corridas: {duracion_mismo:.2f} s en total")
    print(f"Proceso de una corrida (arranque, importación y despliegue): {resumir_tiempos(duraciones_procesos)}")

    if faltantes_mismo or faltantes_separados or fallos:
        print("Veredicto: xatlas se cae o no termina con esta malla; no se puede afirmar el determinismo.")
        return 2
    if distintas_mismo or distintas_separados:
        print("Veredicto: no determinista.")
        return 1
    print(f"Veredicto: determinista ({2 * corridas} de {2 * corridas} corridas idénticas bit a bit).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
