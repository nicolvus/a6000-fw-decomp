#!/usr/bin/env python3
"""Paquete = TAR_BASE (un CFW ya empaquetado, p. ej. el 4.22) con `nflasha3` (av-cam) y `nflasha15` (/usr) tomados de TAR_NUEVO y sus líneas de part_image.sum al día;
el resto de miembros (WBI/BIS, Darwin, DmmConfig, kemco…) queda como en la base. Audita: solo cambian esos tres miembros y `/bin/im.elf` es el de Sony.
Uso: reempaqueta_cfw.py TAR_BASE TAR_NUEVO SALIDA VERSION"""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[1])]
import build_package_wbi_propio as P
from e25_27 import build, sums, tarball


def main(base: Path, nuevo: Path, out: Path, version: str) -> Path:
    sb, sn = ({e.name: e.data for e in tarball.parse(d.read_bytes())[0]} for d in (base, nuevo))
    n3, n15 = P.N[3], P.N[15]
    sony = (P.FW / "firmware.tar_unpacked" / (n15 + "_unpacked_unpacked/bin/im.elf")).read_bytes()
    if P.im_elf(sn[n15]) != sony:
        raise ValueError("el nflasha15 nuevo debe llevar /bin/im.elf de Sony (con otro, el interruptor reabre la escalera)")
    psum = sb[build.PART_SUM].decode("ascii")
    for dev, k in ((3, n3), (15, n15)):
        psum, _ = sums.update(psum, f"dev/nflasha{dev}", sn[k])
    out.mkdir(parents=True, exist_ok=True)
    dat = P._empaqueta(base.read_bytes(), {n3: sn[n3], n15: sn[n15], build.PART_SUM: psum.encode("ascii")}, (3, 15), out, version)
    final = {e.name: e.data for e in tarball.parse((out / "firmware.tar").read_bytes())[0]}
    cambiados = sorted(k for k in sb if sb[k] != final.get(k))
    assert cambiados == sorted([n3, n15, build.PART_SUM]), cambiados
    assert set(final) == set(sb)
    return dat


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
