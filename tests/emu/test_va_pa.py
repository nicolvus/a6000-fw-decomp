"""Traducir VA→PA en el volcado de 1 GiB de la cámara y leer los módulos cargados (C-18 y C-02).

El 06-12-2026 se dio por imposible la traducción («no hay tablas de páginas en el volcado») y se pidió
a la cámara leer `/sys/module/*/sections/*` (ficha C-20). Era falso: `swapper_pg_dir` está en PA
**0x80034000** dentro del propio volcado, con L1 de descriptores cortos y tablas L2 coarse en la zona
de módulos.

Prueba de oro que lo ata todo: `traduce(0x3f339588) == 0x8d0d3588`, que es la cadena de `upm` que
se había localizado por **contenido** (no por traducción), así que las dos vías independientes
coinciden.

Con eso, `.text` de `upm` empieza en la base de `/proc/modules` (`0x3f326000`, bytes iguales al `.ko`)
y `.data` cae justo antes de `struct module` (`this_module = 0x3f33b208` → `.data = 0x3f33a940`).
Valores medidos en el volcado (`datos/ram_0x80000000.bin`):

* C-18, bloque de temperatura de caja en `.data+0x346` = `01 00 8f 02` → `{validez 1, 00, código
  0x028F}`; y con ese código `upm` deja `nivel = 2` (`.data+0x124`) y `kind = 1` (`.data+0x120`).
  En el emulador el código sale 0 y el nivel 5 (D-17).
* C-02, batería/térmico: `.data+0x130 = 3`, `.data+0x370 = 103`, `.data+0x390 = 8f 02 01 00` (otra
  copia del bloque de temperatura, con el código primero).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

CAMPOS = RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps"
RAM = CAMPOS / "20261206-serie-color/datos/ram_0x80000000.bin"
EXTRACTO = RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-extract"
KO = EXTRACTO / "usr/kmod/upm.ko"
KMOD = EXTRACTO / "rootfs/kmod"

falta = pytest.mark.skipif(not RAM.is_file(), reason="falta el volcado de 1 GiB de la cámara")


@pytest.fixture(scope="module")
def volcado():
    from va_pa import Volcado

    return Volcado(RAM)


@falta
def test_la_tabla_de_paginas_esta_en_el_volcado(volcado):
    """`swapper_pg_dir` en 0x80034000 y las dos traducciones que fijan el mapa."""
    assert volcado.u32(0x80034000) is not None
    assert volcado.traduce(0x3F339588) == 0x8D0D3588     # cadena de upm, hallada por contenido
    assert volcado.traduce(0x80038000) == 0x80038000     # Kernel text: mapeo lineal
    assert volcado.traduce(0x3F8FFFFF) is None           # más allá de la zona de módulos, sin traducir


@falta
@pytest.mark.skipif(not KO.is_file(), reason="falta upm.ko")
def test_las_secciones_del_modulo(volcado):
    sec = volcado.secciones("upm", KO, 0x3F326000)
    assert sec["this_module"] == 0x3F33B208
    assert sec["data"] == 0x3F33A940
    # el .text cargado es el del .ko (16 primeros bytes, que no llevan reubicación)
    ko = KO.read_bytes()
    assert volcado.lee(sec["texto"], 16) == ko[0x34:0x44]


@falta
@pytest.mark.skipif(not KO.is_file(), reason="falta upm.ko")
def test_las_secciones_por_tres_vias(volcado):
    """El layout entero de `upm`, con la vía por la que se sabe cada sección."""
    mapa = volcado.layout("upm", KO, 0x3F326000)
    assert mapa[".text"] == (0x3F326000, 78056, "base")
    assert mapa[".exit.text"][0] == 0x3F3390E8
    assert mapa[".rodata.str1.1"][0] == 0x3F339580
    assert mapa[".data"] == (0x3F33A940, 2248, "modulo")
    assert mapa[".gnu.linkonce.this_module"][0] == 0x3F33B208
    assert mapa[".bss"][0] == 0x3F33B334


@falta
@pytest.mark.skipif(not (KMOD / "lld.ko").is_file(), reason="falta lld.ko")
def test_los_otros_modulos_tambien(volcado):
    """`lld` y `nand`: `.text` en su base y `.data` anclada en `struct module`."""
    for nombre, base, data, tm in (("lld", 0x3F00F000, 0x3F018C88, 0x3F018D6C),
                                   ("nand", 0x3F01F000, 0x3F03AC00, 0x3F03AD50)):
        mapa = volcado.layout(nombre, KMOD / f"{nombre}.ko", base)
        assert mapa[".text"][:3] == (base, mapa[".text"][1], "base")
        assert mapa[".data"][0] == data, nombre
        assert mapa[".gnu.linkonce.this_module"][0] == tm, nombre
        # el `.text` cargado es el del `.ko`: primeros 16 B sin reubicar
        ko = (KMOD / f"{nombre}.ko").read_bytes()
        off = next(s[5] for s in volcado._elf(KMOD / f"{nombre}.ko") if s[0] == ".text")
        assert volcado.lee(base, 16) == ko[off:off + 16], nombre


@falta
@pytest.mark.skipif(not KO.is_file(), reason="falta upm.ko")
def test_c18_la_temperatura_de_caja(volcado):
    """El bloque que publica av-cam: `{validez, 00, código u16}` y el nivel que calcula upm."""
    ram = volcado.lee(volcado.secciones("upm", KO, 0x3F326000)["data"], 0x8C8)
    assert ram[0x346:0x34A] == bytes((0x01, 0x00, 0x8F, 0x02))
    assert struct.unpack_from("<H", ram, 0x348)[0] == 0x028F
    assert struct.unpack_from("<I", ram, 0x120)[0] == 1      # kind
    assert struct.unpack_from("<I", ram, 0x124)[0] == 2      # nivel (en el emulador sale 5)


@falta
@pytest.mark.skipif(not KO.is_file(), reason="falta upm.ko")
def test_c02_bateria_y_termico(volcado):
    ram = volcado.lee(volcado.secciones("upm", KO, 0x3F326000)["data"], 0x8C8)
    assert struct.unpack_from("<I", ram, 0x130)[0] == 3
    assert struct.unpack_from("<I", ram, 0x370)[0] == 103
    assert ram[0x390:0x394] == bytes((0x8F, 0x02, 0x01, 0x00))


@falta
@pytest.mark.skipif(not KO.is_file(), reason="falta upm.ko")
def test_el_modelo_arranca_con_los_codigos_de_la_camara(volcado):
    """D-31: los códigos por defecto del modelo son los dos vivos de `upm.data` (patch 186)."""
    ram = volcado.lee(volcado.secciones("upm", KO, 0x3F326000)["data"], 0x8C8)
    caja, bateria = struct.unpack_from("<H", ram, 0x348)[0], ram[0x370]
    parche = (RAIZ / "scripts/emu/maquina/186-termistor-de-la-camara.patch").read_text()
    assert f"submicro_box_temp = 0x{caja:03x};" in parche
    assert f"submicro_batt_temp = 0x{bateria:02x};" in parche
    assert f"out[0x3a] = 0x{caja & 0xFF:02x};" in parche       # el relleno de los primeros 500 ms
    assert f"out[0x3e] = 0x{bateria:02x};" in parche
