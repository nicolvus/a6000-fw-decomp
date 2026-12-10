#!/usr/bin/env python3
"""Barrido de accesos a los campos del autodisparador en el objeto del modelo.

Los campos (de `pvt_ActionSetSelfTimerMode` 0x6899DC y de esta sesión):
  +0x19C modo, +0x1A0 intervalo, +0x1A4 repetición, +0x1A8 WITH_DRIVE_MODE,
  +0x1AC código de acción, +0x1B4 estado del autodisparador, +0x1B8 transcurrido,
  +0x1BC total, +0x1C8 «en curso», +0x268 TimerEvent.
Se buscan los accesos `str.w/ldr.w rX,[rN,#imm]` T3 (F8CN/F8DN) con imm12 = campo,
para cualquier registro base y de datos, y se anota el inmediato previo cuando es
un `movs rX,#imm` (escritura de constante).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Bin  # noqa: E402

CAMPOS = {0x19C: "modo", 0x1A0: "intervalo", 0x1A4: "repeticion", 0x1A8: "with_drive",
          0x1AC: "accion", 0x1B4: "estado", 0x1B8: "transcurrido", 0x1BC: "total",
          0x1C8: "en_curso", 0x268: "TimerEvent"}


def main():
    b = Bin()
    ini, _o, sz = b.secs[".text"]
    filas = []
    for va in range(ini, ini + sz - 4, 2):
        w1, w2 = struct.unpack_from("<HH", b.data, va)
        op = w1 & 0xFFF0
        if op not in (0xF8C0, 0xF8D0):          # str.w / ldr.w con imm12
            continue
        imm = w2 & 0xFFF
        if imm not in CAMPOS:
            continue
        rt = (w2 >> 12) & 0xF
        rn = w1 & 0xF
        # ¿movs rT,#imm justo antes (2 B o el halfword previo)?
        prev = ""
        if va >= 2:
            pw = struct.unpack_from("<H", b.data, va - 2)[0]
            if (pw & 0xF800) == 0x2000 and (pw & 0x700) >> 8 == rt:
                prev = f"movs r{rt},#{pw & 0xFF}"
            elif (pw & 0xF800) == 0x2000:
                prev = f"movs r{(pw >> 8) & 7},#{pw & 0xFF}"
        filas.append({
            "va": va, "bytes": b.rd(va, 4).hex(),
            "tipo": "str" if op == 0xF8C0 else "ldr",
            "campo": CAMPOS[imm], "off": imm, "rn": rn, "rt": rt, "previo": prev,
            "funcion": b.ini_de(va),
        })
    out = Path(__file__).resolve().parents[2] / "reports/evidence/autodisparador-20261213/campos.json"
    import json
    out.write_text(json.dumps([{k: (hex(v) if k in ("va", "funcion") else v) for k, v in f.items()}
                               for f in filas], indent=0))
    for f in filas:
        print(f"{f['va']:08x}  {f['bytes']}  {f['tipo']} [r{f['rn']}+{f['off']:#x}] r{f['rt']}"
              f"  {f['campo']:<13} fn {f['funcion']:#x} {f['previo']}")
    print("total accesos:", len(filas))


if __name__ == "__main__":
    main()
