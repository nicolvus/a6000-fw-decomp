"""Frontera del arranque: la primera línea que la cámara escribe y el emulador todavía no.

    .venv/bin/python scripts/emu/frontera.py KLOG_CAMARA KLOG_EMULADOR

Las marcas de tiempo no se comparan (el invitado del emulador corre a otra velocidad): se quitan y
se busca la primera línea de la cámara que no aparece, en orden, en el klog del emulador. Las
líneas del emulador que la cámara no tiene (avisos propios del modelo) no cuentan: se saltan.
Así, un arranque que se para se resume en una sola línea — lo que falta — en vez de en dos klogs.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

MARCA = re.compile(r"^\[\s*\d+\.\d+\]\s*")
NUM = re.compile(r"0x[0-9a-fA-F]+|[0-9a-f]{6,}|\d+")


def limpia(lineas: list[str]) -> list[str]:
    """Sin marca de tiempo y con los números a `#`: duraciones, direcciones y contadores cambian
    entre dos arranques de la misma cámara, así que no distinguen una frontera de una diferencia."""
    return [NUM.sub("#", MARCA.sub("", linea).strip()) for linea in lineas if linea.strip()]


def frontera(camara: list[str], emulador: list[str]) -> tuple[int, str]:
    """(índice en `camara`, línea) de la primera que el emulador no llega a escribir; ("", len) si no hay.

    Solo cuentan las líneas que la cámara escribe **una vez**: los drivers que reanudan varias veces
    (`UDIF: resume start: b-252`) se repiten con el mismo texto y contar cuántas veces salen no dice
    nada del avance del arranque — la primera línea única que falta, sí.
    """
    c, e = limpia(camara), limpia(emulador)
    veces = {linea: c.count(linea) for linea in set(c)}
    j = 0
    for i, linea in enumerate(c):
        if veces[linea] > 1:
            continue
        while j < len(e) and e[j] != linea:
            j += 1
        if j == len(e):
            return i, linea
        j += 1
    return len(c), ""


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("camara", type=Path, help="klog de la cámara (referencia)")
    p.add_argument("emulador", type=Path, help="klog del emulador")
    p.add_argument("--contexto", type=int, default=3, help="líneas de la cámara alrededor de la frontera")
    a = p.parse_args()
    camara = a.camara.read_text(errors="replace").splitlines()
    emulador = a.emulador.read_text(errors="replace").splitlines()
    i, linea = frontera(camara, emulador)
    if not linea:
        print(f"frontera: no falta ninguna de las {len(limpia(camara))} líneas de la cámara")
        return 0
    print(f"frontera: la cámara tiene {len(limpia(camara))} líneas; el emulador se queda antes de la {i}:")
    c = limpia(camara)
    for k in range(max(0, i - a.contexto), min(len(c), i + a.contexto + 1)):
        print(f"  {'->' if k == i else '  '} {c[k]}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
