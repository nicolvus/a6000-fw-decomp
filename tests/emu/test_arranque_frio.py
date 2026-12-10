"""Arranque en frío hasta `init`, con el reloj perdido como en la cámara.

Lo que se mide: con una NAND sacada de fábrica o de un paquete, el invitado tiene que llegar a
`init (1)` y **no** puede acabar en la cadena térmica `add_off_factor: 0x13` → `0x1d` → `SUS_ERROR`
que apaga la cámara. Esa cadena aparece si el arranque se hace con el reloj del sub-micro emulado
(`rtc_lost=False`); con la pila fuera —el caso real de un frío— la cámara arranca con
`0x800210E4 = 1` y llega a init. Medido el 05-12-2026 sobre `runs/cfw428.nand`:

* `rtc_lost=False`: `add_off_factor: 0x13` en el anillo, `0x1d` + `SUS_ERROR`, apagado a ~13 s de
  tiempo de invitado (`runs/reg1/{bt,klog}.txt`).
* `rtc_lost=True`: 359-418 líneas de klog, `L: Kernel Jump[MODE#12]`, `init (1)`
  (`runs/BIS/{camara,viejos}/klog.txt`), y lo mismo con las dos variantes de `devinfo`.

`A6000_NAND` tiene que ser una NAND **de fábrica** (o provisionada desde el volcado). Medido el 06-12:
con la NAND ya sellada del CFW (`runs/estado-listo/camara.nand`) el frío no llega a `init` en 150 s
(107 líneas de anillo), porque esa imagen arranca por el camino del BIS, no por el de un frío de fábrica.

Es opt-in porque cada arranque son ~2-3 min de QEMU y una plaza:

```bash
A6000_FRIO=1 A6000_NAND=<nand provisionada> .venv/bin/python -m pytest tests/emu/test_arranque_frio.py -q -s
```
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]


def _nand() -> Path:
    ruta = os.environ.get("A6000_NAND")
    if not ruta:
        pytest.skip("sin A6000_NAND: esta prueba necesita una NAND ya provisionada")
    p = Path(ruta).expanduser()
    if not p.is_file():
        pytest.skip(f"A6000_NAND no existe: {p}")
    return p


@pytest.mark.skipif(os.environ.get("A6000_FRIO") != "1", reason="arranque completo (~3 min): A6000_FRIO=1")
def test_el_frio_llega_a_init_y_no_se_apaga_por_la_cadena_termica(tmp_path):
    # scripts/emu llega por el sys.path de conftest
    import completa as K  # type: ignore[import-not-found]

    nand = tmp_path / "frio.nand"
    shutil.copyfile(_nand(), nand)
    s = K.Sesion(nand, tmp_path / "vm")            # rtc_lost=True por defecto: frío con la pila fuera
    try:
        fin = int(os.environ.get("A6000_FRIO_SEGUNDOS") or 150)
        while fin > 0 and s.vivo() and not any("init (1)" in ln for ln in s.klog()):
            import time

            time.sleep(5)
            fin -= 5
        klog, log = s.klog(), s.qemu_log()
    finally:
        s.para()
    (tmp_path / "klog.txt").write_text("\n".join(klog))
    assert any("init (1)" in ln for ln in klog), f"no llegó a init: {len(klog)} líneas"
    assert "sub-micro power off" not in log, "se apagó solo: la cadena térmica sigue viva"
    assert "add_off_factor: 0x1d" not in "\n".join(klog), "SUS_ERROR en el anillo"


@pytest.mark.skipif(os.environ.get("A6000_ESCALERA_PC") != "1",
                    reason="arranque de la escalera y lectura del PC (~5 min): A6000_ESCALERA_PC=1")
def test_la_escalera_se_queda_en_reposo_y_no_en_un_bucle(tmp_path):
    """El invitado de la escalera queda **en reposo** en el PC de la cámara, no girando.

    Referencia real: `analysis/camera-dumps/20261107-swd-339-pantalla-negra/estado-cpu.txt` da
    `pc=0x40049e9c` y `mem@pc = e1a0f00e` (`mov pc, lr`) — la rutina de reposo del kernel, con el
    kernel vivo (`docs/gui/g09-silent-a6300-menu.md:212`). Si el invitado del emulador se queda en
    otro PC, o el mismo PC sin `init`, el bloqueo es otro y esta prueba lo dice.
    """
    # scripts/emu llega por el sys.path de conftest
    import completa as K  # type: ignore[import-not-found]

    nand = tmp_path / "esc.nand"
    shutil.copyfile(_nand(), nand)
    s = K.Sesion(nand, tmp_path / "vm")
    try:
        import time

        fin = int(os.environ.get("A6000_ESCALERA_PC_SEGUNDOS") or 180)
        while fin > 0 and s.vivo() and not any("init (1)" in ln for ln in s.klog()):
            time.sleep(5)
            fin -= 5
        pcs = [s.pc(c) for c in range(4)]
        klog = s.klog()
    finally:
        s.para()
    (tmp_path / "pcs.txt").write_text(repr(pcs))
    assert any("init (1)" in ln for ln in klog), "no llegó a init"
    assert 0x40049E9C in pcs, f"ningún núcleo en la rutina de reposo de la cámara: {[hex(p) for p in pcs if p]}"


@pytest.mark.skipif(os.environ.get("A6000_FRIO") != "1", reason="arranque completo (~2 min): A6000_FRIO=1")
def test_el_frio_con_nand_de_fabrica_llega_a_la_ui(tmp_path):
    """Con la NAND de fábrica el frío no se queda en `init`: pinta el diálogo de primera vez.

    Medido el 05-12-2026 sobre `runs/base.nand`: a los 100 s la captura del búfer del invitado trae
    «Ajustar área/fecha/hora.» con 134 colores distintos (`runs/pantalla/pantalla.png`) y, tras
    `down`+`ret`, la UI sigue navegando (`runs/ui/2-tras-cancelar.png`, `runs/ui2/3-pantalla.png`).
    Lo que se comprueba sin OCR: que la pantalla **no** es negra y que el *userland* escribe en
    `0x83430000` (el klog del núcleo se para a los 3,4 s y no sirve como señal de avance).
    """
    import completa as K  # type: ignore[import-not-found]
    from PIL import Image

    nand = tmp_path / "fabrica.nand"
    shutil.copyfile(_nand(), nand)
    s = K.Sesion(nand, tmp_path / "vm")
    try:
        import time

        time.sleep(100)
        png = s.captura(tmp_path / "pantalla.png")
        ulog = s.ulog()
    finally:
        s.para()
    colores = len(Image.open(png).convert("RGB").getcolors(1 << 16) or [])
    assert colores > 8, f"pantalla negra o casi negra tras el frío: {colores} colores"
    assert any("CAMERA_MAIN" in ln for ln in ulog), f"el userland no escribe en su área de log: {ulog[-3:]}"
