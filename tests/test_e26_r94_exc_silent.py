"""E26-R94-EXC-SILENT: la regla de Silent en las dos evaluadoras de ExcMgr y su factor de inhibición (libObj/libSysDef 3.21)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/gui"))
import exc_silent as E

LONG_NR, NR_OFF, NR_NORM = 0x95A4, 0xD6, 0xD7


def test_silent_on_fuerza_nr_larga_off_en_ambas_evaluadoras() -> None:
    d = E.LIB.read_bytes()
    for f0, f1 in E.EVALUADORAS:
        ev = E.Evaluadora(d, f0, f1)
        assert ev(E.SILENT, E.ON, LONG_NR, NR_NORM) == (0x38, 1, NR_OFF)       # excluido, fuerza OFF
        assert ev(E.SILENT, E.OFF, LONG_NR, NR_NORM)[1] == 0xFFFFFFFF          # Silent OFF no impone nada
        assert not ev.fuera
    ev = E.Evaluadora(d, *E.EVALUADORAS[0])
    assert ev(0x9533, 0x5A, 0x9963, -1)[1:] == (1, 0x42D)                      # control positivo: EZOOM OFF fuerza Zoom Drive OFF


def test_factor_de_silent_on_y_sus_features() -> None:
    r = E.inhibiciones()
    assert r["SILENT_ON"] == {"factor": "0xa83", "features": ["0x16", "0x146", "0x148"]}
    assert r["SILENT_OFF"] == {"factor": "0xa82", "features": ["0x16"]}
