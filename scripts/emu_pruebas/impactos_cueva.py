#!/usr/bin/env python3
"""impactos_cueva.py — cuenta desde fuera los impactos en la cueva de la serie (`libObj`).

La cueva de `focus_bracket_serie` deja cuatro contadores seguidos en la `CELDA` del `.bss` del módulo:

    +0  tomas hechas de la serie en curso        +4  N de la serie (0 = ninguna)
    +8  impactos en `cueva_serie` (monótono)     +12 fines de toma (monótono)

Ninguno de los cuatro se puede leer por dirección (VA ≠ PA en el invitado y el `gdbstub` de este
QEMU solo inserta puntos de ruptura en la CPU seleccionada, `gdbstub/gdbstub.c`), pero sí se pueden
**buscar los cuatro valores seguidos** en la RAM del invitado: es la prueba de que la rama del parche
llegó a la cueva. Se barren trozos con `pmemsave` (que se borran al terminar) y se buscan las tuplas
que cumplen `N` de la tabla, `impactos >= 1` y `fines >= impactos`.

Uso:
    impactos_cueva.py SESION [--json FICHERO] [--desde 0x80000000] [--hasta 0xc0000000]
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
sys.path[:0] = [str(EMU)]
import api

DELTA = 0x40000000        # el `gdbstub` lee/escribe con VA = PA - 0x40000000 (ventana plana de la DDR)
NS = (0, 3, 5, 10, 15, 20, 30)


def busca(sesion: str, desde: int = 0x80000000, hasta: int = 0xC0000000,
          trozo: int = 0x4000000) -> list[dict]:
    sock = RAIZ / "build" / "emu434" / sesion / "api.sock"

    def c(p):
        return api.cliente(sock, p, tope=600)

    fuera = []
    for pa in range(desde, hasta, trozo):
        f = Path(f"/tmp/impactos-{pa:x}.bin")
        c({"cmd": "hmp", "orden": f'pmemsave {pa:#x} {trozo:#x} "{f}"'})
        if not f.exists():
            continue
        d = f.read_bytes()
        for i in range(0, len(d) - 16, 4):
            tomas, n, armados, fines = struct.unpack_from("<4I", d, i)
            if n in NS and 1 <= armados < 10000 and armados <= fines < 10000 and tomas <= max(n, 100):
                fuera.append({"pa": pa + i, "va": pa + i + DELTA, "tomas": tomas, "n": n,
                              "impactos": armados, "fines": fines})
        f.unlink(missing_ok=True)
    return fuera


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sesion")
    ap.add_argument("--desde", default="0x80000000")
    ap.add_argument("--hasta", default="0xc0000000")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    r = busca(a.sesion, int(a.desde, 0), int(a.hasta, 0))
    if a.json:
        a.json.write_text(json.dumps(r, indent=1))
    for x in r[:20]:
        print(f"PA {x['pa']:#x} (VA {x['va']:#x}): tomas={x['tomas']} N={x['n']} "
              f"impactos={x['impactos']} fines={x['fines']}")
    print(f"{len(r)} candidato(s)")
    return 0 if r else 1


if __name__ == "__main__":
    raise SystemExit(main())
