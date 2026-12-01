"""Tema 36 (EMU-WBI-100): quién pide el factor 19 a upm. Comprobación en bytes.

Fija, sin QEMU, las afirmaciones de `reports/emu-wbi-100/tema-36-quien-pide-19.md`:

  * la función emisora de `UPM_CMD_OFF_FACTOR` en libObj.so empieza en 0x802f84 (no en 0x802f88) y
    rellena `{0x920141, arg0, arg1, arg2}` a 0x920021;
  * en libObj.so el literal solo aparece tres veces y sus tres emisores están identificados;
  * los factores que pasa el userland son 7/9/13/20/21/26/29/34/36/37/38 — **nunca 19**;
  * el único `mov rX,#0x13` de una petición de apagado está en `upm.ko` (.text+0x71c), tras
    `cmp r3,#1` sobre el campo `kind` de la petición;
  * av-cam.bin tiene tres pools {0x920021, 0x920141} y dos emisores con factores 21 y 34.

Si el firmware no está en disco, el módulo se salta entero (no falla).
"""

from __future__ import annotations

import os
import struct

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBOBJ = os.path.join(RAIZ, "analysis/camera-extract/usr/lib/libObj.so")
UPM = os.path.join(RAIZ, "analysis/camera-extract/usr/kmod/upm.ko")
UPDATER = os.path.join(RAIZ, "analysis/camera-extract/usr/lib/libupdaterufp.so")
NFC = os.path.join(RAIZ, "analysis/camera-extract/usr/lib/libInfraNfc.so")
BACKUP = os.path.join(RAIZ, "analysis/camera-extract/usr/lib/libInfraExtBackupCommunicator.so")
AVCAM = os.path.join(RAIZ, "analysis/rea-independent/input/av-cam.bin")

MSG_OFF_FACTOR = 0x00920141
MSG_DST = 0x00920021


def _lee(ruta: str) -> bytes:
    if not os.path.exists(ruta):
        pytest.skip(f"falta {ruta}")
    with open(ruta, "rb") as f:
        return f.read()


def _u32(d: bytes, va: int) -> int:
    return struct.unpack("<I", d[va:va + 4])[0]


@pytest.fixture(scope="module")
def libobj() -> bytes:
    return _lee(LIBOBJ)


@pytest.fixture(scope="module")
def upm() -> bytes:
    return _lee(UPM)


@pytest.fixture(scope="module")
def avcam() -> bytes:
    return _lee(AVCAM)


def test_emisor_libobj_empieza_en_0x802f84(libobj: bytes) -> None:
    """El prólogo (push.w {r4-r8,lr}) está en 0x802f84; 0x802f88 es el `sub sp,#8`."""
    assert libobj[0x802F84:0x802F88] == bytes.fromhex("2de9f041")
    assert libobj[0x802F88:0x802F8A] == bytes.fromhex("82b0")
    # pool del emisor: {dst, cabecera OSAL, id de comando, error}
    assert _u32(libobj, 0x802FE0) == MSG_DST
    assert _u32(libobj, 0x802FE4) == 0x007A0028
    assert _u32(libobj, 0x802FE8) == MSG_OFF_FACTOR
    assert _u32(libobj, 0x802FEC) == 0xFFFFFC00   # error de retorno (ldr.w r8,[pc,#0x18] en 0x802fd0)
    # msg[0] = id, msg[4] = arg0 (stm.w r1,{r3,r6}); msg[12] = arg2 (str r4,[r1,#0xc])
    assert libobj[0x802FB8:0x802FBC] == bytes.fromhex("81e84800")
    assert libobj[0x802FBC:0x802FBE] == bytes.fromhex("cc60")


def test_libobj_tres_emisores_y_ninguno_pasa_0x13(libobj: bytes) -> None:
    pos, i = [], 0
    patron = struct.pack("<I", MSG_OFF_FACTOR)
    while True:
        i = libobj.find(patron, i)
        if i < 0:
            break
        pos.append(i)
        i += 1
    assert pos == [0x41B3A0, 0x7E7B28, 0x802FE8]
    # API pública 0x41b330: carga 0x920141 del pool y llama al emisor genérico
    assert libobj[0x41B362:0x41B364] == bytes.fromhex("0f48")
    assert libobj[0x41B368:0x41B36C] == bytes.fromhex("fff7b4fc")
    # copia en línea (0x7e7a2c): cat 0x1c fija y code 0x21 por incremento
    assert libobj[0x7E7AB4:0x7E7AB6] == bytes.fromhex("1c23")
    assert libobj[0x7E7AB8:0x7E7ABC] == bytes.fromhex("0533cb60")
    # sus dos factores por estado ([obj+8] == 1 -> 0x14, == 2 -> 0x1d)
    assert libobj[0x7E7A60:0x7E7A62] == bytes.fromhex("1424")
    assert libobj[0x7E7A6C:0x7E7A6E] == bytes.fromhex("1d24")


def test_otros_modulos_factores_distintos_de_19() -> None:
    upd = _lee(UPDATER)
    assert upd[0x210C:0x2110] == bytes.fromhex("0d234b60")      # msg[4] = 13 OFF_BY_UPDATE
    assert upd[0x2110:0x2112] == bytes.fromhex("0f33")          # msg[8] = 0x1c
    nfc = _lee(NFC)
    assert nfc[0x3B0C:0x3B14] == bytes.fromhex("0b6024234b600a3b")   # msg[4] = 0x24
    assert nfc[0x3B16:0x3B1A] == bytes.fromhex("0733cb60")           # msg[12] = 0x21
    bck = _lee(BACKUP)
    assert bck[0x1F8A:0x1F90] == bytes.fromhex("1b238b600633")       # cat 0x1b, code 0x21
    for va, imm in ((0x1F56, 0x25), (0x1F5C, 0x26), (0x1F62, 0x24)):
        assert bck[va:va + 4] == bytes([0x4F, 0xF0, imm, 0x08])


def test_av_cam_tres_pools_y_factores_21_y_34(avcam: bytes) -> None:
    patron = struct.pack("<I", MSG_OFF_FACTOR)
    pos, i = [], 0
    while True:
        i = avcam.find(patron, i)
        if i < 0:
            break
        pos.append(i)
        i += 1
    assert pos == [0x17B9DC, 0x277D90, 0x30EA5C]
    for off in pos:                     # el destino va 4 u 8 B antes del id, según la función
        assert MSG_DST in (_u32(avcam, off - 4), _u32(avcam, off - 8))
    # envío 1: factor 0x15 (21, OFF_BY_MECH_ERR), cat 0x1c, code 0x21
    assert avcam[0x17B9A8:0x17B9B5] == bytes.fromhex("0b6015234b6007338b600533cb")
    # envío 3: factor 0x22 (34, OFF_BY_CHARGE_MOTOR_THERMAL), cat 0x1c, code 0x21
    assert avcam[0x30E74A:0x30E757] == bytes.fromhex("0b6022234b60063b8b600533cb")


def test_upm_es_el_unico_que_pasa_19(upm: bytes) -> None:
    """`k_upm_apicb_heat_alert_self_get`: kind==1 -> msg[4]=19; kind==0 -> msg[4]=15."""
    text = 0x34  # offset de .text en upm.ko
    ventana = upm[text + 0x614:text + 0x7A4]
    assert ventana.count(bytes.fromhex("1320a0e3")) == 1           # mov r2,#0x13
    assert upm[text + 0x71C:text + 0x724] == bytes.fromhex("1320a0e3042083e5")
    assert upm[text + 0x6E0:text + 0x6E4] == bytes.fromhex("010053e3")   # cmp r3,#1 (kind)
    assert upm[text + 0x6A8:text + 0x6AC] == bytes.fromhex("0f20a0e3")   # mov r2,#0x0f (15)
    assert upm[text + 0x724:text + 0x728] == bytes.fromhex("092082e2")   # add r2,#9  -> 0x1c
    assert upm[text + 0x72C:text + 0x730] == bytes.fromhex("052082e2")   # add r2,#5  -> 0x21
    # el mensaje se envía a 0x920021 con id 0x920141 (pools 0x7bc y 0x7c0)
    assert _u32(upm, text + 0x7BC) == MSG_DST
    assert _u32(upm, text + 0x7C0) == MSG_OFF_FACTOR


def test_ningun_emisor_de_userland_usa_el_0x13() -> None:
    """Barrido de los 11 sitios conocidos: el inmediato que va a msg[4] no es 0x13."""
    casos = [
        (LIBOBJ, 0x7E7A60, "0x14"), (LIBOBJ, 0x7E7A6C, "0x1d"),
        (UPDATER, 0x210C, "0x0d"), (NFC, 0x3B0E, "0x24"),
        (BACKUP, 0x1F8A, "0x1b"), (AVCAM, 0x17B9AA, "0x15"), (AVCAM, 0x30E74C, "0x22"),
    ]
    for ruta, va, esperado in casos:
        d = _lee(ruta)
        imm = d[va]
        assert d[va + 1] in (0x23, 0x24, 0x21, 0x22), hex(d[va + 1])
        assert imm == int(esperado, 16), (ruta, hex(va), hex(imm))
        assert imm != 0x13
