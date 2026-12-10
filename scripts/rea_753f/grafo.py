#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Grafo de llamadas de `libObj.so` por FDE de `.ARM.exidx`, para el respondedor de `(0x3100, 0x753F)`.

No hay `.symtab` (el módulo va estriado), así que los límites de función se sacan de `.ARM.exidx` (prel31) y las
llamadas se recogen desensamblando cada función con Capstone. Los destinos de `blx` que caen en `.plt` se resuelven
con `.rel.plt` + `.dynsym` (mismo método que `scripts/rea_tanda20261212/plt.py`).

Uso:
    grafo.py --json build/rea753f/grafo.json          # construye y guarda
    grafo.py --quien 0x4d41a8                          # llamadores de la función que contiene esa VA
    grafo.py --desde 0x69a7f0 --profundidad 3          # lo que llama esa función
"""
from __future__ import annotations

import argparse
import bisect
import json
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
LIBOBJ = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libObj.so"


def ror_imm(imm12: int) -> int:
    imm8, rot = imm12 & 0xFF, ((imm12 >> 8) & 0xF) * 2
    return ((imm8 >> rot) | (imm8 << (32 - rot))) & 0xFFFFFFFF if rot else imm8


def plt_names(f) -> dict:
    dyn = list(f.get_section_by_name(".dynsym").iter_symbols())
    slot2name = {r["r_offset"]: dyn[r["r_info_sym"]].name for r in f.get_section_by_name(".rel.plt").iter_relocations()}
    plt = f.get_section_by_name(".plt")
    addr, size, d = plt["sh_addr"], plt["sh_size"], plt.data()
    out = {}
    for o in range(0, size - 11, 4):
        w0, w1, w2 = struct.unpack("<III", d[o:o + 12])
        if (w0 & 0xFFFFF000) == 0xE28FC000 and (w1 & 0xFFFFF000) == 0xE28CC000 and (w2 & 0xFFFFF000) == 0xE5BCF000:
            slot = addr + o + 8 + ror_imm(w0 & 0xFFF) + ror_imm(w1 & 0xFFF) + (w2 & 0xFFF)
            out[addr + o] = slot2name.get(slot)
    return out


def funciones(f, data: bytes) -> list:
    ex = f.get_section_by_name(".ARM.exidx")
    a, size, o = ex["sh_addr"], ex["sh_size"], ex["sh_offset"]
    vistos = set()
    for k in range(0, size, 8):
        w = struct.unpack_from("<I", data, o + k)[0]
        if w == 1:
            continue
        v = w & 0x7FFFFFFF
        if v & 0x40000000:
            v -= 0x80000000
        dest = (a + k + v) & 0xFFFFFFFF
        if 0 < dest < len(data):
            vistos.add(dest)
    return sorted(vistos)


def construye(p: Path) -> dict:
    f = ELFFile(p.open("rb"))
    data = p.read_bytes()
    text = f.get_section_by_name(".text")
    tini, tfin = text["sh_addr"], text["sh_addr"] + text["sh_size"]
    starts = [s for s in funciones(f, data) if tini <= s < tfin]
    plt = plt_names(f)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = False
    off = lambda va: va - tini + text["sh_offset"]
    llamadas = {}
    for i, ini in enumerate(starts):
        fin = starts[i + 1] if i + 1 < len(starts) else tfin
        cuerpo = data[off(ini):off(fin)]
        salida = []
        for ins in md.disasm(cuerpo, ini):
            if ins.mnemonic in ("bl", "blx") and "#" in ins.op_str:
                try:
                    dst = int(ins.op_str.split("#")[-1], 16)
                except ValueError:
                    continue
                salida.append({"de": ins.address, "a": dst, "sim": plt.get(dst) if dst not in (0,) else None})
        if salida:
            llamadas[hex(ini)] = salida
    return {"binario": str(p.relative_to(ROOT)), "sha256": __import__("hashlib").sha256(data).hexdigest(),
            "funciones": len(starts), "inicios": [hex(s) for s in starts], "llamadas": llamadas,
            "plt": {hex(k): v for k, v in plt.items()}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(ROOT / "build/rea753f/grafo.json"))
    ap.add_argument("--quien")
    ap.add_argument("--desde")
    ap.add_argument("--profundidad", type=int, default=2)
    a = ap.parse_args()
    j = Path(a.json)
    if a.quien or a.desde:
        g = json.loads(j.read_text())
    else:
        g = construye(LIBOBJ)
        j.parent.mkdir(parents=True, exist_ok=True)
        j.write_text(json.dumps(g))
        print(json.dumps({"funciones": g["funciones"], "con_llamadas": len(g["llamadas"]), "json": str(j)}))
        return
    inicios = [int(x, 16) for x in g["inicios"]]
    fn = lambda va: inicios[bisect.bisect_right(inicios, va) - 1]
    if a.quien:
        obj = int(a.quien, 16)
        objetivo = fn(obj)
        quien = []
        for inicio, salida in g["llamadas"].items():
            for c in salida:
                if fn(c["a"]) == objetivo:
                    quien.append({"llamada_en": hex(c["de"]), "desde_funcion": inicio,
                                  "dst": hex(c["a"]), "sim": c["sim"]})
        print(json.dumps({"objetivo": hex(obj), "funcion": hex(objetivo), "llamadores": quien}, indent=1))
        return
    desde = int(a.desde, 16)
    vistos, cola = set(), [(fn(desde), 0)]
    salida = []
    while cola:
        actual, nivel = cola.pop(0)
        if actual in vistos or nivel > a.profundidad:
            continue
        vistos.add(actual)
        for c in g["llamadas"].get(hex(actual), []):
            salida.append({"nivel": nivel, "de": hex(actual), "en": hex(c["de"]), "a": hex(c["a"]),
                           "sim": c["sim"], "fn_dst": hex(fn(c["a"]))})
            cola.append((fn(c["a"]), nivel + 1))
    print(json.dumps({"desde": hex(desde), "funcion": hex(fn(desde)), "llamadas": salida}, indent=1))


main()
