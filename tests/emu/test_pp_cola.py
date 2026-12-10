"""Tabla del selector de Picture Profile, huella de píxeles y cola a ceros de la tarjeta.

Los tres nacen de datos medidos en la cámara el 06-12-2026:
`analysis/camera-dumps/20261206-serie-color` (selector PP y serie de color) y
`analysis/camera-dumps/20261206-sd-usb` (82 JPEG con la cola a ceros, C-19).
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import camara as C
import completa as K
import pp as PP


def test_tabla_del_selector_medida_en_la_camara():
    """PP1…PP9 = 00…08, **Off = 09**, PP10 = 0A: no es correlativo con Off al principio."""
    assert [PP.valor(f"pp{i}").hex() for i in range(1, 10)] == [f"{i - 1:02x}" for i in range(1, 10)]
    assert PP.valor("off") == b"\x09"
    assert PP.valor("pp10") == b"\x0a"
    assert PP.nombre(b"\x09") == "off" and PP.nombre(b"\x00") == "pp1" and PP.nombre(b"\x0a") == "pp10"
    assert PP.nombre(b"\x7f") == "0x7f"


def test_otro_perfil_nunca_es_el_mismo():
    assert PP.otro(b"\x09") == ("pp1", b"\x00")
    for v in (b"\x00", b"\x05", None):
        assert PP.otro(v)[1] != v


def _jpeg(color: tuple[int, int, int], *extra: bytes) -> bytes:
    im = Image.new("RGB", (32, 32), color)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=90)
    datos = b.getvalue()
    i = datos.rfind(b"\xff\xd9")
    return datos[:i] + b"".join(extra) + datos[i:]


def test_la_huella_es_de_pixeles_no_del_fichero():
    """Dos JPEG que solo difieren en metadatos tienen la misma huella (EMU-FID-EFECTO-PP-FALSO)."""
    a = _jpeg((120, 90, 60))
    b = _jpeg((120, 90, 60), b"\x00" * 8)
    assert a != b
    assert C.huella_jpeg(a)["pixeles"] == C.huella_jpeg(b)["pixeles"]
    assert C.huella_jpeg(_jpeg((10, 90, 60)))["pixeles"] != C.huella_jpeg(a)["pixeles"]
    assert C.huella_jpeg(b"no es un jpeg")["pixeles"] is None


def test_cola_a_ceros_tras_el_eoi(tmp_path):
    """La tarjeta emulada queda como la de la cámara: JPEG + ceros hasta el tamaño declarado."""
    sd = tmp_path / "sd.img"
    K.sd_crea(sd)
    foto = _jpeg((200, 30, 30)) + b"\x11\x22" * 4000          # cola con basura
    foto += b"\x00" * (-len(foto) % 32768)                    # tamaño múltiplo de 32 KiB, como la cámara
    assert len(foto) % 32768 == 0
    origen = tmp_path / "foto.jpg"
    origen.write_bytes(foto)
    import subprocess
    # `DCIM/10040101` ya existe: la tarjeta parte de lo que la cámara crea al formatear
    ruta = "DCIM/10040101/DSC00001.JPG"
    subprocess.run(["mcopy", "-i", f"{sd}@@{K.SD_OFFSET}", str(origen), f"::{ruta}"], check=True)
    antes = K.sd_lee(sd, ruta)
    assert C.huella_jpeg(antes)["pixeles"] is not None

    hecho = K.sd_cola_ceros(sd, ruta)
    assert hecho["cambiada"] is True and hecho["bytes"] == 32768
    crudo = subprocess.run(["mtype", "-i", f"{sd}@@{K.SD_OFFSET}", f"::{ruta}"],
                           capture_output=True, check=True).stdout
    i = crudo.rfind(b"\xff\xd9")
    assert i == hecho["eoi"]                      # el JPEG no se toca
    assert crudo[i + 2:] == b"\x00" * (len(crudo) - i - 2)
    assert K.sd_lee(sd, ruta) == antes      # y lo que se lee es el JPEG de antes
    assert K.sd_cola_ceros(sd, ruta)["cambiada"] is False   # idempotente


def test_lo_que_la_camara_hace_con_sus_fotos():
    """Dato medido (C-19): en las 82 fotos de la cámara, tamaño múltiplo de 32 768 y `EOI` antes."""
    sd_usb = (RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps/20261206-sd-usb")
    if not sd_usb.is_dir():
        pytest.skip("falta el volcado de la tarjeta de la cámara")
    fotos = sorted(p for p in sd_usb.rglob("*.JPG"))
    if not fotos:
        pytest.skip("el volcado no trae JPEG")
    for p in fotos:
        d = p.read_bytes()
        assert len(d) % 32768 == 0, p
        i = d.rfind(b"\xff\xd9")
        assert 0 < i < len(d) - 2, p
        assert d[i + 2:] == b"\x00" * (len(d) - i - 2), p
