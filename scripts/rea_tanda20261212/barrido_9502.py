"""Barrido del /usr del invitado + av-cam: quién usa las constantes 0x9502 y 0xf000."""
import os, sys, struct, json
sys.path.insert(0, "/tmp/rea-run")
import dz

D = dz.ROOT + "/firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
DIRS = ["lib", "bin", "sbin", "local"]
AVCAM = dz.ROOT + "/analysis/rea-independent/input/av-cam.bin"
AVCAM_BASE = 0x43541000

def elf_named_func(b, va):
    lo, nxt = dz.func_containing(b, va)
    d = dz.dynsyms(b)
    # nombre dinámico cuyo valor esté dentro de [lo,nxt)
    best = None
    for nm, v in d.items():
        if lo is not None and lo <= v < (nxt or lo + 1):
            best = (nm, v)
    return lo, nxt, best

def scan_candidates():
    hits = []
    files = []
    for d in DIRS:
        p = os.path.join(D, d)
        if not os.path.isdir(p):
            continue
        for f in sorted(os.listdir(p)):
            fp = os.path.join(p, f)
            if os.path.isfile(fp) and not os.path.islink(fp):
                files.append(fp)
    files.append(AVCAM)
    for fp in files:
        try:
            raw = open(fp, "rb").read()
        except Exception:
            continue
        if not raw:
            continue
        # ¿ELF ARM?
        is_elf = raw[:4] == b"\x7fELF"
        base = pow2 = None
        if is_elf:
            try:
                b = dz.Bin(fp)
                base = 0
            except Exception:
                continue
        else:
            b = None
            base = AVCAM_BASE
        c = {"file": os.path.relpath(fp, dz.ROOT), "size": len(raw), "movw_9502": [], "movw_f000": [], "par_9502_f000": []}
        # movw #0x9502 / #0xf000 en Thumb (cualquier registro)
        for imm, key in ((0x9502, "movw_9502"), (0xf000, "movw_f000")):
            for r in range(13):
                pat = dz.thumb_pat_movw(r, imm)
                i = 0
                while True:
                    i = raw.find(pat, i)
                    if i < 0:
                        break
                    va = (b.va_of_off(i) if b is not None else (AVCAM_BASE + i))
                    c[key].append({"va": hex(va) if va else None, "off": hex(i), "reg": r})
                    i += 1
        # pares {0x9502,0xf000} contiguos (u16/u16 o u16/u32) en cualquier parte
        pats = [("<H", struct.pack("<H", 0x9502) + struct.pack("<H", 0xf000)),
                (None, struct.pack("<HH", 0x9502, 0xf000))]
        i = 0
        while True:
            i = raw.find(struct.pack("<HH", 0x9502, 0xf000), i)
            if i < 0:
                break
            va = (b.va_of_off(i) if b is not None else (AVCAM_BASE + i))
            c["par_9502_f000"].append({"va": hex(va) if va else None, "off": hex(i), "bytes": raw[i:i + 8].hex()})
            i += 2
        if c["movw_9502"] or c["movw_f000"] or c["par_9502_f000"]:
            hits.append(c)
    return hits

if __name__ == "__main__":
    hits = scan_candidates()
    print(json.dumps(hits, indent=1))
