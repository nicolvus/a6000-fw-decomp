#!/usr/bin/env python3
"""Paquete = TAR_BASE con solo `nflasha3` (av-cam) tomado de TAR_NUEVO y su línea de part_image.sum al día. Uso: reempaqueta_nflasha3.py TAR_BASE TAR_NUEVO SALIDA VERSION
(FN-PP-1: la 4.22 es la 4.21 con el av-cam sin el solape de la copia W de PP con la zona de Film)."""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[1])]
import build_package_wbi_propio as P
from e25_27 import build, sums, tarball


def main(base: Path, nuevo: Path, out: Path, version: str) -> None:
    sb, sn = ({e.name: e.data for e in tarball.parse(d.read_bytes())[0]} for d in (base, nuevo))
    n3 = P.N[3]
    psum, _ = sums.update(sb[build.PART_SUM].decode("ascii"), "dev/nflasha3", sn[n3])
    out.mkdir(parents=True, exist_ok=True)
    P._empaqueta(base.read_bytes(), {n3: sn[n3], build.PART_SUM: psum.encode("ascii")}, (3,), out, version)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
