"""EMU-WBI-100 tema 33 — «LC start.» de av-cam: quién la imprime y qué hace.

Verifica en bytes (sin QEMU y sin cámara) lo que sostiene el informe
`reports/emu-wbi-100/tema-33-lc-re.md`:

1. La cadena `"LC start. \\0"` está una sola vez en `av-cam.bin`, en el fichero
   0x766727 ⇒ VA **0x43CA7727** (convenio del repo, `VA = 0x43541000 + offset`).
2. No hay **ningún** puntero absoluto a esa VA ni a su offset (ni `u32`, ni
   `movw/movt`): en `av-cam.bin` los literales de `.rodata` son **desplazamientos
   PC-relativos** y el código los materializa con `ldr rD,[pc,#imm]` + `add rD,pc`.
3. El único sitio que la materializa es el par 0x437C1560 (`32 4b`, carga
   0x004E61C1 del pool 0x437C162C) + 0x437C1562 (`7b 44`, `add r3,pc`), dentro de
   la función que entra en 0x437C1468 (`30 b5 85 b0`).
4. Esa función escribe un **mensaje de texto** con `vsnprintf` (0x439C1C2C) y
   formato `"%4X %s %s"` con los argumentos (3, `"B "`, `"LC start. "`), y lo
   despacha por los thunks de tabla 0x435612D0 / 0x43561228 / 0x435612EC. No
   pide ningún factor a upm y no llama al camino térmico de caja
   (0x43989EC8 / 0x43989F08 / 0x4398CA74).
"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"

BASE = 0x43541000
CADENA = b"LC start. \x00"
FICHERO = 0x766727
VA = BASE + FICHERO                      # 0x43CA7727
POOL = 0x437C162C                        # .word 0x004E61C1
SITIO_ADD = 0x437C1562                    # add r3, pc
ENTRADA = 0x437C1468                      # push {r4,r5,lr}; sub sp,#0x14
VSNPRINTF = 0x439C1C2C
FORMATO = 0x43C382AE                      # "%4X %s %s"
ARG_TAG = 0x43CFB04A                      # "B "
LLAMADOR = 0x437881BE                     # dentro de «Liro Start» (0x43787F78)
TERMICOS = (0x43989EC8, 0x43989F08, 0x4398CA74)   # decodificador, emisor, handler


def _avcam() -> bytes:
    if not AVCAM.is_file():
        pytest.skip("falta analysis/rea-independent/input/av-cam.bin")
    return AVCAM.read_bytes()


def _en(datos: bytes, va: int, n: int) -> bytes:
    return datos[va - BASE: va - BASE + n]


def _rama(addr: int, datos: bytes):
    """(clase, destino) de un BL/BLX(imm) Thumb-2 en `addr`, o None."""
    hw1, hw2 = struct.unpack_from("<HH", datos, addr - BASE)
    if (hw1 & 0xF800) != 0xF000:
        return None
    if (hw2 & 0xD000) == 0xD000:
        clase = "bl"
    elif (hw2 & 0xD001) == 0xC000:
        clase = "blx"
    else:
        return None
    s = (hw1 >> 10) & 1
    i1 = 1 - (((hw2 >> 13) & 1) ^ s)
    i2 = 1 - (((hw2 >> 11) & 1) ^ s)
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
    if imm & (1 << 24):
        imm -= 1 << 25
    base = (addr + 4) & ~3 if clase == "blx" else addr + 4
    return clase, (base + imm) & 0xFFFFFFFF


def _llamadas(datos: bytes, desde: int, hasta: int):
    salida, a = [], desde
    while a < hasta:
        r = _rama(a, datos)
        if r:
            salida.append((a, r[0], r[1]))
            a += 4
        else:
            hw = struct.unpack_from("<H", datos, a - BASE)[0]
            a += 4 if (hw >> 11) in (0x1D, 0x1E, 0x1F) else 2
    return salida


def test_cadena_unica_y_en_su_offset():
    datos = _avcam()
    assert datos[FICHERO:FICHERO + len(CADENA)] == CADENA
    assert datos.count(CADENA) == 1


def test_va_del_convenio_del_repo():
    # corrección al tema 29, que publicó 0x43CA3727 (se dejó 0x3000)
    assert VA == 0x43CA7727
    assert VA - BASE == FICHERO


def test_sin_puntero_absoluto():
    datos = _avcam()
    assert datos.find(struct.pack("<I", VA)) == -1
    assert datos.find(struct.pack("<I", FICHERO)) == -1
    for rd in range(16):                       # movw rD,#0x7727 / movt rD,#0x43ca
        assert datos.find(struct.pack("<HH", 0xF247, 0x7000 | (rd << 8) | 0x27)) == -1
        assert datos.find(struct.pack("<HH", 0xF2C4, 0x3000 | (rd << 8) | 0xCA)) == -1


def test_pool_pc_relativo():
    datos = _avcam()
    assert _en(datos, POOL, 4) == struct.pack("<I", 0x004E61C1)
    assert 0x004E61C1 + SITIO_ADD + 4 == VA


def test_instrucciones_del_sitio():
    datos = _avcam()
    assert _en(datos, SITIO_ADD - 2, 2) == b"\x32\x4b"      # ldr r3,[pc,#0xc8]
    assert _en(datos, SITIO_ADD, 2) == b"\x7b\x44"          # add r3,pc
    assert _en(datos, ENTRADA, 4) == b"\x30\xb5\x85\xb0"    # push {r4,r5,lr}; sub sp,#0x14


def test_mensaje_de_texto_y_no_factor():
    datos = _avcam()
    assert _en(datos, SITIO_ADD + 6, 4) == b"\x00\xf2\x60\xfb"     # bl 0x439C1C2C
    assert _rama(SITIO_ADD + 6, datos) == ("bl", VSNPRINTF)
    assert _en(datos, FORMATO, 9) == b"%4X %s %s"
    assert _en(datos, FORMATO + 9, 1) == b"\x00"
    assert _en(datos, ARG_TAG, 3) == b"B \x00"
    llamadas = {t for _, _, t in _llamadas(datos, ENTRADA, ENTRADA + 0x160)}
    assert VSNPRINTF in llamadas
    assert {0x435612D0, 0x43561228, 0x435612EC} <= llamadas       # thunks de tabla
    assert not (set(TERMICOS) & llamadas)


def test_un_solo_llamador_y_es_liro_start():
    datos = _avcam()
    sitios = [a for a in range(BASE + 4, BASE + len(datos) - 3, 2)
              if (_rama(a, datos) or (None, None))[1] in (ENTRADA, ENTRADA | 1)]
    assert sitios == [LLAMADOR]
    assert _en(datos, 0x43787F80, 4) == b"\xaf\xb0\x00\x21"       # sub sp,#0xbc tras «Liro Start»


def test_decodificador_termico_es_otro_camino():
    datos = _avcam()
    assert _en(datos, 0x43989ED6, 4) == b"\xa1\xf8\x70\x30"       # strh.w r3,[r1,#0x70]
    assert _en(datos, 0x43989EDC, 4) == b"\x81\xf8\x72\x30"       # strb.w r3,[r1,#0x72]
    assert _en(datos, 0x4398CA98, 4) == struct.pack("<I", 0x002802DF)
    assert _en(datos, 0x43989FAC, 4) == struct.pack("<I", 0x002802E0)
