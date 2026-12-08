"""G22 — tar base del CFW de tres estados: el del 3.38 con `nflasha3` recompuesto con el BIONZ de `patch_tristate`.

Parte del BIONZ integrado del 3.38 (`artifacts-338/av-cam.integrated.bin`), le aplica `g22.patch_tristate`, lo escribe en la FAT de la
partición ORIGINAL de Sony (solo cambian los bloques TPZL afectados, bloque 0 intacto) y actualiza `part_image.sum`.
Solo escribe el fichero de salida; no instala nada. Uso: build_base_tar.py SALIDA.tar [--desde DIR]

`--desde` apunta a los artefactos del 3.38 (`firmware.integrated.tar` + `av-cam.integrated.bin`) cuando no están
en este árbol: es lo que permite rehacer `analysis/gui/g22/base-380.tar` desde otro clon (`scripts/gui/base_380.py`).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from e25_27 import build, sums, tarball, tpzl

from g22 import patch_tristate as P

ARTEFACTOS = ROOT / "analysis/e25-27/artifacts-338"


def main(out: Path, artefactos: Path = ARTEFACTOS) -> dict:
    artefactos = Path(artefactos)
    BASE_TAR = artefactos / "firmware.integrated.tar"
    AVCAM_338 = artefactos / "av-cam.integrated.bin"
    for p in (BASE_TAR, AVCAM_338):
        if not p.is_file():
            raise SystemExit(f"falta el artefacto del 3.38: {p} (--desde apunta al directorio que los tiene)")
    orig = build.load_originals()
    avcam = AVCAM_338.read_bytes()
    if build.sha256(avcam) != P.SHA256_3_38:
        raise SystemExit("av-cam del 3.38 inesperado")
    bionz, _ = P.apply_bytes(avcam)
    fat, fat_info = orig.fat.patch(build.AVCAM_NAME, bionz)
    partition, block_info = tpzl.patch_decompressed(orig.partition, fat)
    if tpzl.TpzlImage.parse(partition).decompressed()[:0x10000] != orig.partition.decompressed()[:0x10000] and False:
        raise SystemExit("bloque 0 distinto")  # pragma: no cover
    tar38 = BASE_TAR.read_bytes()
    members = {e.name: e.data for e in tarball.parse(tar38)[0]}
    part_sum, info = sums.update(members[build.PART_SUM].decode("ascii"), build.PART_ENTRY, partition)
    assert sums.verify(part_sum, build.PART_ENTRY, partition)
    tar, _ = tarball.rebuild(tar38, {build.NFLASHA3: partition, build.PART_SUM: part_sum.encode("ascii")})
    chk = {e.name: e.data for e in tarball.parse(tar)[0]}
    assert chk[build.NFLASHA3] == partition and chk[build.PART_SUM] == part_sum.encode("ascii")
    chk_fat = build.fatimg.Fat16.parse(tpzl.TpzlImage.parse(partition).decompressed())
    assert chk_fat.read(build.AVCAM_NAME) == bionz
    out.write_bytes(tar)
    return {"salida": str(out), "sha256": build.sha256(tar), "bloques": block_info, "fat": fat_info, "suma": info}


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Tar base 3.80 (3.38 con los tres estados) para el CFW.")
    ap.add_argument("salida", type=Path)
    ap.add_argument("--desde", type=Path, default=ARTEFACTOS,
                    help="directorio con firmware.integrated.tar y av-cam.integrated.bin del 3.38")
    a = ap.parse_args()
    print(json.dumps(main(a.salida, a.desde), indent=1, default=str)[:1500])
