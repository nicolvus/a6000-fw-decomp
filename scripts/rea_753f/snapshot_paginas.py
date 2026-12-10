#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Análisis de la instantánea de RAM: ¿queda código sin dueño? ¿hay tabla con `0x753F`?

Complementa `barrido_wbi.py` (constantes). Aquí:

  A. Atribución **página a página** (4 KiB): la firma de 16 B de cada página no vacía de la
     instantánea se busca en un índice con las primeras 16 B de cada página de las secciones
     ejecutables de **todos** los binarios ya barridos (los 2 767 únicos de `barrido.json`).
     Las páginas que no casan se clasifican con una heurística Thumb y se listan: si
     apareciera código de un módulo que no está en ninguna partición, saldría aquí.
  B. Parejas `0x753F` + `0x3100` en datos (literal `3f 75` a ≤ 16 B de `00 31`) y palabras
     empaquetadas `0x3100_753F`, que es como se representan los ids en las tablas.

Sólo lectura.
"""
from __future__ import annotations

import json
import struct
from collections import Counter
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
WBI = ROOT / "firmware/extracted/wbi321"
MD = Cs(CS_ARCH_ARM, CS_MODE_THUMB)


def paginas_modulos():
    """{firma16: (modulo, va)} de cada página de 4 KiB de las secciones ejecutables barridas."""
    idx = {}
    barrido = json.loads(Path(ROOT / "build/rea753f/barrido.json").read_text())
    vistos = set()
    for b in barrido["binarios"]:
        if b["sha256"] in vistos:
            continue
        vistos.add(b["sha256"])
        if not b["elf"]:
            continue
        p = ROOT / b["rutas"][0]
        try:
            e = ELFFile(open(p, "rb"))  # noqa: SIM115  # noqa: SIM115
        except Exception:  # noqa: BLE001, S112  (fichero ilegible: se omite)
            continue
        for s in e.iter_sections():
            if not (s["sh_flags"] & 0x4) or s["sh_type"] == "SHT_NOBITS" or s["sh_size"] < 64:
                continue
            d = s.data()
            ini = (-s["sh_addr"]) % 4096      # páginas alineadas a VA, no al inicio de la sección
            for off in range(ini, len(d) - 16, 4096):
                idx.setdefault(d[off:off + 16], (b["rutas"][0], s["sh_addr"] + off))
    return idx, len(vistos)


def paginas_crudos():
    """Índice de páginas de 4 KiB de los binarios **no ELF** (kernel, busybox, av-cam, sabin…).

    Se toman los ficheros barridos que no son ELF, de entre 64 KiB y 64 MiB, y se indexa el
    comienzo de cada página alineada a 4 KiB (la carga de un módulo/imagen es page-aligned).
    """
    idx = {}
    barrido = json.loads(Path(ROOT / "build/rea753f/barrido.json").read_text())
    vistos = set()
    for b in barrido["binarios"]:
        if b["sha256"] in vistos or b["elf"]:
            continue
        vistos.add(b["sha256"])
        if not (64 * 1024 <= b["bytes"] <= 64 * 1024 * 1024):
            continue
        p = ROOT / b["rutas"][0]
        try:
            d = p.read_bytes()
        except OSError:
            continue
        for off in range(0, len(d) - 16, 4096):
            idx.setdefault(d[off:off + 16], (b["rutas"][0], off))
    return idx


def densidad_thumb(d: bytes) -> float:
    n = 0
    for _ in MD.disasm(d[:2048], 0):
        n += 1
    return min(1.0, n / 512.0)


def main() -> int:
    idx, n_bin = paginas_modulos()
    print(f"índice ELF: {len(idx):,} firmas de página de {n_bin:,} binarios barridos")
    crudos = paginas_crudos()
    print(f"índice de binarios crudos (kernel, busybox, av-cam…): {len(crudos):,} firmas")

    secciones = {int(p.stem, 16): p.read_bytes() for p in WBI.iterdir()}
    atrib = Counter()
    por_modulo = Counter()
    desconocidas = []
    total_pag = vacias = 0
    for base, d in sorted(secciones.items()):
        for off in range(0, len(d) - 16, 4096):
            total_pag += 1
            pag = d[off:off + 4096]
            if not pag.strip(b"\x00"):
                vacias += 1
                continue
            if pag[:16] in idx:
                atrib["atribuida"] += 1
                por_modulo[idx[pag[:16]][0]] += 1
                continue
            desplazada = None
            for k in (16, 32, 64, 128, 256, 512, 1024, 2048):
                if pag[k:k + 16] in idx:
                    desplazada = k
                    break
            if desplazada is not None:
                atrib["atribuida_desplazada"] += 1
                por_modulo[idx[pag[desplazada:desplazada + 16]][0]] += 1
                continue
            if pag[:16] in crudos:
                atrib["atribuida_crudo"] += 1
                por_modulo[crudos[pag[:16]][0]] += 1
                continue
            atrib["desconocida"] += 1
            densidad = densidad_thumb(pag)
            if densidad > 0.25:
                desconocidas.append({"pa": hex(base + off), "densidad_thumb": round(densidad, 3),
                                     "bytes": pag[:32].hex(" ")})
    print(f"páginas: {total_pag:,} vacías: {vacias:,} · {dict(atrib)}")
    print(f"desconocidas que parecen código: {len(desconocidas)}")
    for x in desconocidas[:20]:
        print(" ", x)
    print("\nmódulos con más páginas en RAM:")
    for m, n in por_modulo.most_common(15):
        print(f"  {n:5d}  {m}")

    # ---- B) parejas y palabras empaquetadas
    pares, palabras = [], []
    for base, d in sorted(secciones.items()):
        i = d.find(b"\x3f\x75")
        while i >= 0:
            if b"\x00\x31" in d[max(0, i - 16):i + 16]:
                pares.append({"va": hex(base + i), "win": d[max(0, i - 8):i + 24].hex(" ")})
            i = d.find(b"\x3f\x75", i + 1)
        j = d.find(struct.pack("<I", 0x3100753F))
        while j >= 0:
            palabras.append(hex(base + j))
            j = d.find(struct.pack("<I", 0x3100753F), j + 1)
    print(f"\nliterales 3f75 con 0031 a <=16 B: {len(pares)}")
    for p in pares[:15]:
        print(" ", p)
    print(f"palabras 0x3100753F en RAM: {len(palabras)}")

    res = {"paginas": total_pag, "vacias": vacias, "atribucion": dict(atrib),
           "desconocidas_codigo": desconocidas,
           "modulos_en_ram": {m: n for m, n in por_modulo.most_common()},
           "pares_753f_3100": pares, "palabras_3100753f": palabras}
    salida = ROOT / "build/rea753f/ram_paginas.json"
    salida.write_text(json.dumps(res, indent=1))
    print(f"escrito {salida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
