"""La máquina pinta: sin el apagado térmico, la NAND del CFW llega al diálogo de primera vez.

Cadena medida el 06-12 (D-17 → D-12): la trama del sub-micro llevaba `+0x3A = 0`, que es
«sin medida»; upm la lee como la única entrada que sube a nivel 5, el invitado escribe
`OFF_BY_BOX_THERMAL`, suspende y el sub-micro apaga en frío. Con
`170-termistor-caja-medido.patch` (`+0x3A = 0x027D` = 637, el código medido que nunca produce
`0x13`) ni la NAND de fábrica ni la del CFW se apagan, y las dos pintan el diálogo
**«Ajustar área/fecha/hora.»** (640×480, 134 colores). Los PNG de `tests/emu/data` son las
capturas de `runs/box-{fabrica,cfw}/pantalla.png`.

Opt-in (arranque completo, ~2,5 min):

```bash
A6000_UI=1 A6000_NAND=<nand> .venv/bin/python -m pytest tests/emu/test_ui_pinta.py -q -s
```
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DATOS = Path(__file__).parent / "data"
PARCHE = "170-termistor-caja-medido.patch"


def test_el_parche_del_termistor_esta_en_la_pila_y_pone_637():
    """637 = 0x027D, dentro de la banda del juego D (0x244..0x2B4) que lee upm."""
    orden = (RAIZ / "scripts/emu/maquina/orden.txt").read_text()
    assert PARCHE in orden
    texto = (RAIZ / "scripts/emu/maquina" / PARCHE).read_text()
    assert "out[0x3a] = 0x7d;" in texto and "out[0x3b] = 0x02;" in texto
    assert "OFF_BY_BOX_THERMAL" in texto, "el comentario dice qué cadena cierra"


@pytest.mark.parametrize("png", ["ui-fabrica-134.png", "ui-cfw-134.png"])
def test_las_capturas_de_referencia_pintan(png):
    """Golden: las dos NAND (fábrica y CFW) pintan el diálogo, no una pantalla negra."""
    from PIL import Image

    im = Image.open(DATOS / png).convert("RGB")
    assert im.size == (640, 480)
    colores = len(im.getcolors(1 << 20) or [])
    assert colores >= 100, f"{png}: {colores} colores, se esperaba el diálogo (~134)"


@pytest.mark.skipif(os.environ.get("A6000_UI") != "1", reason="arranque completo (~2,5 min): A6000_UI=1")
def test_el_cfw_no_se_apaga_y_pinta(tmp_path):
    """Prueba de extremo a extremo: `stay off` no aparece y la pantalla no es negra."""
    nand = os.environ.get("A6000_NAND")
    if not nand:
        pytest.skip("sin A6000_NAND")
    import time

    import completa as K  # type: ignore[import-not-found]

    s = K.Sesion(Path(nand).expanduser(), tmp_path / "vm")
    try:
        fin = time.time() + 150
        while time.time() < fin and s.vivo():
            time.sleep(15)
        s.captura(tmp_path / "pantalla.png")
        (tmp_path / "ulog.txt").write_text("\n".join(s.ulog()))
        log = s.qemu_log()
    finally:
        s.para()
    from PIL import Image

    assert "stay off" not in log, "se apagó: la cadena térmica sigue viva"
    colores = len(Image.open(tmp_path / "pantalla.png").convert("RGB").getcolors(1 << 20) or [])
    assert colores >= 100, f"pantalla negra ({colores} colores)"


def test_la_aceptacion_no_da_por_bueno_lo_que_no_puede_medir():
    """`verifica` sin el paquete base y `foto` sin SD salen BLOQUEADOS con causa, no en verde."""
    texto = (RAIZ / "scripts/emu/aceptar.py").read_text()
    assert "bloqueado\": True" in texto
    assert "falta el paquete base para verificar" in texto
    assert "D-20" in texto and "no hay DCIM que mirar" in texto
    assert "pantalla se queda negra" in texto, "la causa medida de D-20"
    assert "K.Sesion(copia, carpeta / \"vm\")" in texto, "la máquina corre sin SD mientras D-20 siga abierta"


def test_los_umbrales_termicos_son_los_del_modulo_de_la_camara():
    """Golden con referencia real: los desplazamientos del juego D salen de `upm.ko`.

    `a6k_termica_lo/hi` de `hw/arm/sony_a6000.c` son *desplazamientos* dentro del `.data` de upm
    (0x244…0x24C y 0x260…0x268 para el juego D). Se comprueban contra el desensamblado del módulo
    que trae la cámara: `upm_calc_heat_alert_box` (`0x6968` en `analysis/camera-extract/usr/kmod/
    upm.ko`) los lee con `ldrb`. Sin el árbol de la cámara la prueba se salta.
    """
    import shutil
    import subprocess

    modulo = RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-extract/usr/kmod/upm.ko"
    if not modulo.is_file():
        pytest.skip(f"sin upm.ko de la cámara: {modulo}")
    if not shutil.which("llvm-objdump"):
        pytest.skip("sin llvm-objdump")
    d = subprocess.run(["llvm-objdump", "-d", "--triple=armv7-linux-gnueabi",
                        "--start-address=0x6968", "--stop-address=0x6c68", str(modulo)],
                       capture_output=True, text=True, check=False).stdout
    # los que upm_calc_heat_alert_box lee de verdad en el módulo de la cámara
    for off in (0x240, 0x241, 0x244, 0x245, 0x248, 0x25C, 0x25D, 0x260, 0x261, 0x264, 0x268):
        assert f"#0x{off:x}]" in d, f"upm.ko no lee +0x{off:x}: el juego D del modelo no cuadra"
