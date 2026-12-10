"""E26-R94-MENU-RAM: el bloque de la fila RAM (sin invitado) y los datos estáticos que da por buenos en el firmware 3.21."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/gui/menu_ram"))
import fila_ram as F

LIB = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib"


def test_bloque_enlaza_nodos_y_conserva_entradas() -> None:
    t, cc, kids, ents = 0xAF6AAC80, 0x7906A000, 0x796D807C, [0x792331F4, 0x7923326C, 0x792333AC, 0x792329AC]
    b = F.bloque(t, cc, kids, 4, ents)
    w = lambda off: b[off // 4]
    assert b[:3] == [F.MAGIC, kids, 4]                                   # lo necesario para revertir
    assert w(F.ROW) == cc + F.VPTR and w(F.ROW + 4) == t + F.KIDS2 and w(F.ROW + 8) == 2 and w(F.ROW + 12) == cc + F.EFCS_PROPS
    assert w(F.ON + 12) == cc + F.ON_PROPS and w(F.OFF + 12) == cc + F.OFF_PROPS
    assert b[F.KIDS2 // 4:F.KIDS2 // 4 + 2] == [t + F.ON, t + F.OFF]
    assert b[F.PAGE_KIDS // 4:] == ents + [t + F.ROW]


def test_lista_efcs_y_vptr_en_caution_config() -> None:
    d = (LIB / "CautionConfig.so").read_bytes()
    lista = [struct.unpack_from("<3i", d, F.EFCS_LIST + 12 * i) for i in range(5)]
    assert lista == [(0, 0, 0x0204F04E), (6, 0, 0x0204E930), (0xB, 1, 2), (0xC, 1, 0), (0xE, 1, 0x46)]
    assert b"_ZTV18CmnViewSettingNode" in d  # el vptr (+8) se comprueba en vivo con la página antes de escribir
