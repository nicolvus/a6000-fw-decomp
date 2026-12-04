#!/usr/bin/env python3
"""F5 — análisis de la sonda: encuentra el campo de la velocidad y el byte de modo de `av-cam`.

Lee los volcados que deja `shutter_limit_probe.py` (`<modo>.bin`, 5 MiB de `.data/.bss` de `av-cam`,
base física `PA_BASE = 0x83b00000` = VA `0x43b00000`) y busca, por comparación entre modos:

* **u16 (Tv)**: valores en el dominio del control de exposición (`0x1100…0x1180`, el que acota el
  conversor `0x4382fefc`) que cambian entre modos y no son ruido del live view;
* **byte de modo**: bytes que toman un valor distinto y estable en cada modo (P/A/S/M = 3/5/4/6 en el
  dial) y que no cambian entre dos tomas del mismo modo.

Uso:

    P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
    $P scripts/gui/shutter_limit_analiza.py build/emu/SA4/f5 [--verbose]
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

PA_BASE = 0x83B00000          # PA del inicio de la ventana volcada
PHANTOM = 0x40000000          # +0x40000000: PA → VA de av-cam


def lee(carpeta: Path, modo: str) -> bytes | None:
    p = carpeta / f"{modo}.bin"
    return p.read_bytes() if p.exists() else None


def u16(d: bytes, i: int) -> int:
    return struct.unpack_from("<H", d, i)[0]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("carpeta", nargs="?", default="build/emu/SA4/f5", type=Path)
    ap.add_argument("--margen", type=int, default=0x40, help="margen del dominio del Tv (0x1100…0x1180)")
    a = ap.parse_args(argv[1:])
    carpeta = a.carpeta.resolve()
    sonda = json.loads((carpeta / "sonda.json").read_text()) if (carpeta / "sonda.json").exists() else {}
    tomas = {m: lee(carpeta, m) for m in ("P", "A", "S", "M")}
    if any(v is None for v in tomas.values()):
        print("faltan volcados:", [m for m, v in tomas.items() if v is None], file=sys.stderr)
        return 2
    n = min(len(v) for v in tomas.values())
    lo, hi = 0x1100 - a.margen, 0x1180 + a.margen
    tv, modo = [], []
    for i in range(0, n - 1, 2):                       # los u16 de estas estructuras van alineados
        v = {m: u16(tomas[m], i) for m in tomas}
        if max(v.values()) > 0x4000 or min(v.values()) < 0x800:
            continue
        if len(set(v.values())) < 2:
            continue
        if lo <= v["P"] <= hi or lo <= v["A"] <= hi:
            tv.append({"va": f"{PA_BASE + i + PHANTOM:#x}", "off": f"{i:#x}", **v})
    for i in range(n):
        v = {m: tomas[m][i] for m in tomas}
        if len(set(v.values())) < 2 or max(v.values()) > 0x10:
            continue
        # byte de modo: los cuatro distintos y en el dominio de las posiciones del dial (3…6) o un enum 0…6
        if len(set(v.values())) == 4 and all(0 < x < 0x10 for x in v.values()):
            modo.append({"va": f"{PA_BASE + i + PHANTOM:#x}", "off": f"{i:#x}", **v})
    res = {"ventana": f"{PA_BASE:#x}", "tv_u16": tv[:80], "modo_byte": modo[:80],
           "sonda_modos": {k: (v.get("ocr", "")[:80] if isinstance(v, dict) else v)
                           for k, v in (sonda.get("modos") or {}).items()}}
    (carpeta / "analisis.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(f"candidatos Tv (u16 en {lo:#x}…{hi:#x}): {len(tv)}")
    for c in tv[:12]:
        print(f"  {c['va']} (u16 en {c['off']}): P={c['P']:#06x} A={c['A']:#06x} S={c['S']:#06x} M={c['M']:#06x}")
    print(f"candidatos byte de modo (4 valores distintos <0x10): {len(modo)}")
    for c in modo[:12]:
        print(f"  {c['va']}: P={c['P']} A={c['A']} S={c['S']} M={c['M']}")
    if sonda.get("foto"):
        print("foto:", json.dumps(sonda["foto"], ensure_ascii=False)[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
