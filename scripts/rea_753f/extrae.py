#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Descomprime las particiones de los paquetes 4.34/4.35 que hay en `build/` para el barrido del respondedor de
`(0x3100, 0x753F)`.

Por cada versión: saca `nflasha15` y `nflasha3` del `firmware.tar` del paquete, deshace el TPZL con
`scripts/e25_27/tpzl.py` y vuelca el sistema de ficheros sin root (`debugfs rdump` para el ext2 de `nflasha15`,
`7z` para el FAT de `nflasha3`, que es como lo hizo `scripts/e25_27`). Solo lectura sobre el paquete; escribe en
`build/rea753f/`.

Uso: extrae.py 434|435 [--n15|--n3]
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

# El TPZL reparte los bloques con `ProcessPoolExecutor`; bajo `systemd-run --scope` el forkserver no arranca.
multiprocessing.set_start_method("fork", force=True)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from e25_27 import tpzl

OUT = ROOT / "build" / "rea753f"


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def miembro(tar: Path, nombre: str) -> bytes:
    with tarfile.open(tar, "r:") as t:
        f = t.extractfile(nombre)
        assert f is not None, nombre
        return f.read()


def saca(version: str, particion: str) -> dict:
    pkg = ROOT / f"build/cfw{version}/stage/pkg-4.{version[1:]}/firmware.tar"
    crudo = miembro(pkg, f"0700_part_image/dev/{particion}")
    img = tpzl.TpzlImage.parse(crudo).decompressed()
    base = OUT / f"v{version}"
    base.mkdir(parents=True, exist_ok=True)
    fijo = base / f"{particion}.img"
    fijo.write_bytes(img)
    arbol = base / f"{particion}_unpacked"
    if arbol.exists():
        shutil.rmtree(arbol)
    arbol.mkdir()
    if particion == "nflasha15":
        subprocess.run(["debugfs", "-R", f"rdump / {arbol}", str(fijo)], check=True, capture_output=True)
    else:
        subprocess.run(["7z", "x", "-y", f"-o{arbol}", str(fijo)], check=True, capture_output=True)
    n = sum(1 for p in arbol.rglob("*") if p.is_file())
    return {"version": version, "particion": particion, "tar": str(pkg.relative_to(ROOT)),
            "sha256_tar_miembro": sha256(crudo), "bytes_tar": len(crudo), "sha256_img": sha256(img),
            "bytes_img": len(img), "arbol": str(arbol.relative_to(ROOT)), "ficheros": n}


def main() -> None:
    version = sys.argv[1]
    quiere = [a for a in sys.argv[2:] if a.startswith("--")]
    partes = [p for p in ("nflasha15", "nflasha3") if not quiere or f"--{p[-2:]}" in quiere]
    filas = [saca(version, p) for p in partes]
    # darwin y las particiones que el paquete trae tal cual (se comparan por sha256 en el informe)
    pkg = ROOT / f"build/cfw{version}/stage/pkg-4.{version[1:]}/firmware.tar"
    sumas = {}
    with tarfile.open(pkg, "r:") as t:
        for m in t.getmembers():
            if m.isfile() and m.name.startswith("0700_part_image/dev/"):
                sumas[m.name] = {"bytes": m.size, "sha256": sha256(t.extractfile(m).read())}
    j = OUT / f"extrae-{version}.json"
    j.parent.mkdir(parents=True, exist_ok=True)
    j.write_text(json.dumps({"filas": filas, "miembros": sumas}, indent=1))
    print(json.dumps({"filas": filas, "sha256": {k: v["sha256"] for k, v in sumas.items()}}, indent=1))


main()
