import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/emu"))
from compara_bateria import compara, estados


def test_estado_sigue_el_stride_y_los_bits_del_enlace():
    bloque = bytearray(range(0x70))
    bloque[0x5c:0x5e] = b"\x02\x08"
    a, b = estados(bloque)
    assert a == bytes.fromhex("01 6e 10 00 34 35 36 37 38 00 39 3a 3b 3c 3d 3e 3f 00 41 42 43 44 45 00 46 00")
    assert b == bytes.fromhex("02 6f 01 00 47 48 49 4a 4b 00 4c 4d 4e 4f 50 51 52 00 54 55 56 57 58 00 59 00")
    with pytest.raises(ValueError):
        estados(bloque[:-1])


def test_ram_321_reproduce_ambos_estados_upm():
    ruta = ROOT / "analysis/camera-dumps/ram-servicio-20261020/ram_0x80000000.bin"
    if not ruta.is_file():
        pytest.skip("falta el volcado físico de referencia")
    assert compara(ruta) == {"copia_a": [26, 26], "copia_b": [26, 26], "sio_a": [14, 9]}
