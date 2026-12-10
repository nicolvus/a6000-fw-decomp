#!/usr/bin/env python3
"""Índice de xrefs de libObj guiado por .ARM.exidx.

Las llamadas se clasifican por **grupos de Capstone** (`CS_GRP_CALL`/`CS_GRP_JUMP`) y no
por el mnemónico: `b.w` sale como `b.w` y `b` como `b`, y filtrar por texto perdía los
saltos largos (0x69A834 `b.w #0x67e234`). Se recogen además los casos de `tbh`/`tbb` y
los punteros absolutos en datos.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from capstone import CS_GRP_CALL, CS_GRP_JUMP
from capstone.arm import ARM_OP_IMM

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Bin  # noqa: E402


def llamadas(b: Bin):
    """{destino: [va]} de llamadas y saltos directos dentro de las funciones."""
    out: dict[int, list[int]] = {}
    for ini, fin in b.funciones():
        if fin <= ini:
            continue
        for i in b.thumb(ini, fin - ini):
            if not (i.group(CS_GRP_CALL) or i.group(CS_GRP_JUMP)):
                continue
            for op in i.operands:
                if op.type == ARM_OP_IMM:
                    out.setdefault(op.imm, []).append(i.address)
    return out


def tablas(b: Bin):
    """[(va_tbh, indice, destino)] de cada caso de cada `tbh`/`tbb` dentro de funciones."""
    out = []
    for ini, fin in b.funciones():
        if fin <= ini:
            continue
        for i in b.thumb(ini, fin - ini):
            if i.mnemonic not in ("tbh", "tbb"):
                continue
            base = i.address + 4
            for k in range(0x100):
                if i.mnemonic == "tbh":
                    v = b.u16(base + 2 * k)
                else:
                    v = b.data[b.off(base + k)]
                out.append((i.address, k, base + 2 * v))
    return out


def main():
    b = Bin()
    llam = llamadas(b)
    tab = tablas(b)
    destino = Path(__file__).resolve().parents[2] / "reports/evidence/autodisparador-20261213"
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "xrefs.json").write_text(json.dumps(
        {"funciones": len(b.funciones()),
         "llamadas": {hex(k): v for k, v in llam.items()},
         "tablas": [[hex(a), k, hex(t)] for a, k, t in tab]}, indent=0))
    print("funciones:", len(b.funciones()), "| destinos de llamada:", len(llam),
          "| tbh/tbb:", len({a for a, _k, _t in tab}))
    for objetivo in (0x67E234, 0x69A82C, 0x67B4B0, 0x131F28, 0x67DA50, 0x67B610):
        print("%#010x llamadas=%s tablas=%s" % (
            objetivo, [hex(x) for x in llam.get(objetivo, [])],
            [(hex(a), k) for a, k, t in tab if t == objetivo]))


if __name__ == "__main__":
    main()
