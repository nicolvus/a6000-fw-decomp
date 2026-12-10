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


@pytest.fixture(scope="module")
def log_arranque(tmp_path_factory):
    """Un solo arranque para todas las pruebas de este módulo (cada uno son ~2 min de QEMU)."""
    if os.environ.get("A6000_FRIO") != "1":
        pytest.skip("un arranque (~3 min): A6000_FRIO=1")
    import shutil

    import completa as K  # scripts/emu llega por el sys.path de conftest

    tmp = tmp_path_factory.mktemp("l3")
    nand = tmp / "l3.nand"
    shutil.copyfile(_nand(), nand)
    s = K.Sesion(nand, tmp / "vm")
    try:
        fin = 120
        while fin > 0 and s.vivo() and "L: check POWER" not in s.qemu_log():
            time.sleep(5)
            fin -= 5
        time.sleep(10)
        return {"log": s.qemu_log(), "klog": s.klog()}
    finally:
        s.para()


def test_las_lineas_l_del_emulador_estan_en_las_capturas_de_la_camara(log_arranque):
    camara = _lineas_camara()
    assert camara, f"no hay capturas con líneas `L: check` en {DUMP}"
    log = log_arranque["log"]
    nuestras = sorted({ln[ln.index("L: check "):].strip() for ln in log.splitlines() if "L: check " in ln})
    assert nuestras, "el emulador no escribió ni una línea `L: check`"
    fuera = [ln for ln in nuestras if ln not in camara]
    assert not fuera, "líneas que la cámara nunca escribió: " + " | ".join(fuera)


def test_el_mapa_de_memoria_es_el_de_la_camara(log_arranque):
    """`Memory: …` y los `memplug` son los mismos números que la cámara (no se inventó el mapa de DDR)."""
    def limpia(ln: str) -> str:
        return ln.split("] ", 1)[1].strip() if "] " in ln else ln.strip()   # sin la marca de tiempo

    camara = set()
    for f in DUMP.rglob("*.txt"):
        for ln in f.read_text(errors="replace").splitlines():
            if "Memory:" in ln or "memplug:" in ln:
                camara.add(limpia(ln))
    nuestras = {limpia(ln) for ln in log_arranque["klog"] if "Memory:" in ln or "memplug:" in ln}
    assert nuestras, "el emulador no escribió ni una línea de memoria"
    fuera = [ln for ln in nuestras if ln not in camara]
    assert not fuera, "líneas de memoria que la cámara nunca escribió: " + " | ".join(fuera)
