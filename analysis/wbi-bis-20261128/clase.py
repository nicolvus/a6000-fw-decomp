"""Instancias de una clase C++ de libObj en el im.elf de una WBI, por su vptr (RTTI), y volcado de campos.
Uso: clase.py WBI LIBOBJ NOMBRE_MANGLED [BYTES]"""
import re
import struct
import sys
from pathlib import Path

sys.path[:0] = ['scripts/wbi', 'scripts']
from audita_wbi import F_DENTRY, MM_PGD, V_END, V_FILE, V_FLAGS, V_NEXT, V_PGOFF, V_START, tablas  # noqa: E402
from elftools.elf.elffile import ELFFile  # noqa: E402
from montajes import dpath  # noqa: E402
from snapram import Missing, Ram  # noqa: E402

r = Ram(Path(sys.argv[1]))
L = Path(sys.argv[2]).read_bytes()
nombre = sys.argv[3].encode()
n = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x100
e = ELFFile(open(sys.argv[2], 'rb'))
seg = [(s['p_vaddr'], s['p_offset'], s['p_filesz']) for s in e.iter_segments() if s['p_type'] == 'PT_LOAD']


def fo2va(o):
    return next(v + o - po for v, po, sz in seg if po <= o < po + sz)


t, mm = next(r.tasks(b'im.elf'))
pgd = r.u(mm + MM_PGD)
vm = []
v = r.u(mm)
while v:
    fp = r.u(v + V_FILE)
    vm.append((r.u(v + V_START), r.u(v + V_END), r.u(v + V_FLAGS), r.u(v + V_PGOFF),
               dpath(r, r.u(fp + F_DENTRY)) if fp else None))
    v = r.u(v + V_NEXT)
bias = min(s - po * 4096 for s, e_, f, po, ru in vm if ru and ru.endswith('libObj.so') and po == 0)


def u(va):
    a = tablas(r, pgd, va & ~4095)
    if a is None:
        return None
    try:
        return r.u(a + (va & 4095))
    except Missing:
        return None


# typeinfo name -> typeinfo (dirección que contiene el puntero al nombre, en .data.rel.ro) -> vtable
o = L.find(b'\0' + nombre + b'\0') + 1
assert o > 0, 'nombre no encontrado'
nm_va = fo2va(o)
# la RAM contiene los punteros reubicados: buscar en el propio im.elf
cands = []
for s, e_, f, po, ru in vm:
    if not (ru and ru.endswith('libObj.so')):
        continue
    for va in range(s, e_, 4096):
        a = tablas(r, pgd, va)
        if a is None:
            continue
        try:
            b = r.read(a, 4096)
        except Missing:
            continue
        for m in re.finditer(re.escape(struct.pack('<I', nm_va + bias)), b):
            if m.start() % 4 == 0:
                cands.append(va + m.start() - 4)  # typeinfo = [vtable_ti, name]
print(f'bias {bias:#x}; nombre {nm_va:#x}; typeinfo {[hex(c) for c in cands]}')
vptrs = []
for s, e_, f, po, ru in vm:
    if not (ru and ru.endswith('libObj.so')):
        continue
    for va in range(s, e_, 4096):
        a = tablas(r, pgd, va)
        if a is None:
            continue
        try:
            b = r.read(a, 4096)
        except Missing:
            continue
        for ti in cands:
            for m in re.finditer(re.escape(struct.pack('<I', ti)), b):
                if m.start() % 4 == 0 and va + m.start() != ti:
                    vptrs.append(va + m.start() + 4)
print('vptr candidatos', [hex(x) for x in vptrs], [hex(x - bias) for x in vptrs])
for s, e_, f, po, ru in vm:
    if not f & 2:
        continue
    for va in range(s, e_, 4096):
        a = tablas(r, pgd, va)
        if a is None:
            continue
        try:
            b = r.read(a, 4096)
        except Missing:
            continue
        for vp in vptrs:
            for m in re.finditer(re.escape(struct.pack('<I', vp)), b):
                if m.start() % 4:
                    continue
                inst = va + m.start()
                print(f'instancia {inst:#x} vptr {vp - bias:#x} ({ru or "anon"})')
                for k in range(0, n, 16):
                    print(f'  +{k:03x}', ' '.join(f'{u(inst + k + j) or 0:08x}' for j in range(0, 16, 4)))
