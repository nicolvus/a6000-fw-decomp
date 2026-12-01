#!/usr/bin/env python3
"""Tema 54 / T53-3 — los seis miembros del tar que difieren entre el 4.11 (WBI sellada por la cámara) y el 4.20
(WBI sellada en el PC): qué son y si el código del invitado es el mismo.

Descomprime `nflasha3` y `nflasha15` de los dos paquetes (TPZL → ext2 con debugfs) y compara fichero a fichero.
Solo lee ficheros del PC: sin cámara, sin QEMU.

Uso (raíz del repo):
  .venv/bin/python analysis/emu-wbi-100/tema-54/miembros.py [--max N]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
import audita_wbi as A  # type: ignore[import-not-found]

PARES = {
    "4.11": ROOT / "build/wbi_propio/candidato-bis-411/firmware.tar",
    "4.20": ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/firmware.tar",
}
VOLS = ("0700_part_image/dev/nflasha3", "0700_part_image/dev/nflasha15")


def miembros(p: Path) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    with tarfile.open(p) as t:
        for e in t.getmembers():
            if e.isfile() and e.name in VOLS:
                f = t.extractfile(e)
                if f is not None:
                    out[e.name] = f.read()
    return out


def main() -> int:
    v = argparse.ArgumentParser()
    v.add_argument("--max", type=int, default=12, help="nombres por lista")
    x = v.parse_args()
    a, b = miembros(PARES["4.11"]), miembros(PARES["4.20"])
    print(f"tar 4.11: {PARES['4.11'].relative_to(ROOT)}")
    print(f"tar 4.20: {PARES['4.20'].relative_to(ROOT)}")
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as t:
        tmp = Path(t)
        for n in VOLS:
            va = A.Volumen("a" + n[-2:], a[n], tmp)
            vb = A.Volumen("b" + n[-2:], b[n], tmp)
            fa = {p.relative_to(va.dir) for p in va.dir.rglob("*") if p.is_file()}
            fb = {p.relative_to(vb.dir) for p in vb.dir.rglob("*") if p.is_file()}
            print(f"\n== {n}: 4.11 {len(a[n])} B / {len(fa)} ficheros · 4.20 {len(b[n])} B / {len(fb)} ficheros")
            solo_b, solo_a = sorted(fb - fa), sorted(fa - fb)
            print(f"   sólo en 4.11: {len(solo_a)} · sólo en 4.20: {len(solo_b)}")
            for x_ in solo_b[:x.max]:
                print("   + 4.20:", x_)
            for x_ in solo_a[:x.max]:
                print("   − 4.20:", x_)
            dist = []
            for f in sorted(fa & fb):
                ha = hashlib.sha256((va.dir / f).read_bytes()).digest()
                hb = hashlib.sha256((vb.dir / f).read_bytes()).digest()
                if ha != hb:
                    dist.append((f, (va.dir / f).stat().st_size, (vb.dir / f).stat().st_size))
            print(f"   comunes con bytes distintos: {len(dist)} de {len(fa & fb)}")
            for f, sa, sb in dist[:x.max]:
                print(f"   ≠: {f}  {sa} → {sb}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
