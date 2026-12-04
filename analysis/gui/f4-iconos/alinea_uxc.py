"""F4/ICON-1: alineación y contigüidad de los datos de image_cmn_169.uxc (Sony) y capacidad de las ranuras libres 70×60."""
from __future__ import annotations

import collections
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[3] / "scripts/gui"), str(Path(__file__).resolve().parents[3] / "scripts")]
import uxc_imagenes as U


def main(usr: Path) -> None:
    d = (usr / "share/app/image_cmn_169.uxc").read_bytes()
    n, base, primero, tab = U._indice(d)
    regs = U.registros(d)
    lista = sorted(regs.items(), key=lambda kv: kv[1][1])
    print("tamaño fichero", len(d), "registros", len(regs), "primer payload", hex(lista[0][1][1]), "último fin",
          hex(max(p + r[5] for r, p in regs.values())))
    print("resto tras el último payload", len(d) - max(p + r[5] for r, p in regs.values()))
    for m in (4, 8, 16, 32):
        c = collections.Counter(p % m for _, (_, p) in lista)
        print(f"  payload inicio % {m}", dict(c))
    huecos = collections.Counter()
    fin_anterior = None
    for rid, (r, p) in lista:
        if fin_anterior is not None:
            huecos[p - fin_anterior] += 1
        fin_anterior = p + r[5]
    print("separación entre final de un payload y el siguiente (bytes)", sorted(huecos.items())[:8])
    # capacidad de las ranuras no referenciadas de 70×60
    ids_ref = set()
    for p in (usr).rglob("*"):
        if not p.is_file() or p.name == "image_cmn_169.uxc":
            continue
        b = p.read_bytes()
        if len(b) < 4:
            continue
        a = np.frombuffer(b, np.uint8)
        v = (a[:-3].astype(np.uint32) | a[1:-2].astype(np.uint32) << 8
             | a[2:-1].astype(np.uint32) << 16 | a[3:].astype(np.uint32) << 24)
        ids_ref |= {int(x) for x in np.unique(v[(v >= 0x0205C000) & (v <= 0x0205DC97)]) - 0x02050000}
    cand = [rid for rid, (r, p) in regs.items() if (r[3], r[4]) == (70, 60) and r[2] == 0xC0000000 and rid not in ids_ref]
    cap = np.array([regs[rid][0][5] for rid in cand])
    print("candidatos 70x60 planos no referenciados", len(cand), "capacidad min/med/max", cap.min(), int(np.median(cap)), cap.max())
    print("  con capacidad >= 900:", int((cap >= 900).sum()), ">= 1200:", int((cap >= 1200).sum()), ">= 1600:", int((cap >= 1600).sum()))
    print("  ids", [hex(x) for x in cand[:20]])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
