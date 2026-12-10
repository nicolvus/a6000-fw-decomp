# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
import json
import re
import subprocess
import sys

sys.path.insert(0, '/tmp/rea-run')
import dz
import plt
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

b = dz.Bin('libScalarDaemon')
M = plt.build(b)
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

_dem = {}
def dem(n):
    if not n:
        return None
    if n not in _dem:
        _dem[n] = subprocess.run(['c++filt', n], capture_output=True, text=True).stdout.strip()
    return _dem[n]

def texto(va, n):
    return [(i.address, i.mnemonic, i.op_str, i.bytes.hex()) for i in md.disasm(b.read(va, n), va)]

INICIO, FIN = 0xf9ae4, 0xf9e44
code = texto(INICIO, FIN - INICIO)
print('instrucciones', len(code))

RE_CMP = re.compile(r'cmp(?:[.]w)?[ ]+r0, #(0x[0-9a-f]+)')
RE_BEQ = re.compile(r'b(eq|ne|lt|gt|hi|ls|ge|le)(?:[.]w)?[ ]+#?(0x[0-9a-f]+)')
RE_BL = re.compile(r'blx?[ ]+#?(0x[0-9a-f]+)')

clases = []
for k, (a, mn, ops, by) in enumerate(code):
    m = RE_CMP.match(mn + ' ' + ops)
    if m:
        for (a2, mn2, ops2, by2) in code[k + 1:k + 4]:
            m2 = RE_BEQ.match(mn2 + ' ' + ops2)
            if m2:
                clases.append((int(m.group(1), 16), m2.group(1), int(m2.group(2), 16), (a, by)))
                break
print('comparaciones:', len(clases))

def bloque(va, hasta=0x80):
    out = []
    for (a, mn, ops, by) in texto(va, hasta):
        m = RE_BL.match(mn + ' ' + ops)
        if m:
            t = int(m.group(1), 16)
            out.append((a, t, M.get(t, (None, None))[1]))
            continue
        if a > va and re.match(r'b(?:[.]w)?[ ]+#?0x', mn + ' ' + ops):
            break
        if a > va and mn.startswith('pop') and 'pc' in ops:
            break
    return out

filas = []
for imm, cond, dest, cmp_site in clases:
    bl = bloque(dest)
    ctor = [d for a, t, d in bl if d and ('C1E' in d or 'C2E' in d)]
    cp = [d for a, t, d in bl if d and 'createProcessor' in d]
    filas.append({'clase': imm, 'cmp_va': cmp_site[0], 'cmp_bytes': cmp_site[1], 'bloque': dest,
                  'ctor': ctor[0] if ctor else None, 'cp': cp[0] if cp else None,
                  'dem_ctor': dem(ctor[0]) if ctor else None, 'dem_cp': dem(cp[0]) if cp else None,
                  'cond': cond})
    print('%-6s %-6s bloque=%-9s %-52s %s' % (hex(imm), cond, hex(dest), (dem(ctor[0]) if ctor else '(sin ctor)'), (dem(cp[0]) if cp else '(sin createProcessor)')))
json.dump(filas, open('/tmp/rea-run/despacho-tabla.json', 'w'), indent=1)
