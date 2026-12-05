"""Las líneas `L: check …` del sustituto de Loader3, contra las que la cámara dejó en su anillo.

Divergencia D-03: se decía que el emulador escribía `KEY_L#21 RMEM#FFFFFFFF R_REQ#1` y una versión de PMIC que la
cámara no tiene. Al juntar **todas** las capturas de la cámara (`analysis/camera-dumps/**/bt*.txt`) resulta que
`KEY_L#201`, `RMEM#0`, `R_REQ#0`, `H/C#0` y `IC#7 VER.B#00.46 C#00.78` son valores que la cámara escribe: lo que se
comparaba eran clases de encendido distintas (batería/pila perdida frente a interruptor). Esta prueba lo fija: cada
línea `L: check` que escribe el emulador tiene que existir tal cual en alguna captura de la cámara.

Es opt-in (un arranque): `A6000_FRIO=1 A6000_NAND=<nand> pytest tests/emu/test_lineas_loader3.py -q -s`.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DUMP = RAIZ / "analysis/camera-dumps"


def _nand() -> Path:
    ruta = os.environ.get("A6000_NAND")
    if not ruta:
        pytest.skip("sin A6000_NAND: hace falta una NAND ya provisionada")
    p = Path(ruta).expanduser()
    if not p.is_file():
        pytest.skip(f"A6000_NAND no existe: {p}")
    return p


def _lineas_camara() -> set[str]:
    fuera: set[str] = set()
    for f in DUMP.rglob("*.txt"):
        for ln in f.read_text(errors="replace").splitlines():
            if "L: check " in ln:
                fuera.add(ln[ln.index("L: check "):].strip())
    return fuera


@pytest.mark.skipif(os.environ.get("A6000_FRIO") != "1", reason="un arranque (~3 min): A6000_FRIO=1")
def test_las_lineas_l_del_emulador_estan_en_las_capturas_de_la_camara(tmp_path):
    import shutil

    import completa as K  # scripts/emu llega por el sys.path de conftest

    camara = _lineas_camara()
    assert camara, f"no hay capturas con líneas `L: check` en {DUMP}"

    nand = tmp_path / "l3.nand"
    shutil.copyfile(_nand(), nand)
    s = K.Sesion(nand, tmp_path / "vm")
    try:
        fin = 120
        while fin > 0 and s.vivo() and "L: check POWER" not in s.qemu_log():
            time.sleep(5)
            fin -= 5
        time.sleep(10)
        log = s.qemu_log()
    finally:
        s.para()
    nuestras = sorted({ln[ln.index("L: check "):].strip() for ln in log.splitlines() if "L: check " in ln})
    assert nuestras, "el emulador no escribió ni una línea `L: check`"
    fuera = [ln for ln in nuestras if ln not in camara]
    assert not fuera, "líneas que la cámara nunca escribió: " + " | ".join(fuera)
