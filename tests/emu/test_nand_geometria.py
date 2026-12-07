"""La NAND del modelo **es** el chip de la cámara; esto lo deja clavado con los bytes delante.

Lo medido en la cámara (`analysis/camera-dumps/`):

* `20261108-swd-3{44a,48,50,52}/esram-0xc0000000.bin` +`0xC00`: la lista de bloques malos iniciales
  (ficha C-06) —`{0,1,2,3,4,5}` y nada más— y en `+0x1500` el `init_param` que deja el cargador.
* `regiones-20261020/nandreg_0x20000_0x10000.bin`: los registros del controlador vivos (ficha C-07),
  de donde sale la geometría: `0x170 = 0x800` (2048 B de datos por página), `0x180 = 0x40` (64 de
  repuesto), `0x150 = 0x40` (64 páginas por bloque), `0x140/0x270 = 1` (dos planos) y
  `0x6D0 = 0x800 >> 9 = 4` sectores por página.

Es decir: el chip de la cámara es 4096 bloques × 64 páginas × 2048 B = 512 MiB, de dos planos, Hynix.

Hasta el 06-12-2026 el modelo servía **otro** chip (4096 B de página, 2048 bloques, un plano) porque
con la geometría de la cámara `nand.ko` no montaba (`mumin_mount() failed...[-65543]`); el reparto del
grupo de dos planos está resuelto desde el 07-12 y desde entonces el parche `184` es el defecto
(`docs/emu/NAND_PROTOCOL.md` §1.3, D-30 y D-32). Este test existe para que el cambio de geometría, en
un sentido o en el otro, no se haga a escondidas.
"""
from __future__ import annotations

import os
import re
import struct
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CAMPOS = RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps"
ESRAM = CAMPOS / "20261108-swd-344a/esram-0xc0000000.bin"
NANDREG = CAMPOS / "regiones-20261020/nandreg_0x20000_0x10000.bin"
MODELO = Path(os.environ.get("A6000_COMPLETO", str(Path.home() / ".cache/a6000-emu/emu-fidelidad"))) / \
    "a6000-qemu/qemu/hw/block/cxd90014_nand.c"

falta = pytest.mark.skipif(not (ESRAM.is_file() and NANDREG.is_file()),
                          reason="faltan los volcados de la cámara")


def _reg(off: int) -> int:
    return struct.unpack_from("<I", NANDREG.read_bytes(), off)[0]


def _define(nombre: str) -> int:
    m = re.search(rf"^#define\s+{nombre}\s+(\d+)", MODELO.read_text(), re.MULTILINE)
    assert m, f"el modelo no define {nombre}"
    return int(m.group(1))


@falta
def test_la_lista_de_bloques_malos_es_la_medida():
    """C-06: seis entradas `{0..5}`, sin marcas de fábrica, y la cuenta en la cabecera."""
    ibt = struct.unpack_from("<16H", ESRAM.read_bytes(), 0xC00)
    assert ibt[:6] == (0, 1, 2, 3, 4, 5)
    assert set(ibt[6:]) == {0xFFFF}
    assert struct.unpack_from("<5I", ESRAM.read_bytes(), 0x1500)[2] == 6


@falta
@pytest.mark.skipif(not MODELO.is_file(), reason="falta el árbol del emulador")
def test_el_modelo_sirve_el_chip_de_la_camara():
    """La geometría, clavada contra los bytes: si alguien la cambia, esto falla y obliga a documentarlo."""
    assert (_define("PSZ"), _define("PPB"), _define("NBLK")) == (2048, 64, 4096)
    assert _define("NBLK") * _define("PPB") * _define("PSZ") == 512 * 1024 * 1024
    # los dos registros que la cámara declara y que el modelo tiene que servir:
    assert (_reg(0x170), _reg(0x150)) == (0x800, 0x40)      # 2048 B de página, 64 páginas/bloque
    assert _define("NBLK") == 4096                          # devinfo[4] de la cámara


@falta
@pytest.mark.skipif(not MODELO.is_file(), reason="falta el árbol del emulador")
def test_la_placa_escribe_la_lista_medida():
    """La lista que la placa deja en `0xC0000C00` (y su cuenta) son los bytes de la cámara (C-06)."""
    placa = MODELO.parents[1] / "arm/sony_a6000.c"
    fuente = placa.read_text()
    m = re.search(r"static const uint16_t ibt\[16\] = \{(.*?)\};", fuente, re.S)
    assert m, "no encuentro la lista en la placa"
    palabras = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", m.group(1))]
    assert palabras == list(struct.unpack_from("<16H", ESRAM.read_bytes(), 0xC00))
    cabecera = re.search(r"static const uint32_t ip\[5 \+ 50\] = \{\s*([^,]+),([^,]+),([^,]+),", fuente)
    assert cabecera, "no encuentro la cabecera del init_param en la placa"
    assert (int(cabecera.group(2), 0), int(cabecera.group(3), 0)) == (0xC0000C00, 6)
