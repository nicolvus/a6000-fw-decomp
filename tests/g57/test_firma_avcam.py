"""La firma de `av-cam` de las ventanas del modelo (`scripts/g57/firma_avcam.py`), sin QEMU.

Lo que se fija aquí es lo que hace que una ventana `207` **signifique** algo (D-43ae):

* el desplazamiento en el fichero es `VA − 0x43541000` (imagen plana), también para el lector del
  pin de `av-cam` que `serie_435.py` direccionaba con otra delta;
* la firma no puede caer sobre bytes que reescribe el CFW: `focus_bracket_patch` cambia los 4 B de
  `0x438C6F68` y la ventana que empezaba ahí no se arma en la imagen instalada;
* los primeros bytes de `Stage_EncodeJpeg_MainYC` son los mismos en fábrica y en el paquete, y la
  firma elegida es única en la imagen.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/g57"), str(RAIZ / "scripts"), str(RAIZ / "scripts/gui")]

firma = pytest.importorskip("firma_avcam")


def test_el_desplazamiento_es_va_menos_la_base_del_modulo():
    """`av-cam.bin` es una imagen plana en `0x43541000`: no hay delta propia ni cabecera que reste."""
    assert firma.BASE == 0x43541000
    assert firma.desplazamiento(0x438C6E90) == 0x385E90        # `Stage_EncodeJpeg_MainYC`
    assert firma.direccion(0x385E90) == 0x438C6E90
    # el lector del pin de `av-cam` (la ventana `avcam_pin` de `serie_435.py`): 0x4372A758 es
    # 0x4372A758 − 0x43541000, no 0x1E9948 (`AVCAM_DELTA = 0x43540E10`, 0x1F0 de más).
    assert firma.desplazamiento(0x4372A758) == 0x1E9758
    assert firma.desplazamiento(0x4372A758) != 0x1E9948


def test_la_ventana_vieja_caia_sobre_los_bytes_que_reescribe_el_cfw():
    """La regresión de D-43ae: `0x385F68` sí, `0x385F6C` no, y con el mismo tamaño de ventana."""
    assert firma.TAM == 0x40
    assert firma.pisa_bytes_del_cfw(0x385F68) is True          # el `bl` del gancho de `focus_bracket_patch`
    assert firma.pisa_bytes_del_cfw(firma.CODIFICA_OFF) is False
    assert firma.CODIFICA_OFF == 0x385F6C


def test_los_rangos_reescritos_son_los_del_parche_del_cfw():
    """Los rangos de `REESCRITO` son los de `focus_bracket_patch` y sus cuevas del paquete."""
    fb = pytest.importorskip("focus_bracket_patch")
    cfw = pytest.importorskip("build_cfw_film")
    assert (fb.GANCHO, fb.GANCHO + 4) == firma.REESCRITO[0]
    assert (fb.BASE,) == (firma.BASE,)
    assert tuple(cfw.FB_CUEVAS[0:2]) == firma.REESCRITO[1]
    assert tuple(cfw.FB_CUEVAS[2:4]) == firma.REESCRITO[2]
    assert (cfw.FB_CUEVAS[4], cfw.FB_CUEVAS[4] + 4) == firma.REESCRITO[3]


def test_los_primeros_bytes_de_la_etapa_son_los_de_la_imagen_de_fabrica():
    """`push.w {r4-r8, lr}; sub sp, #0xb8; bl …` y el `bl` de fábrica del sitio del gancho."""
    datos = firma.FICHERO.read_bytes()
    assert len(datos) == 0xAE5DA4
    assert datos[0x385E90:0x385E90 + len(firma.ENTRADA)] == firma.ENTRADA
    assert datos[0x385E90:0x385E92] == b"\x2d\xe9"            # `push.w`
    # en el sitio del gancho, la imagen de fábrica lleva `ff f7 e2 fe` (`bl 0x438C6D30`)
    assert datos[0x385F68:0x385F6C] == b"\xff\xf7\xe2\xfe"
    assert fb_salto(datos[0x385F68:0x385F6C], 0x438C6F68) == 0x438C6D30


def test_la_firma_elegida_es_unica_en_la_imagen():
    """Una ventana con dos copias se arma dos veces y atribuye mal; esta aparece una sola vez."""
    datos = firma.FICHERO.read_bytes()
    assert datos.count(firma.firma()) == 1
    assert datos.count(firma.firma(firma.desplazamiento(firma.ETAPA))) == 1


def test_la_ventana_de_la_codificacion_es_la_de_la_etapa_y_no_la_del_bl():
    """La ventana que devuelve el módulo es la de `0x385F6C`, con la VA y el tamaño de `207`."""
    v = firma.ventana_codifica()
    assert v["off"] == 0x385F6C and v["va"] == 0x438C6F6C and v["tam"] == 0x40
    assert Path(v["fichero"]).is_file()
    e = firma.ventana_etapa()
    assert e["off"] == 0x385E90 and e["va"] == 0x438C6E90


def test_la_pagina_de_la_camara_coincide_con_el_fichero():
    """Medido en la cámara: PA `0x83803000` == fichero `0x2C2000` (prueba de que el mapa es plano).

    Los `.bin` del volcado no se versionan: si no están, la prueba se omite (el dato queda en el
    informe con su ruta y su sha256).
    """
    dump = (Path.home() / "Documents/a6000/sony-a6000-electronic-shutter"
            / "analysis/camera-dumps/mem-20261020-silent/mem_83803000_1000.bin")
    if not dump.is_file():
        pytest.skip("sin el volcado de la cámara (mem_83803000_1000.bin)")
    datos = firma.FICHERO.read_bytes()
    assert dump.read_bytes() == datos[0x2C2000:0x2C3000]


def fb_salto(codigo: bytes, va: int) -> int:
    """Destino de un `bl` Thumb-2 de 4 B en `va` (la cuenta que hace el parche)."""
    h1 = int.from_bytes(codigo[0:2], "little")
    h2 = int.from_bytes(codigo[2:4], "little")
    s, imm10 = (h1 >> 10) & 1, h1 & 0x3FF
    j1, j2, imm11 = (h2 >> 13) & 1, (h2 >> 11) & 1, h2 & 0x7FF
    imm = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | (imm10 << 12) | (imm11 << 1)
    return va + 4 + (imm - (1 << 25) if s else imm)
