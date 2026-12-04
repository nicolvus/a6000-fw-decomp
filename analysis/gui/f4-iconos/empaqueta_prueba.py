"""F4/ICON-1 — empaquetado de prueba para el emulador: base 4.25 + `nflasha3`/`nflasha15` de la build con iconos.

Es `reempaqueta_cfw.main` sin el veto de CAM-394 (que solo se relaja con la aprobación del emulador, ver el informe). Sirve para llevar el `.uxc`
con iconos a la NAND emulada; **no** produce un paquete para la cámara.

Uso: empaqueta_prueba.py TAR_BASE TAR_NUEVO SALIDA VERSION
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ / "scripts/gui"), str(RAIZ / "scripts")]
import build_package_wbi_propio as P
from e25_27 import build, sums, tarball


def main(base: Path, nuevo: Path, out: Path, version: str) -> Path:
    sb, sn = ({e.name: e.data for e in tarball.parse(d.read_bytes())[0]} for d in (base, nuevo))
    n3, n15 = P.N[3], P.N[15]
    sony = (P.FW / "firmware.tar_unpacked" / (n15 + "_unpacked_unpacked/bin/im.elf")).read_bytes()
    assert P.im_elf(sn[n15]) == sony, "el nflasha15 nuevo debe llevar /bin/im.elf de Sony"
    psum = sb[build.PART_SUM].decode("ascii")
    for dev, k in ((3, n3), (15, n15)):
        psum, _ = sums.update(psum, f"dev/nflasha{dev}", sn[k])
    out.mkdir(parents=True, exist_ok=True)
    dat = P._empaqueta(base.read_bytes(), {n3: sn[n3], n15: sn[n15], build.PART_SUM: psum.encode("ascii")}, (3, 15), out, version)
    final = {e.name: e.data for e in tarball.parse((out / "firmware.tar").read_bytes())[0]}
    cambiados = sorted(k for k in sb if sb[k] != final.get(k))
    assert set(cambiados) <= {n3, n15, build.PART_SUM} and n15 in cambiados, cambiados
    assert set(final) == set(sb)
    print("tar", (out / "firmware.tar").stat().st_size, "dat", dat)
    return dat


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
