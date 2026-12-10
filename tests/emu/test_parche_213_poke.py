"""213 — `qom-set /machine poke PA=BYTES` (EMU-ISP-FORZAR-62B): escribe memoria física del invitado sin gdbstub.

Medido el 10-12-2026 con la cámara viva: `poke 83846fb8=fee700bf` (un `b .` en `0x43846FB8`) dejó una CPU
clavada en esa dirección (la función se ejecuta sola) y `poke 83b67414=fee7` dejó otra en el copiador del
gamma, con `r0 = 0xF3000000`; restaurados los bytes, la tabla de 96 palabras apareció en `0xF3015300` y
`0xF3115300` (10 bits, de 10 a 1023, monótona) y `0xF3215300` siguió a cero en esa sesión.
"""
from pathlib import Path

MAQ = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
PARCHE = MAQ / "213-poke-memoria-invitado.patch"
GAMMA_MEDIDO = [10, 21, 31, 46, 62, 79, 95, 110, 122, 136, 151, 168, 182, 199, 214, 226, 238, 250, 261, 275, 289,
                303, 314, 325, 336, 348, 360, 376, 385, 395, 405, 416, 437, 458, 474, 488, 502, 519, 533, 546,
                557, 571, 583, 595, 607, 620, 631, 642, 662, 681, 698, 714, 729, 745, 758, 770, 783, 793, 803,
                812, 821, 829, 837, 845, 859, 874, 888, 900, 911, 920, 928, 936, 943, 949, 956, 962, 966, 970,
                974, 976, 985, 993, 999, 1004, 1010, 1015, 1021] + [1023] * 9


def test_el_213_es_el_ultimo_y_solo_toca_la_maquina() -> None:
    orden = [l.strip() for l in (MAQ / "orden.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert orden[-1] == PARCHE.name
    assert [l for l in PARCHE.read_text().splitlines() if l.startswith("+++ ")] == ["+++ b/qemu/hw/arm/sony_a6000.c"]
    assert 'object_class_property_add_str(oc, "poke"' in PARCHE.read_text()


def test_el_gamma_que_deja_el_invitado_es_una_curva_de_96_puntos_monotona() -> None:
    assert len(GAMMA_MEDIDO) == 96
    assert all(b >= a for a, b in zip(GAMMA_MEDIDO, GAMMA_MEDIDO[1:]))
    assert GAMMA_MEDIDO[0] == 10 and GAMMA_MEDIDO[-1] == 1023 and max(GAMMA_MEDIDO) <= 1023


def test_la_tabla_del_firmware_se_convierte_en_curva_y_se_parece_a_sr2_std() -> None:
    import sys

    import numpy as np
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/gui/isp"))
    import modelo
    import tabla_hw

    c = tabla_hw.curva_2048(GAMMA_MEDIDO)
    assert c.shape == (2048,) and abs(c[-1] - 1) < 1e-9 and np.all(np.diff(c) >= 0)
    ref = np.asarray(modelo.Tablas().curvas["sr2_std"], float)
    ref = ref / ref.max()
    # con la ganancia medida (1,2) la curva del firmware y la de sr2_std difieren 0,012 en RMSE (0,027 sin ganancia)
    pred = np.interp(np.clip(np.arange(2048) / 2047 / 1.2, 0, 1) * 2047, np.arange(2048), c)
    assert np.sqrt(np.mean((pred - ref) ** 2)) < 0.02
    t = tabla_hw.con_tabla(modelo.Tablas(), GAMMA_MEDIDO)
    assert np.allclose(t.curvas["sr2_std"], c)
