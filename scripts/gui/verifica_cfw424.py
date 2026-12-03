#!/usr/bin/env python3
"""Verifica un paquete CFW (4.25) contra su base 4.22 y contra los parches que debe llevar: solo cambian nflasha3, nflasha15 y part_image.sum; el av-cam final trae
cada parche (Film, NR, Focus Bracket) byte a byte, sin solapes entre ellos, y no trae el núcleo ISO (bucle de reinicios de G105-B). Uso: verifica_cfw424.py TAR_FINAL TAR_BASE_4_22 → JSON, sale 1 si falla."""
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for d in ("scripts/gui", "scripts", "scripts/lut", "scripts/g57"):
    sys.path.insert(0, str(ROOT / d))
import build_cfw_completo as C
import build_cfw_film as F
from e25_27 import build, fatimg, tarball, tpzl


def miembros(tar: Path) -> dict[str, bytes]:
    return {e.name: e.data for e in tarball.parse(tar.read_bytes())[0]}


def avcam(n3: bytes) -> bytes:
    return fatimg.Fat16.parse(tpzl.TpzlImage.parse(n3).decompressed()).read(build.AVCAM_NAME)


def main(final: Path, base422: Path) -> dict:
    mf, mb = miembros(final), miembros(base422)
    n3, n15 = build.NFLASHA3, "0700_part_image/dev/nflasha15"
    r = {"miembros_cambiados": sorted(k for k in mb if mb[k] != mf.get(k)), "miembros_igual_conjunto": set(mf) == set(mb)}
    cfg_f = [k for k in mf if k.endswith(".yaml")]
    nuevo, previo = avcam(mf[n3]), avcam(mb[n3])
    orig = avcam(miembros(C.BASE_TAR)[n3])
    F._reubica_fb()
    parches = {"film": F.film_patch.apply_bytes, "nr": lambda d: F.nr_avcam_patch.apply_bytes(d)[0], "fb": F.focus_bracket_patch.apply_bytes}
    toc = {}
    for k, f in parches.items():
        o = f(orig)
        toc[k] = {i for i, (a, b) in enumerate(zip(orig, o)) if a != b}
        r[f"avcam.{k}.bytes_en_el_paquete"] = all(nuevo[i] == o[i] for i in toc[k])
        r[f"avcam.{k}.ausente_en_la_4_22"] = any(previo[i] != o[i] for i in toc[k]) if k in ("nr", "fb") else None
    iso = F.iso_avcam_patch.apply_bytes(orig)
    r["avcam.sin_nucleo_iso"] = not all(nuevo[i] == iso[i] for i, (a, b) in enumerate(zip(orig, iso)) if a != b)   # G105-B: bucle de reinicios al arrancar
    r["avcam.sin_solapes"] = all(not toc[a] & toc[b] for a, b in itertools.combinations(toc, 2))
    r["avcam.bytes_cambiados_vs_4_22"] = sum(1 for a, b in zip(previo, nuevo) if a != b)
    r["avcam.mismo_tamano"] = len(nuevo) == len(previo)
    ok = [v for k, v in r.items() if k.startswith("avcam.") and isinstance(v, bool)]
    r["todo_ok"] = all(v for v in ok) and r["miembros_igual_conjunto"] and r["miembros_cambiados"] == sorted([n3, n15, build.PART_SUM])
    return r


if __name__ == "__main__":
    res = main(Path(sys.argv[1]), Path(sys.argv[2]))
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["todo_ok"] else 1)
