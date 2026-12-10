# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
import collections
import json
import re
import sys

sys.path.insert(0, '/tmp/rea-run')
import dz
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

b = dz.Bin('libObj')
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB); md.detail = True
EX = dz.exidx_funcs(b)
det = json.load(open('/tmp/rea-run/9502-sitios.json'))

RE_ADD = re.compile(r'blx?[ ]+#?(0x[0-9a-f]+)')
sitios_add = []
for d in det:
    if d['accesor'] in ('0xe01a8', '0xe1364'):
        sitios_add.append(int(d['va'], 16))
print('sitios AddParam(0x9502):', len(sitios_add))

def func_start(va):
    lo = None
    for f in EX:
        if f <= va:
            lo = f
        else:
            break
    return lo

INTERES = (0x0000f000, 0x0000f001, 0xf000)
res = []
for s in sitios_add:
    ini = func_start(s)
    if ini is None:
        continue
    ins = list(md.disasm(b.read(ini, s - ini + 4), ini))
    lit = []
    for i in ins:
        if i.mnemonic.startswith('ldr') and ', [pc' in i.op_str:
            # calcular destino
            for op in i.operands:
                if op.type == 3 and op.mem.base != 0:  # ARM_OP_MEM
                    pass
            try:
                disp = int(i.op_str.split('#')[-1].rstrip(']'), 0)
            except Exception:
                continue
            pc = (i.address + 4) & ~3
            tgt = pc + disp
            v = b.u32(tgt)
            lit.append((i.address, tgt, v))
    hits = [x for x in lit if x[2] in INTERES]
    if hits:
        res.append({'sitio': hex(s), 'func': hex(ini), 'literales': [(hex(a), hex(t), hex(v)) for a, t, v in hits]})
print('sitios AddParam(0x9502) con literal 0xf000 en su funcion:', len(res))
for r in res:
    print(r)
json.dump(res, open('/tmp/rea-run/9502-f000.json', 'w'), indent=1)

# todos los literales distintos usados justo antes de AddParam(0x9502)
vals = collections.Counter()
for s in sitios_add:
    ini = func_start(s) or s
    ins = list(md.disasm(b.read(max(ini, s - 0x40), min(0x40, s - max(ini, s - 0x40) + 4)), max(ini, s - 0x40)))
    for i in ins:
        if i.mnemonic.startswith('ldr') and ', [pc' in i.op_str:
            try:
                disp = int(i.op_str.split('#')[-1].rstrip(']'), 0)
            except Exception:
                continue
            tgt = ((i.address + 4) & ~3) + disp
            vals[b.u32(tgt)] += 1
print()
print('literales cargados en las 0x40 instrucciones previas a un AddParam(0x9502) (top 20):')
for v, n in vals.most_common(20):
    print('   %08x  x%d' % (v, n))
