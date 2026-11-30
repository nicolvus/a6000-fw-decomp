"""SD y sensor de la máquina completa (scripts/emu/completa.py): imagen con mtools y PGM de luma."""
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/emu"))
import completa as C


@pytest.mark.skipif(not (C.E / "tools/mksd.py").exists(), reason="a6k no montado")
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


def test_sesion_usa_el_sensor_en_la_foto(tmp_path, monkeypatch):
    sensor = tmp_path / "sensor.png"
    Image.new("RGB", (8, 6), (255, 30, 5)).save(sensor)
    vm = tmp_path / "vm"
    argumentos = []

    def arrancar(argv, **kwargs):
        argumentos.extend(argv)
        (vm / "mon.sock").touch()

    monkeypatch.setattr(C.subprocess, "Popen", arrancar)
    C.Sesion(tmp_path / "base.nand", vm, sensor=sensor)
    assert f"cxd90014-aif.lv-source=file:{vm / 'sensor.pgm'}" in argumentos
    assert f"cxd90014-sa.still-source=file:{vm / 'sensor.ppm'}" in argumentos
    with Image.open(vm / "sensor.ppm") as foto:
        assert foto.size == (8, 6)
        assert foto.getpixel((0, 0)) == (255, 30, 5)


def test_sensor_arw_usa_su_curva_para_la_foto(tmp_path, monkeypatch):
    import numpy as np
    from gui.isp import raw_entrada

    lineal = np.full((4, 6, 3), 0.25, dtype=np.float32)
    lineal[0, 1, 1:] = 0
    sr2 = {0x7800: np.eye(3) * 1024, 0x7802: np.linspace(0, 1023, 512)}
    monkeypatch.setattr(raw_entrada, "carga", lambda _: {"lin": lineal, "sr2": sr2})
    ruta = tmp_path / "sensor.ARW"
    vista = tmp_path / "sensor.pgm"
    foto = tmp_path / "sensor.ppm"
    C.sensor_pgm(ruta, vista, 6, 4, foto=foto)
    with Image.open(foto) as im:
        assert im.getpixel((0, 0)) == (64, 64, 64)
        assert im.getpixel((1, 0)) == (64, 0, 0)
    with Image.open(vista) as im:
        assert im.mode == "L"
        assert im.getpixel((0, 0)) != 64


def test_sensor_arw_vista_usa_nudos_medidos(tmp_path, monkeypatch):
    import numpy as np
    from gui.isp import raw_entrada

    gris = np.array([2, 4, 6]) / 2047
    lineal = np.broadcast_to(gris[None, :, None], (1, 3, 3))
    monkeypatch.setattr(raw_entrada, "carga", lambda _: {"lin": lineal})
    vista = C.sensor_pgm(tmp_path / "sensor.ARW", tmp_path / "sensor.pgm", 3, 1)
    with Image.open(vista) as im:
        assert [im.getpixel((x, 0)) for x in range(3)] == [4, 7, 16]
