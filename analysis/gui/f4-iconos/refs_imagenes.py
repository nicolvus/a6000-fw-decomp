"""F4/ICON-1: ids de imagen de `image_cmn_169.uxc` (0x0205c000…0x0205dc97) referenciados por algún fichero de /usr.

Uso: refs_imagenes.py USR_DIR [--json SALIDA]
"""
from __future__ import annotations

import collections
import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[3] / "scripts/gui"), str(Path(__file__).resolve().parents[3] / "scripts")]
import uxc_imagenes as U

PRIMERO_ESPERADO = 0xC000


def main(usr: Path, salida: Path | None) -> None:
    uxc = usr / "share/app/image_cmn_169.uxc"
    d = uxc.read_bytes()
    n, base, primero, tab = U._indice(d)
    regs = {}
    for i, t in enumerate(tab):
        if t == U.VACIA:
            continue
        r = struct.unpack_from("<HHIHHII", d, base + 4 * t)
        regs[primero + i] = dict(id=r[0], formato=hex(r[2]), w=r[3], h=r[4], largo=r[5], off=base + 4 * t + 4 + r[6])
    assert primero == PRIMERO_ESPERADO, hex(primero)
    lo, hi = min(regs), max(regs)
    print(f"cuenta {n} registros {len(regs)} ids {lo:#x}…{hi:#x}")

    usos = collections.defaultdict(set)
    ficheros = [p for p in usr.rglob("*") if p.is_file()]
    for p in ficheros:
        if p == uxc:
            continue
        b = p.read_bytes()
        if len(b) < 4:
            continue
        a = np.frombuffer(b, np.uint8)
        v = (a[:-3].astype(np.uint32) | a[1:-2].astype(np.uint32) << 8
             | a[2:-1].astype(np.uint32) << 16 | a[3:].astype(np.uint32) << 24)
        for valor in np.unique(v[(v >= lo) & (v <= hi)]):
            usos[int(valor)].add(str(p.relative_to(usr)))
    print("ficheros escaneados", len(ficheros))
    print("ids referenciados", len(usos))
    libres = [i for i in sorted(regs) if i not in usos]
    print("ids SIN referencia", len(libres))
    por_tam = collections.Counter((regs[i]["w"], regs[i]["h"]) for i in libres)
    print("tamaños de los no referenciados", sorted(por_tam.items(), key=lambda kv: -kv[1])[:12])
    print("70x60 no referenciados", por_tam[(70, 60)])
    if salida:
        salida.write_text(json.dumps({"registros": regs, "usos": {hex(k): sorted(v) for k, v in usos.items()},
                                      "libres": libres}, indent=1))
        print("escrito", salida)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
