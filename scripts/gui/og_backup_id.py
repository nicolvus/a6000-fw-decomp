#!/usr/bin/env python3
"""Barrido G56 §2 del hueco de ids de Backup del CFW: qué ids de 1 B están de fábrica a 0 y no los nombra nadie.

Un id de Backup sirve para un ajuste propio del CFW si (a) **existe** en el `Backup.bin` de la cámara con **1 B** y valor 0,
(b) **no aparece como literal de 32 bits** en ningún fichero del `/usr` de la cámara ni en `av-cam.bin` —nadie lo compara ni lo
indexa con un número fijo— y (c) no es uno de los 341 ids de Picture Profile, que `libObj` calcula con `base + índice`.

Criterio **negativo**: (b) no excluye que un código lo alcance como `base + índice`; por eso además se comprueba el id elegido
contra los demás parches del CFW (`git grep` de los ids ya tomados) y se revalida en el emulador (la UI escribe y el byte
persiste). Uso:

    og_backup_id.py                       # barrido del hueco siguiente a Grano (0x107021A)
    og_backup_id.py 0x107021b 0x1070220   # rango a mano
"""
from __future__ import annotations

import io
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "references/pmca")]

AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
# `/usr` completos: el del 3.21 (base de las funciones) y el del 4.25 (el que lleva el 4.27/4.28 instalado)
ARBOLES = (ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/usr",
           ROOT / "build/cmp/t425")
# Volcados del `Backup.bin` de la cámara. Los que no pasan la suma de control se saltan (y se dice).
VOLCADOS = (ROOT / "build/g57-f2/ajuste/Backup.bin",
            ROOT / "build/emu/SA4/f5/P.backup.bin",
            ROOT / "build/emu/SA4/f5/A.backup.bin",
            ROOT / "build/emu/SA4/f5/S.backup.bin",
            ROOT / "build/emu/SA4/f5/M.backup.bin")
HUECO = (0x107021B, 0x1070220)      # siguiente a 0x107021A (Grano, G123); el barrido decide cuál se usa
TOMAADOS = (0x1070208, 0x1070209, 0x107020C, 0x107020D, 0x107020E, 0x107020F,
            0x1070210, 0x1070211, 0x1070216, 0x1070217, 0x1070218, 0x1070219, 0x107021A)


def propiedades(ruta: Path) -> dict[int, bytes] | None:
    """{id: bytes} del `Backup.bin`, o None si la suma de control no cuadra (volcado parcial)."""
    from pmca.backup import BackupFile
    try:
        b = BackupFile(io.BytesIO(ruta.read_bytes()))
        return {i: bytes(p.data) for i, p in b.listProperties()}
    except Exception:                           # noqa: BLE001 — pmca lanza `Exception('Wrong checksum')` en un volcado a medias
        return None


def volcados_validos() -> dict[Path, dict[int, bytes]]:
    return {p: pr for p in VOLCADOS if p.is_file() and (pr := propiedades(p)) is not None}


def literales(ident: int, arboles=ARBOLES) -> list[str]:
    """Ficheros (y desplazamiento) que contienen el id como palabra de 32 bits: código que lo nombra."""
    pat = struct.pack("<I", ident)
    fuera = []
    for arbol in arboles:
        if not arbol.is_dir():
            continue
        for f in sorted(arbol.rglob("*")):
            if not f.is_file():
                continue
            d = f.read_bytes()
            i = d.find(pat)
            if i >= 0:
                fuera.append(f"{f.relative_to(ROOT)}@{i:#x}")
    if AVCAM.is_file():
        i = AVCAM.read_bytes().find(pat)
        if i >= 0:
            fuera.append(f"{AVCAM.relative_to(ROOT)}@{i:#x}")
    return fuera


def ids_pp() -> set[int]:
    return {i for fila in json.loads((ROOT / "analysis/gui/isp/pp_ids.json").read_text())["ids"] for i in fila}


def barrido(hueco=HUECO) -> dict[int, dict]:
    """Una fila por id candidato: tamaño y valor en cada volcado válido, literales y si es id de PP."""
    vols, pp = volcados_validos(), ids_pp()
    out = {}
    for ident in range(hueco[0], hueco[1] + 1):
        out[ident] = {"volcados": {p.name: (None if (v := pr.get(ident)) is None else [len(v), v.hex()])
                                   for p, pr in vols.items()},
                      "literales": literales(ident), "pp": ident in pp, "tomado": ident in TOMAADOS}
    return out


def libre(ident: int, vols: dict[Path, dict[int, bytes]] | None = None, pp: set[int] | None = None) -> tuple[bool, str]:
    """(apto, motivo): el id existe con 1 B a 0 en TODOS los volcados válidos, sin literales y fuera de PP."""
    vols = volcados_validos() if vols is None else vols
    pp = ids_pp() if pp is None else pp
    if not vols:
        return False, "sin volcados válidos"
    for p, pr in vols.items():
        v = pr.get(ident)
        if v is None:
            return False, f"no existe en {p.name}"
        if len(v) != 1 or v != b"\0":
            return False, f"en {p.name} es {len(v)} B = {v.hex()}"
    if ident in pp:
        return False, "es id de Picture Profile"
    if lit := literales(ident):
        return False, "literal en " + ", ".join(lit)
    return True, "1 B = 0 en todos los volcados, sin literales, fuera de PP"


def main(argv: list[str]) -> int:
    hueco = (int(argv[0], 0), int(argv[1], 0)) if len(argv) >= 2 else HUECO
    vols, pp = volcados_validos(), ids_pp()
    print(f"volcados válidos: {', '.join(sorted(p.name for p in vols)) or 'ninguno'}")
    print(f"{'id':>10} {'1 B=0':>6} {'lits':>5} {'PP':>3}  motivo")
    for ident in range(hueco[0], hueco[1] + 1):
        ok, por = libre(ident, vols, pp)
        print(f"{ident:#010x} {'sí' if ok else 'no':>6} {len(literales(ident)):>5} {'sí' if ident in pp else 'no':>3}  {por}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
