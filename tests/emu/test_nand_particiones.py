"""La NAND emulada expone las MISMAS particiones que la cámara (prueba de oro de D-15).

La cámara imprime `nflasha0: p1 p2 p3 p4 p5 p6 p7 p10 p11 p15 p16 p17 p18 p23`
(`analysis/camera-dumps/20261128-409-memclr/klog.txt:176`). Con `scripts/emu/lee_particiones.sh` se
pregunta lo mismo a una NAND emulada, con la pila NAND de Sony y sin escribir en ella.

Opt-in porque arranca QEMU (~35 s):

```bash
A6000_NAND=<nand provisionada> A6000_COMPLETO=~/.cache/a6000-emu/<tu-arbol> \\
  .venv/bin/python -m pytest tests/emu/test_nand_particiones.py -q
```
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DE_LA_CAMARA = {1, 2, 3, 4, 5, 6, 7, 10, 11, 15, 16, 17, 18, 23}


def test_la_lista_de_la_camara_es_la_que_se_comprueba():
    assert DE_LA_CAMARA == {1, 2, 3, 4, 5, 6, 7, 10, 11, 15, 16, 17, 18, 23}


@pytest.mark.skipif(not os.environ.get("A6000_NAND") or not os.environ.get("A6000_COMPLETO"),
                    reason="necesita A6000_NAND (NAND ya provisionada) y A6000_COMPLETO")
def test_una_nand_programada_tiene_las_particiones_de_la_camara(tmp_path):
    nand = Path(os.environ["A6000_NAND"]).expanduser()
    if not nand.is_file():
        pytest.skip(f"A6000_NAND no existe: {nand}")
    log = tmp_path / "particiones.log"
    subprocess.run(["bash", str(RAIZ / "scripts/emu/lee_particiones.sh"), str(nand), str(log)],
                   check=False, timeout=180, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    texto = log.read_text(errors="replace")
    vistas = {int(m) for m in re.findall(r"nflasha0p(\d+)", texto)}
    assert vistas == DE_LA_CAMARA, f"particiones del emulador {sorted(vistas)} != cámara {sorted(DE_LA_CAMARA)}\n{texto[-800:]}"
