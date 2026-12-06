"""El `devinfo` vivo de la cámara, leído del volcado de RAM por su dirección física (C-17).

Volcado: `analysis/camera-dumps/20261206-serie-color/datos/ram_0x80000000.bin` (1 GiB desde
0x80000000). En PA **0x8cff9f40** está la copia que `lld.ko` hace de la SRAM del ARM7 —el mismo
desplazamiento, `+0x9f40`, que el `0x4cff9f40` de la WBI 4.11— y sus 13 palabras son las del parche
111, que es lo que usa la cámara en marcha.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import devinfo
import va_pa

DATOS = RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps/20261206-serie-color/datos"
RAM = DATOS / "ram_0x80000000.bin"


@pytest.fixture(scope="module")
def volcado():
    if not RAM.is_file():
        pytest.skip("falta el volcado de RAM de la cámara")
    v = va_pa.Volcado(RAM)
    yield v
    v.cierra()


def test_devinfo_vivo_en_la_ram_es_el_de_la_camara(volcado):
    """PA 0x8cff9f40: las 13 palabras del parche 111, no las viejas del emulador."""
    palabras = volcado.palabras_pa(0x8CFF9F40, 13)
    assert tuple(palabras) == devinfo.CAMARA
    assert tuple(palabras) != devinfo.ANTIGUO


def test_la_cadena_de_lld_esta_donde_se_calcula(volcado):
    """La caché de páginas del módulo (`lld.ko`) también está en el volcado; sirve de ancla de contenido."""
    aguja = b"mumin_devif_get_initial_bad_pblks"
    pa = volcado.busca(aguja)
    assert pa, "no aparece la cadena del módulo"
    assert any(volcado.lee_pa(p, len(aguja)) == aguja for p in pa)


def test_fuera_del_volcado_no_se_inventa_nada(volcado):
    assert volcado.lee_pa(0x7FFF_FFFF, 4) is None
    assert volcado.lee_pa(0xC000_0000, 4) is None
