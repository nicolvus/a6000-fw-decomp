"""La página de *hand-off* de la cámara, leída de su propio volcado de RAM (test de oro de D-17).

`0x80021000` es la página que el núcleo de la cámara deja al cargador en cada apagado: dentro van el
vector de reanudación (`+0x54`), el `sus_error` (`+0x60`) y la palabra de reloj perdido (`+0xE4`). El
emulador la reproduce con `data/handoff_80021000.bin` y la compara contra el volcado de la WBI 4.11;
aquí se fija lo que hoy se puede afirmar con el volcado **de un apagado bueno** que ya está en el repo.

Lo que dice (medido, `full-20261020-nand/ram_0x80000000.bin`):

* `sus_error = 0` con la cámara **en marcha** (es una foto, no un volcado tras apagar). En el emulador
  cada paso de la escalera deja `sus_error = 1` (D-17); el valor de la cámara tras un apagado sigue
  **NO_VERIFICADO** (C-16).
* `resume = 0` a mitad de página: el vector de reanudación lo escribe el kernel **solo** cuando va a
  suspender; en un volcado tomado con la cámara en marcha está a cero.
* `rtc_lost = 0` con el reloj bueno (la WBI 4.11 sellada, en cambio, lo deja a 1: D-01).

El volcado son 1 GiB no versionados: sin él la prueba se salta y **no** se sustituye por una NAND
sintética.
"""
from __future__ import annotations

import struct
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
# los `.bin` del volcado no se versionan: en un worktree nuevo están en el repo principal
VOLCADO = next((p for p in (
    RAIZ / "analysis/camera-dumps/full-20261020-nand/ram_0x80000000.bin",
    Path.home() / "Documents/a6000/sony-a6000-electronic-shutter"
    / "analysis/camera-dumps/full-20261020-nand/ram_0x80000000.bin") if p.is_file()), None)
PAGINA = 0x21000


def _palabra(pa: int) -> int:
    if VOLCADO is None:
        pytest.skip(f"falta el volcado de RAM de la cámara: {VOLCADO}")
    with VOLCADO.open("rb") as f:
        f.seek(PAGINA + (pa - 0x80021000))
        return struct.unpack("<I", f.read(4))[0]


def test_sus_error_de_un_apagado_bueno_es_cero():
    """`+0x60`: 0 con la cámara en marcha; el valor tras apagar es NO_VERIFICADO (D-17, C-16)."""
    assert _palabra(0x80021060) == 0


def test_resume_cero_con_la_camara_en_marcha():
    """`+0x54`: el vector de reanudación solo se escribe al suspender."""
    assert _palabra(0x80021054) == 0


def test_rtc_lost_cero_con_el_reloj_bueno():
    """`+0xE4`: 0 con reloj válido; la WBI 4.11 sellada deja 1 (D-01, `Sesion(rtc_lost=True)`)."""
    assert _palabra(0x800210E4) == 0
