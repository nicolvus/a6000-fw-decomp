#!/usr/bin/env python3
"""Volcado legible de funciones: instrucciones, bytes, literales y llamadas resueltas.

Las llamadas a `.plt` se anotan con el símbolo importado (si no, `blx 0xdc100` no
dice nada) y las llamadas internas con la entrada de función del `.ARM.exidx`.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Bin  # noqa: E402
from plt import tabla_plt  # noqa: E402


def dump(b: Bin, plt: dict[int, str], va: int, comentario: str = ""):
    ini, fin = b.ini_de(va), b.fin_de(va)
    print(f"\n######## {ini:#010x}..{fin:#010x} ({fin - ini} B) {comentario}")
    for i in b.thumb(ini, fin - ini):
        extra = ""
        if i.mnemonic.startswith("ldr") and "[pc" in i.op_str:
            t = b.literal(i)
            if t is not None:
                v = b.u32(t)
                extra = f"   ; [{t:#x}] = {v:#x}"
                s = b.str_pc(i)
                if s:
                    extra += f' "{s}"'
        if i.mnemonic in ("bl", "blx", "b.w", "b") and i.op_str.startswith("#"):
            tgt = int(i.op_str[1:], 0)
            if tgt in plt:
                extra += f"   ; PLT {plt[tgt]}"
            elif b.en_seccion(tgt, ".plt"):
                extra += "   ; PLT sin resolver"
        print(f"{i.address:08x}  {i.bytes.hex():<12} {i.mnemonic:<8} {i.op_str}{extra}")


if __name__ == "__main__":
    b = Bin()
    plt = tabla_plt(b)
    for arg in sys.argv[1:]:
        va, _, nota = arg.partition(":")
        dump(b, plt, int(va, 0), nota)
