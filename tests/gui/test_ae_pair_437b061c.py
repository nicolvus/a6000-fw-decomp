"""F5 — `FUN_437b061c` de `av-cam` 3.21 en Unicorn: qué es cada u16 y dónde topa el rango.

Fija en bytes+emulación lo que el informe `reports/shutter-f5-par-437b061c-20261204.md`
demuestra: `[r2+0x1a]` es la Tv/SS (sale como `out[0]`), `[r2+0x1c]` es el ancla del lado ISO,
`out[2] = A − presupuesto` con la ventana fija `0x801/0x1800` que devuelven `0x4383c7a8` y
`0x4383c7c4`, y el único tope contra un rango es `[AE+0x5a]`.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/gui"))
import ae_pair_437b061c as ae

BIN = ROOT / "analysis/rea-independent/input/av-cam.bin"
pytestmark = pytest.mark.skipif(not BIN.exists(), reason="requiere av-cam.bin (no versionado)")

VENTANA = 0x43E18C60  # objeto de estado donde los dos callees graban la ventana
SLOT_VENTANA = 0x44025A2C  # GOT+0x6b48, el mismo para 0x4383c7a8 y 0x4383c7c4
POOL = 0x437B07F4  # pool de literales de FUN_437b061c (7 palabras)


def test_par_ss_es_la_entrada():
    """`[r2+0x1a]` sale sin tocar como out[0]: es la Tv/SS con la que trabaja la AE."""
    for a in (0x1000, 0x1300, 0x1600, 0x1800):
        assert ae.par(a, 0x1000, 0x1000)[0] == a


def test_iso_es_a_menos_el_presupuesto():
    """out[2] = A − presupuesto (lado ISO) y out[3] = 0x1000 − out[2]."""
    for a, pres in ((0x1600, 0x1000), (0x1300, 0x0C00), (0x1800, 0x1400)):
        out = ae.par(a, 0x1000, pres)
        assert out[2] == (a - pres) & 0xFFFF
        assert out[3] == (0x1000 - out[2]) & 0xFFFF
        assert out[1] == 0


def test_b_no_cambia_el_valor_en_este_camino():
    """`[r2+0x1c]` sólo elige rama: con el objeto de la AE a cero no altera out[2]."""
    base = ae.par(0x1600, 0x1000, 0x1000)[2]
    for b in (0x0000, 0x1000, 0x1400, 0x1800):
        assert ae.par(0x1600, b, 0x1000)[2] == base


def test_ventana_fija_801_1800():
    """El suelo 0x801 y el techo 0x1800 son constantes de los dos callees, no del usuario."""
    out = ae.par(0x1000, 0x1000, 0x0000)  # A − presupuesto < 0 → suelo
    assert out[3] == 0x0801 and out[2] == 0x07FF
    out = ae.par(0x1800, 0x1000, 0x0000)  # muy por encima → también suelo
    assert out[3] == 0x0801


def test_tope_de_rango_5a():
    """`[AE+0x5a]` es el único tope contra un rango: `out[3] = min(out[3], [0x5a])`."""
    out = ae.par(0x1600, 0x1000, 0x1000, cfg={"ae": {0x5A: 0x0900}})
    assert out[3] == 0x0900 and out[2] == 0x0700
    out = ae.par(0x1600, 0x1000, 0x1000, cfg={"ae": {0x5A: 0x0C00}})  # por encima: no toca
    assert out[3] == 0x0A00 and out[2] == 0x0600
    out = ae.par(0x1600, 0x1000, 0x1000, cfg={"ae": {0x5A: 0x0500}})  # bajo el suelo: manda 0x801
    assert out[3] == 0x0801 and out[2] == 0x07FF


def test_limite_inferior_de_tv_38():
    """`[AE+0x38]` sube la Tv (out[0]) y arrastra el lado ISO en la misma cuantía."""
    out = ae.par(0x1600, 0x1000, 0x1000, cfg={"ae": {0x38: 0x1700}})
    assert out[0] == 0x1700 and out[2] == 0x0700


def test_anulacion_por_iv8():
    """Los bytes de `0x43ea6ad4` sustituyen el par calculado (depuración del módulo)."""
    out = ae.par(0x1600, 0x1000, 0x1000, cfg={"iv8": {0x30: 1, 0x0A: 0x1400}})
    assert out[2] == 0x0200


def _callee(va: int) -> tuple[int, bytes]:
    mu = ae._uc(BIN.read_bytes())
    mu.mem_write(ae.STACK, b"\x00" * 8)
    mu.reg_write(UC_ARM_REG_SP, ae.STACK)
    mu.reg_write(UC_ARM_REG_R0, 0xDEAD)
    mu.reg_write(UC_ARM_REG_R1, 0xBEEF)
    mu.reg_write(UC_ARM_REG_LR, ae.RET)
    mu.emu_start(va | 1, ae.RET, count=1000)
    return mu.reg_read(UC_ARM_REG_R0), bytes(mu.mem_read(VENTANA + 0x568, 4))


def test_callees_constantes_y_registro():
    """`0x4383c7a8`→0x1800 en +0x568 y `0x4383c7c4`→0x801 en +0x56a: ignoran sus argumentos."""
    data = BIN.read_bytes()
    assert struct.unpack_from("<I", data, SLOT_VENTANA - ae.BASE)[0] == VENTANA
    r0, par = _callee(0x4383C7A8)
    assert r0 == 0x1800 and par == b"\x00\x18\x00\x00"
    r0, par = _callee(0x4383C7C4)
    assert r0 == 0x801 and par == b"\x00\x00\x01\x08"


def test_pool_de_literales_sin_maximo_del_usuario():
    """El pool de la función sólo trae el estado de la AE, el de `iVar8` y los bytes de anulación.

    No hay ninguna lectura nueva (p. ej. el id de Backup del rango ISO): si aparece, el tope del
    rango habrá que volver a localizarlo y este test obliga a revisar el informe.
    """
    data = BIN.read_bytes()
    pool = [struct.unpack_from("<I", data, POOL - ae.BASE + 4 * k)[0] for k in range(7)]
    assert pool == [0x86E898, 0x619C, 0x353C, 0x2080, 0x2044, 0x5D18, 0x1320]
