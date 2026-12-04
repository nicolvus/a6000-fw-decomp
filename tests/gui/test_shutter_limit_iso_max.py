"""F5 (quinta vuelta) — el **máximo del rango ISO AUTO** no está en la decisión ni en el estado de la AE.

Fija lo que demuestra `reports/shutter-f5-iso-auto-max-20261204.md` con los bytes del `av-cam` 3.21 y con
Unicorn:

* el estado de la AE es `*(0x43eae26c)`, y entra en la decisión por el slot GOT `0x619c` (`0x437b0658`);
* el juego **completo** de campos de ese objeto que la decisión lee es
  `{+0x1c8, +0x1c9, +0x1ca, +0x38, +0x3a, +0x4c, +0x4e, +0x5a}` — **no hay máximo de ISO**; el hermano
  `+0x5c` (que el desempaquetador sí escribe) no lo lee nadie;
* `+0x58` es el **mínimo** directo (lo compara el EC con `EC::CapISO … MinCap`) y `+0x5a` el mismo mínimo
  complementado (`0x1000 − Sv_min`): subirlo **sube** el ISO y nunca lo baja;
* `+0x38` es el suelo de Tv («Vel. mín.» de fábrica): subirlo sube `out[0]` sin tocar el ISO.

Si alguien encuentra el máximo, el primer test que debe romperse es `test_la_decision_no_lee_el_maximo`.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/gui"))
import shutter_limit_iso_max as M

BIN = ROOT / "analysis/rea-independent/input/av-cam.bin"
pytestmark = pytest.mark.skipif(not BIN.exists(), reason="requiere av-cam.bin (no versionado)")

ESPERADOS = {0x1C8, 0x1C9, 0x1CA, 0x38, 0x3A, 0x4C, 0x4E, 0x5A}


def _i(va: int) -> str:
    return f"{next(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(BIN.read_bytes()[va - M.BASE:va - M.BASE + 4], va)).mnemonic} " + \
           next(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(BIN.read_bytes()[va - M.BASE:va - M.BASE + 4], va)).op_str


def test_el_estado_de_la_ae_es_el_global_0x43eae26c():
    e = M.estado_ae()
    assert e["slot"] == M.AE_GLOBAL == 0x43EAE26C
    assert e["literal_del_pool"] == M.SLOT_GOT == 0x619C
    assert e["carga_sl"] == [0x437B0658]


def test_la_decision_no_lee_el_maximo():
    """El negativo que cierra la pregunta: en el objeto sólo hay mínimo de ISO (y suelos de Tv)."""
    campos = set(M.campos_leidos())
    assert campos == ESPERADOS, f"campos leídos: {sorted(hex(c) for c in campos)}"
    assert 0x5C not in campos, "el hermano del mínimo (+0x5c) no lo lee la decisión"
    assert 0x58 not in campos, "el mínimo directo (+0x58) lo usa el EC, no esta función"


def test_el_minimo_de_iso_se_compara_directo_en_el_control_de_exposicion():
    assert _i(0x4383FF34) == "ldrh.w r3, [r8, #0x58]"


def test_el_suelo_de_iso_complementado_es_0x5a():
    assert _i(0x437B0786) == "ldrh.w r3, [sl, #0x5a]"


def test_el_desempaquetador_llena_el_bloque_del_estado():
    """`blob+0xbe4 → +0x58`, `blob+0xc68 → +0x5a`, `blob+0xc6a → +0x5c` (por registro, no por orden)."""
    assert M.desempaquetador() == [(0xBE4, 0x58), (0xC68, 0x5A), (0xC6A, 0x5C)]


def test_0x5a_es_suelo_de_iso_y_no_toca_la_velocidad():
    """Subir `[+0x5a]` sube el ISO (nunca lo baja) y deja la Tv como estaba."""
    for v, o0, o1, o2, o3 in M.sonda():
        assert (o0, o1, o3) == (0x1600, 0, (0x1000 - o2) & 0xFFFF)
        esperado = 0x0600 if v == 0 else min(0x7FF, max(0x0600, 0x1000 - v))
        assert o2 == esperado, f"+0x5a={v:#06x} → out[2]={o2:#06x}, se esperaba {esperado:#06x}"


def test_el_suelo_de_tv_sube_la_velocidad_sin_tocar_el_iso():
    import ae_pair_437b061c as A

    base = A.par(0x1600, 0x1000, 0x1000)
    alto = A.par(0x1600, 0x1000, 0x1000, cfg={"ae": {0x38: 0x1700}})
    assert alto[0] == 0x1700 and base[0] == 0x1600
    assert alto[2] == base[2] + 0x100          # la Tv sube ⇒ el ISO sube (0x100 = 1 EV)


def test_clasifica_los_ids_del_volcado():
    prop = {0x1070200: b"\x03", 0x1070201: b"\x40", 0x1070202: b"\x05\x00", 0x1070203: b"\x00"}
    con = {0x1070200, 0x1070202}
    def lit(i):
        return ["libObj.so@0x10"] if i in con else []
    assert M.clasifica(0x1070200, prop, lit)["apto"] is True
    assert M.clasifica(0x1070201, prop, lit)["apto"] is False        # valor fuera del espacio ISO
    assert M.clasifica(0x1070202, prop, lit)["apto"] is True         # u16 con forma de código
    assert M.clasifica(0x1070203, prop, lit)["apto"] is False        # 0 = Off, no es un rango
    assert M.clasifica(0x10702FF, prop, lit)["apto"] is False        # no existe en el volcado
    assert "sin literal" in M.clasifica(0x1070200, prop, lambda i: [])["motivo"]


def test_indice_de_literales_una_pasada(tmp_path: Path):
    av = tmp_path / "av-cam.bin"
    av.write_bytes(b"\x00" * 8 + struct.pack("<I", 0x1070210) + b"\x00" * 8 + struct.pack("<I", 0x1070211))
    idx = M.indice_literales(0x1070200, 0x1070300, arboles=(), avcam=av)
    assert set(idx) == {0x1070210, 0x1070211}
    assert idx[0x1070210] == ["av-cam.bin@0x8"]
