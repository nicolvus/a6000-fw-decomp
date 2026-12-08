"""Pantalla de disparo en ≤ 60 s y foto en ≤ 3 s con la tarjeta de la cámara (D-36, D-29).

La cámara real, con una tarjeta de 32 GB formateada, llega a la pantalla de disparo en segundos y hace
la foto en ~1 s; `runs/d33-final` (pila de `86231875`, antes de `189`) daba pantalla a los 45 s y foto en
**3,2 s** (su `DSC03046.JPG` está completo: EOI en 708 710 B). El 07-12 se vio que los «64 s» de
`runs/t-camara-hoy` **no eran del pipeline**: ese arnés pulsaba «Intro» y dejaba la cámara en el ajuste de
fecha, así que medía una cámara que no estaba en la pantalla de disparo (`runs/causa64c`). Con el camino de
la aceptación (`camara.listo`) la pantalla llega a los **86 s contando los cuatro diálogos de primera vez**
(el userland habla a los 7,4 s) y el disparo necesita reintento. Este test mide lo mismo que la cámara
exige, así que hoy sale **rojo** en la pantalla y es el rojo que D-36 tiene que cerrar.

Opt-in por tiempo (una corrida son ~8 min): `A6K_TIEMPOS=1 pytest tests/emu/test_tiempos_camara.py`.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K

PANTALLA_MAX_S = 60.0
FOTO_MAX_S = 3.0


def test_los_umbrales_son_los_de_la_camara():
    """La cota sale de la cámara y de `runs/d33-final`: 45 s a la pantalla y 3,2 s de foto."""
    assert PANTALLA_MAX_S == 60.0 and FOTO_MAX_S == 3.0
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    assert "def tiempos_arranque(" in fuente and "def foto_valida(" in fuente


@pytest.mark.skipif(not os.environ.get("A6K_TIEMPOS"),
                    reason="una corrida de tiempos son ~8 min: opt-in con A6K_TIEMPOS=1")
def test_pantalla_de_disparo_y_foto_dentro_de_las_cotas(tmp_path):
    r = K.tiempos_arranque(K.nand_sellada(), tmp_path / "tiempos")
    assert r["pantalla_s"] is not None and r["pantalla_s"] <= PANTALLA_MAX_S, r
    assert r["foto_s"] is not None and r["foto_s"] <= FOTO_MAX_S, r
