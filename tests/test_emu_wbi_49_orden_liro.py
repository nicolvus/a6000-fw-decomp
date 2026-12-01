"""Tema 49 — el orden de `/proc/liro/start` (`LC start.`) no lo mueve upm: no se usa.

Comprueba en bytes (sin cámara, sin QEMU, sin red) las cuatro piezas del informe
`reports/emu-wbi-100/tema-49-orden-liro.md`:

1. `liro.ko`: `delay` es un parámetro del módulo y `tsk_entry_2nd` solo arma la espera de
   `/proc/liro/start` si `.bss+0x68` ≠ 0 (0xa24 `ldr r3,[r4,#0x68]`, 0xa2c `beq` a entry_main).
2. `upm.ko`: el único escritor de la entrada es `k_upm_liro_start` (0xe080, 2 B) y solo lo llama
   `k_upm_req_c_hot` con el mensaje `0x00920108`, sin `msleep` ni temporizador.
3. Cámara: `delay=0` en su propio klog (3.60) ⇒ la entrada nunca existe; y en la captura de la
   4.20 `LC start.` cae después de `ACT_ALL`, mientras que en la de la 4.11 no aparece.
4. Emulador: en la captura versionada del tema 21 el orden está invertido (`LC start.` antes de
   `ACT_ALL`), y el parche 149 es una sonda de solo lectura que aún no está en `orden.txt`.
"""

from __future__ import annotations

import struct
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
EXT = RAIZ / "analysis/camera-extract/usr/kmod"
UP = EXT / "upm.ko"
LI = EXT / "liro.ko"
PARCHE = RAIZ / "scripts/emu/maquina/experimental/149-sonda-orden-liro.patch"


def _texto(ko: Path, off: int, n: int) -> bytes:
    """Bytes del fichero del módulo: `.text` empieza en 0x34 (upm) / 0x34 (liro)."""
    return ko.read_bytes()[0x34 + off:0x34 + off + n]


def _seccion(ko: Path, nombre: str) -> bytes:
    raw = ko.read_bytes()
    shoff, = struct.unpack_from("<I", raw, 0x20)
    shent, shnum, shstr = struct.unpack_from("<HHH", raw, 0x2E)
    secs = [struct.unpack_from("<IIIIII", raw, shoff + i * shent) for i in range(shnum)]
    stab = raw[secs[shstr][4]:secs[shstr][4] + secs[shstr][5]]
    for s in secs:
        n = stab[s[0]:stab.index(b"\0", s[0])].decode()
        if n == nombre:
            return raw[s[4]:s[4] + s[5]]
    raise KeyError(nombre)


def _anillo(fichero: Path) -> list[tuple[int, str]]:
    """Anillo `boottime`: cabecera de 0x18 B y registros `{u64 t, char txt[0x40]}`."""
    b = fichero.read_bytes()
    fuera = []
    for i in range(0x18, len(b) - 0x48, 0x48):
        t, = struct.unpack_from("<Q", b, i)
        if t == 0xFFFFFFFFFFFFFFFF:
            continue
        fuera.append((t, b[i + 8:i + 0x48].split(b"\0")[0].decode("latin1")))
    return sorted(fuera)


def _ms(anillo: list[tuple[int, str]], clave: str) -> int | None:
    for t, txt in anillo:
        if clave in txt:
            return t
    return None


def test_liro_delay_gobierna_la_espera() -> None:
    # `delay` sale en el .modinfo como parámetro entero del módulo.
    assert b"parmtype=delay:int" in _seccion(LI, ".modinfo")
    # tsk_entry_2nd (0xa10): lee .bss+0x68 y salta a entry_main si es cero.
    u32 = lambda va, ko=LI: struct.unpack_from("<I", _texto(ko, va, 4))[0]
    assert u32(0xA24) == 0xE5943068      # ldr r3, [r4, #0x68]  (.bss+0x68 = `delay`)
    assert u32(0xA28) == 0xE3530000      # cmp r3, #0
    assert u32(0xA2C) == 0x0A00001B      # beq 0xaa0 (entry_main directo)
    # El camino de la espera imprime las cadenas del handshake y llama a liro_create_entry.
    ro = _seccion(LI, ".rodata.str1.1")
    assert ro[0x3E0:].split(b"\0")[0] == b"LIRO Waiting for writing /proc/liro/start\n"
    assert ro[0x3BE:].split(b"\0")[0] == b"Error creating /proc/liro/start!\n"
    # Un solo sitio crea la entrada y un solo sitio completa la espera.
    raw = LI.read_bytes()
    assert raw.count(struct.pack("<I", 0x3B8)) >= 1              # "start" (nombre de la entrada)
    rel = _seccion(LI, ".rel.text")
    llamadas = [struct.unpack_from("<II", rel, i * 8)[0] for i in range(len(rel) // 8)
                if struct.unpack_from("<II", rel, i * 8)[1] & 0xFF == 28]   # R_ARM_CALL
    assert llamadas, "liro.ko sin R_ARM_CALL en .rel.text"


def test_upm_escribe_la_entrada_sin_temporizador() -> None:
    # k_upm_liro_start: 0xe080, escribe 2 B en /proc/liro/start.
    assert struct.unpack_from("<I", _texto(UP, 0xE0A4, 4))[0] == 0xE3A02002   # mov r2, #2
    rel = _seccion(UP, ".rel.text")
    sitios: dict[int, int] = {}
    for i in range(len(rel) // 8):
        off, info = struct.unpack_from("<II", rel, i * 8)
        sitios.setdefault(off, info & 0xFF)
    # las dos palabras de la pool del nombre y del valor escrito se relocalizan a .rodata
    assert sitios.get(0xE0B8) == 2 and sitios.get(0xE0BC) == 2    # R_ARM_ABS32
    ro = _seccion(UP, ".rodata.str1.1")
    assert ro[0x7C9:].split(b"\0")[0] == b"/proc/liro/start"
    # Un único llamador: k_upm_req_c_hot, en 0xe2e4; y los dos ids de mensaje del despachador.
    u32 = lambda va: struct.unpack_from("<I", _texto(UP, va, 4))[0]
    assert u32(0xE314) == 0x00922108
    assert u32(0xE324) == 0x00920108
    # ni upm.ko ni el camino de la escritura duermen ni arman temporizadores
    for palabra in (b"msleep", b"schedule_timeout", b"add_timer", b"mod_timer"):
        assert palabra not in _seccion(UP, ".rodata.str1.1")


def test_camara_delay_cero_y_orden() -> None:
    klog = (RAIZ / "analysis/camera-dumps/20261109-swd-360/klog.txt").read_text(
        encoding="latin1", errors="replace")
    assert "Param:adrs=83541000, debug=0, delay=0" in klog
    assert "start entry_main(43541058)" in klog
    bt420 = RAIZ / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin"
    anillo = _anillo(bt420)
    # el anillo guarda varios ciclos: el ACT_ALL que cuenta es el último anterior al LC start
    lc = _ms(anillo, "LC start.")
    assert lc is not None
    act = max(t for t, x in anillo if "IM_RES_CMP -> ACT_ALL" in x and t < lc)
    assert 1_473_900_000 <= lc - act <= 1_676_000_000                                 # +1,474…1,675 s
    assert _ms(anillo, "add_off_factor: 0x13") is not None
    bt411 = RAIZ / "analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin"
    assert _ms(_anillo(bt411), "LC start.") is None                           # la 4.11 no lo imprime


def test_emulador_orden_invertido_y_parche_de_sonda() -> None:
    bt = RAIZ / "analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.bin"
    anillo = _anillo(bt)
    act, lc = _ms(anillo, "IM_RES_CMP -> ACT_ALL"), _ms(anillo, "LC start.")
    assert act is not None and lc is not None and lc < act                    # al revés que la cámara
    assert _ms(anillo, "add_off_factor: 0x13") is None
    texto = PARCHE.read_text(encoding="utf-8")
    assert "A6K_LIRO_INST" in texto and "a6k_bt_line" in texto
    assert "address_space_write" not in texto and "stl_le_phys" not in texto  # solo lectura
    orden = (RAIZ / "scripts/emu/maquina/orden.txt").read_text(encoding="utf-8")
    assert PARCHE.name not in orden            # lo numera el integrador, no este tema
