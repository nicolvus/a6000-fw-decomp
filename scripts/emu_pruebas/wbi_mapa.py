#!/usr/bin/env python3
"""Busca patrones de un fichero (p. ej. `libObj.so`) dentro de un volcado de RAM de la WBI.

Para cada patrón devuelve las direcciones donde aparece y el **desplazamiento implícito**
(`dirección − offset en el fichero`), que es la base del mapeo si la imagen fuese lineal.
Una sola pasada por las secciones del volcado, para no inflar la memoria.

Uso:
    wbi_mapa.py WBI FICHERO [--offsets 0x67DBF0,0x264ED8,...]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/wbi"))
import snapram


def busca(volcado: Path, fichero: Path, offsets: list[int], largo: int = 24) -> list[dict]:
    """[(offset, [(VA, base) …])] por patrón; `base` = VA − offset del patrón."""
    datos = fichero.read_bytes()
    patrones = {off: datos[off:off + largo] for off in offsets}
    r = snapram.Ram(volcado)
    salida: dict[int, list[tuple[int, int]]] = {off: [] for off in offsets}
    for ini, sec in r.secs:
        for off, pat in patrones.items():
            i = sec.find(pat)
            while i >= 0:
                salida[off].append((ini + i, ini + i - off))
                i = sec.find(pat, i + 1)
    return [{"offset": off, "hits": salida[off]} for off in offsets]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wbi", type=Path)
    ap.add_argument("fichero", type=Path)
    ap.add_argument("--offsets", default="0x67DBF0,0x264ED8,0x2648D8,0xd4e934,0xd4f322")
    ap.add_argument("--largo", type=int, default=24)
    a = ap.parse_args(argv)
    offsets = [int(x, 0) for x in a.offsets.split(",")]
    for fila in busca(a.wbi, a.fichero, offsets, a.largo):
        hits = ", ".join(f"{va:#x}(base {b:#x})" for va, b in fila["hits"])
        print(f"{fila['offset']:#09x}: {hits or 'sin aparición'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
