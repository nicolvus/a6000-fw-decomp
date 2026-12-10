#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Qué módulos están cargados en la instantánea de RAM (`nflasha5` → `wbi321`) y si son idénticos.

Motivo: el respondedor de `(0x3100, 0x753F)` podría ser código que **sólo** existe en RAM. La
instantánea es la única prueba directa de la RAM de la cámara que hay en disco. Se comprueba, con
páginas de 4 KiB **alineadas a VA** (no al inicio de la sección):

  1. qué páginas de cada binario barrido aparecen en la instantánea, en qué VA y si son
     **idénticas byte a byte** al fichero (página completa por sha1, no por firma de 16 B);
  2. qué páginas de RAM no casan con ningún binario barrido (candidatas a código desconocido);
  3. dónde caen en RAM la tabla de 84 ids `0x3100_XXXX` (`libObj` VA `0x6948DC`), el pool
     `0x3100753F` (`0x6925F8`) y el sitio `0x753F` (`0x66DF90`), y qué bytes hay allí.

Las páginas que casan se agrupan por módulo y desplazamiento K = PA − VA (el cargador las mapea
1:1 con desplazamiento constante, así que K debe ser único por módulo).

Sólo lectura. Uso:
    snapshot_modulos.py --json build/rea753f/snapshot.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
WBI = ROOT / "firmware/extracted/wbi321"
PAG = 4096


def paginas_va(path: Path):
    """[(va_pagina, sha1, bytes)] de las páginas de 4 KiB alineadas a VA de las secciones ejecutables."""
    out = []
    try:
        e = ELFFile(open(path, "rb"))  # noqa: SIM115
    except Exception:  # noqa: BLE001
        return out
    for s in e.iter_sections():
        if not (s["sh_flags"] & 0x4) or s["sh_type"] == "SHT_NOBITS" or s["sh_size"] < 512:
            continue
        va0, d = s["sh_addr"], s.data()
        ini = (-va0) % PAG
        for off in range(ini, len(d) - PAG + 1, PAG):
            pag = d[off:off + PAG]
            if pag.strip(b"\x00"):
                out.append((va0 + off, hashlib.sha1(pag).digest(), pag))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()

    barrido = json.loads(Path(ROOT / "build/rea753f/barrido.json").read_text())
    vistos = set()
    rutas = []
    for b in barrido["binarios"]:
        if b["sha256"] in vistos or not b["elf"]:
            continue
        vistos.add(b["sha256"])
        rutas.append((b["rutas"][0], b["bytes"]))

    indice = {}          # sha1 de página -> (modulo, va)
    defaultdict(list)
    for rel, _ in rutas:
        for va, h, _pag in paginas_va(ROOT / rel):
            if h not in indice:
                indice[h] = (rel, va)
    print(f"módulos ELF barridos: {len(rutas):,} · páginas indexadas: {len(indice):,}")

    # ---- instantánea
    segs = {int(p.stem, 16): p.read_bytes() for p in WBI.iterdir()}
    total = pag_ok = pag_vac = 0
    cubiertas = defaultdict(list)
    desconocidas = []
    for base, d in sorted(segs.items()):
        for off in range(0, len(d) - PAG + 1, PAG):
            total += 1
            pag = d[off:off + PAG]
            if not pag.strip(b"\x00"):
                pag_vac += 1
                continue
            h = hashlib.sha1(pag).digest()
            if h in indice:
                mod, va = indice[h]
                cubiertas[mod].append((base + off, va))
                pag_ok += 1
            else:
                desconocidas.append((base + off, pag))
    print(f"páginas de RAM: {total:,} (vacías {pag_vac:,}) · idénticas a un módulo: {pag_ok:,}"
          f" · sin dueño: {len(desconocidas):,}")

    resumen = []
    for mod, lista in sorted(cubiertas.items(), key=lambda x: -len(x[1])):
        ks = Counter(pa - va for pa, va in lista)
        k, n = ks.most_common(1)[0]
        vas = sorted(va for _, va in lista)
        resumen.append({"modulo": mod, "paginas": len(lista), "K": hex(k),
                        "K_consistente": n == len(lista),
                        "va_min": hex(vas[0]), "va_max": hex(vas[-1])})
    print(f"módulos con páginas idénticas en RAM: {len(resumen)}")
    for r in resumen[:20]:
        print(f"  {r['paginas']:4d} pág  K={r['K']} (~{r['K_consistente']})  "
              f"VA {r['va_min']}..{r['va_max']}  {r['modulo']}")

    # ---- puntos de interés de libObj
    K = None
    for r in resumen:
        if r["modulo"].endswith("lib/libObj.so"):
            K = int(r["K"], 16)
    interes = {}
    if K is not None:
        def leer(va, n=16):
            pa = va + K
            for base, d in segs.items():
                if base <= pa < base + len(d):
                    o = pa - base
                    return d[o:o + n].hex(" "), hex(pa)
            return None, hex(pa)
        for va, que in ((0x66DF90, "sitio_753f"), (0x66DE44, "manejador_753f"),
                        (0x6925F8, "pool_3100753F"), (0x6948DC, "tabla_84_ids"),
                        (0x69A7F0, "registro_0x44A284")):
            datos, pa = leer(va)
            interes[que] = {"va": hex(va), "pa": pa, "bytes": datos}
        print("\nlibObj K =", hex(K))
        for k, v in interes.items():
            print(f"  {k:22s} VA={v['va']} PA={v['pa']} bytes={v['bytes']}")

    # ¿hay algún objeto ya construido con 0x9502 y 0xF000 juntos en estructuras de datos?
    patrones = {
        "u16 0x9502 + u16 0xf000": struct.pack("<HH", 0x9502, 0xF000),
        "u32 0x9502 + u32 0xf000": struct.pack("<II", 0x9502, 0xF000),
        "u32 0x3100753f": struct.pack("<I", 0x3100753F),
    }
    hallazgos = {}
    for nombre, pat in patrones.items():
        sitios = []
        for base, d in sorted(segs.items()):
            i = d.find(pat)
            while i >= 0 and len(sitios) < 20:
                sitios.append(hex(base + i))
                i = d.find(pat, i + 1)
        hallazgos[nombre] = sitios
    print("\npatrones de ack en RAM:")
    for k, v in hallazgos.items():
        print(f"  {k}: {len(v)} {v[:5]}")

    res = {"paginas_ram": total, "vacias": pag_vac, "identicas": pag_ok,
           "modulos": resumen, "libobj": interes, "patrones": hallazgos,
           "desconocidas": [hex(pa) for pa, _ in desconocidas[:200]]}
    if args.json:
        args.json.write_text(json.dumps(res, indent=1))
        print(f"escrito {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
