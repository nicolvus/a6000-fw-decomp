#!/usr/bin/env python3
"""Empaqueta una `nflasha15` nueva en un firmware.tar existente y genera FDAT/DAT (G08/G09). NO instala nada.

Pasos: sustituir `0700_part_image/dev/nflasha15` y su línea de `part_image.sum` (CRC-32 + tamaño) en el tar base → `fwtool`
(`e25_05.build_packages`) con la versión pedida (el actualizador solo acepta versiones mayores) → desempaquetar y comprobar que el
tar, el `nflasha15` y la suma verifican byte a byte.
Uso: build_package_nflasha15.py NFLASHA15_NUEVO SALIDA [--base-tar TAR] [--version 3.39] [--sin-wbi | --wbi base|drop|invl]
La base por defecto es el CFW 3.38 (`analysis/e25-27/artifacts-338/firmware.integrated.tar`: EFCS desactivado = electrónico).

**`nflasha5` (la cabecera de la WBI, D-11) es un miembro de tres estados:**
* `wbi="base"` (por omisión): se deja el `nflasha5` del tar base. En las bases de fábrica ese miembro son **42 293 120 B
  que empiezan por `WBI1`** (la WBI de la fábrica, `firmware/extracted/fw321/firmware.tar`): es una instantánea de RAM que
  **no** es la del `/usr` que lleva el paquete, así que reanudarla es el error de D-13.
* `wbi="drop"` (= `sin_wbi=True`): se quita el miembro y su línea de `part_image.sum` (**5 líneas** en vez de 6). El
  actualizador de Sony invalida la WBI por su cuenta (`ud_wbi_drop`, `us_mkfs.sh`) y arranca en frío, pero **quien escriba
  los miembros en la NAND sin el actualizador** (el emulador: `scripts/emu_pruebas/arranca_paquete.py`) deja la `WBI1`
  vieja en `nflasha5` y Loader3 la reanuda: medido el 11-12-2026, `LD3: Load Image WBI1 MODE#11 … 1006 sections,
  0xa5c5000 bytes` + `watchdog expired … resetting system` en bucle, sin blob `FILM` en 240 s (3 corridas).
* `wbi="invl"` (lo que hacen los paquetes de Sony, p. ej. `build/cfw435/final/package-4.35`): el miembro son **262 144 B
  (0x40000) = solo el sector de cabecera**, con la versión puesta en `invl`. Loader3 no reanuda nada, el arranque es en
  frío y funciona **igual con actualizador que sin él**. Es lo que pide el camino del emulador (`--solo-nflasha15` deja de
  hacer falta reinyectarlo: la base queda con `invl` para siempre).

`--funciones` (G125) se guarda en el `container.json` de la salida: es lo único que dice con qué pila se construyó
el `av-cam`, y sin ese dato `verifica` compara contra una pila que no es la del paquete (`aceptar.py` lo lee de ahí).
"""
import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from e25_05 import build_packages as B
from e25_27 import build, sums, tarball, tpzl

NFLASHA15 = "0700_part_image/dev/nflasha15"
NFLASHA5 = "0700_part_image/dev/nflasha5"  # WBI1: instantánea de RAM de Sony con el TOC y la caché del /usr de Sony (G11 §11)
NFLASHA5_ENTRY = "dev/nflasha5"
NFLASHA5_CABECERA = 0x40000     # lo único que escribe un paquete de Sony de `nflasha5`: el sector de cabecera (invl)
WBI_MODOS = ("base", "drop", "invl")
ENTRY = "dev/nflasha15"
FW = ROOT / "firmware/extracted/fw321"
DEFAULT_BASE = ROOT / "analysis/e25-27/artifacts-338/firmware.integrated.tar"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cabecera_invl(miembro: bytes) -> bytes:
    """`nflasha5` de 0x40000 B con la versión de la WBI puesta en `invl` (lo que escribe un paquete de Sony).

    Solo se tocan los 4 primeros bytes (`WBI1`/`WBI0`/`prof` → `invl`); el resto de la cabecera del tar base se
    conserva. Loader3 decide por esos 4 bytes si reanuda la WBI o arranca en frío (`g22-wbi-loader3.md` §53-71);
    el resto de campos de la cabecera no se interpretan cuando la versión es `invl` (NO_VERIFICADO: se conservan
    los del tar base, no se sintetizan).
    """
    if len(miembro) < NFLASHA5_CABECERA:
        raise ValueError(f"el `nflasha5` del tar base son {len(miembro)} B: no llega a los {NFLASHA5_CABECERA:#x} "
                         f"de la cabecera que escribe un paquete de Sony")
    return b"invl" + bytes(miembro[4:NFLASHA5_CABECERA])


def main(new15: Path, out: Path, base_tar: Path, version: str, darwin_v3: bool = False, sin_wbi: bool = False,
         funciones: str | None = None, wbi: str = "base") -> dict:
    out.mkdir(parents=True, exist_ok=True)
    blob, base = new15.read_bytes(), base_tar.read_bytes()
    modo_wbi = "drop" if sin_wbi else wbi
    if modo_wbi not in WBI_MODOS:
        raise ValueError(f"wbi={wbi!r}: no está en {WBI_MODOS}")
    entries, _ = tarball.parse(base)
    members = {e.name: e.data for e in entries}
    part_sum, detail = sums.update(members[build.PART_SUM].decode("ascii"), ENTRY, blob)
    assert sums.verify(part_sum, ENTRY, blob)
    invl, detalle5 = None, None
    if modo_wbi == "drop":  # sin nflasha5 el WBI queda invalidado por ud_wbi_drop (us_mkfs.sh) y Loader3 arranca en frío
        lines = part_sum.splitlines(keepends=True)
        part_sum = "".join(ln for ln in lines if not ln.rstrip().endswith("," + NFLASHA5_ENTRY + ","))
        assert len(part_sum.splitlines()) == len(lines) - 1, "falta la línea de dev/nflasha5"
    elif modo_wbi == "invl":    # la cabecera `invl`: arranque en frío también sin actualizador (arranca_paquete.py)
        invl = cabecera_invl(members[NFLASHA5])
        part_sum, detalle5 = sums.update(part_sum, NFLASHA5_ENTRY, invl)
        assert sums.verify(part_sum, NFLASHA5_ENTRY, invl)
    repl: dict[str, bytes | None] = {NFLASHA15: blob, build.PART_SUM: part_sum.encode("ascii")}
    if modo_wbi == "drop":
        repl[NFLASHA5] = None
    elif invl is not None:
        repl[NFLASHA5] = invl
    if darwin_v3:  # R82/R83: tabla EFCS por velocidad en Darwin (neutra con la tabla NVRAM a ceros)
        core, _ = build.efcs_tabla_diff(members[build.DARWIN_CORE])
        dsum, _ = build._sum_text_with_core(members[build.DARWIN_SUM].decode("ascii"), core)
        repl |= {build.DARWIN_CORE: core, build.DARWIN_SUM: dsum.encode("ascii")}
    tar_bytes, _ = tarball.rebuild(base, repl)
    tar_path = out / "firmware.tar"
    tar_path.write_bytes(tar_bytes)
    cfg = out / f"config-{version.replace('.', '')}.yaml"
    cfg.write_text(build._config_text((FW / "config.yaml").read_text(), version), encoding="utf-8")
    pkg = out / f"package-{version}"
    pkg.mkdir(exist_ok=True)
    B.pack(cfg, tar_path, FW / "updater.img", pkg)
    header = B.header_of(pkg / "firmware_packed.fdat")
    assert header["version"] == version and header["model"] == f"0x{build.MODEL:08x}", header
    with tempfile.TemporaryDirectory() as tmp:
        B.unpack(pkg / "firmware_packed.dat", Path(tmp))
        got = (Path(tmp) / "firmware.tar").read_bytes()
        assert sha(got) == sha(tar_bytes), "el tar extraído no coincide"
        got_members = {e.name: e.data for e in tarball.parse(got)[0]}
        assert all(got_members.get(k) == v for k, v in repl.items()) and got_members[NFLASHA15] == blob and sums.verify(got_members[build.PART_SUM].decode("ascii"), ENTRY, blob)
        if invl is not None:
            assert sums.verify(got_members[build.PART_SUM].decode("ascii"), NFLASHA5_ENTRY, invl)
        assert tpzl.TpzlImage.parse(got_members[NFLASHA15]).decompressed()[1080:1082] == b"\x53\xef"  # firma ext2 (superbloque)
        for name, data in members.items():  # el resto de miembros, intacto
            if name not in repl:
                assert got_members[name] == data, name
    B.package_checksums(pkg)
    result = {"version": version, "funciones": funciones, "darwin_v3": darwin_v3, "sin_wbi": modo_wbi == "drop", "wbi": modo_wbi, "base_tar": str(base_tar), "tar_sha256": sha(tar_bytes), "part_sum_linea": detail["line_after"], "nflasha5_linea": (detalle5 or {}).get("line_after"),
              "dat": str(pkg / "firmware_packed.dat"), "dat_sha256": B.sha256(pkg / "firmware_packed.dat"),
              "estado": "CONSTRUIDO OFFLINE — INSTALACIÓN NO AUTORIZADA"}
    (out / "container.json").write_text(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("nflasha15", type=Path)
    ap.add_argument("salida", type=Path)
    ap.add_argument("--base-tar", type=Path, default=DEFAULT_BASE)
    ap.add_argument("--version", default="3.39")
    ap.add_argument("--darwin-v3", action="store_true", help="añade el parche EFCS v3 de Darwin (R82, commit 20b33eed)")
    ap.add_argument("--sin-wbi", action="store_true", help="quita nflasha5 (WBI de Sony) para forzar arranque en frío (G11 §11)")
    ap.add_argument("--wbi", choices=WBI_MODOS, default="base",
                    help="qué hace el paquete con nflasha5: base (dejarlo), drop (=--sin-wbi) o invl (cabecera 0x40000 B, "
                         "como los paquetes de Sony: arranque en frío también sin actualizador)")
    ap.add_argument("--funciones", help="G125: el --funciones con el que se construyó el av-cam (va al container.json)")
    a = ap.parse_args()
    print(json.dumps(main(a.nflasha15, a.salida, a.base_tar, a.version, a.darwin_v3, a.sin_wbi, a.funciones, a.wbi), indent=1))
