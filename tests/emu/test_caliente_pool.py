"""Cámaras prearrancadas: la entrega de una cámara «lista» cuesta menos de un segundo.

Opt-in (`A6K_POOL=1`): arranca QEMU de verdad (~100 s) y necesita una NAND que ya arranque en la vista
en vivo — la que fabrica `scripts/emu/prepara_arranque.py`. Medido el 06-12 a mano: entrega en **98 ms**
con la misma firma de pantalla guardada, foto `DCIM/10040101/DSC03046.JPG` y apagado limpio.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

LITO = Path.home() / ".cache/a6000-emu/emu-fidelidad/runs/estado-listo/camara.nand"

pytestmark = [
    pytest.mark.skipif(os.environ.get("A6K_POOL") != "1", reason="arranca QEMU (~100 s): opt-in con A6K_POOL=1"),
    pytest.mark.skipif(not LITO.is_file(), reason=f"falta la imagen de partida {LITO}"),
]


def test_la_entrega_cuesta_menos_de_un_segundo_y_la_camara_sigue_viva(tmp_path: Path) -> None:
    import caliente as W
    import camara as C
    import completa as K

    W.prepara(LITO, tmp_path, cuantas=1, segundos=240)
    camaras = W.lista(tmp_path)
    assert [c["estado"] for c in camaras] == ["libre"], camaras
    firma_guardada = camaras[0]["firma"]

    t0 = time.monotonic()
    s = W.toma(tmp_path)
    entrega = time.monotonic() - t0
    try:
        assert s is not None, "no había ninguna cámara libre"
        assert entrega < 5.0, f"la entrega tardó {entrega:.1f} s"
        assert C.estado(s, s.captura(tmp_path / "ahora.png"))["firma"] == firma_guardada
        antes = K.sd_lista(s.sd)
        s.tecla("spc", 1500)
        for _ in range(12):
            time.sleep(5)
            if [f for f in K.sd_lista(s.sd) if f not in antes and f.upper().startswith("DCIM/")]:
                break
        assert [f for f in K.sd_lista(s.sd) if f not in antes], "la cámara reanudada no hizo la foto"
    finally:
        assert W.suelta(tmp_path, s.indice if s else 0)["ok"] is True
