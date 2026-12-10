"""ΔE de la serie de color de la cámara: el listón que tendrá que batir el ISP del emulador.

Datos: `analysis/camera-dumps/20261206-serie-color/serie` (4.27, 06-12-2026). Se comprueba el pipeline
de medida con tres tomas de Film y el dato que importa: **el ruido de luz de la serie** (`base_final`
contra `base`, ~7,3 de ΔE medio) y que el look más fuerte se sale muy por encima. Con eso, cualquier
efecto que el emulador presuma por debajo de ese ruido no se puede atribuir al ajuste.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import serie_color as S

SERIE = (RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps/20261206-serie-color/serie")


@pytest.fixture(scope="module")
def film():
    if not (SERIE / "film").is_dir():
        pytest.skip("falta la serie de color de la cámara")
    return S.por_etiqueta(SERIE / "film")


def test_las_etiquetas_con_guion_bajo_no_se_mezclan(film):
    """`base_final` y `pp_off` tienen que quedar como etiquetas propias, no como `base`/`pp`."""
    assert {"base", "base_final", "look01"} <= set(film)
    assert S.por_etiqueta(SERIE / "pp").keys() >= {"pp_off", "pp1", "pp10"}


def test_el_ruido_de_luz_y_el_look_mas_fuerte(film):
    """`base_final` vs `base` es el ruido (~7,3); el look más fuerte, muchas veces más."""
    ruido = S.delta(S.lab(film["base_final"]), S.lab(film["base"]))["media"]
    assert 5.0 < ruido < 10.0, ruido
    fuerte = S.delta(S.lab(film["look30"]), S.lab(film["base"]))["media"]
    assert fuerte > 3 * ruido, fuerte


def test_el_grano_de_la_427_no_se_distingue_del_ruido():
    """Dato del usuario y de la serie: grano 20/50 por debajo del ruido de luz (FILM-16)."""
    if not (SERIE / "grano").is_dir():
        pytest.skip("falta la carpeta de grano")
    ref = S.lab(S.por_etiqueta(SERIE / "film")["base"])
    ruido = S.delta(S.lab(S.por_etiqueta(SERIE / "film")["base_final"]), ref)["media"]
    for etiqueta, ruta in S.por_etiqueta(SERIE / "grano").items():
        assert S.delta(S.lab(ruta), ref)["media"] < ruido, etiqueta
