"""`scripts/emu/frontera.py`: la primera línea de la cámara que el emulador no llega a escribir."""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts/emu"))

import frontera as F

CAMARA = """\
[    2.746577] UDIF: resume end: b-250
[    2.758148] Restarting tasks ... done.
[    3.265528] rmon:H
[   15.667445] mmc_hwip_system_off START
"""


def test_sin_faltas():
    assert F.frontera(CAMARA.splitlines(), CAMARA.splitlines()) == (4, "")


def test_marca_el_primero_que_falta():
    emulador = CAMARA.splitlines()[:2] + ["[    3.406203] Restarting tasks ... done.".replace("Restarting", "otra cosa")]
    assert F.frontera(CAMARA.splitlines(), emulador) == (2, "rmon:H")


def test_las_marcas_de_tiempo_no_cuentan():
    emulador = ["[    0.1] UDIF: resume end: b-250", "[ 9.9] Restarting tasks ... done."]
    assert F.frontera(CAMARA.splitlines(), emulador) == (2, "rmon:H")


def test_las_lineas_del_emulador_que_la_camara_no_tiene_no_estorban():
    emulador = ["qemu: aviso propio"] + CAMARA.splitlines()[:2] + ["[ 1.0] otro aviso", "[ 3.2] rmon:H"]
    assert F.frontera(CAMARA.splitlines(), emulador) == (3, "mmc_hwip_system_off START")


def test_conserva_el_orden_de_la_camara():
    # El emulador tiene las líneas 0, 2 y 3, pero no la 1: la frontera es la 1.
    camara = ["a", "b", "c", "d"]
    assert F.frontera(camara, ["x", "a", "c", "d"]) == (1, "b")
