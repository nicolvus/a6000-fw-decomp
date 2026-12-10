#!/usr/bin/env python3
"""Resuelve los stubs de `.plt` de una biblioteca a su símbolo importado.

Sin esto, `blx 0xdc100` no dice nada: es una importación. En libObj los stubs son
ARM de 12 B con `add ip,pc,#imm8 ror rot` / `add ip,ip,#imm8 ror rot` /
`ldr pc,[ip,#off]!` (GOT lejano: de ahí los dos `add`), a veces precedidos de un
veneer Thumb `78 47` (`bx pc`) que salta al stub ARM en +4. El inmediato se parsea
de los bits, no del texto: Capstone imprime el rotado como «#80, #20».
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Bin  # noqa: E402


def rel_plt(b: Bin) -> dict[int, str]:
    """{ranura .got: nombre del símbolo} desde `.rel.plt` (SHT_REL)."""
    sec = b.elf.get_section_by_name(".rel.plt")
    dynsym = b.elf.get_section_by_name(".dynsym")
    out = {}
    for i in range(0, sec.data_size, 8):
        off, info = struct.unpack_from("<II", sec.data(), i)
        out[off] = dynsym.get_symbol(info >> 8).name
    return out


def _rot(imm12: int) -> int:
    v, rot = imm12 & 0xFF, ((imm12 >> 8) & 0xF) * 2
    if rot == 0:
        return v
    return ((v >> rot) | (v << (32 - rot))) & 0xFFFFFFFF


def _stub(b: Bin, va: int) -> int | None:
    """Ranura .got a la que salta el stub ARM de 12 B en `va`, o None."""
    w0, w1, w2 = struct.unpack("<III", b.rd(va, 12))
    if (w0 & 0xFFFFF000) != 0xE28FC000:      # add ip, pc, #imm
        return None
    if (w1 & 0xFFFFF000) != 0xE28CC000:      # add ip, ip, #imm
        return None
    if (w2 & 0xFFFFF000) != 0xE5BCF000:      # ldr pc, [ip, #imm]!
        return None
    return (va + 8) + _rot(w0 & 0xFFF) + _rot(w1 & 0xFFF) + (w2 & 0xFFF)


def tabla_plt(b: Bin) -> dict[int, str]:
    rel = rel_plt(b)
    ini, _o, sz = b.secs[".plt"]
    out = {}
    for va in range(ini, ini + sz - 12, 4):
        got = _stub(b, va)
        if got is None or got not in rel:
            continue
        out[va] = rel[got]
        if va >= 4 and b.rd(va - 4, 2) == b"\x78\x47":   # veneer Thumb `bx pc`
            out[va - 4] = rel[got]
    return out


def nombre(t: dict[int, str], va: int) -> str:
    return t.get(va, "")


if __name__ == "__main__":
    b = Bin()
    t = tabla_plt(b)
    destino = Path(__file__).resolve().parents[2] / "reports/evidence/autodisparador-20261213/plt.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({hex(k): v for k, v in t.items()}, indent=0))
    print("stubs resueltos:", len(t))
    for va in (0xdc100, 0xdb66c, 0xdc9c8, 0xdf298, 0xdd620, 0xfffb6, 0xde540, 0xdf00c,
               0xe01a8, 0xdc144, 0xdd7a8, 0xddd94, 0xdd4f8, 0xdc24c, 0xdffb6, 0xdc9bc,
               0xdd4e8, 0xe0c68):
        print(f"  {va:#010x} → {t.get(va, '¿no es un stub?')}")
