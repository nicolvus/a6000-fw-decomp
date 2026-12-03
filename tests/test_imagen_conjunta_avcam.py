"""Imagen conjunta de av-cam: los parches de Film, NR, ISO y objetivos no se pisan entre sí (PP/monocromo ocupa 0x43FB7400…0x43FB8EE0 y es excluyente con Film)."""
import itertools
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut"), str(ROOT / "scripts")]
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
pytestmark = pytest.mark.skipif(not AVCAM.is_file(), reason="falta av-cam.bin")


def test_film_nr_iso_og_sin_solapes_y_se_aplican_en_cadena():
    import film_patch as F
    import iso_avcam_patch as I
    import nr_avcam_patch as N
    import og_avcam_patch as O
    base = AVCAM.read_bytes()
    parches = {"film": F.apply_bytes, "nr": lambda d: N.apply_bytes(d)[0], "iso": I.apply_bytes, "og": O.apply_bytes}
    tocados = {}
    for k, f in parches.items():
        o = f(base)
        tocados[k] = {i for i, (a, b) in enumerate(zip(base, o)) if a != b}
    for a, b in itertools.combinations(tocados, 2):
        assert not tocados[a] & tocados[b], (a, b)
    cadena = base
    for f in parches.values():
        cadena = f(cadena)
    assert {i for i, (a, b) in enumerate(zip(base, cadena)) if a != b} == set().union(*tocados.values())
