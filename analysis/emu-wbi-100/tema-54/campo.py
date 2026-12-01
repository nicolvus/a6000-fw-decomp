#!/usr/bin/env python3
"""Tema 54 — volcar palabras de las dos WBI (una sellada por la cámara, otra en el PC) en un VA dado.

Uso (raíz del repo):
  .venv/bin/python analysis/emu-wbi-100/tema-54/campo.py --va 0x3F4183D0 --n 0x100
  .venv/bin/python analysis/emu-wbi-100/tema-54/campo.py --va 0x43FB0314 --n 0x40 --paso 0x1020 --veces 8

Sólo lee ficheros del PC: sin cámara, sin QEMU.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
import diff_ram as D  # type: ignore[import-not-found]
from snapram import Missing  # type: ignore[import-not-found]

SPECS = {
    "cam411": ROOT / "analysis/camera-dumps/20261128-411-wbi1",
    "pc420": ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat",
}


def main() -> int:
    v = argparse.ArgumentParser()
    v.add_argument("--va", type=lambda s: int(s, 0), required=True)
    v.add_argument("--n", type=lambda s: int(s, 0), default=0x40)
    v.add_argument("--paso", type=lambda s: int(s, 0), default=0)
    v.add_argument("--veces", type=int, default=1)
    v.add_argument("--spec", action="append", default=[])
    x = v.parse_args()
    specs = {k: v for k, v in SPECS.items()} if not x.spec else {s.split("=", 1)[0]: Path(s.split("=", 1)[1]) for s in x.spec}
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as t:
        tmp = Path(t)
        ims = {}
        for et, spec in specs.items():
            datos, etiqueta = D.carga(spec, tmp)
            ims[et] = D.Imagen(datos, etiqueta, tmp)
        for i in range(x.veces):
            va = x.va + i * x.paso if x.paso else x.va
            print(f"--- {va:#010x}")
            for et, im in ims.items():
                try:
                    b = im.lee(va, x.n)
                except (Missing, Exception) as e:      # noqa: BLE001
                    print(f"  {et}: {type(e).__name__} {e}")
                    continue
                pal = " ".join(f"{int.from_bytes(b[o:o + 4], 'little'):08x}" for o in range(0, len(b) - 3, 4))
                print(f"  {et}: {pal}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
