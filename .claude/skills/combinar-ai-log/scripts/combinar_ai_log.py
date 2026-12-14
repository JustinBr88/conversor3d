"""Une `docs/ai-log.md` cuando un merge choca porque las dos ramas agregaron entradas.

Uso, desde la raíz del repo y con el merge a medias:

    python .claude/skills/combinar-ai-log/scripts/combinar_ai_log.py [--revisar]

Lee las tres versiones del índice de git (base, nuestra y de ellos), toma el bloque de
entradas que agregó uno de los lados y lo pone justo antes del marcador del resumen en
la versión del otro. Termina con error, sin escribir nada, si ningún lado es una única
inserción, si alguno borró o renombró una entrada o si los dos agregaron la misma: esos
conflictos los resuelve una persona.
"""

import argparse
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ARCHIVO = "docs/ai-log.md"
MARCADOR = b"<!-- Las entradas nuevas van antes de este resumen. -->"
TITULO = re.compile(rb"^## .+$", re.MULTILINE)


class NoSePuedeUnir(Exception):
    """El conflicto no es de entradas agregadas en paralelo."""


def bloque_insertado(base: bytes, lado: bytes) -> bytes | None:
    """Las entradas que `lado` insertó en `base`, o None si cambió algo más."""
    inicio = 0
    while inicio < min(len(base), len(lado)) and base[inicio] == lado[inicio]:
        inicio += 1
    final = 0
    while final < min(len(base), len(lado)) - inicio and base[-1 - final] == lado[-1 - final]:
        final += 1
    if inicio + final != len(base):
        return None
    bloque = lado[inicio : len(lado) - final].strip(b"\n")
    return bloque if bloque.startswith(b"## ") else None


def insertar(bloque: bytes, destino: bytes) -> bytes:
    """`destino` con `bloque` justo antes del marcador y una línea en blanco a cada lado."""
    if destino.count(MARCADOR) != 1 or MARCADOR in bloque:
        raise NoSePuedeUnir("el log tiene que tener una sola vez el marcador del resumen")
    antes, despues = destino.split(MARCADOR)
    return antes.rstrip(b"\n") + b"\n\n" + bloque + b"\n\n" + MARCADOR + despues


def unir(base: bytes, nuestro: bytes, ellos: bytes) -> bytes:
    """El log con las entradas de los dos lados; primero prueba con la rama propia."""
    titulos_base, titulos_nuestros, titulos_de_ellos = (
        Counter(TITULO.findall(version)) for version in (base, nuestro, ellos)
    )
    borradas = (titulos_base - titulos_nuestros) + (titulos_base - titulos_de_ellos)
    if borradas:
        raise NoSePuedeUnir(f"un lado borró o renombró {nombres(borradas)}")
    repetidas = (titulos_nuestros - titulos_base) & (titulos_de_ellos - titulos_base)
    if repetidas:
        raise NoSePuedeUnir(f"los dos lados agregaron {nombres(repetidas)}")
    for lado, otro in ((nuestro, ellos), (ellos, nuestro)):
        bloque = bloque_insertado(base, lado)
        if bloque is not None:
            return insertar(bloque, otro)
    raise NoSePuedeUnir("los dos lados cambiaron algo más que entradas nuevas")


def nombres(titulos: Counter) -> str:
    return ", ".join(f"«{titulo[3:].decode()}»" for titulo in titulos)


def version_del_indice(etapa: int) -> bytes:
    salida = subprocess.run(["git", "show", f":{etapa}:{ARCHIVO}"], capture_output=True)
    if salida.returncode != 0:
        raise NoSePuedeUnir(f"{ARCHIVO} no está en conflicto en este repositorio")
    return salida.stdout.replace(b"\r\n", b"\n")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Une docs/ai-log.md en un merge con conflicto.")
    parser.add_argument("--revisar", action="store_true", help="comprueba, pero no escribe")
    args = parser.parse_args()
    try:
        unido = unir(*(version_del_indice(etapa) for etapa in (1, 2, 3)))
    except NoSePuedeUnir as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if not args.revisar:
        Path(ARCHIVO).write_bytes(unido)
    print(f"Unido: {len(TITULO.findall(unido))} apartados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
