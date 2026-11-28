import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/cam"))
from setting_ocupado import comprueba

LS = """-rwxrwxrwx    1 0        0          852647 Jan  1 00:00 Backup.bak
-rw-rw-rw-    1 0        0          852647 Jan  1  1980 Backup.bin
drwxr-xr-x    2 0        0           16384 Jan  1 00:00 appfw_infra
-r--r--r--    1 0        0         4182016 Jan  1  1980 psd.bin
-rw-r--r--    1 0        0               0 Jan  1 00:02 first_ssboot
"""
GRANDE = "-rw-r--r--    1 0        0         6815744 Jan  1  1980 init_bk.bak\n"


def test_limpia():
    ok, msg = comprueba("ls; echo __TRAS__; ls\n" + GRANDE + "__TRAS__\n" + LS)
    assert ok, msg


def test_init_bk_sigue():
    assert not comprueba("__TRAS__\n" + LS + GRANDE)[0]


def test_sin_marca_o_llena():
    assert not comprueba(LS)[0]
    lleno = "-rw-r--r--    1 0        0         9000000 Jan  1  1980 otro.bin\n"
    assert not comprueba("__TRAS__\n" + LS + lleno)[0]
