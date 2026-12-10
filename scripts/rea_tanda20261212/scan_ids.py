# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
import json
import os
import sys

sys.path.insert(0, '/tmp/rea-run')
import dz

D = dz.ROOT + "/firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
OBJETIVOS = [0x750a, 0x7620, 0x9502, 0x9836, 0xf000]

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

res = {hex(o): [] for o in OBJETIVOS}
ficheros = []
for root, dirs, files in os.walk(D):
    for f in files:
        p = os.path.join(root, f)
        if os.path.isfile(p) and not os.path.islink(p):
            ficheros.append(p)
for p in sorted(ficheros):
    try:
        cab = open(p, 'rb').read(4)
    except Exception:
        continue
    if cab != b"\x7fELF":
        continue
    try:
        b = dz.Bin(p)
    except Exception:
        continue
    if not b.data:
        continue
    sc = secs(b)
    for o in OBJETIVOS:
        for r in range(13):
            for pat, tipo in ((dz.thumb_pat_movw(r, o), 'movw'), (dz.thumb_pat_movt(r, o), 'movt')):
                i = 0
                while True:
                    i = b.data.find(pat, i)
                    if i < 0:
                        break
                    va = b.va_of_off(i)
                    if va is not None:
                        s, ex = en_sec(sc, va)
                        if ex:
                            res[hex(o)].append({"file": os.path.basename(p), "va": hex(va), "insn": tipo, "reg": r})
                    i += 1
for k, v in res.items():
    print(k, len(v), [(x['file'], x['va'], x['insn'], 'r%d' % x['reg']) for x in v][:20])
json.dump(res, open('/tmp/rea-run/ids-scan.json', 'w'), indent=1)
