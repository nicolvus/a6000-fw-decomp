"""`escalera --updater` sin PC no instala porque el actualizador espera al PC: se dice en el JSON.

D-18: con `--updater` el núcleo del actualizador arranca y su userland se queda en `Darwin: state 4
(update mode)` para siempre (`runs/dev-viejo`: 443 líneas en 8 min, 0 `Kernel Jump`, 0
`SSBI Create`, `escalera.json` = `{"sellada": false}`). Eso **no** es una divergencia: `state 4` es
la petición del invitado al sub-micro para entrar en modo actualización (protocolo de
`ud_darwin_init`, E24-02 §2), y el que instala es el PC que manda las tramas `0x14`/`0x15`. El mismo
camino con PC (`escalera <dat> --usb`) instala y sella (`runs/esc184`, `runs/esc-h1`, `runs/esc-h2`).

Lo que se arregla aquí es que el arnés lo **nombre**: antes una corrida `--updater` salía como
`sellada: false` y se leía como «la escalera no funciona».
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K

# Lo que deja `runs/dev-viejo/vm/qemu.log` (recortado): el actualizador arranca y su userland pide
# el modo actualización una y otra vez, sin que nadie le mande el paquete.
LOG_SIN_PC = """qemu-system-arm: info: sony-a6000: L: stage 2 — kernel 977820 B @0x81528000, initrd 3809280 B @0x80628000 from NAND
qemu-system-arm: info: sony-a6000: Darwin: state 4 (update mode)
qemu-system-arm: info: sony-a6000: Darwin: state 4 (update mode)
qemu-system-arm: info: sony-a6000: Darwin: state 4 (update mode)
"""

# Lo que deja `runs/esc184/vm/qemu.log`: el mismo camino, con el PC detrás, sella.
LOG_CON_PC = """qemu-system-arm: info: sony-a6000: L: stage 2 — kernel 977820 B @0x81528000, initrd 3809280 B @0x80628000 from NAND
qemu-system-arm: info: sony-a6000: Darwin: state 4 (update mode)
qemu-system-arm: info: sony-a6000: Darwin: state 4 (update mode)
qemu-system-arm: info: sony-a6000: R_REQ#1 (MISC_RSTREQ_SET 0x11)
qemu-system-arm: info: sony-a6000: power-on after OFF_BY_BIS (DDR kept)
qemu-system-arm: info: sony-a6000: L: LD3: Load Image WBI1 MODE#11
"""


def test_sin_pc_el_actualizador_espera():
    """`state 4` repetido y ninguna señal de la escalera: esperando al PC."""
    assert K.esperando_pc(LOG_SIN_PC) is True


def test_con_pc_y_sellando_no_es_espera():
    """Con la escalera encadenada (LD3) no se etiqueta de «esperando»."""
    assert K.esperando_pc(LOG_CON_PC) is False


def test_un_log_cualquiera_no_es_espera():
    assert K.esperando_pc("") is False
    assert K.esperando_pc("qemu-system-arm: info: sony-a6000: L: stage 1 (loader)\n") is False


def test_la_escalera_lo_deja_en_su_json():
    """El JSON de la corrida dice el estado y qué hacer, en vez de un `sellada: false` a secas."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    trozo = fuente[fuente.index("def escalera("):fuente.index("class Servicio:")]
    assert '"esperando_pc"' in trozo
    assert "--usb" in trozo


def test_la_ayuda_de_updater_no_promete_una_escalera():
    """La ayuda del flag decía «corre la escalera BIS»: sin PC no corre nada."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    ayuda = [ln for ln in fuente.splitlines() if "updater" in ln and "help=" in ln]
    assert ayuda, "ha desaparecido la ayuda de --updater"
    assert all("escalera BIS" not in ln for ln in ayuda), ayuda
    assert any("PC" in ln or "Darwin" in ln for ln in ayuda)
