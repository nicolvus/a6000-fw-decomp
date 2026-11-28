"""Llamadas Thumb-2 BL/BLX directas a una dirección (decodificación manual, sin capstone). Uso: bl.py ELF VA..."""
import sys

from elftools.elf.elffile import ELFFile

p = sys.argv[1]
d = open(p, 'rb').read()
tx = ELFFile(open(p, 'rb')).get_section_by_name('.text')
a0, o0, sz = tx['sh_addr'], tx['sh_offset'], tx['sh_size']
objs = {int(x, 16) & ~1 for x in sys.argv[2:]}
for i in range(0, sz - 4, 2):
    h1 = d[o0 + i] | d[o0 + i + 1] << 8
    h2 = d[o0 + i + 2] | d[o0 + i + 3] << 8
    if h1 >> 11 != 0b11110 or (h2 >> 14) != 0b11 or not (h2 >> 12) & 1 and (h2 >> 12) & 5 != 4:
        continue
    s = (h1 >> 10) & 1
    j1, j2 = (h2 >> 13) & 1, (h2 >> 11) & 1
    i1, i2 = 1 - (j1 ^ s), 1 - (j2 ^ s)
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
    if s:
        imm -= 1 << 25
    pc = a0 + i + 4
    blx = not (h2 >> 12) & 1
    dst = ((pc & ~3) + imm) if blx else pc + imm
    if dst in objs:
        print(f'{"blx" if blx else "bl"} {a0 + i:#x} -> {dst:#x}')
