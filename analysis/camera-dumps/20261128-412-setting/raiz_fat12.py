"""Raíz y FAT12 de un volcado de /setting (nflasha2): python3 raiz_fat12.py part00.bin part01.bin"""
import struct
import sys

d = b"".join(open(p, "rb").read() for p in sys.argv[1:])
bps, spc, res, nf, rootent, _, _, fatsz = struct.unpack_from("<HBHBHHBH", d, 11)
cl, fat0 = bps * spc, res * bps
root = fat0 + nf * fatsz * bps
total = (len(d) - root - rootent * 32) // cl


def sig(n):
    v = int.from_bytes(d[fat0 + n * 3 // 2:fat0 + n * 3 // 2 + 2], "little")
    return v >> 4 if n & 1 else v & 0xFFF


def cadena(c):
    r = []
    while 2 <= c < 0xFF8 and len(r) <= total:
        r.append(c)
        c = sig(c)
    return r


usados = sum(1 for n in range(2, total + 2) if sig(n))
print(f"clústeres de {cl} B: {total}, usados {usados}, libres {total - usados}")
for i in range(rootent):
    e = d[root + 32 * i:root + 32 * i + 32]
    if e[0] == 0:
        break
    if e[11] == 0x0F:
        continue
    nombre = e[:8].decode("latin1").strip() + "." + e[8:11].decode("latin1").strip()
    c, tam = struct.unpack_from("<H", e, 26)[0], struct.unpack_from("<I", e, 28)[0]
    marca = "BORRADO " if e[0] == 0xE5 else ""
    print(f"{marca}{nombre:14} attr={e[11]:#04x} clúster={c:4} tamaño={tam:8} clústeres={len(cadena(c)) if not marca else '-'}")
