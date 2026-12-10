# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Busca escrituras a desplazamientos concretos en av-cam.bin (Thumb-2): str/strh/strb con imm12,
y str con imm8 (T3/T4). Devuelve (VA, tipo, Rt, Rn, desplazamiento)."""
import sys

import numpy as np

sys.path.insert(0, '/tmp/rea-run')
import dz

b = dz.Bin('av-cam.bin', base=0x43541000)
BASE = 0x43541000
ini = BASE
fin = BASE + len(b.data)
raw = np.frombuffer(b.read(ini, len(b.data)), dtype='<u2')
n = len(raw) - 1
hw1 = raw[:n].astype(np.int64)
hw2 = raw[1:].astype(np.int64)
va = ini + np.arange(n) * 2

FAM = {0xA0: 'strh', 0xC0: 'str', 0x80: 'strb'}   # 0xF8A0/0xF8C0/0xF880 (imm12)
res = []
for f, nom in FAM.items():
    m = ((hw1 >> 4) == (0xF80 | f >> 4)) & ((hw1 & 0xF) < 13)
    m = ((hw1 & 0xFFF0) == (0xF880 | (f - 0x80) << 4) | (f & 0))  # placeholder
for f, nom in ((0xF8A0, 'strh'), (0xF8C0, 'str'), (0xF880, 'strb')):
    m = ((hw1 & 0xFFF0) == f)
    idx = np.nonzero(m)[0]
    for k in idx:
        rn = hw1[k] & 0xF
        if rn > 12:
            continue
        rt = (hw2[k] >> 12) & 0xF
        imm = hw2[k] & 0xFFF
        res.append((int(va[k]), nom, int(rt), int(rn), int(imm)))

if __name__ == '__main__':
    lo, hi = int(sys.argv[1], 0), int(sys.argv[2], 0)
    sel = [x for x in res if lo <= x[4] <= hi]
    print('escrituras con desplazamiento 0x%x..0x%x: %d' % (lo, hi, len(sel)))
    for x in sel:
        print('  %08x  %-5s r%d, [r%d, #0x%x]  off=%d' % (x[0], x[1], x[2], x[3], x[4], x[0] - BASE))
