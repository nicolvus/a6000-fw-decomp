"""OG-BOOT, por bytes: la pila del 4.28 **con** OpenGate no pisa los ganchos ni las cuevas de OpenGate.

`docs/PENDIENTES.md` (OG-BOOT) dejó abiertas dos causas: colisión de cuevas en `ZONA_G18` y reentrancia de
`Backup_read`. Esta prueba cierra la primera por bytes: aplica la pila en el orden de
`build_cfw_film.bionz_de` sobre la base 3.80 real y exige que, **desde que se aplica OpenGate**, sigan ahí
sus dos ganchos después de cada etapa y, al final, sus dos cuevas completas. Si un parche posterior los
pisara, la prueba dice cuál.

La base (`analysis/gui/g22/base-380.tar`, 212 MB) no se versiona: sin ella la prueba se omite.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/gui"), str(RAIZ / "scripts/lut"),
                str(RAIZ / "scripts/e25_27"), str(RAIZ / "scripts/g57")]
BASE = RAIZ / "analysis/gui/g22/base-380.tar"

import build_base_pp
import fatimg
import film_patch
import focus_bracket_patch
import iso_avcam_patch
import min_ss_patch
import nr_avcam_patch
import og_avcam_patch as OG
import tpzl
import verifica_cfw428 as V

import build


@pytest.mark.skipif(not BASE.is_file(), reason="falta analysis/gui/g22/base-380.tar (base 3.80, no versionada)")
def test_la_pila_con_opengate_conserva_ganchos_y_cuevas():
    mf = V.miembros(BASE)
    n3 = mf[next(k for k in mf if k.endswith("nflasha3"))]
    d = fatimg.Fat16.parse(tpzl.TpzlImage.parse(n3).decompressed(workers=1)).read(build.AVCAM_NAME)

    etapas = (("pp", build_base_pp.bionz_cfw),
              ("film", film_patch.apply_bytes),
              ("iso", iso_avcam_patch.apply_bytes),
              ("og", OG.apply_bytes),
              ("nr", lambda x: nr_avcam_patch.apply_bytes(x)[0]),
              ("fb", focus_bracket_patch.apply_bytes),
              ("minss", min_ss_patch.apply_bytes))
    aplicado = False
    for nombre, fn in etapas:
        d = fn(d)
        aplicado = aplicado or nombre == "og"
        if not aplicado:
            continue
        for va, _orig, nuevo in OG.sitios():
            assert nuevo in d, f"tras «{nombre}» ya no está el gancho de OpenGate en {va:#x}"
    for va, cueva in OG.cuevas():
        assert cueva in d, f"la cueva de OpenGate en {va:#x} no está intacta"
