"""SA-0 — prueba viva del arnés: un QEMU de verdad, ~10 min.

No entra en la suite normal (cada arranque son ~150 s y 1 GiB de RAM); se lanza a mano:

```bash
A6000_EMU=1 pytest tests/emu/test_vivo.py -q
```

Comprueba lo que solo se puede ver con la cámara emulada: `bloqueo()` + `Camara` + `listo()`,
la navegación al menú Film con el valor en el Backup, la foto en la SD y Fn sin reinicio. Es la
misma prueba que `build/emu425/prueba_film.py` (aquí, con su PASS como aserción).
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("A6000_EMU") != "1",
    reason="prueba viva con QEMU (~10 min, 1 GiB): exporta A6000_EMU=1 para lanzarla")


def test_film_fn_y_foto_en_la_maquina_completa(tmp_path: Path) -> None:
    import prueba_film

    res = prueba_film.main(tmp_path / "film", con_sd=True, lente=False, fn=True)
    assert (tmp_path / "film" / "resultado.json").is_file()
    assert res["PASS"], res["comprobaciones"]
