"""EMU-FID-LIRO-OOPS: el oops de `liro-kliro_99` es una **división por cero** de av-cam.

D-37 dejó el oops como causa del reinicio del vigilante y EMU-FID-LIRO-OOPS como la ficha viva.
Medido el 08-12-2026 (bytes y gdb sobre la máquina en marcha):

* `PC is at 0x43a3aa5a` es `strb r3,[r3]` con `r3` recién puesto a cero por `movs r3,#0` en
  `0x43a3aa58` (fichero `0x4F9A58`): el invitado **se escribe a sí mismo en la dirección 0**, no
  desreferencia un puntero que venga de un registro del modelo.
* Esos 30 bytes (`0023 1b70` + cuatro `08b5`/`bl` + `7047`) están **idénticos** en el av-cam de la
  A6000 (3.21), de la A7S (3.20) y de la A6300 → es una rutina de pánico compartida de Sony.
* Se entra siempre por el stub `0x43a3aa62` (`push {r3,lr}` → `bl 0x43a3aa58`), que deja
  `LR = 0x43a3aa69`: por eso **todos** los oops de esta familia traen el mismo LR.
* Las **únicas** dos referencias a ese stub son `B.W` desde las rutas de divisor cero de
  `__aeabi_uidiv` (`0x4355fd48`) y `__aeabi_idiv` (`0x4355fff8`), y sólo saltan a la trampa cuando
  el dividendo también es 0 (`cbz r0`): con divisor 0 y dividendo distinto de 0 devuelven `−1`. Es
  decir: la trampa exige **0/0**.

La primera comprobación es la que muerde: `completa.oops_pc` y `TRAMPA_DIV0` no existían antes del
cambio, así que la tabla de `arranques_perfil` decía «hubo oops» sin decir de qué familia. Las de
bytes se saltan solas si el `av-cam.bin` no está en este clon (no se versiona).
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
BASE = 0x43541000          # base real de LIRO (klog: `entry_resume:43541078`), NO 0x43540000
TRAMPA = 0x43A3AA58        # `movs r3,#0` / `strb r3,[r3]`
STUB = 0x43A3AA62          # `push {r3,lr}; bl 0x43a3aa58` (la entrada que deja LR=0x43a3aa69)
BLOB = bytes.fromhex("00231b7008b5fff7fbff08b5fff7f8ff08b5fff7f5ff08b5fff7f2ff7047")
AVCAM = (RAIZ / "analysis/rea-independent/input/av-cam.bin",
         Path.home() / "Documents/a6000/sony-a6000-electronic-shutter"
         / "analysis/rea-independent/input/av-cam.bin")


def imagen() -> bytes:
    for p in AVCAM:
        if p.exists() and p.resolve().exists():
            return p.resolve().read_bytes()
    pytest.skip("falta av-cam.bin (no se versiona): aquí sólo corren las pruebas de fuente")


def test_el_anillo_dice_de_que_familia_es_el_oops():
    """`completa.oops_pc` saca el `PC is at` del klog: es lo que separa la trampa de otro fallo."""
    import completa as C

    assert C.TRAMPA_DIV0 == "0x43a3aa5a", "la trampa medida es 0x43a3aa5a (strb r3,[r3])"
    # líneas literales de runs/d37-pausa-20261208-015824/w1-klog.txt
    klog = [
        "[    6.089130] UDIF: resume end:   unified drivers",
        "[    6.467764] Unable to handle kernel NULL pointer dereference at virtual address 00000000",
        "[    6.474682] PC is at 0x43a3aa5a",
        "[    6.475100] pc : [<43a3aa5a>]    lr : [<43a3aa69>]    psr: 60000133",
    ]
    assert C.oops_pc(klog) == ["0x43a3aa5a"]
    assert C.oops_pc(["[    1.0] PC is at free_block+0x4c/0x160"]) == ["free_block+0x4c/0x160"]


def test_la_trampa_son_los_bytes_de_av_cam_y_no_un_cero_del_modelo():
    """En el PC del oops el firmware hace `movs r3,#0; strb r3,[r3]`: el cero lo pone él."""
    d = imagen()
    off = TRAMPA - BASE
    assert d[off:off + 2] == bytes.fromhex("0023"), "0x43a3aa58 tiene que ser movs r3,#0"
    assert d[off + 2:off + 4] == bytes.fromhex("1b70"), "0x43a3aa5a tiene que ser strb r3,[r3]"
    assert d[off:off + len(BLOB)] == BLOB
    assert d.count(BLOB) == 1, "la trampa aparece una sola vez en av-cam.bin"
    # el 0x4FAA5A del encargo es una página más allá: la base de LIRO es 0x43541000
    assert d[0x4FAA5A:0x4FAA5E] != bytes.fromhex("00231b70")


def _salto(d: bytes, off: int) -> tuple[str, int] | None:
    """(tipo, destino) si en `off` hay un BL o un B.W de 32 bits de Thumb-2."""
    if (d[off + 1] & 0xF8) != 0xF0:      # hw1 bits 15:11 = 11110 (instrucción de 32 bits)
        return None
    h1, h2 = struct.unpack_from("<HH", d, off)
    tipo = {3: "bl", 2: "b.w"}.get(h2 >> 14)
    if tipo is None or (tipo == "bl" and not h2 & 0x1000):
        return None
    s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
    imm = ((s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22)
           | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1))
    if imm & (1 << 24):
        imm -= 1 << 25
    return tipo, BASE + off + 4 + imm


def test_solo_se_llega_por_las_dos_divisiones_y_solo_con_0_entre_0():
    """Las únicas referencias al stub son los `B.W` de las rutas de divisor cero de libgcc."""
    d = imagen()
    refs = [(BASE + off, s[0]) for off in range(0, len(d) - 4, 2)
            if (s := _salto(d, off)) and s[1] == STUB]
    fuera = sorted(r for r in refs if not (TRAMPA <= r[0] < TRAMPA + 0x20))
    assert fuera == [(0x4355FD48, "b.w"), (0x4355FFF8, "b.w")]
    # y las dos rutas que saltan son las de divisor cero de __aeabi_uidiv / __aeabi_idiv
    assert d[0x4355FAF6 - BASE:0x4355FAF6 - BASE + 4] == bytes.fromhex("c0f02481"), \
        "0x4355faf6 es el `blo.w` de __aeabi_uidiv hacia su ruta de divisor cero"
    assert d[0x4355FD6A - BASE:0x4355FD6A - BASE + 4] == bytes.fromhex("00f03e81"), \
        "0x4355fd6a es el `beq.w` de __aeabi_idiv hacia la suya"


def test_la_tabla_de_arranques_distingue_la_familia():
    """`arranques_perfil` publica `oops_pc` por arranque y `oops_trampa` en el resumen."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text()
    assert 'r["oops_pc"] = oops_pc(klog)' in fuente
    assert '"oops_trampa": sum(TRAMPA_DIV0 in r["oops_pc"] for r in res)' in fuente
    assert re.search(r'^TRAMPA_DIV0 = "0x43a3aa5a"', fuente, re.MULTILINE)
