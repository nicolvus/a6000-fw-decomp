# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""0xF000 como inmediato modificado Thumb-2 (and/orr/add/cmp...) y como dato en .rodata/.data."""
import json
import os
import struct
import sys

sys.path.insert(0, '/tmp/rea-run')
import dz

D = dz.ROOT + "/firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
OP = {0: 'and', 1: 'bic', 2: 'orr', 3: 'orn', 4: 'eor', 8: 'add', 10: 'adc', 11: 'sbc', 13: 'sub', 14: 'rsb'}

def secs(b):
    out = []
    if b.elf is None:
        return out
    for s in b.elf.iter_sections():
        if s["sh_size"] and s["sh_addr"]:
            out.append((s["sh_addr"], s["sh_addr"] + s["sh_size"], s.name, bool(s["sh_flags"] & 0x4)))
    return out

def en_sec(sc, va):
    for a, z, n, e in sc:
        if a <= va < z:
            return n, e
    return None, None

def main():
    ficheros = []
    for root, dirs, files in os.walk(D):
        for f in files:
            p = os.path.join(root, f)
            if os.path.isfile(p) and not os.path.islink(p):
                ficheros.append(p)
    inm, datos = [], []
    hw2pats = [(rd, struct.pack('<H', 0x4000 | (rd << 8) | 0x70)) for rd in range(16)]
    for p in sorted(ficheros):
        try:
            if open(p, 'rb').read(4) != b"\x7fELF":
                continue
            b = dz.Bin(p)
        except Exception:
            continue
        if not b.data:
            continue
        sc = secs(b)
        # (a) inmediato modificado 0xf000 en código
        for rd, pat in hw2pats:
            i = 0
            while True:
                i = b.data.find(pat, i)
                if i < 0:
                    break
                if i >= 2:
                    hw1 = struct.unpack('<H', b.data[i - 2:i])[0]
                    if (hw1 >> 11) == 0x1E and (hw1 & 0x400) and not (hw1 & 0x200):
                        op = (hw1 >> 5) & 0xF
                        S = (hw1 >> 4) & 1
                        rn = hw1 & 0xF
                        va = b.va_of_off(i - 2)
                        if va is not None and en_sec(sc, va)[1]:
                            inm.append({"file": os.path.basename(p), "va": hex(va), "op": OP.get(op, hex(op)),
                                        "s": S, "rn": rn, "rd": rd, "bytes": b.data[i - 2:i + 2].hex()})
                i += 1
        # (b) 0xf000 como dato u16/u32 alineado en secciones no ejecutables
        for s in sc:
            a, z, n, e = s
            if e or (a == 0):
                continue
            o0, o1 = b.off(a), b.off(z)
            if o0 is None or o1 is None:
                continue
            trozo = b.data[o0:o1]
            for j in range(0, len(trozo) - 3, 2):
                v = struct.unpack('<H', trozo[j:j + 2])[0]
                if v == 0xF000:
                    ctx = trozo[max(0, j - 8):j + 10].hex()
                    datos.append({"file": os.path.basename(p), "va": hex(a + j), "sec": n, "ctx": ctx})
    print("== inmediato modificado 0xf000 en código:", len(inm))
    for x in inm:
        print('  ', x)
    print("== u16 0xf000 en datos no ejecutables:", len(datos))
    for x in datos[:60]:
        print('  ', x)
    json.dump({'inm': inm, 'datos': datos}, open('/tmp/rea-run/f000-otras.json', 'w'), indent=1)

main()
