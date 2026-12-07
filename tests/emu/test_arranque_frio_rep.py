"""Arranques en frío repetidos sobre copias de la NAND sellada: **0 atascos en `stage 1`** (D-35).

El 07-12, de cuatro encendidos en frío después de instalar por USB, **uno se quedó en `stage 1
(loader)`**: el `vm/qemu.log` de `runs/esc-sin113` no escribió una línea más en 5 min, su
`avance.json` tenía una sola fila con `klog: 0` y el arnés lo terminó. Un `stage 1` normal tarda ~1 s.
El binario quedó descartado (la pila sin `113` compila el mismo `sony_a6000.c` y selló dos veces
seguidas: `runs/esc-h1`, `runs/esc-h2`), así que la medida que queda es contar atascos.

Cada arranque son ~90 s, de ahí que la prueba sea **opt-in**: `A6K_LOOP_FRIO=1 pytest
tests/emu/test_arranque_frio_rep.py` (con `A6K_LOOP_FRIO_N` para cambiar el número). El contador
(`completa.arranques_frios`) guarda el PC de las cuatro CPU y la cola de la traza del que se atasque.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K


def test_el_contador_de_arranques_en_frio_cuenta_ocho_por_defecto():
    """El contrato que pide D-35: ocho encendidos en frío y cero atascos."""
    assert K.arranques_frios.__defaults__[0] == 8
    assert K.arranques_frios.__defaults__[1] >= 120          # tope por arranque, en segundos
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    for pieza in ('os.environ.setdefault("A6K_DEBUG_CONSOLE", "1")',
                  'os.environ.setdefault("A6K_TRACE", "cxd_nand_*")',
                  "info registers", "LD3: Load Image"):
        assert pieza in fuente, pieza


@pytest.mark.skipif(not os.environ.get("A6K_LOOP_FRIO"),
                    reason="8 arranques en frío (~15 min): opt-in con A6K_LOOP_FRIO=1")
def test_ocho_arranques_en_frio_no_se_atascan(tmp_path):
    r = K.arranques_frios(int(os.environ.get("A6K_LOOP_FRIO_N", "8")), raiz=tmp_path / "loop")
    assert r["atascos"] == [], r
