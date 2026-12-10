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
EX = dz.exidx_funcs(b)
DYN = dz.dynsyms(b)

_dem = {}
def dem(n):
    if not n:
        return None
    if n not in _dem:
        _dem[n] = subprocess.run(['c++filt', n], capture_output=True, text=True).stdout.strip()
    return _dem[n]

RE_CMPI = re.compile(r'cmp(?:[.]w)?[ ]+(r1|r2|r3|r4), #(0x[0-9a-f]+)')
RE_CMPR = re.compile(r'cmp(?:[.]w)?[ ]+r1, (r[0-9]+)')
RE_BR = re.compile(r'b(eq|ne|lt|gt|hi|ls|ge|le)(?:[.]w)?[ ]+#?(0x[0-9a-f]+)')
RE_B = re.compile(r'b(?:[.]w)?[ ]+#?(0x[0-9a-f]+)')
RE_BL = re.compile(r'blx?[ ]+#?(0x[0-9a-f]+)')
RE_MOVW = re.compile(r'movw[ ]+(r[0-9]+), #(0x[0-9a-f]+)')

def texto(va, n):
    return [(i.address, i.mnemonic, i.op_str, i.bytes.hex()) for i in md.disasm(b.read(va, n), va)]

def extent(va):
    nxt = None
    for f in EX:
        if f > va:
            nxt = f
            break
    return (nxt - va) if nxt else 0x200

def nombre_en(va):
    best = None
    for n, v in DYN.items():
        if v <= va < v + 0x400 and (best is None or v > best[1]):
            best = (n, v)
    return best[0] if best else None

def crear_tabla(fn_va, nombre):
    fn_va = fn_va & ~1
    n = extent(fn_va)
    code = texto(fn_va, min(n, 0x1400))
    # registro -> constante movw en orden
    ult = {}
    filas = []
    for k, (a, mn, ops, by) in enumerate(code):
        m = RE_MOVW.match(mn + ' ' + ops)
        if m:
            ult[m.group(1)] = int(m.group(2), 16)
            continue
        # cmp r1, #imm  o  cmp r1, rX (donde rX tiene constante)
        imm = None
        m = RE_CMPI.match(mn + ' ' + ops)
        if m and m.group(1) == 'r1':
            imm = int(m.group(2), 16)
        m = RE_CMPR.match(mn + ' ' + ops)
        if m:
            imm = ult.get(m.group(1))
        if imm is None:
            continue
        # rama siguiente
        dest = None
        for (a2, mn2, ops2, by2) in code[k + 1:k + 4]:
            m2 = RE_BR.match(mn2 + ' ' + ops2)
            if m2:
                cond, t = m2.group(1), int(m2.group(2), 16)
                if cond == 'eq':
                    dest = t
                else:
                    # bne: el bloque es el siguiente `b`
                    for (a3, mn3, ops3, by3) in code[k + 1:k + 8]:
                        m3 = RE_B.match(mn3 + ' ' + ops3)
                        if m3 and not re.match(r'b(eq|ne|lt|gt|hi|ls|ge|le)', mn3):
                            dest = int(m3.group(1), 16)
                            break
                break
            m3 = RE_B.match(mn2 + ' ' + ops2)
            if m3:
                dest = int(m3.group(1), 16)
                break
        if dest is None:
            continue
        # en el bloque: primer blx a un ctor (no operator new) y el tamaño pedido
        ctor = None
        tam = None
        for (a2, mn2, ops2, by2) in texto(dest, 0x30):
            m4 = re.match(r'movs?[ ]+r0, #(0x[0-9a-f]+)', mn2 + ' ' + ops2)
            if m4:
                tam = int(m4.group(1), 16)
            m5 = RE_BL.match(mn2 + ' ' + ops2)
            if m5:
                t = int(m5.group(1), 16)
                nm = M.get(t, (None, None))[1]
                d = dem(nm) or ''
                if 'operator new' in d or 'malloc' in d:
                    continue
                ctor = d or nm or hex(t)
                break
        filas.append({'id': imm, 'bloque': dest, 'tam': tam, 'procesador': ctor})
    # dedup
    vistos, out = set(), []
    for f in filas:
        k = (f['id'], f['procesador'])
        if k in vistos:
            continue
        vistos.add(k)
        out.append(f)
    return out

FABS = [(n, v) for n, v in DYN.items() if re.search(r'Factory[A-Za-z]*15createProcessorEN?15ScalarDaemonMsg10MESSAGE_IDE', n)]
FABS = [(n, v) for n, v in FABS if 'Factory' in n]
res = {}
for n, v in sorted(FABS, key=lambda x: x[1]):
    clase = re.search(r'CommandProcessorFactory([A-Za-z]*)15createProcessor', n)
    filas = crear_tabla(v, n)
    res[clase.group(1) or '?'] = {'va': hex(v), 'filas': filas}
    print('==', clase.group(1), hex(v), len(filas))
    for f in filas:
        print('   %-6s tam=%-4s %s' % (hex(f['id']), f['tam'], f['procesador']))
json.dump(res, open('/tmp/rea-run/fabricas.json', 'w'), indent=1)
