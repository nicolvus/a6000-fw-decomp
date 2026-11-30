"""SD y sensor de la máquina completa (scripts/emu/completa.py): imagen con mtools y PGM de luma."""
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/emu"))
import completa as C

pytestmark = pytest.mark.skipif(not (C.E / "tools/mksd.py").exists(), reason="a6k no montado")


def test_sd_crea_y_lista(tmp_path):
    (tmp_path / "c/DCIM/100MSDCF").mkdir(parents=True)
    (tmp_path / "c/DCIM/100MSDCF/DSC00001.JPG").write_bytes(b"x")
    img = C.sd_crea(tmp_path / "sd.img", tmp_path / "c", gb=1)
    assert C.sd_lista(img) == ["DCIM/100MSDCF/DSC00001.JPG"]
    assert (C.sd_extrae(img, tmp_path / "o") / "DCIM/100MSDCF/DSC00001.JPG").read_bytes() == b"x"


def test_sensor_pgm(tmp_path):
    Image.new("RGB", (8, 8), (255, 255, 255)).save(tmp_path / "i.png")
    d = C.sensor_pgm(tmp_path / "i.png", tmp_path / "s.pgm", 16, 8).read_bytes()
    assert d.startswith(b"P5\n16 8\n255\n") and len(d) == 12 + 16 * 8
