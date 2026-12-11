"""Separación de looks parecidos (`scripts/lut/diferencia_g97.py`): lineal, afín y con tope de deriva."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import cube_a6000 as C
import diferencia_g97 as D


def _looks():
    rng = np.random.default_rng(0)
    base = rng.random((300, 3)) * 0.8 + 0.1
    # tres looks casi iguales (desplazamientos de ~0,5 ΔE) y uno lejano
    Y0 = np.stack([base, base + [0.004, 0, -0.004], base + [-0.004, 0.004, 0], np.clip(base[:, ::-1], 0, 1)])
    return Y0


def test_pesos_separan_a_los_parecidos_y_dejan_al_lejano_en_paz():
    Y0 = _looks()
    W = D.pesos(Y0, min_de=3.0, tope=6.0)
    assert np.allclose(W.sum(1), 1) and np.allclose(W[3], np.eye(4)[3])
    d0, d1 = D.de_pares(Y0), D.de_pares(np.clip(np.tensordot(W, Y0, 1), 0, 1))
    assert d1[0, 1] > 2 * d0[0, 1] and d1[0, 2] > 2 * d0[0, 2]


def test_ningun_look_se_desplaza_mas_del_tope():
    Y0 = _looks()
    W = D.pesos(Y0, min_de=6.0, tope=1.5)
    Y = np.clip(np.tensordot(W, Y0, 1), 0, 1)
    assert all(float(C.de2000(Y[i], Y0[i]).mean()) <= 1.5 + 1e-6 for i in range(4))


def test_separa_bn_aleja_las_dos_curvas_y_las_deja_monotonas():
    x = np.linspace(0, 1, 1024)
    a, b = (x ** 0.95 * 1023).astype(np.uint16), (x ** 1.05 * 1023).astype(np.uint16)
    a2, b2 = D.separa_bn(a, b, 2.0)
    assert np.all(np.diff(a2.astype(int)) >= 0) and np.all(np.diff(b2.astype(int)) >= 0)
    assert np.abs(a2.astype(float) - b2).max() > 2.5 * np.abs(a.astype(float) - b).max()
