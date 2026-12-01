#!/usr/bin/env python3
"""Tema 54 — `av-cam.bin` (el ORIL que imprime `LC start.`) NO es el mismo en los dos paquetes.

Saca `av-cam.bin` de `nflasha3` de los dos paquetes (TPZL → ext2 con debugfs), lo compara con el original de la
cámara (`analysis/rea-independent/input/av-cam.bin`) y lista las regiones de bytes distintas.

Uso (raíz del repo):
  .venv/bin/python analysis/emu-wbi-100/tema-54/avcam_bin.py

Sólo lee ficheros del PC: sin cámara, sin QEMU.
"""
from __future__ import annotations

import hashlib
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
import audita_wbi as A  # type: ignore[import-not-found]

TARES = {
    "4.11": ROOT / "build/wbi_propio/candidato-bis-411/firmware.tar",
    "4.20": ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/firmware.tar",
}
ORIGINAL = ROOT / "analysis/rea-independent/input/av-cam.bin"


def avcam(tar: Path, tmp: Path) -> bytes:
    with tarfile.open(tar) as t:
        miembro = next(e for e in t.getmembers()
                       if e.isfile() and e.name.endswith("0700_part_image/dev/nflasha3"))
        f = t.extractfile(miembro)
        assert f is not None
        datos = f.read()
    vol = A.Volumen("v" + tar.parent.name[:6].replace("/", ""), datos, tmp)
    return (vol.dir / "av-cam.bin").read_bytes()


def regiones(x: bytes, y: bytes, hueco: int = 16) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for i in (i for i in range(len(x)) if x[i] != y[i]):
        if out and i - out[-1][1] <= hueco:
            out[-1][1] = i
        else:
            out.append([i, i])
    return [(a, b) for a, b in out]


def main() -> int:
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as t:
        tmp = Path(t)
        ims = {k: avcam(v, tmp) for k, v in TARES.items()}
    orig = ORIGINAL.read_bytes() if ORIGINAL.is_file() else None
    for k, datos in ims.items():
        print(f"av-cam.bin {k}: {len(datos)} B sha256 {hashlib.sha256(datos).hexdigest()[:16]}")
    if orig is not None:
        print(f"av-cam.bin cámara: {len(orig)} B sha256 {hashlib.sha256(orig).hexdigest()[:16]} "
              f"(igual a 4.11: {orig == ims['4.11']}, igual a 4.20: {orig == ims['4.20']})")
    todos = dict(ims)
    if orig is not None:
        todos["cámara"] = orig
    for et, bruto in todos.items():
        print(f"{et}  0x00ac0480..0x00ac04e8: {bruto[0x00ac0480:0x00ac04e8].hex()}")
        print(f"{et}  0x00a6e2f0..0x00a6e320: {bruto[0x00a6e2f0:0x00a6e320].hex()}")
    r = regiones(ims["4.11"], ims["4.20"])
    print(f"regiones distintas 4.11↔4.20: {len(r)} (bytes: {sum(b - a + 1 for a, b in r)})")
    for ini, fin in r:
        print(f"  0x{ini:08x}..0x{fin:08x} ({fin - ini + 1} B)  "
              f"4.11={ims['4.11'][ini:ini + 8].hex()}  4.20={ims['4.20'][ini:ini + 8].hex()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
