"""Quien llama (bl) a ACT_IconBattery en viewUnified2.so. Estatico, sin QEMU.

Uso: xref_iconbateria.py [so] [inicio-fin]...
Desensambla .text en secuencia (thumb-2 con saltos de datos) y lista los bl cuyo destino cae en las ventanas.
"""
import sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

RUTA = sys.argv[1] if len(sys.argv) > 1 else '/tmp/est2/viewUnified2.so'
VENTANAS = [(0x275500, 0x2758c0), (0x2c90c0, 0x2c9200)] if len(sys.argv) <= 2 else \
           [tuple(int(x, 16) for x in a.split('-')) for a in sys.argv[2:]]

datos = open(RUTA, 'rb').read()
sec = next(s for s in ELFFile(open(RUTA, 'rb')).iter_sections() if s.name == '.text')
base, tam = sec['sh_offset'], sec['sh_size']
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
md.detail = True
md.skipdata = True

def dentro(t):
    return any(a <= t < b for a, b in VENTANAS)

hits = []
for i in md.disasm(datos[base:base + tam], sec['sh_addr']):
    if i.mnemonic in ('bl', 'blx') and i.operands and i.operands[0].type == 2:  # IMM
        t = i.operands[0].imm
        if dentro(t):
            hits.append((i.address, t))
print(f'{len(hits)} llamadas:')
for a, t in hits:
    print(f'  bl {a:x} -> {t:x}')
