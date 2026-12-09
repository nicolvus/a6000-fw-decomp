"""La sonda de `libObj` del emulador: firmas, PA→base y VAs de los sitios del portón.

Los números de referencia son los medidos el 09-12-2026 en `build/emu434/fb432b`
(`reports/focus-bracket-serie-emu-20261209.md` §2): PA `0x88448BF0` para el portón y `0x8962FED8`
para la cueva, que dan las dos bases `0x47DCB000` y `0x493CB000` de **dos regiones de la misma
imagen** (la imagen no es lineal: `0x47DCB000 + 0x264ED8` cae en rodata).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts/emu_pruebas"))

import libobj_sonda as S

LIBOBJ = RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libObj.so"
PARCHEADO = RAIZ / "build/cfw434/stage/files/lib/libObj.so"


def test_desplazamientos_documentados():
    """Los sitios del portón, relativos a la entrada (bytes de libObj.so de fábrica)."""
    assert S.LEE_109 == 0x67DC36
    assert S.LEE_265 == 0x67DCA2
    assert S.DISPARO_A == 0x67DD50
    assert S.DISPARO_B == 0x67DD58


def test_firma_gate_es_el_prologo_de_pvt_actionexecapturestart():
    if not LIBOBJ.exists():
        pytest.skip("falta el /usr del 3.21")
    firma = S.firma_gate(LIBOBJ)
    assert len(firma) == S.TAM_GATE
    # `push {r4,r5,r6,r7,lr}` + `sub sp,#0x5c`: los bytes del binario, no una copia a mano
    assert firma[:4] == bytes.fromhex("f0b597b0")
    datos = LIBOBJ.read_bytes()
    assert S.busca(datos, firma) == [S.GATE], "la firma tiene que ser única en libObj.so"


def test_firma_cueva_solo_en_el_parcheado():
    if not LIBOBJ.exists() or not PARCHEADO.exists():
        pytest.skip("faltan el libObj de fábrica o el parcheado")
    firma = S.firma_cueva(PARCHEADO)
    assert len(firma) == S.TAM_CUEVA
    assert firma[:4] == bytes.fromhex("2de90f50")          # push.w {r0-r3, ip, lr}
    assert S.busca(PARCHEADO.read_bytes(), firma) == [S.CUEVA]
    assert firma not in LIBOBJ.read_bytes(), "en el de fábrica ese hueco es otro código"


def test_busca_devuelve_pa_no_offsets():
    ram = b"\x00" * 16 + b"ABCD" + b"\x00" * 8 + b"ABCD"
    assert S.busca(ram, b"ABCD", pa_inicial=0x80000000) == [0x80000010, 0x8000001C]


def test_bases_medidas_reproducen_la_sesion():
    b = S.bases_medidas(pa_gate=0x88448BF0, pa_cueva=0x8962FED8)
    assert b == {"texto_gate": 0x47DCB000, "texto_cueva": 0x493CB000}


def test_sitios_son_la_entrada_mas_el_desplazamiento():
    s = S.sitios(0x47DCB000)
    assert s["entrada"] == 0x48448BF0
    assert s["lee_109"] == 0x48448C36
    assert s["disparo_a"] == 0x48448D50
    assert s["disparo_b"] == 0x48448D58
    assert s["emisor"] == 0x484464B0
    assert s["cueva"] == 0x4802FED8


def test_sitios_en_la_otra_base():
    s = S.sitios(0x493CB000)
    assert s["entrada"] == 0x49A48BF0
    assert s["cueva"] == 0x4962FED8


def test_firma_vacia_es_error():
    with pytest.raises(ValueError):
        S.busca(b"cualquier cosa", b"")
