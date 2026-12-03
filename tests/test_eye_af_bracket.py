"""Focus bracketing por la API remota, sin cámara: barrido de puntos, disparos y descarga."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "eye-af"))

from eyeaf import bracket
from eyeaf.api import CameraRemoteAPI
from fake_camera import FakeCamera

JPG = b"\xff\xd8" + b"foto" + b"\xff\xd9"


def test_sweep_reparte_los_puntos_de_extremo_a_extremo():
    assert bracket.sweep(5, 30, 70) == [30.0, 40.0, 50.0, 60.0, 70.0]
    assert bracket.sweep(2, 0, 100) == [0.0, 100.0]
    assert bracket.sweep(1, 30, 70) == [50.0]


def test_sweep_rechaza_lo_imposible():
    for n, a, b in ((0, 30, 70), (5, -1, 70), (5, 30, 101)):
        with pytest.raises(ValueError):
            bracket.sweep(n, a, b)


def test_bracket_dispara_en_cada_punto_y_descarga(tmp_path):
    with FakeCamera([JPG]) as cam:
        api = CameraRemoteAPI("127.0.0.1", cam.port, timeout=5)
        shots = bracket.run_bracket(api, [30.0, 50.0, 70.0], out=tmp_path, settle=0)
        assert cam.shots == 3
        assert cam.af_calls == [(50.0, 30.0), (50.0, 50.0), (50.0, 70.0)]
    assert [s.index for s in shots] == [1, 2, 3]
    assert [s.af_ok for s in shots] == [True, True, True]
    ficheros = sorted(tmp_path.glob("fb-*.jpg"))
    assert [f.name for f in ficheros] == ["fb-001.jpg", "fb-002.jpg", "fb-003.jpg"]
    assert all(f.read_bytes() == JPG for f in ficheros)


def test_bracket_por_el_eje_x():
    with FakeCamera([JPG]) as cam:
        api = CameraRemoteAPI("127.0.0.1", cam.port, timeout=5)
        bracket.run_bracket(api, [20.0, 80.0], axis="x", settle=0, download_photos=False)
        assert cam.af_calls == [(20.0, 50.0), (80.0, 50.0)]


def test_bracket_sin_carpeta_no_descarga():
    with FakeCamera([JPG]) as cam:
        api = CameraRemoteAPI("127.0.0.1", cam.port, timeout=5)
        shots = bracket.run_bracket(api, [40.0, 60.0], settle=0)
        assert cam.shots == 2
    assert all(s.path is None for s in shots)
    assert all(s.url and s.url.endswith("/photo.jpg") for s in shots)


def test_af_fallido_no_impide_la_toma(tmp_path):
    with FakeCamera([JPG], af_result=False) as cam:
        api = CameraRemoteAPI("127.0.0.1", cam.port, timeout=5)
        shots = bracket.run_bracket(api, [30.0, 70.0], out=tmp_path, settle=0)
        assert cam.shots == 2
    assert [s.af_ok for s in shots] == [False, False]
    assert len(list(tmp_path.glob("fb-*.jpg"))) == 2


def test_eje_desconocido():
    with FakeCamera([JPG]) as cam:
        api = CameraRemoteAPI("127.0.0.1", cam.port, timeout=5)
        with pytest.raises(ValueError):
            bracket.run_bracket(api, [50.0], axis="z", settle=0)


def test_cli_contra_camara_falsa(tmp_path, capsys):
    with FakeCamera([JPG]) as cam:
        code = bracket.main(["--host", "127.0.0.1", "--port", str(cam.port),
                             "--shots", "3", "--settle", "0", "--out", str(tmp_path)])
        assert cam.shots == 3
    assert code == 0
    assert len(list(tmp_path.glob("fb-*.jpg"))) == 3
    assert "3 tomas" in capsys.readouterr().out


def test_cli_argumentos_imposibles():
    assert bracket.main(["--host", "127.0.0.1", "--shots", "0"]) == 2
