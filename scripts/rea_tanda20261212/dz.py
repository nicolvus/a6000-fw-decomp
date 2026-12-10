# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Utilidades mínimas de bytes para la tanda REA 12-12-2026: ELF + Capstone + búsquedas.

Sin dependencias fuera de capstone/pyelftools. Los .so del invitado vienen de
firmware/extracted/fw321/.../nflasha15_unpacked_unpacked/lib y av-cam.bin de
analysis/rea-independent/input (VA base 0x43541000, mapa plano offset = VA - base).
"""
import os
import struct

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile

# La raíz se deduce del propio fichero (scripts/rea_tanda20261212/dz.py) para poder mover el repo.
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
LIBDIR = ROOT + "/firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib"

def path(n):
    if n.startswith("/"):
        return n
    if n in ("av-cam.bin", "av-cam-a6300.bin", "av-cam-a7s.bin"):
        return ROOT + "/analysis/rea-independent/input/" + n
    if n.startswith(("lib", "view")) or n in ("cmnviewViewModel",):
        return LIBDIR + "/" + n + ".so" if not n.endswith(".so") else LIBDIR + "/" + n
    if n in ("libObj", "libScalarDaemon", "libsdcom", "viewUnified2", "libbackup", "libmprctrl"):
        return LIBDIR + "/" + n + ".so"
    return n

class Bin:
    def __init__(self, name, base=None):
        self.name = name
        self.base = base
        self.p = path(name)
        self.data = open(self.p, "rb").read()
        self.syms = {}          # name -> va (primary)
        self.symlist = []       # (va, size, name)
        self.funcs = {}
        try:
            f = ELFFile(open(self.p, "rb"))
            self.elf = f
            st = f.get_section_by_name(".symtab")
            if st:
                for s in st.iter_symbols():
                    if s["st_value"]:
                        self.symlist.append((s["st_value"], s["st_size"], s.name))
                        if s.name not in self.syms:
                            self.syms[s.name] = s["st_value"]
            self.loads = [(p["p_vaddr"], p["p_offset"], p["p_filesz"]) for p in f.iter_segments() if p["p_type"] == "PT_LOAD"]
            self.maps = []
            for sec in f.iter_sections():
                if sec["sh_flags"] & 0x2 and sec["sh_size"]:
                    self.maps.append((sec["sh_addr"], sec["sh_addr"] + sec["sh_size"], sec.name))
        except Exception:
            self.elf = None
            self.loads = [(base or 0, 0, len(self.data))]
            self.maps = []

    def off(self, va):
        for v, o, sz in self.loads:
            if v <= va < v + sz:
                return o + (va - v)
        return None

    def read(self, va, n):
        o = self.off(va)
        return self.data[o:o + n] if o is not None else None

    def u16(self, va):
        b = self.read(va, 2); return struct.unpack("<H", b)[0] if b else None

    def u32(self, va):
        b = self.read(va, 4); return struct.unpack("<I", b)[0] if b else None

    def sym_at(self, va):
        best = None
        for v, sz, n in self.symlist:
            if v <= va < v + max(sz, 1) and (best is None or v > best[0]):
                best = (v, sz, n)
        return best

    def funcs_in(self, va):
        return [x for x in self.symlist if x[0] == va]

    def dis(self, va, n, thumb=True, stop_ret=True):
        code = self.read(va, n)
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
        md.detail = False
        out = []
        for i in md.disasm(code, va):
            out.append("%08x  %-24s %s %s" % (i.address, i.bytes.hex(), i.mnemonic, i.op_str))
            if stop_ret and i.mnemonic in ("pop", "bx") and ("pc" in i.op_str):
                break
        return "\n".join(out)

    def find(self, pat, start=0, end=None):
        """todos los offsets de fichero donde aparece pat"""
        end = end if end is not None else len(self.data)
        res = []
        i = start
        while True:
            i = self.data.find(pat, i, end)
            if i < 0:
                break
            res.append(i)
            i += 1
        return res

    def va_of_off(self, o):
        for v, off, sz in self.loads:
            if off <= o < off + sz:
                return v + (o - off)
        return None

    def func_of(self, va):
        """símbolo FUNC que contiene va, si hay .symtab"""
        best = None
        for v, sz, n in self.symlist:
            if v <= va < v + max(sz, 1) and (best is None or v > best[0]):
                best = (v, sz, n)
        return best

def thumb_pat_movw(rd, imm16):
    """bytes de `movw rd, #imm16` (ARM Thumb-2, encoding T3: f240..)"""
    imm4 = (imm16 >> 12) & 0xF
    i = (imm16 >> 11) & 1
    imm3 = (imm16 >> 8) & 0x7
    imm8 = imm16 & 0xFF
    hw1 = 0xF240 | (i << 10) | imm4
    hw2 = (imm3 << 12) | (rd << 8) | imm8
    return struct.pack("<HH", hw1, hw2)

def thumb_pat_movt(rd, imm16):
    imm4 = (imm16 >> 12) & 0xF
    i = (imm16 >> 11) & 1
    imm3 = (imm16 >> 8) & 0x7
    imm8 = imm16 & 0xFF
    hw1 = 0xF2C0 | (i << 10) | imm4
    hw2 = (imm3 << 12) | (rd << 8) | imm8
    return struct.pack("<HH", hw1, hw2)

def find_movw(bin_, regs, imm16):
    out = []
    for r in regs:
        out += [bin_.va_of_off(o) for o in bin_.find(thumb_pat_movw(r, imm16))]
    return [x for x in out if x]

def find_any_movw(bin_, imm16):
    """cualquier registro"""
    return find_movw(bin_, list(range(13)), imm16)

def find_movt(bin_, regs, imm16):
    out = []
    for r in regs:
        out += [bin_.va_of_off(o) for o in bin_.find(thumb_pat_movt(r, imm16))]
    return [x for x in out if x]

def lit32(b):
    return struct.unpack("<I", b)[0]

# ---- tabla de funciones desde .ARM.exidx (sin .symtab) ----
def prel31(word, place):
    # EHABI prel31 con place < 2^31: suma módulo 2^31 (los VA de estos .so son < 0x80000000)
    return ((word & 0x7fffffff) + place) & 0x7fffffff

def exidx_funcs(b):
    if b.elf is None:
        return []
    sec = b.elf.get_section_by_name(".ARM.exidx")
    if sec is None:
        return []
    addr, size = sec["sh_addr"], sec["sh_size"]
    data = sec.data()
    out = []
    for i in range(0, size - 7, 8):
        w1 = struct.unpack("<I", data[i:i + 4])[0]
        out.append(prel31(w1, addr + i))
    out = sorted({x for x in out if 0 < x < 0x2000000})
    return out

def func_containing(b, va, funcs=None):
    funcs = funcs if funcs is not None else exidx_funcs(b)
    lo = None
    for f in funcs:
        if f <= va:
            lo = f
        else:
            break
    nxt = None
    for f in funcs:
        if f > lo:
            nxt = f
            break
    return lo, nxt

def dynsyms(b):
    if b.elf is None:
        return {}
    sec = b.elf.get_section_by_name(".dynsym")
    if sec is None:
        return {}
    d = {}
    for s in sec.iter_symbols():
        if s["st_value"]:
            d.setdefault(s.name, s["st_value"])
    return d
