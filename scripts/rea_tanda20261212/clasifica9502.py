# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
import collections
import json
import re
import sys

sys.path.insert(0, '/tmp/rea-run')
import dz
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

b = dz.Bin('libObj')
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
filas = json.load(open('/tmp/rea-run/const-scan.json'))
sitios = [x for x in filas if x['const'] == '0x9502' and x['file'].endswith('libObj.so')]
print('sitios 0x9502 en libObj:', len(sitios))

RE_BL = re.compile(r'blx?[ ]+#?(0x[0-9a-f]+)')
RE_STR = re.compile(r'str[ ]+r[0-9]+, \[r0\]')
grupos = collections.Counter()
detalle = []
for s in sitios:
    va = int(s['va'], 16)
    ins = list(md.disasm(b.read(va, 0x18), va))
    llamada = None
    for i in ins:
        m = RE_BL.match(i.mnemonic + ' ' + i.op_str)
        if m:
            llamada = int(m.group(1), 16)
            break
    grupos[llamada] += 1
    detalle.append({'va': s['va'], 'reg': s['reg'], 'accesor': hex(llamada) if llamada else None})

print()
print('accesor (destino del primer bl tras el movw) -> nº de sitios')
for k, v in grupos.most_common():
    print('  %-10s %4d' % (hex(k) if k else 'ninguno', v))
json.dump(detalle, open('/tmp/rea-run/9502-sitios.json', 'w'), indent=1)
