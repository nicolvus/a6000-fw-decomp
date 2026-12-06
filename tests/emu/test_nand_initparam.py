"""El `init_reg_param` que deja el cargador de la cámara reproduce los registros del controlador.

`analysis/camera-dumps/20261108-swd-344a/esram-0xc0000000.bin` guarda en `0xC0001500` el `init_param`
(`{0, 0xC0000C00, 6, 1, 0xC0001514}` + 50 words). Aplicado como lo hace `nand_reset` —`0x10 + 4p`
para p ≤ 52, `0x20 + 4p` para 56 ≤ p ≤ 164, y `0x300/0x3C0/0x780` con p 168/172/176— salen 45
registros; 43 son exactamente los del controlador vivo
(`regiones-20261020/nandreg_0x20000_0x10000.bin`, ficha C-07) y los otros dos (`0x070` y `0x3C0`) los
cambia el driver en marcha. Es la prueba de que el juego de 50 words del modelo no era de esta cámara.
"""
from __future__ import annotations

import struct
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
CAMPOS = RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps"
ESRAM = CAMPOS / "20261108-swd-344a/esram-0xc0000000.bin"
NANDREG = CAMPOS / "regiones-20261020/nandreg_0x20000_0x10000.bin"

falta = pytest.mark.skipif(not (ESRAM.is_file() and NANDREG.is_file()),
                           reason="faltan los volcados de la cámara")


def _reg(off: int) -> int:
    return struct.unpack_from("<I", NANDREG.read_bytes(), off)[0]


@falta
def test_la_cabecera_del_init_param():
    assert struct.unpack_from("<5I", ESRAM.read_bytes(), 0x1500) == (0, 0xC0000C00, 6, 1, 0xC0001514)


@falta
def test_el_init_param_reproduce_los_registros_vivos():
    p = struct.unpack_from("<50I", ESRAM.read_bytes(), 0x1514)
    regs = {}
    for q in range(0, 53, 4):
        regs[(0x10 + 4 * q) // 4] = p[q // 4]
    for q in range(56, 165, 4):
        regs[(0x20 + 4 * q) // 4] = p[q // 4]
    regs[0x300 // 4], regs[0x3C0 // 4], regs[0x780 // 4] = p[168 // 4], p[172 // 4], p[176 // 4]
    assert len(regs) == 45
    distintos = {idx * 4 for idx, v in regs.items() if _reg(idx * 4) != v}
    assert distintos == {0x070, 0x3C0}, sorted(hex(o) for o in distintos)


@falta
def test_la_geometria_que_declara_el_init_param():
    """Los cinco registros que fijan el chip salen de los bytes medidos, no de una suposición."""
    assert _reg(0x170) == 0x800, "2048 B de datos por página"
    assert _reg(0x180) == 0x40, "64 B de repuesto"
    assert _reg(0x150) == 0x40, "64 páginas por bloque"
    assert (_reg(0x140), _reg(0x270)) == (1, 1), "dos planos, el segundo empieza en el bloque 1"
    assert _reg(0x6D0) == _reg(0x170) >> 9 == 4, "sectores por página = 0x170 >> 9"
    assert _reg(0x300) == 0xAD, "ID de fabricante: Hynix"
