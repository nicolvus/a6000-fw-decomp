#!/usr/bin/env python3
"""G57 / F2 — paquete CFW 4.28 de Focus Bracket para el emulador: `build_cfw_film` tal cual **más** el parche de serie en `libObj`.

No modifica `scripts/gui/build_cfw_film.py` (es de SA-6): reproduce su `main()` llamando a sus propias piezas y, entre `build_files` y
`build_nflasha15`, aplica `focus_bracket_serie.apply_bytes` sobre el `lib/libObj.so` ya parcheado por PP/eco. Uso:

    $P scripts/g57/construye_cfw428_fb.py build/cfw428-SA2 --funciones film,pp,exfine,nr,fb
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/g57"), str(ROOT / "scripts/lut")]
import build_cfw_film as F
import focus_bracket_serie as FB


def main(out: Path, version: str, funciones: frozenset[str]) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    files = F.build_files(out, F.LOOKS, False, 99, funciones)      # aquí ya corren `ajustes_fb()` (ids de Backup) y el av-cam no
    libobj = files / "lib/libObj.so"
    libobj.write_bytes(FB.apply_bytes(libobj.read_bytes()))         # motor de la serie (libObj)
    nf15 = out / f"nflasha15-{version.replace('.', '')}.bin"
    rep15 = F.build_nflasha15.main(F.C.DEV_A / "nflasha15", files, nf15)
    base = out / "base-film.tar"
    rep_base = F.build_base_pp.main(F.C.BASE_TAR, base, bionz=F.bionz_de(funciones))
    res = F.build_package_nflasha15.main(nf15, out / f"pkg-{version}", base, version, darwin_v3=True, sin_wbi=True,
                                         funciones=",".join(sorted(funciones)))
    (out / "build-nflasha15.json").write_text(json.dumps(rep15, indent=1))
    (out / "build-base.json").write_text(json.dumps(rep_base, indent=1))
    res["libobj_serie"] = {"cueva": hex(FB.CAVE), "celda": hex(FB.CELDA), "espera_ms": FB.ESPERA_MS}
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", type=Path)
    ap.add_argument("--version", default="4.28")
    ap.add_argument("--funciones", default="film,pp,exfine,nr,fb")
    a = ap.parse_args()
    print(json.dumps(main(a.salida, a.version, frozenset(x for x in a.funciones.split(",") if x)), indent=1))
