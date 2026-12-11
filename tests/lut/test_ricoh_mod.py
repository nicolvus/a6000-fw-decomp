"""Looks de bonyback1/sony-pmca-ricoh-mod (`scripts/lut/aplica_ricoh_mod.py`)."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut")]
CLON = ROOT / "references/external/sony-pmca-ricoh-mod"
pytestmark = pytest.mark.skipif(not (CLON / "GR3-P-V3 Plady.cube").is_file(), reason="falta references/external/sony-pmca-ricoh-mod (f3b6645)")


def test_los_cinco_presets_son_gamma_de_1024_y_matriz_con_filas_de_1024():
    import aplica_ricoh_mod as R
    p = R.presets()
    assert [n for n, _, _ in p][:2] == ["Ricoh Positive Film", "Ricoh Negative Film"] and len(p) == 5
    for _, g, m in p:
        assert g.shape == (1024,) and g.min() >= 0 and g.max() <= 1023 and np.all(np.diff(g) >= -2)
        assert m.shape == (3, 3) and np.all(m.sum(1) == 1024)


def test_aplica_mod_con_gamma_identidad_y_matriz_identidad_no_cambia_la_imagen():
    import aplica_ricoh_mod as R
    x = np.random.default_rng(0).random((50, 3))
    assert np.allclose(R.aplica_mod(np.arange(1024), np.eye(3) * 1024, x), x, atol=1 / 1023)
