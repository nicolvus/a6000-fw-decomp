"""FN-PP-1: el Action y el Cmp REALES de Picture Profile de la libObj del CFW (Unicorn) con NVRAM de fábrica: cada perfil sale y se confirma igual."""
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "build/cfw_film415/files/lib/libObj.so"
pytest.importorskip("unicorn")
pytestmark = pytest.mark.skipif(not LIB.is_file(), reason="falta build/cfw_film415")
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
from g22.sim.armlib import Lib, Machine  # noqa: E402
import pp_factory  # noqa: E402

BASE = 0x20000000
IDS = json.loads((ROOT / "analysis/gui/isp/pp_ids.json").read_text())["ids"]
IDMAP = {x: (p, i) for p, r in enumerate(IDS) for i, x in enumerate(r)}


@pytest.fixture(scope="module")
def sim():
    m = Machine()
    m.automap = True
    Lib(m, LIB.read_bytes(), BASE)
    this = m.alloc(0x3000)
    m.call(BASE + 0x4A9A56, this)
    st = {"req": 0, "sent": [], "sets": [], "P": 0, "vals": {}}
    ov, A = m.overrides, lambda x: (BASE + x) & ~1
    for f in (0x4DF3B4, 0x4DF2C2, 0x4DF2EA, 0x4DF26A, 0x4DF27C, 0x42ABCC, 0x42ABA8, 0x44A284, 0x449E48, 0x4A5914):
        ov[A(f)] = lambda mm: 0
    ov[A(0x42067C)] = lambda mm: 1
    ov[A(0x13200A)] = lambda mm: 0xD00D0000
    ov[A(0x4BCC54)] = lambda mm: st["sent"].append(mm.reg(1)) or 0

    def getparam(mm):
        if mm.reg(1) == 0x274:
            mm.uc.mem_write(mm.reg(2), struct.pack("<I", st["req"]))
            return 0
        return 1

    keys = {m.u32(this + 0x3EC + 4 * i): i for i in range(31)}

    def getter(mm):
        i = keys.get(mm.reg(1))
        if i is None or not st["vals"][i][0]:
            return 1
        mm.uc.mem_write(mm.reg(2), struct.pack("<I", st["vals"][i][1]))
        return 0

    ov[A(0x42AC00)] = getparam
    for f in (0x449FA8, 0x449F78, 0x449EE8, 0x449EB8):
        ov[A(f)] = getter
    ov[A(0x44A1A8)] = lambda mm: mm.uc.mem_write(mm.reg(1), struct.pack("<I", st["P"])) or 0
    ov[A(0x4A5836)] = lambda mm: st["sets"].append(mm.reg(0))
    ov[A(0x4A58EA)] = lambda mm: st["sets"].append(mm.reg(0))
    m.handlers["BackupManager::Bkup_Read(int, void*)"] = lambda mm: (
        mm.uc.mem_write(mm.reg(1), bytes([pp_factory.perfil(IDMAP[mm.reg(0)][0])[IDMAP[mm.reg(0)][1]] & 0xFF]))
        if mm.reg(0) in IDMAP else mm.uc.mem_write(mm.reg(1), bytes([st["P"]]))) and 0
    return m, this, st


@pytest.mark.parametrize("p", range(11))
def test_action_y_cmp_de_cada_perfil(sim, p):
    m, this, st = sim
    st.update(req=p, P=p, sent=[], sets=[])
    m.call(BASE + 0x4C0A78, this, 0x7E000000)
    assert st["sent"], f"PP{p + 1}: el Action no envía la orden"
    assert m.u32(this + 0x274) == p
    for i in range(31):
        buf = m.alloc(16)
        st["vals"][i] = (m.call(BASE + 0x4B46B8, this, i, pp_factory.perfil(p)[i], buf), m.u32(buf))
    m.call(BASE + 0x4B7230, this)
    assert len(st["sets"]) >= 31
