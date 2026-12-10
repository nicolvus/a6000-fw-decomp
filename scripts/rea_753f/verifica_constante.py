#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Verificación independiente del censo de `0x753F` en los 2 767 binarios únicos del barrido.

Usa la decodificación a mano de `barrido_wbi.py` (que se contrasta con Capstone en su `--autotest`)
sobre los ficheros que `barrido.json` ya declara barridos, deduplicados por sha256. Sirve para
comprobar que el censo de `movw/movt` de `barrido.py` no depende de sus patrones de bytes.

Uso: verifica_constante.py [--constante 0x753f]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from barrido_wbi import busca_constante

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--constante", default="0x753f")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    objetivo = int(args.constante, 16)

    d = json.loads(Path(ROOT / "build/rea753f/barrido.json").read_text())
    vistos = set()
    total = bytes_leidos = 0
    sitios = []
    for b in d["binarios"]:
        if b["sha256"] in vistos:
            continue
        vistos.add(b["sha256"])
        p = ROOT / b["rutas"][0]
        try:
            datos = p.read_bytes()
        except OSError as e:
            print(f"ilegible {p}: {e}", file=sys.stderr)
            continue
        bytes_leidos += len(datos)
        for off in busca_constante(datos, objetivo):
            total += 1
            sitios.append({"ruta": b["rutas"][0], "off": off,
                           "bytes": datos[off:off + 4].hex(" "), "copias": len(b["rutas"])})
    print(f"binarios únicos: {len(vistos):,} · bytes: {bytes_leidos:,}")
    print(f"materializaciones de {hex(objetivo)}: {total}")
    for s in sitios:
        print(f"  {s['ruta']} off={s['off']:#x} {s['bytes']} ({s['copias']} copias)")
    if args.json:
        args.json.write_text(json.dumps({"constante": hex(objetivo), "binarios": len(vistos),
                                         "bytes": bytes_leidos, "sitios": sitios}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
