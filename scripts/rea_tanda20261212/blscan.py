# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Localiza todas las llamadas bl (Thumb-2) a una VA dada, sin desincronizar: decodifica los 4 bytes
en cada posición par y comprueba el destino (no depende del flujo de desensamblado)."""
import sys

import numpy as np

sys.path.insert(0, '/tmp/rea-run')
import dz


def llamadas(b, objetivo, ini=None, fin=None):
    if ini is None:
        t = b.elf.get_section_by_name('.text')
        ini, sz = t['sh_addr'], t['sh_size']
    else:
        sz = fin - ini
    o0 = b.off(ini)
    raw = np.frombuffer(b.data[o0:o0 + sz], dtype='<u2')
    n = len(raw) - 1
    hw1 = raw[:n].astype(np.int64)
    hw2 = raw[1:].astype(np.int64)
    # BL T1: 11110 S imm10H | 11 J1 1 J2 imm10L
    m = ((hw1 >> 11) == 0x1E) & ((hw2 >> 14) == 3) & (((hw2 >> 12) & 1) == 1)
    idx = np.nonzero(m)[0]
    if len(idx) == 0:
        return []
    S = (hw1[idx] >> 10) & 1
    J1 = (hw2[idx] >> 13) & 1
    J2 = (hw2[idx] >> 11) & 1
    I1 = (~(J1 ^ S)) & 1
    I2 = (~(J2 ^ S)) & 1
    imm = (S << 24) | (I1 << 23) | (I2 << 22) | ((hw1[idx] & 0x3FF) << 12) | ((hw2[idx] & 0x7FF) << 1)
    imm = np.where(S == 1, imm - (1 << 25), imm)
    va = ini + idx * 2
    destino = va + 4 + imm
    hit = np.nonzero(destino == objetivo)[0]
    return [(int(va[k]), int(raw[idx[k]]), int(raw[idx[k] + 1])) for k in hit]


if __name__ == '__main__':
    b = dz.Bin(sys.argv[1] if len(sys.argv) > 1 else 'libObj')
    for arg in sys.argv[2:]:
        obj = int(arg, 0)
        r = llamadas(b, obj)
        print(hex(obj), '->', len(r), 'llamadas:', [(hex(x), f'{y:04x}{z:04x}') for x, y, z in r[:12]])
