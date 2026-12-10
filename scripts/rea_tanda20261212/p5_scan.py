# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Busca ids de 16 y 32 bits (movw y dword) en todos los ELF del /usr del invitado."""
import json
import os
import struct
import sys

sys.path.insert(0, '/tmp/rea-run')
import dz

D = dz.ROOT + "/firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
IDS16 = [0x9201, 0x0063, 0x0913, 0x0713]     # movw de 16 bits (0x920168 y 0x92015a comparten 0x9201)
IDS32 = [0x000920168 & 0xFFFFFFFF, 0x92015a, 0x920020, 0x0713, 0x0913, 0x00280005, 0x00280000, 0x280005]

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

ficheros = []
for root, dirs, files in os.walk(D):
    for f in files:
        p = os.path.join(root, f)
        if os.path.isfile(p) and not os.path.islink(p):
            ficheros.append(p)

res = {"movw_9201": [], "dword": []}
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
    for r in range(13):
        pat = dz.thumb_pat_movw(r, 0x9201)
        i = 0
        while True:
            i = b.data.find(pat, i)
            if i < 0:
                break
            va = b.va_of_off(i)
            if va:
                s, ex = en_sec(sc, va)
                if ex:
                    res["movw_9201"].append({"file": os.path.basename(p), "va": hex(va), "reg": r})
            i += 1
    for val in (0x920168, 0x92015a, 0x920020, 0x00090713, 0x00090913, 0x00280005, 0x00280000):
        pat = struct.pack("<I", val)
        i = 0
        while True:
            i = b.data.find(pat, i)
            if i < 0:
                break
            va = b.va_of_off(i)
            if va:
                s, ex = en_sec(sc, va)
                res["dword"].append({"file": os.path.basename(p), "va": hex(va), "val": hex(val), "sec": s, "exec": ex})
            i += 1
json.dump(res, open('/tmp/rea-run/p5-scan.json', 'w'), indent=1)
print('movw #0x9201 (código):', len(res['movw_9201']))
for x in res['movw_9201'][:20]:
    print('  ', x)
print('dwords:', len(res['dword']))
for x in res['dword'][:40]:
    print('  ', x)
