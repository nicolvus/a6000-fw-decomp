"""ELF de usuario para la auditoría de la WBI: segmentos, reubicaciones dinámicas, símbolos y desenrollado EHABI.

Todo sale de los bytes del fichero del paquete (pyelftools); el desenrollado interpreta el bytecode de
.ARM.exidx según el ARM EHABI (IHI 0038, §9.3).
"""
from __future__ import annotations

import bisect
import io
import struct

from elftools.elf.elffile import ELFFile

R_ARM_ABS32, R_ARM_GLOB_DAT, R_ARM_JUMP_SLOT, R_ARM_RELATIVE = 2, 21, 22, 23


class Elf:
    def __init__(self, datos: bytes):
        e = ELFFile(io.BytesIO(datos))
        self.dinamico = e["e_type"] == "ET_DYN"
        self.loads = [(p["p_vaddr"], p["p_offset"], p["p_filesz"], p["p_memsz"]) for p in e.iter_segments()
                      if p["p_type"] == "PT_LOAD"]
        # PT_GNU_RELRO: el enlazador lo escribe (reubicaciones, .dynamic ajustado, estado de ld.so) y luego lo
        # protege; sus páginas se comparan aparte porque guardan estado de arranque.
        self.relro = [(p["p_vaddr"], p["p_vaddr"] + p["p_memsz"]) for p in e.iter_segments()
                      if p["p_type"] == "PT_GNU_RELRO"]
        self.undef_weak: set[str] = set()
        self.plt_canon: dict[str, int] = {}
        self.relocs: dict[int, tuple[int, str]] = {}
        self.defs: dict[str, int] = {}
        funcs: dict[int, str] = {}
        for s in e.iter_sections():
            if s["sh_type"] == "SHT_REL" and s["sh_flags"] & 2:  # SHF_ALLOC: reubicaciones dinámicas
                symtab = e.get_section(s["sh_link"])
                for rel in s.iter_relocations():
                    sym = symtab.get_symbol(rel["r_info_sym"]).name if rel["r_info_sym"] else ""
                    self.relocs[rel["r_offset"]] = (rel["r_info_type"], sym)
            elif s["sh_type"] in ("SHT_DYNSYM", "SHT_SYMTAB"):
                for sym in s.iter_symbols():
                    if sym["st_shndx"] == "SHN_UNDEF" and sym["st_info"]["bind"] == "STB_WEAK":
                        self.undef_weak.add(sym.name)
                    if s["sh_type"] == "SHT_DYNSYM" and sym["st_shndx"] == "SHN_UNDEF" and sym["st_value"]:
                        self.plt_canon[sym.name] = sym["st_value"]  # dirección canónica: entrada PLT del ejecutable
                    if sym["st_shndx"] == "SHN_UNDEF" or not sym.name:
                        continue
                    if s["sh_type"] == "SHT_DYNSYM":
                        self.defs.setdefault(sym.name, sym["st_value"])
                    if sym["st_info"]["type"] == "STT_FUNC" and sym["st_value"]:
                        funcs.setdefault(sym["st_value"] & ~1, sym.name)
        self.func_addr = sorted(funcs)
        self.func_name = [funcs[a] for a in self.func_addr]
        self.exidx: list[tuple[int, object]] = []
        info = e.get_ehabi_infos()
        for i in info or []:
            for k in range(i.num_entry()):
                en = i.get_entry(k)
                if en.function_offset is not None:
                    self.exidx.append((en.function_offset, en))
        self.exidx.sort(key=lambda x: x[0])
        self.exidx_addr = [a for a, _ in self.exidx]

    def delta(self, off: int) -> int | None:
        """p_vaddr - p_offset del segmento que contiene el offset de fichero (alineado a página)."""
        for va, fo, fs, _ in self.loads:
            if (fo & ~4095) <= off < fo + fs:
                return va - fo
        return None

    def en_relro(self, vaddr: int) -> bool:
        return any(a & ~4095 <= vaddr < b for a, b in self.relro)

    def simbolo(self, vaddr: int) -> str:
        i = bisect.bisect_right(self.func_addr, vaddr & ~1) - 1
        return f"{self.func_name[i]}+{(vaddr & ~1) - self.func_addr[i]:#x}" if i >= 0 else f"{vaddr:#x}"

    def entrada(self, vaddr: int):
        i = bisect.bisect_right(self.exidx_addr, vaddr & ~1) - 1
        return self.exidx[i][1] if i >= 0 else None


def esperado(elf: Elf, pagina: bytes, vaddr: int, bias: int, simbolos) -> tuple[bytes, dict]:
    """Aplica a la página del fichero las reubicaciones dinámicas que caen en ella.

    simbolos(nombre) -> conjunto de direcciones posibles (bias + st_value de cada objeto que lo define).
    Devuelve la página esperada y el recuento por tipo; las palabras de símbolo se aceptan si el valor real
    es una de las direcciones posibles (se marcan con None para que el comparador las verifique).
    """
    out = bytearray(pagina)
    cuenta = {"relativas": 0, "simbolo": 0, "otras": 0}
    pendientes = {}
    for o in range(0, 4096, 4):
        r = elf.relocs.get(vaddr + o)
        if r is None:
            continue
        tipo, sym = r
        orig = struct.unpack_from("<I", out, o)[0]
        if tipo == R_ARM_RELATIVE:
            struct.pack_into("<I", out, o, (orig + bias) & 0xFFFFFFFF)
            cuenta["relativas"] += 1
        elif tipo in (R_ARM_GLOB_DAT, R_ARM_JUMP_SLOT, R_ARM_ABS32):
            cands = {(a + (orig if tipo == R_ARM_ABS32 else 0)) & 0xFFFFFFFF for a in simbolos(sym)}
            if sym in elf.undef_weak:
                cands.add(0)  # débil no definido: el enlazador escribe 0
            if tipo == R_ARM_JUMP_SLOT:
                cands.add((orig + bias) & 0xFFFFFFFF)  # ranura perezosa aún sin resolver: apunta a la PLT
            pendientes[o] = (sym, cands)
            cuenta["simbolo"] += 1
        else:
            pendientes[o] = (f"tipo {tipo}", None)
            cuenta["otras"] += 1
    return bytes(out), {"cuenta": cuenta, "pendientes": pendientes}


def desenrolla(elf: Elf, pc_vaddr: int, regs: dict[int, int], lee) -> tuple[int, dict[int, int]] | None:
    """Un paso de desenrollado EHABI. regs: {13: sp, 14: lr, ...}. lee(va) -> palabra o None.

    Devuelve (pc_llamador, registros_llamador) o None si la entrada no permite desenrollar.
    """
    en = elf.entrada(pc_vaddr)
    if en is None or not en.unwindable or en.bytecode_array is None:
        return None
    bc, i, vsp = en.bytecode_array, 0, regs[13]
    r = {k: v for k, v in regs.items() if k != 15}

    def pop(mask: int, base: int = 0) -> bool:
        nonlocal vsp
        for b in range(16):
            if mask >> b & 1:
                v = lee(vsp)
                if v is None:
                    return False
                r[base + b] = v
                vsp += 4
        return True
    while i < len(bc):
        op = bc[i]
        i += 1
        if op & 0xC0 == 0x00:
            vsp += ((op & 0x3F) << 2) + 4
        elif op & 0xC0 == 0x40:
            vsp -= ((op & 0x3F) << 2) + 4
        elif op & 0xF0 == 0x80:
            mask = ((op & 0x0F) << 8) | bc[i]
            i += 1
            if mask == 0 or not pop(mask << 4):
                return None
            if mask & (1 << 9):  # r13 restaurado
                vsp = r[13]
        elif op & 0xF0 == 0x90:
            vsp = r.get(op & 0x0F, vsp)
        elif op & 0xF8 == 0xA0:
            if not pop(((1 << ((op & 7) + 1)) - 1) << 4):
                return None
        elif op & 0xF8 == 0xA8:
            if not pop((((1 << ((op & 7) + 1)) - 1) << 4) | (1 << 14)):
                return None
        elif op == 0xB0:
            break
        elif op == 0xB1:
            if not pop(bc[i] & 0x0F):
                return None
            i += 1
        elif op == 0xB2:
            v, s = 0, 0
            while True:
                b = bc[i]
                i += 1
                v |= (b & 0x7F) << s
                s += 7
                if not b & 0x80:
                    break
            vsp += 0x204 + (v << 2)
        elif op in (0xB3, 0xC8, 0xC9):
            vsp += ((bc[i] & 0x0F) + 1) * 8 + (4 if op == 0xB3 else 0)
            i += 1
        elif op & 0xF8 == 0xB8:
            vsp += ((op & 7) + 1) * 8 + 4
        elif op & 0xF8 == 0xD0:
            vsp += ((op & 7) + 1) * 8
        else:
            return None  # iWMMX o reservado
    pc = r.pop(15, r.get(14))
    r[13] = vsp
    return (pc, r) if pc else None
