"""G57 / F2 — huellas del parche: los bytes que el paquete tiene que llevar, clavados.

El paquete del 4.28 se comprueba byte a byte en `scripts/g57/revisa_paquete_fb.py`, pero eso necesita el `.dat` y descomprimir `nflasha15` (183 MB y
multiprocessing). Esta prueba fija las mismas huellas sin ficheros: si alguien cambia un id del Backup, un retardo, la celda o las tablas de opciones,
el sha256 deja de cuadrar y se ve aquí, no al final de una sesión de emulador.

Las dos mitades se generan con los ids de la build combinada (`build_cfw_film.FB_IDS` = `0x107020E`/`0x107020F`, porque `0x107020C/D` los ocupa Film)
y con las cuevas de `av-cam` reubicadas a `ZONA_G18` (`build_cfw_film.FB_CUEVAS`), que es lo que hace el constructor.
"""
import hashlib
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "scripts/g57")]

import cfw_ajustes as C
import focus_bracket_patch as A
import focus_bracket_serie as F

FB_IDS = (("fb_n", 0x107020E), ("fb_paso", 0x107020F))
FB_CUEVAS = (0x43FB8160, 0x43FB8220, 0x43FB8220, 0x43FB8240, 0x43FB8240)

HUELLAS = {
    "serie_0x264ed8": "287e9823bb9d2408f2fb0eeda449b9901a1f0c7ab6fc746b2090680ee7b73966",   # D-43v: dentro del cuerpo muerto que exige el verificador
    "serie_0x264f70": "38fc962d7da6f83099999eddac720595651ab3cec181f2e196bb2267012ae392",
    "avcam_cueva": "9c606f30b73726101a6d218baa260047f8deb00f1211b3f18b8e4718ee3e469f",   
    "avcam_envoltorio": "ee65235d56dfac975151d5c84c8f33116cea439ca9ae3ee794fe0dc14ce599c1",
}


@pytest.fixture()
def ids_del_cfw(monkeypatch):
    """Pone los ids de la build combinada y las cuevas de av-cam en ZONA_G18, y lo deja como estaba."""
    for nombre, bk in FB_IDS:
        monkeypatch.setitem(C.POR_ID, nombre, replace(C.POR_ID[nombre], backup=bk))
    for attr, valor in zip(("CAVE", "CAVE_END", "ENVOLTORIO", "ENVOLTORIO_FIN", "CELDA"), FB_CUEVAS):
        monkeypatch.setattr(A, attr, valor)


def test_huellas_del_motor_de_serie(ids_del_cfw):
    piezas = F.piezas()
    assert [hex(va) for va in sorted(piezas)] == ["0x264ed8", "0x264f70"]
    for va, code in piezas.items():
        nombre = f"serie_{hex(va)}"
        assert hashlib.sha256(code).hexdigest() == HUELLAS[nombre], (nombre, len(code))


def test_huellas_de_avcam(ids_del_cfw):
    cave, envoltorio = A.cave_bytes(), A.envoltorio_bytes()
    assert len(cave) == 170 and len(envoltorio) == 16
    assert hashlib.sha256(envoltorio).hexdigest() == HUELLAS["avcam_envoltorio"]
    assert hashlib.sha256(cave).hexdigest() == HUELLAS["avcam_cueva"]


def test_las_cuevas_caben(ids_del_cfw):
    assert F.CAVE_FIN - F.CAVE <= F.MUERTA[1] - (F.CAVE - F.MUERTA[0])
    assert F.CELDA + 8 <= 0x10E3000
    assert A.CAVE + len(A.cave_bytes()) <= A.CAVE_END
    assert A.ENVOLTORIO + len(A.envoltorio_bytes()) <= A.ENVOLTORIO_FIN
