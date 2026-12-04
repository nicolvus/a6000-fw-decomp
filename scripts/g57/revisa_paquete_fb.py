#!/usr/bin/env python3
"""Comprueba el paquete 4.28 de Focus Bracket: los ganchos y las cuevas del motor de serie **byte a byte** contra lo que genera
`focus_bracket_serie.piezas()` sobre el `libObj.so` original, el gancho de `av-cam`, el id del Backup que lee la cueva y los hashes de los miembros.

Uso: $P scripts/g57/revisa_paquete_fb.py build/cfw428-SA2/pkg-4.28"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/g22"), str(ROOT / "scripts/g57"), str(ROOT / "scripts/lut")]
import build_cfw_film as BF
import focus_bracket_patch as A
import focus_bracket_serie as F
import reempaqueta_cfw as R
from e25_27 import build as B
from e25_27 import fatimg, tarball, tpzl

N3, N15 = "0700_part_image/dev/nflasha3", "0700_part_image/dev/nflasha15"


def main(pkg: Path) -> dict:
    BF._reubica_fb()                                          # las cuevas de av-cam viven en ZONA_G18 en esta build (SA-6)
    tar = pkg / "firmware.tar"
    m = {e.name: e.data for e in tarball.parse(tar.read_bytes())[0]}
    lib = R.fichero(m[N15], "lib/libObj.so")                 # /usr es ext2: se lee con debugfs, como reempaqueta_cfw
    avcam = fatimg.Fat16.parse(tpzl.TpzlImage.parse(m[N3]).decompressed()).read("av-cam.bin")
    r = {
        "miembros": sorted(m),
        "libObj": {"sha256": hashlib.sha256(lib).hexdigest(), "bytes": len(lib)},
        "avcam": {"sha256": hashlib.sha256(avcam).hexdigest(), "bytes": len(avcam)},
        "nflasha15_sha256": hashlib.sha256(m[N15]).hexdigest(),
        "nflasha3_sha256": hashlib.sha256(m[N3]).hexdigest(),
        B.PART_SUM: hashlib.sha256(m.get(B.PART_SUM, b"")).hexdigest(),
    }
    orig = F.SRC.read_bytes()
    piezas = F.piezas()                                      # {VA: código} tal y como las coloca el constructor
    r["ganchos_serie"] = {hex(a): lib[a:a + 4].hex() == F.bl(a, F.CAVE).hex() for a, _ in F.DISPARO}
    r["gancho_toma"] = lib[F.TOMA[0]:F.TOMA[0] + 4] == F.bl(F.TOMA[0], F.TOMA_VA())
    r["cuevas_byte_a_byte"] = {hex(va): lib[va:va + len(code)] == code for va, code in piezas.items()}
    r["cuevas_hashes"] = {hex(va): {"sha256": hashlib.sha256(code).hexdigest(), "bytes": len(code)}
                          for va, code in piezas.items()}
    r["cueva_ajena_al_original"] = all(orig[va:va + len(code)] != code for va, code in piezas.items())
    r["bytes_distintos_del_321"] = sum(1 for a, b in zip(orig, lib) if a != b)   # informativo: incluye PP/eco de la base
    # Desensamblado de los tres sitios: la rama tiene que ir a la cueva, no a la función de fábrica.
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    r["desensamblado"] = {}
    for sitio in [a for a, _ in F.DISPARO] + [F.TOMA[0]] + sorted(piezas):
        txt = next((f"{i.mnemonic} {i.op_str}" for i in md.disasm(lib[sitio:sitio + 4], sitio)), "?")
        r["desensamblado"][hex(sitio)] = txt
    # El `libObj.so` que viaja en `nflasha15` tiene que ser exactamente el que dejó el constructor en `files/lib/`.
    staged = ROOT / "build/cfw428-SA2/files/lib/libObj.so"
    r["packet_igual_al_staged"] = staged.exists() and staged.read_bytes() == lib
    r["gancho_avcam"] = avcam[A.GANCHO - A.BASE:A.GANCHO - A.BASE + 4].hex() == A.bl(A.GANCHO, A.ENVOLTORIO).hex()
    r["movimiento_avcam"] = any(avcam[A.CAVE - A.BASE:A.CAVE_END - A.BASE])
    # La otra mitad del parche (av-cam): cueva y envoltorio byte a byte contra lo que genera el constructor, y los ids que lee dentro.
    piezas_av = {"cave": (A.CAVE, A.cave_bytes()), "envoltorio": (A.ENVOLTORIO, A.envoltorio_bytes())}
    r["avcam_byte_a_byte"] = {k: avcam[va - A.BASE:va - A.BASE + len(c)] == c for k, (va, c) in piezas_av.items()}
    r["avcam_hashes"] = {k: {"va": hex(va), "bytes": len(c), "sha256": hashlib.sha256(c).hexdigest()}
                         for k, (va, c) in piezas_av.items()}
    md_av = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    ids = []
    for i in md_av.disasm(avcam[A.CAVE - A.BASE:A.CAVE - A.BASE + len(piezas_av["cave"][1])], A.CAVE):
        if i.mnemonic in ("movw", "movt") and "r0" in i.op_str:
            ids.append(i.op_str)
    r["avcam_ids"] = ids[:6]
    r["avcam_lee_los_ids_del_cfw"] = ids[:4] == ["r0, #0x20e", "r0, #0x107", "r0, #0x20f", "r0, #0x107"]
    # Las tablas de `cfw.leer_asm` van como `.short` seguidos: N = 0/3/5/10/15/20/30 y paso = 4/16/64 (Fino/Medio/Grueso).
    tabla = lambda vs: b"".join(struct.pack("<H", v) for v in vs)
    cave_av = piezas_av["cave"][1]
    r["avcam_tablas"] = {"n": tabla((0, 3, 5, 10, 15, 20, 30)) in cave_av,
                         "paso": tabla((4, 16, 64)) in cave_av}
    r["avcam_mueve_el_enfoque"] = any(
        i.mnemonic == "bl" and i.op_str == f"#{A.MOVER:#x}"
        for i in md_av.disasm(avcam[A.CAVE - A.BASE:A.CAVE - A.BASE + len(piezas_av["cave"][1])], A.CAVE))
    r["todo_ok"] = (all(r["ganchos_serie"].values()) and r["gancho_toma"] and all(r["cuevas_byte_a_byte"].values())
                    and r["cueva_ajena_al_original"] and r["packet_igual_al_staged"]
                    and r["gancho_avcam"] and r["movimiento_avcam"] and all(r["avcam_byte_a_byte"].values())
                    and r["avcam_lee_los_ids_del_cfw"] and r["avcam_mueve_el_enfoque"]
                    and all(r["avcam_tablas"].values()))
    return r


if __name__ == "__main__":
    res = main(Path(sys.argv[1]))
    (Path(sys.argv[1]) / "revisa-fb.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in res.items() if k != "miembros"}, indent=1, ensure_ascii=False))
    raise SystemExit(0 if res["todo_ok"] else 1)
