#!/usr/bin/env python3
"""Utilidades de bytes compartidas: mapa VA↔fichero, cadenas, literales y xrefs (Capstone)."""
from __future__ import annotations

import struct
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, Cs
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG
from elftools.elf.elffile import ELFFile

RAIZ = Path(__file__).resolve().parents[2]
LIBOBJ = RAIZ / "build/cfw435/stage/files/lib/libObj.so"


class Bin:
    def __init__(self, path=LIBOBJ):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        self.elf = ELFFile(open(self.path, "rb"))
        self.segs = [(s.header.p_offset, s.header.p_vaddr, s.header.p_filesz)
                     for s in self.elf.iter_segments() if s.header.p_type == "PT_LOAD"]
        self.secs = {s.name: (s.header.sh_addr, s.header.sh_offset, s.header.sh_size)
                     for s in self.elf.iter_sections()}
        ex = self.elf.get_section_by_name(".ARM.exidx")
        self.exidx = (ex.header.sh_addr, ex.data()) if ex is not None else None
        self.md_t = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        self.md_t.detail = True
        self.md_a = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        self.md_a.detail = True

    # ---- mapa ----
    def off(self, va: int) -> int:
        for off, vaddr, sz in self.segs:
            if vaddr <= va < vaddr + sz:
                return off + (va - vaddr)
        raise ValueError(f"VA {va:#x} fuera de los PT_LOAD")

    def rd(self, va: int, n: int) -> bytes:
        return self.data[self.off(va):self.off(va) + n]

    def u32(self, va: int) -> int:
        return struct.unpack("<I", self.rd(va, 4))[0]

    def u16(self, va: int) -> int:
        return struct.unpack("<H", self.rd(va, 2))[0]

    def zstr(self, va: int, maxlen=256) -> str:
        o = self.off(va)
        z = self.data.find(b"\0", o, o + maxlen)
        return self.data[o:z].decode("latin1", "replace")

    # ---- secciones ----
    def en_seccion(self, va: int, nombre: str) -> bool:
        a, _o, s = self.secs[nombre]
        return a <= va < a + s

    # ---- funciones (.ARM.exidx) ----
    def funciones(self):
        """[(inicio, fin)] aplicando los PREL31 del .ARM.exidx, ordenados."""
        base, raw = self.exidx
        marcas = []
        for i in range(len(raw) // 8):
            w = struct.unpack_from("<I", raw, i * 8)[0]
            prel = w & 0x7FFFFFFF
            if prel & 0x40000000:
                prel -= 0x80000000
            marcas.append((base + i * 8) + prel)
        marcas = sorted(set(marcas))
        return list(zip(marcas, marcas[1:] + [self.secs[".ARM.exidx"][0]]))

    def fin_de(self, va: int) -> int:
        for a, b in self.funciones():
            if a <= va < b:
                return b
        raise ValueError(f"{va:#x} no cae en ninguna función del exidx")

    def ini_de(self, va: int) -> int:
        for a, b in self.funciones():
            if a <= va < b:
                return a
        raise ValueError(f"{va:#x} no cae en ninguna función del exidx")

    # ---- desensamblado ----
    def thumb(self, va: int, n: int):
        return list(self.md_t.disasm(self.data[self.off(va):self.off(va) + n], va))

    def funcion(self, va: int):
        ini = self.ini_de(va)
        return self.thumb(ini, self.fin_de(ini) - ini)

    def literal(self, i) -> int | None:
        """Valor del pool para `ldr rX,[pc,#imm]` (PC alineado a 4)."""
        for op in i.operands:
            if op.type == ARM_OP_MEM and op.mem.base != 0 and i.reg_name(op.mem.base) == "pc":
                tgt = ((i.address + 4) & ~3) + op.mem.disp
                return tgt
        return None

    def str_pc(self, i, ventana: int = 6) -> str | None:
        """Texto del patrón PIC `ldr rX,[pc,#imm]` … `add rX, pc`.

        El `add` no está necesariamente en la instrucción siguiente (hay `movs`/`add`
        intercalados), y su PC es la dirección del `add` + 4 con los dos bits bajos a 0:
        usar la del `ldr` desplaza la cadena y se leen fragmentos («imerC» por
        «…SelfTimerC…»).
        """
        t = self.literal(i)
        if t is None:
            return None
        reg = None
        for op in i.operands:
            if op.type == ARM_OP_REG and op.access and (op.access & 2):  # escrito
                reg = i.reg_name(op.reg)
                break
        if reg is None:
            return None
        v = self.u32(t)
        for k in range(1, ventana + 1):
            sig = i.address + sum(x.size for x in self.thumb(i.address, 0)) if False else None
            nxt = self.thumb(i.address, 4 * (k + 1))
            if len(nxt) <= k:
                break
            j = nxt[k]
            if j.mnemonic == "add" and reg in j.op_str and "pc" in j.op_str:
                d = ((j.address + 4) & ~3) + v
                if self.en_seccion(d, ".rodata"):
                    return self.zstr(d)
                return None
        return None


def xrefs_bl(b: Bin, destino: int):
    """Sitios `bl`/`b`/`blx` (Thumb y ARM) cuya inmediato cae en `destino`."""
    sitios = []
    d = b.data
    # Thumb BL/BLX: 32 bits; B.W 30 bits. Barrido de 32 bits con máscara.
    for va in range(0, b.secs[".text"][0], 2):
        w = struct.unpack_from("<H", d, va)[0] if va + 2 <= len(d) else None
        if w is None:
            continue
        if (w & 0xF800) in (0xF000, 0xF800):  # prefijo BL/BLX/B.W
            w2 = struct.unpack_from("<H", d, va + 2)[0]
            s = (w >> 10) & 1
            j1 = (w2 >> 13) & 1
            j2 = (w2 >> 11) & 1
            i1 = (~(j1 ^ s)) & 1
            i2 = (~(j2 ^ s)) & 1
            imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((w & 0x3FF) << 12) | ((w2 & 0x7FF) << 1)
            if s:
                imm -= 1 << 25
            tgt = va + 4 + imm
            if tgt == destino:
                sitios.append(va)
    return sitios


def punteros(b: Bin, valor: int):
    """Dónde aparece `valor` como palabra (tablas/vtables/pools), por sección."""
    pat = struct.pack("<I", valor)
    out = []
    pos = 0
    d = b.data
    while True:
        i = d.find(pat, pos)
        if i < 0:
            break
        # VA de ese fichero
        va = None
        for off, vaddr, sz in b.segs:
            if off <= i < off + sz:
                va = vaddr + (i - off)
                break
        if va is not None:
            out.append(va)
        pos = i + 2
    return out
