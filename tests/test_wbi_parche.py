"""WBI lista: parchear páginas de una WBI1 sin volver a la cámara (scripts/wbi/wbi_parche.py)."""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/wbi"))
from e25_27.tpzl import encode_lz, encode_raw
from escalera import valida_loader3
from wbi_parche import (
    _por_pagina,
    cambios,
    delta_pagina,
    descomprime,
    parchea,
    secciones,
)

P = 4096


def _pag(semilla: int) -> bytes:
    return bytes((semilla * 7 + i * 13 + (i >> 5)) & 0xFF for i in range(P))


def _wbi(paginas_por_seccion: list[list[bytes]]) -> bytes:
    cargas, tabla, addr = [], b"", 0x80100000
    for pags in paginas_por_seccion:
        c = b"".join(min(encode_lz(p), encode_raw(p), key=len) for p in pags)
        c += b"\0" * (-len(c) % 0x200)
        e = [addr, len(c), 0x0F0F0F0F, 0, len(pags) * P, addr - 0x40000000, 0]
        meta = 0x0F0F0F0F
        for x in e:
            meta ^= x
        tabla += struct.pack("<8I", *e, meta)
        cargas.append(c)
        addr += 0x100000
    rd, od = sum(map(len, cargas)), sum(len(p) * P for p in paginas_por_seccion)
    cab = struct.pack("<4s10I", b"WBI1", len(cargas), 9, 0x800523BC, 0x20060224, 0x200, rd, 0, 0, 0x0F0F0F0F, od)
    return cab.ljust(0x40000, b"\0") + b"".join(cargas) + tabla


def _planos(wbi: bytes) -> list[bytes]:
    desc, cargas = secciones(wbi)
    return [descomprime(c, e[4]) for e, c in zip(desc, cargas)]


def test_sustituye_pagina_y_conserva_lo_demas():
    a, b, c, d = (_pag(i) for i in range(4))
    wbi = _wbi([[a, b], [c, d]])
    nueva = b"\xa5" * 100 + b[100:]
    salida, hecho = parchea(wbi, {b: nueva}, [])
    assert valida_loader3(salida)[1] == []
    assert _planos(salida) == [a + nueva, c + d]
    assert secciones(salida)[1][1] == secciones(wbi)[1][1]  # la sección no tocada conserva sus bytes
    assert hecho["paginas_sustituidas"] == 1 and hecho["secciones"] == 1


def test_secuencia_exacta_y_sin_cambios():
    a, b = _pag(1), _pag(2)
    wbi = _wbi([[a, b]])
    assert parchea(wbi, {}, [])[0] == wbi
    viejo = a[P - 8:] + b[:8]  # cruza la frontera de página dentro de la sección
    salida, hecho = parchea(wbi, {}, [(viejo, b"T" * 16)])
    assert _planos(salida) == [a[:P - 8] + b"T" * 16 + b[8:]] and hecho["exactos"] == [1]
    assert valida_loader3(salida)[1] == []


def test_pagina_ambigua_y_uniforme():
    a, b = _pag(5), _pag(6)
    mapa: dict[bytes, bytes] = {}
    quien: dict[bytes, str] = {}
    assert _por_pagina(a + bytes(P), b + b"\x01" * P, "x", mapa, quien) == 1  # la de ceros no identifica nada
    with pytest.raises(ValueError, match="ambigua"):
        _por_pagina(a, _pag(7), "y", mapa, quien)


def test_cambios_en_miembros_fuera_de_particiones():
    a, b = _pag(8), _pag(9)
    base = {"0800_appli/x": a, "0800_appli/y": a[:10], "0700_part_image/dev/nflasha5": b"WBI1"}
    nuevo = {"0800_appli/x": b, "0800_appli/y": a[:20], "0700_part_image/dev/nflasha5": b"invl"}
    mapa, exactos, ficheros, resumen = cambios(base, nuevo)
    assert mapa == {a: b} and exactos == [] and ficheros == {}
    assert resumen["miembros"] == ["0800_appli/x", "0800_appli/y (tamaño distinto, sin páginas)"]


def test_enlaces_rotos_iguales_no_son_problema(tmp_path):
    from wbi_parche import _ficheros_distintos
    for d in ("a", "b"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "mkfifo").symlink_to("/no/existe")
        (tmp_path / d / "f").write_bytes(b"x" if d == "a" else b"y")
    (tmp_path / "b" / "roto").symlink_to("/otro")
    (tmp_path / "a" / "roto").symlink_to("/uno")
    cambiados, problemas = _ficheros_distintos(tmp_path / "a", tmp_path / "b")
    assert cambiados == ["/f"] and problemas == ["/roto: enlace distinto"]


def test_delta_por_palabra_con_reubicaciones():
    viejo = struct.pack("<4I", 0x100, 0x200, 0x300, 0x400)
    nuevo = struct.pack("<4I", 0x101, 0x200, 0x305, 0x407)
    real = struct.pack("<4I", 0x100, 0x5000200, 0x5000300, 0x400)  # palabras 1 y 2 reubicadas (+0x5000000)
    tipos = {4: 23, 8: 23, 12: 21}  # RELATIVE, RELATIVE, GLOB_DAT
    with pytest.raises(ValueError, match="no aditiva"):
        delta_pagina(real, viejo, nuevo, tipos.get)
    tipos[12] = 2  # ABS32
    assert delta_pagina(real, viejo, nuevo, tipos.get) == struct.pack("<4I", 0x101, 0x5000200, 0x5000305, 0x407)
    with pytest.raises(ValueError, match="fichero viejo"):
        delta_pagina(struct.pack("<4I", 0x999, 0, 0, 0), viejo, nuevo, {}.get)
