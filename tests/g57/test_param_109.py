"""La celda de la `ParamList` `0x109` (`scripts/g57/param_109.py`), sin QEMU.

Lo que se fija: la anatomía del nodo que sale de los bytes de `libObj` (`ParamBase::ParamBase`
`0xE50B4` guarda el id en `+4`; el getter `0x42AC00` devuelve `[nodo+0xC]`), y que un número `0x109`
suelto —sin puntero de tabla delante— **no** se confunde con un nodo.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/g57")]

p109 = pytest.importorskip("param_109")


def _nodo(valor: int, *, tabla: int = 0x4046C904, extra: bytes = b"") -> bytes:
    """Un nodo `ParamBase` sintético: [tabla, 0x109, +8, valor, valor, ...]."""
    resto = struct.pack("<5I", tabla, 0x109, 0x4046C8C4, valor, valor) + extra
    return resto.ljust(p109.LARGO_NODO, b"\0")


def test_encuentra_el_nodo_y_su_valor():
    datos = b"\xaa" * 0x40 + _nodo(1) + b"\xbb" * 0x20
    cand = p109.nodos(datos, 0x80000000)
    assert len(cand) == 1
    assert cand[0]["pa"] == 0x80000000 + 0x40
    assert cand[0]["valor"] == 1 and cand[0]["valor2"] == 1
    assert cand[0]["tabla"] == 0x4046C904
    assert p109.nodos(datos, 0x80000000, valor=0) == []


def test_un_0x109_suelto_no_es_un_nodo():
    """Sin puntero de tabla delante (o con uno que no es VA) no es un `ParamBase`: es una constante."""
    datos = struct.pack("<8I", 0, 0, 0, 0, 0, 0x109, 0, 0)
    assert p109.nodos(datos, 0x80000000) == []
    # el mismo con un puntero de tabla bajo (no es VA de módulo)
    datos = struct.pack("<5I", 0x10, 0x109, 0, 1, 1)
    assert p109.nodos(datos, 0x80000000) == []


def test_la_aguja_son_los_16_bytes_del_nodo_y_la_ventana_es_el_valor(tmp_path):
    """La palanca `watch-calida` necesita la aguja y el desplazamiento: `+0xC` es la celda del valor."""
    nodo = p109.nodos(_nodo(1), 0x80000000)[0]
    aguja = p109.firma(nodo)
    assert len(aguja) == 16
    assert aguja[4:8] == struct.pack("<I", 0x109)
    assert aguja[12:16] == struct.pack("<I", 1)
    ruta = tmp_path / "nodo.bin"
    ruta.write_bytes(aguja)
    assert p109.orden_vigila(ruta) == f"qom-set /machine watch-calida {ruta}:0xc:0x4:0"


def test_los_desplazamientos_son_los_de_los_bytes_del_modulo():
    assert p109.ID_109 == 0x109
    assert p109.DESPLAZAMIENTO_ID == 4          # `str r1,[r0,#4]` en `ParamBase::ParamBase`
    assert p109.DESPLAZAMIENTO_VALOR == 0xC     # `ldr r0,[r0,#0xc]` en el getter de `0x42AC00`
