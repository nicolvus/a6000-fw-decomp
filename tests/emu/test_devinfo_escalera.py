"""Regresión de la escalera BIS hasta el sellado de la WBI, con los bytes del `devinfo` de la cámara.

Es la prueba que faltaba: el bisecado del 05-12 concluyó «con `111` la NAND no arranca y la escalera
no sella» y se apañó revirtiendo el `devinfo` con `112` a los valores **del emulador**. Los bytes de
la WBI 4.11 dicen que los valores de la cámara son los del `111` (`test_devinfo_camara.py`), así que
la prueba de verdad es esta: una escalera completa, con el `devinfo` de la cámara, tiene que sellar.

Cuenta ~20 min de reloj y una plaza de emulador, así que es opt-in:

```bash
A6000_ESCALERA=1 A6000_PAQUETE=build/.../firmware_packed.dat \\
A6000_DUMP=~/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps/nand-20261020/dev_nflasha.bin \\
  .venv/bin/python -m pytest tests/emu/test_devinfo_escalera.py -q -s
```

Sin `A6000_PAQUETE` (o sin volcado) se salta: no inventa una NAND.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SELLADO = "SSBI Create Completed!"


def _paquete() -> Path:
    ruta = os.environ.get("A6000_PAQUETE")
    if not ruta:
        pytest.skip("sin A6000_PAQUETE: la escalera necesita un firmware_packed.dat")
    p = Path(ruta)
    if not p.is_file():
        pytest.skip(f"A6000_PAQUETE no existe: {p}")
    return p


@pytest.mark.skipif(os.environ.get("A6000_ESCALERA") != "1", reason="escalera completa (~20 min): A6000_ESCALERA=1")
def test_la_escalera_sella_la_wbi_con_el_devinfo_de_la_camara(tmp_path):
    # scripts/emu llega por el sys.path de conftest
    import completa as K  # type: ignore[import-not-found]

    if K.busca_dump() is None:
        pytest.skip("falta el volcado de la NAND (dev_nflasha.bin, no versionado): exporta A6000_DUMP")
    res = K.escalera(_paquete(), tmp_path, minutos=float(os.environ.get("A6000_ESCALERA_MIN") or 20),
                     dump=K.busca_dump())
    (tmp_path / "escalera.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    assert res["sellada"], f"la escalera no selló: {json.dumps(res, ensure_ascii=False)}"
    assert any(SELLADO in p for p in res["pasos"]) or res.get("nflasha5")
    # la WBI sellada empieza por WBI1 y tiene el vector de reanudación de la escalera
    wbi = Path(res["nflasha5"]).read_bytes()[:0x40000]
    assert wbi[:4] == b"WBI1"
    assert int.from_bytes(wbi[12:16], "little") == 0x800523BC, hex(int.from_bytes(wbi[12:16], "little"))
