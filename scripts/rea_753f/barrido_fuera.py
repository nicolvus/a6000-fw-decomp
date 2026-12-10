#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Barrido de los binarios que quedaron **fuera** de los 15 grupos de `barrido.py`.

`barrido.py` recorrió `firmware/extracted/{fw321,a7s-fw320,a6300-fw201}` + los stage del
CFW 4.35 + `analysis/rea-independent/input`. En disco hay más copias de los mismos
módulos (stage de los CFW 4.25…4.34, árboles de trabajo del emulador, volcados de
`analysis/`) y, sobre todo, `firmware/extracted/wbi321` = las 1164 secciones de la
instantánea de RAM `nflasha5` (eso lo barre `barrido_wbi.py`).

Este script barre el resto con la **misma** decodificación numérica de `barrido_wbi.py`
(sin Capstone para encontrar), deduplica por sha256 y sólo desensambla los aciertos de
`0x753F`.

Salta a propósito (y lo declara en la salida):
  * ficheros > --max-bytes (por omisión 512 MB): son las imágenes qcow2/NAND del
    emulador, cuyo contenido son las particiones ya barridas o los stage de los CFW;
  * `.qcow2`, `.nbd`, `.img` del emulador y ficheros dispersos (tamaño aparente
    >> tamaño en disco).

Uso:
    barrido_fuera.py --json build/rea753f/fuera.json [--csv salida.csv]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from barrido_wbi import busca_constante, contexto, literales

ROOT = Path(__file__).resolve().parents[2]
BARRIDO = ROOT / "build/rea753f/barrido.json"

RAICES = ["firmware/extracted", "analysis", "build", "scripts", "reports"]
SALTAR_EXT = {".py", ".md", ".json", ".csv", ".txt", ".log", ".yaml", ".yml", ".png", ".jpg",
              ".jpeg", ".mp4", ".html", ".js", ".css", ".c", ".h", ".pdf", ".zip", ".gz", ".xz",
              ".bz2", ".lz4", ".db", ".sqlite", ".ini", ".cfg", ".xml", ".sh", ".patch", ".diff",
              ".sav", ".state", ".pickle", ".npy", ".npz", ".pt", ".asm", ".wat", ".dmp"}
SALTAR_DIR = {".git", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache"}
# Contenedores del emulador: su contenido son particiones ya barridas (§ nota del docstring).
SALTAR_EXT_GRANDES = {".qcow2", ".nbd", ".img"}
# Árboles ya barridos exhaustivamente por `barrido_wbi.py` (se declaran, no se repiten).
SALTAR_PREFIJOS = ("firmware/extracted/wbi321/", "firmware/extracted/wbi-sections/")
# Por omisión sólo se busca el id (la constante que hace falta para descartar un respondedor); el
# resto de constantes se cuenta aparte en los ficheros pequeños, donde el ruido es manejable.
CONSTANTES = (0x753F,)
CONSTANTES_PEQUENOS = (0x753F, 0x3100, 0x9502, 0xF000)
TOPE_PEQUENO = 16 * 1024 * 1024


def candidatos():
    d = json.loads(Path(BARRIDO).read_text())
    barridos = {r for b in d["binarios"] for r in b["rutas"]}
    for raiz in RAICES:
        for dp, dn, fn in os.walk(ROOT / raiz):
            dn[:] = [x for x in dn if x not in SALTAR_DIR]
            for f in fn:
                p = Path(dp) / f
                rel = str(p.relative_to(ROOT))
                if rel in barridos or rel.startswith(SALTAR_PREFIJOS):
                    continue
                ext = p.suffix.lower()
                if ext in SALTAR_EXT:
                    continue
                try:
                    st = p.lstat()
                except OSError:
                    continue
                if not os.path.isfile(p) or st.st_size < 1024:
                    continue
                yield p, rel, st


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--max-bytes", type=int, default=512 * 1024 * 1024)
    args = ap.parse_args()

    vistos = {}
    filas = []
    hits753f = []
    saltados = []
    total_bytes = 0
    for p, rel, st in candidatos():
        ext = p.suffix.lower()
        if st.st_size > args.max_bytes or ext in SALTAR_EXT_GRANDES:
            saltados.append({"ruta": rel, "bytes": st.st_size,
                             "motivo": "qcow2/img del emulador" if ext in SALTAR_EXT_GRANDES else "> max-bytes"})
            continue
        try:
            datos = p.read_bytes()
        except OSError as e:
            saltados.append({"ruta": rel, "bytes": st.st_size, "motivo": f"ilegible: {e}"})
            continue
        if len(filas) % 25 == 0:
            print(f"  … {len(filas)} únicos, {total_bytes/1e6:.0f} MB, último: {rel}", flush=True)
        sha = hashlib.sha256(datos).hexdigest()
        if sha in vistos:
            vistos[sha]["rutas"].append(rel)
            continue
        constantes = CONSTANTES_PEQUENOS if len(datos) <= TOPE_PEQUENO else CONSTANTES
        sitios = {c: busca_constante(datos, c) for c in constantes}
        c = Counter({hex(k): len(v) for k, v in sitios.items()})
        fila = {"sha256": sha, "bytes": len(datos), "rutas": [rel],
                "elf": datos[:4] == b"\x7fELF",
                "753f": c.get(hex(0x753F), 0), "3100": c.get(hex(0x3100), 0),
                "9502": c.get(hex(0x9502), 0), "f000": c.get(hex(0xF000), 0),
                "lit3f75": len(literales(datos, b"\x3f\x75"))}
        vistos[sha] = fila
        filas.append(fila)
        total_bytes += len(datos)
        for off in sitios.get(0x753F, []):
            hits753f.append({"ruta": rel, "off": off, "clase": "movw/movt/inm",
                             "bytes": datos[off:off + 4].hex(" "),
                             "ctx": contexto(datos, off, None, 8)})

    res = {"ficheros": len(filas), "bytes": total_bytes, "saltados": len(saltados),
           "filas": filas, "hits_753f": hits753f, "saltados_detalle": saltados}
    print(f"constantes buscadas: id {[hex(c) for c in CONSTANTES]} en todos; "
          f"{[hex(c) for c in CONSTANTES_PEQUENOS]} en ficheros <= {TOPE_PEQUENO//1024//1024} MB")
    print(f"barridos fuera de los 15 grupos: {len(filas)} binarios únicos, {total_bytes:,} B "
          f"({len(saltados)} saltados)")
    con = [f for f in filas if f["753f"]]
    print(f"con movw/movt/inm #0x753f: {len(con)}")
    for f in con:
        print(f"  {f['753f']:3d} 753f  {f['rutas'][0]}" + (f"  (+{len(f['rutas'])-1} copias)" if len(f['rutas']) > 1 else ""))
    print(f"con #0x3100: {sum(1 for f in filas if f['3100'])}  con #0x9502: {sum(1 for f in filas if f['9502'])}")
    for h in hits753f:
        print(f"\n--- {h['ruta']} off={h['off']:#x} {h['clase']} {h['bytes']}")
        print("\n".join(h["ctx"]))
    from collections import Counter as C
    print("\nsaltados por motivo:", dict(C(s["motivo"] for s in saltados)))

    if args.json:
        args.json.write_text(json.dumps(res, indent=1))
        print(f"escrito {args.json}")
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["sha256", "bytes", "elf", "rutas", "hits_753f", "hits_3100", "hits_9502", "hits_f000", "lit_3f75"])
            for f in filas:
                w.writerow([f["sha256"], f["bytes"], f["elf"], ";".join(f["rutas"]),
                            f["753f"], f["3100"], f["9502"], f["f000"], f["lit3f75"]])
        print(f"escrito {args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
