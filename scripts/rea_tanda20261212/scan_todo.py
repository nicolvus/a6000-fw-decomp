# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Barrido exhaustivo del /usr del invitado (nflasha15) por constantes 0xF000 y 0x9502.

Para cada fichero ELF ARM: movw/movt #0xf000 (cualquier registro) y movw #0x9502.
Comprueba además si la dirección cae dentro de una sección ejecutable (.text) o de datos.
"""
import json
import os
import sys

sys.path.insert(0, '/tmp/rea-run')
import dz

D = dz.ROOT + "/firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"

def secciones(b):
    out = []
    if b.elf is None:
        return out
    for s in b.elf.iter_sections():
        if s["sh_size"] and s["sh_addr"]:
            execu = bool(s["sh_flags"] & 0x4)
            out.append((s["sh_addr"], s["sh_addr"] + s["sh_size"], s.name, execu))
    return out

def sec_de(secs, va):
    for a, z, n, e in secs:
        if a <= va < z:
            return n, e
    return None, None

def main():
    filas = []
    ficheros = []
    for root, dirs, files in os.walk(D):
        for f in files:
            p = os.path.join(root, f)
            if os.path.isfile(p) and not os.path.islink(p):
                ficheros.append(p)
    for p in sorted(ficheros):
        try:
            with open(p, "rb") as fh:
                cab = fh.read(4)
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
        secs = secciones(b)
        for imm, clave in ((0xf000, "movw_f000"), (0x9502, "movw_9502")):
            for r in range(13):
                for pat, tipo in ((dz.thumb_pat_movw(r, imm), "movw"), (dz.thumb_pat_movt(r, imm), "movt")):
                    i = 0
                    while True:
                        i = b.data.find(pat, i)
                        if i < 0:
                            break
                        va = b.va_of_off(i)
                        if va is not None:
                            sec, ex = sec_de(secs, va)
                            if ex:
                                filas.append({"file": os.path.relpath(p, dz.ROOT), "va": hex(va), "off": hex(i),
                                              "const": hex(imm), "insn": tipo, "reg": r, "seccion": sec})
                        i += 1
    json.dump(filas, open("/tmp/rea-run/const-scan.json", "w"), indent=1)
    print(json.dumps(filas, indent=1))

main()
