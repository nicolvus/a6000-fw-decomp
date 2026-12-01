"""Tema 50 — quién publica la temperatura de caja de av-cam y por qué no publicaba.

Comprueba en bytes (sin cámara, sin QEMU, sin red) la cadena del informe
`reports/emu-wbi-100/tema-50-publicacion-avcam.md`:

1. `av-cam.bin` decodifica el código de caja de la trama del sub-micro en
   `0x43989EC8` (`code = src[0x2a] << 8 | src[0x29]` → objeto `+0x70`/`+0x72`), con
   `src = trama + 0x11`, o sea `trama + 0x3A`/`0x3B` = el termistor de caja del
   *slot A* (parche 13) y lo que sondea el 139.
2. `0x43B5CC3A` formatea el bloque de 4 B `{validez, 00, código u16}` a partir de
   ese objeto (`+0x72` → `[0]`, `+0x70` → `[2..3]`).
3. `0x4398CA74` lo **publica** con el id `0x2802DF` por el carril de servicio del
   ORIL (`0x435612EC` = `blx [obj+0x14][+0x1F4]`), que es exactamente lo que
   `upm.ko` tiene apuntado como cliente (`upm.ko` fichero `0x81A8` = `0x2802DF`,
   `0x81AC` = `.data+0x346`).
4. El modelo térmico que ya existe (`13-termicos`) escribe el código de caja del
   slot A en `out[0x3A]`/`out[0x3B]`, que es la fuente de (1).
"""

from __future__ import annotations

import struct
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
UPM = RAIZ / "analysis/camera-extract/usr/kmod/upm.ko"

BASE = 0x43541000          # VA del fichero av-cam.bin (VA == 0x43541000 + offset)
SRC_TRAMA = 0x11           # tema 39: el decodificador recibe trama + 0x11


def _av(va: int, n: int) -> bytes:
    return AVCAM.read_bytes()[va - BASE:va - BASE + n]


def _w(path: Path, off: int) -> int:
    return struct.unpack_from("<I", path.read_bytes(), off)[0]


def test_decodificador_lee_el_termistor_de_caja_de_la_trama() -> None:
    """0x43989EC8: code = (src[0x2a] << 8) | src[0x29], validez = 1.

    Y `src = trama + 0x11`, así que los dos bytes son `trama+0x3A`/`0x3B`: el mismo
    sitio que escribe el modelo térmico del 13 y el que sondea el 139.
    """
    assert _av(0x43989EC8, 24) == bytes.fromhex(
        "08b5"          # push {r3, lr}
        "90f82a20"      # ldrb.w r2, [r0, #0x2a]
        "90f82930"      # ldrb.w r3, [r0, #0x29]
        "43ea0223"      # orr.w  r3, r3, r2, lsl #8
        "a1f87030"      # strh.w r3, [r1, #0x70]
        "0123"          # movs   r3, #1
        "81f87230"      # strb.w r3, [r1, #0x72]
    )
    assert SRC_TRAMA + 0x29 == 0x3A
    assert SRC_TRAMA + 0x2A == 0x3B


def test_bloque_publicado_es_validez_y_codigo() -> None:
    """0x43B5CC3A: payload[0] = obj[0x72] (validez), payload[2..3] = obj[0x70] (código)."""
    assert _av(0x43B5CC3A, 22) == bytes.fromhex(
        "10b5"          # push {r4, lr}
        "0446"          # mov  r4, r0
        "2ff687fe"      # bl   0x4398C950  (objeto del módulo)
        "90f87230"      # ldrb.w r3, [r0, #0x72]
        "2370"          # strb r3, [r4]
        "b0f87000"      # ldrh.w r0, [r0, #0x70]
        "6080"          # strh r0, [r4, #2]
        "10bd"          # pop  {r4, pc}
    )


def test_publicador_usa_el_servicio_0x2802df() -> None:
    """0x4398CA74: cerrojo, rellena el bloque, lo suelta y publica 0x2802DF."""
    assert _av(0x4398CA74, 18) == bytes.fromhex(
        "10b5"          # push {r4, lr}
        "0446"          # mov  r4, r0
        "0120"          # movs r0, #1
        "d4f7cff1"      # bl   0x43560E1C  (tomar el cerrojo)
        "2046"          # mov  r0, r4
        "d0f1dbf8"      # bl   0x43B5CC3A  (bloque publicado)
        "0120"          # movs r0, #1
    )
    assert _w(AVCAM, 0x4398CA98 - BASE) == 0x2802DF      # literal del id publicado
    assert _av(0x435612EC, 18) == bytes.fromhex(
        "08b5"          # push {r3, lr}
        "044b" "044a"   # ldr  r3, [pc]; ldr r2, [pc]
        "7b44"          # add  r3, pc
        "9b58"          # ldr  r3, [r3, r2]
        "5b69"          # ldr  r3, [r3, #0x14]
        "d3f8f431"      # ldr.w r3, [r3, #0x1f4]   ← carril de publicación del ORIL
        "9847"          # blx  r3
    )


def test_el_cliente_del_id_es_upm_y_copia_a_data_mas_0x346() -> None:
    """`upm.ko` tiene la tabla {id, destino} con 0x2802DF → `.data+0x346`."""
    assert _w(UPM, 0x81A8) == 0x2802DF
    assert _w(UPM, 0x81AC) == 0x346
    assert _w(UPM, 0x81B0) == 0x2803C5     # vecino: misma tabla
    assert _w(UPM, 0x81B4) == 0x34A


def test_av_cam_pide_el_servicio_0x2802e0_y_el_modelo_ya_escribe_la_trama() -> None:
    """El hermano de 0x43989F08 busca el servicio 0x2802E0 (15 golpes medidos).

    Y el parche 13 (modelo térmico) escribe el código de caja justo en los dos bytes
    que consume (1): no hace falta inventar ninguna publicación, solo el valor.
    """
    assert _av(0x43989F08, 2) == bytes.fromhex("7fb5")   # push {r0-r6, lr}
    # ldr r0,[pc,#0x90] en 0x43989F18 → pool 0x43989FAC = 0x2802E0
    assert _w(AVCAM, 0x43989FAC - BASE) == 0x2802E0
    assert _av(0x43989F18, 4) == bytes.fromhex("2448") + bytes.fromhex("6946")

    modelo = (RAIZ / "scripts/emu/maquina/13-termicos.patch").read_text()
    assert "out[0x3a] = s->submicro_box_temp & 0xff;" in modelo
    assert "out[0x3b] = (s->submicro_box_temp >> 8) & 0xff;" in modelo
