"""Busca punteros (4 B LE, con y sin bit thumb) a una direccion en un .so. Estatico."""
import sys
from elftools.elf.elffile import ELFFile

ruta, valor = sys.argv[1], int(sys.argv[2], 16)
datos = open(ruta, 'rb').read()
elf = ELFFile(open(ruta, 'rb'))
secs = [(s.name, s['sh_offset'], s['sh_size'], s['sh_addr']) for s in elf.iter_sections()]

def nombre(off):
    for n, o, t, va in secs:
        if o and o <= off < o + t:
            return f'{n}+{off - o:x} (va {va + off - o:x})'
    return f'fichero+{off:x}'

for v in (valor | 1, valor & ~1):
    aguja = v.to_bytes(4, 'little')
    i = datos.find(aguja)
    while i != -1:
        print(f'{v:x} en {nombre(i)}')
        i = datos.find(aguja, i + 1)
