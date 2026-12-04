"""F5 — regresión del barrido con flujo de `shutter_limit_writer.py` (bases de objeto de montón).

Lo que fijan estas pruebas:

* el barrido **sigue el registro** del objeto de ajustes desde el `push` de `FUN_437a9d30` hasta el par
  `+0x1448`/`+0x144a`: un barrido lineal del fichero entero lo perdía (en `0x437aa45a` el `r5` salía
  `None`, medido) y el lector desaparecía del informe;
* en el cuerpo de la función del lector **no hay ningún almacén** de ese par (solo lecturas): el
  escritor no está en `av-cam`, y eso es lo que dejó F5 a medias;
* encuentra los tres escritores del puntero `[AE+0x4ad0]` (destructor, init y constructor de copia), que
  es el caso de control: si esa basura deja de salir, el barrido ha vuelto a descarrilarse.

Se saltan en CI sin firmware (misma política que el resto de `tests/gui/test_shutter_limit*`).
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/gui"))

import shutter_limit_writer as W

AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
SALTAR = pytest.mark.skipif(not AVCAM.exists(), reason="requiere av-cam.bin (no versionado)")


@lru_cache(maxsize=1)
def _datos() -> bytes:
    return AVCAM.read_bytes()


@SALTAR
def test_sigue_el_objeto_de_ajustes_hasta_el_par_del_tv():
    """`FUN_437a9d30`: `r5` es el objeto de ajustes y `+0x1448` el numerador del Tv de la foto."""
    usos = W.escritores(_datos(), 0x1448, ventana=0, lee=True, rango=(0x437A9D30, 0x437AAA00))
    sitios = {a for a, _, _, _ in usos}
    assert 0x437AA4B0 in sitios, f"no aparece `ldrh r0,[r2,#8]`: {sorted(map(hex, sitios))}"
    assert all(t[2].startswith("lee") for t in usos), usos


@SALTAR
def test_el_par_del_tv_solo_se_lee_en_su_funcion_el_escritor_no_esta_en_av_cam():
    """Cero almacenes del par en el cuerpo del lector: el escritor no está en `av-cam`."""
    cuerpo = W.escritores(_datos(), 0x1448, ventana=0x8, rango=(0x437A9D30, 0x437AAA00))
    assert not [t for t in cuerpo if t[2].startswith("escribe")], cuerpo


@SALTAR
def test_encuentra_los_tres_escritores_del_puntero_del_objeto_de_ajustes():
    """Caso de control: `[AE+0x4ad0]` lo escriben el destructor (`0`), el init (`0`) y la copia."""
    sitios = set()
    for desde, hasta in ((0x437DCD90, 0x437DCDF0), (0x43AFA4F0, 0x43AFA560), (0x43AFAA30, 0x43AFAA90)):
        for a, _, _, _ in W.escritores(_datos(), 0x4AD0, rango=(desde, hasta)):
            sitios.add(a)
    assert {0x437DCDBE, 0x43AFA51C, 0x43AFAA62} <= sitios, sorted(map(hex, sitios))


@SALTAR
def test_la_ventana_coge_los_vecinos_del_par():
    """Con ±0x8 entra también la lectura de `+0x1450` de otro objeto (`0x438d01ec`)."""
    sitios = {a for a, _, _, _ in W.escritores(_datos(), 0x1448, ventana=0x8, lee=True,
                                              rango=(0x438D0068, 0x438D0300))}
    assert 0x438D01EC in sitios, sorted(map(hex, sitios))


@SALTAR
def test_las_direcciones_del_trozo_son_las_del_fichero():
    """El barrido por tramos conserva las direcciones del fichero (si no, todo el informe miente)."""
    usos = W.escritores(_datos(), 0x15E, ventana=0, rango=(0x437AA400, 0x437AA500))
    assert any(a == 0x437AA4BC for a, _, _, _ in usos), usos
