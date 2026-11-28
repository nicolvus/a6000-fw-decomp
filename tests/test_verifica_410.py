import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/wbi"))
SONY = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked"


def test_verificador_es_estatico():
    fuente = (ROOT / "scripts/wbi/verifica_410.py").read_text()
    for prohibido in ("ffmpeg", "ffprobe", "--lcd", "--anillo", "actas", "LCD_CONTINUO"):
        assert prohibido not in fuente
    assert not (ROOT / "scripts/wbi/patron_lcd.html").exists()


def test_arnes_admite_410_y_rechaza_bcd_invalido():
    from scripts.gui.harness.audita_cfw import version_bcd

    assert version_bcd(4, 0x10) and version_bcd(3, 0x99)
    assert not version_bcd(0xFA, 0x10) and not version_bcd(4, 0x1A)


class _Entrada:
    unwindable = True

    def __init__(self, bc):
        self.bytecode_array = bc


class _Elf:
    def __init__(self, bc):
        self.e = _Entrada(bc)

    def entrada(self, _):
        return self.e


def test_ehabi_pop_y_vsp():
    from elf_wbi import desenrolla

    pila = {0x1000: 0x44, 0x1004: 0x55, 0x1008: 0x12345}  # r4, r5, lr
    # 0xA9: pop {r4-r5, r14}; 0xB0: finish -> pc = lr
    pc, regs = desenrolla(_Elf([0xA9, 0xB0]), 0, {13: 0x1000, 14: 0}, pila.get)
    assert (pc, regs[4], regs[5], regs[13]) == (0x12345, 0x44, 0x55, 0x100C)
    # 0x02: vsp += 12; 0xA8: pop {r4, r14}
    pc, regs = desenrolla(_Elf([0x02, 0xA8, 0xB0]), 0, {13: 0xFF4, 14: 0}, pila.get)
    assert (pc, regs[4]) == (0x55, 0x44)


def test_reubicaciones_relativa_y_de_simbolo():
    from elf_wbi import R_ARM_GLOB_DAT, R_ARM_RELATIVE, esperado

    class E:
        def __init__(self):
            self.relocs = {0x2000: (R_ARM_RELATIVE, ""), 0x2004: (R_ARM_GLOB_DAT, "malloc")}
            self.undef_weak: set = set()

    pag = struct.pack("<II", 0x100, 0) + bytes(4088)
    out, info = esperado(E(), pag, 0x2000, 0x40000, lambda n: {0x7000} if n == "malloc" else set())
    assert struct.unpack_from("<I", out)[0] == 0x40100
    assert info["pendientes"][4] == ("malloc", {0x7000})


@pytest.mark.skipif(not (SONY / "0700_part_image/dev/nflasha5").exists(), reason="sin el 3.21 extraído")
def test_wbi_de_sony_cuadra_con_su_paquete():
    from audita_wbi import audita, fallos

    a = audita(SONY)
    assert a["firma"] == "WBI1" and a["stat_vector"] == 4
    assert sum(f["ro_distintas"] for f in a["ficheros"].values()) == 0
    assert all(m["resultado"] == "igual" for m in a["modulos"].values()) and len(a["modulos"]) == 37
    assert a["kernel"]["distintas"] == 2 and not fallos(a, None)
    assert a["tareas"] > 400 and not any("error" in h for h in a["hilos"])
    assert any("optimizing image done" in ln for ln in a["printk"])
    c = a["camara"]
    assert c["estado_cammanager"] == "0xb1" and c["va_espera_suspension"] == "0x62b0ae6"
