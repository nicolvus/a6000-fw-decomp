"""E26-R94-EXC-SILENT: la regla de Silent en las dos evaluadoras de ExcMgr y su factor de inhibición (libObj/libSysDef 3.21)."""
import io
import struct
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile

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


def test_features_de_silent_son_la_nr_larga() -> None:
    """0x146 = fila «Long Exposure NR» (descriptor del pid 0x1b); 0x148 = su opción On (isValueGrayedOut(0) → isInhOn(0x148))."""
    vu = (E.LIB.parent / "viewUnified2.so").read_bytes()
    segs = [(s["p_vaddr"], s["p_offset"], s["p_filesz"]) for s in ELFFile(io.BytesIO(vu)).iter_segments() if s["p_type"] == "PT_LOAD"]
    off = lambda va: next(o + va - v for v, o, n in segs if v <= va < v + n)
    w = lambda va: struct.unpack_from("<I", vu, off(va))[0]
    desc = w(0x4457D4 + 4 * 0x1B)
    n = w(desc + 0x14) & 0xFF
    assert n == 1 and w(w(desc + 8)) == 0x146
    pdm = (E.LIB.parent / "cmn_view_processDataMgr.so").read_bytes()
    assert pdm[0x6949C:0x694A0] == bytes.fromhex("4ff4a472")  # mov.w r2, #0x148 antes de WrapperSettingUtil::isInhOn
