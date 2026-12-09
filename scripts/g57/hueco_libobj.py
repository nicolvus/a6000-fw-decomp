"""Huecos de código y muertos de `libObj.so`: dónde puede vivir una cueva sin pisar nada vivo.

El parche de la serie necesita unos cientos de bytes **dentro de `.text`** (misma región que los
sitios que engancha: con `p_vaddr == p_offset` en su `PT_LOAD`, la rama relativa llega siempre,
ver `focus_bracket_serie.comprueba_ramas`). Este módulo localiza funciones que **nadie referencia**:

* `.ARM.exidx` da los inicios de función (entradas `prel31`, 8 B cada una);
* se recogen todas las ramas (`bl`/`b.w`/`b` condicional y no condicional) del segmento ejecutable;
* y todas las palabras de 4 B que caen en el rango de código (posibles punteros de tabla).

Una función cuyo inicio no aparece en ninguna de las dos listas es candidata. Es el mismo criterio
que se usó para `0x2648D8` (informe `focus-bracket-serie-emu-20261209.md` §2 y g61 §4), pero sin
depender de una dirección escrita a mano.

Uso:
    python3 scripts/g57/hueco_libobj.py LIBOB.SO [--cerca 0x67DD50] [--minimo 0x200]
"""
from __future__ import annotations

import argparse
import struct
from dataclasses import dataclass
from pathlib import Path


def _prel31(v: int, at: int) -> int:
    x = v & 0x7FFFFFFF
    if x & 0x40000000:
        x -= 0x80000000
    return (at + x) & 0xFFFFFFFF


@dataclass(frozen=True)
class Segmento:
    offset: int
    vaddr: int
    filesz: int
    flags: int

    @property
    def ejecutable(self) -> bool:
        return bool(self.flags & 1)


def segmentos(data: bytes) -> list[Segmento]:
    """Los `PT_LOAD` del ELF32 (sirve para comprobar el criterio de la rama relativa)."""
    e_phoff, = struct.unpack_from("<I", data, 0x1C)
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 0x2A)
    fuera = []
    for i in range(e_phnum):
        p = e_phoff + i * e_phentsize
        p_type, p_offset, p_vaddr, _p_paddr, p_filesz, _memsz, p_flags = struct.unpack_from("<7I", data, p)
        if p_type == 1:                                  # PT_LOAD
            fuera.append(Segmento(p_offset, p_vaddr, p_filesz, p_flags))
    return fuera


def segmento_de(data: bytes, va: int) -> Segmento | None:
    for s in segmentos(data):
        if s.vaddr <= va < s.vaddr + s.filesz:
            return s
    return None


def exidx(data: bytes) -> tuple[int, int]:
    """(offset, tamaño) de `.ARM.exidx` por el `PT_ARM_EXIDX` del fichero."""
    e_phoff, = struct.unpack_from("<I", data, 0x1C)
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 0x2A)
    for i in range(e_phnum):
        p = e_phoff + i * e_phentsize
        p_type, p_offset, _v, _pa, p_filesz = struct.unpack_from("<5I", data, p)
        if p_type == 0x70000001:                         # PT_ARM_EXIDX
            return p_offset, p_filesz
    raise ValueError("el fichero no trae PT_ARM_EXIDX")


def inicios(data: bytes) -> list[int]:
    off, tam = exidx(data)
    fuera = []
    for i in range(0, tam, 8):
        v, = struct.unpack_from("<I", data, off + i)
        if v == 1:               # EXIDX_CANTUNWIND: sigue llevando el inicio de función
            continue
        a = _prel31(v, off + i)
        if 0 < a < len(data):
            fuera.append(a)
    return sorted(set(fuera))


def referencias(data: bytes, segmento: Segmento | None = None) -> set[int]:
    """Direcciones que alguien referencia: destinos de rama y palabras que caen en `.text`."""
    segs = [segmento] if segmento else [s for s in segmentos(data) if s.ejecutable]
    destinos: set[int] = set()
    for s in segs:
        ini, fin = s.offset, s.offset + s.filesz
        for a in range(ini, fin - 4, 2):
            hw1, hw2 = struct.unpack_from("<HH", data, a)
            if (hw1 & 0xF800) == 0xF000 and (hw2 & 0xD000) in (0x9000, 0xD000):
                off = _prel31_hw(hw1, hw2)
                destinos.add((a + 4 + off + s.vaddr - s.offset) & 0xFFFFFFFF)
            elif (hw1 & 0xF000) == 0xD000 or (hw1 & 0xF800) == 0xE000:
                off = _prel16(hw1)
                destinos.add((a + 4 + off + s.vaddr - s.offset) & 0xFFFFFFFF)
    # punteros literales: cualquier palabra de 4 B alineada que caiga dentro de un segmento ejecutable
    for s in segs:
        ini, fin = s.offset, s.offset + s.filesz
        for a in range(ini, fin - 4, 4):
            w, = struct.unpack_from("<I", data, a)
            if s.vaddr <= w < s.vaddr + s.filesz:
                destinos.add(w)
    return destinos


def _prel16(hw: int) -> int:
    x = (hw & 0x7FF) << 1
    if x & 0x800:
        x -= 0x1000
    return x


def _prel31_hw(hw1: int, hw2: int) -> int:
    s = (hw1 >> 10) & 1
    i1 = 1 - (((hw2 >> 13) & 1) ^ s)
    i2 = 1 - (((hw2 >> 11) & 1) ^ s)
    off = (s << 24) | (i1 << 23) | (i2 << 22) | ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
    if off & 0x1000000:
        off -= 0x2000000
    return off


def muertas(data: bytes, *, minimo: int = 0x200) -> list[tuple[int, int]]:
    """[(inicio, tamaño)] de funciones que no aparecen en `referencias` y caben en `minimo`."""
    ini = inicios(data)
    ref = referencias(data)
    fuera = []
    for a, b in zip(ini, ini[1:] + [max(ini) + 0x100]):
        if b - a >= minimo and a not in ref:
            fuera.append((a, b - a))
    return fuera


def cerca(data: bytes, sitio: int, *, minimo: int = 0x200, cuantas: int = 8) -> list[tuple[int, int]]:
    cand = muertas(data, minimo=minimo)
    return sorted(cand, key=lambda t: (abs(t[0] - sitio), t[0]))[:cuantas]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("libobj", type=Path)
    ap.add_argument("--cerca", default="0x67DD50")
    ap.add_argument("--minimo", default="0x200")
    ap.add_argument("--cuantas", type=int, default=8)
    a = ap.parse_args(argv)
    data = a.libobj.read_bytes()
    for va in (0x67DD50, 0x66DF4E):
        print(f"sitio {va:#x}: segmento {segmento_de(data, va)}")
    for ini, tam in cerca(data, int(a.cerca, 0), minimo=int(a.minimo, 0), cuantas=a.cuantas):
        print(f"muerta {ini:#09x} tamaño {tam:#07x} distancia {ini - int(a.cerca, 0):+#x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
