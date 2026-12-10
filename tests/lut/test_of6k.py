"""OF — conversión de OpenFilm6K a looks de la A6000 (`scripts/lut/of6k_a6000.py`)."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import of6k_a6000 as OF

CLON = OF.CLON
sin_clon = pytest.mark.skipif(not (CLON / "host/films/luts").is_dir(), reason="falta references/external/OpenFilm6K (c79581f)")


def test_lector_tolerante_acepta_la_basura_de_adb(tmp_path):
    datos = "\n".join(f"{r / 1:.3f} {g / 1:.3f} {b / 1:.3f}" for b in (0, 1) for g in (0, 1) for r in (0, 1))
    f = tmp_path / "x.cube"
    f.write_text(f"exit:0\nTITLE \"x\"\nLUT_3D_SIZE 2\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n{datos}\n3+0 records in\n3+0 records out\n")
    tab, _lo, _hi = OF.lee_cube(f)
    assert tab.shape == (2, 2, 2, 3) and np.allclose(tab[1, 0, 0], [1, 0, 0]) and np.allclose(tab[0, 0, 1], [0, 0, 1])


def test_lector_exige_el_total(tmp_path):
    f = tmp_path / "x.cube"
    f.write_text("LUT_3D_SIZE 2\n0 0 0\n1 1 1\n")
    with pytest.raises(ValueError):
        OF.lee_cube(f)


@sin_clon
def test_catalogo_son_29_peliculas_con_prefijo_of_e_ids_unicos():
    cat = OF.catalogo()
    assert len(cat) == 29
    assert len({c["id"] for c in cat}) == 29 and all(c["id"].startswith("of_") and c["nombre"].startswith("OF ") for c in cat)
    assert all(len(c["nombre"]) <= 14 for c in cat), [c["nombre"] for c in cat if len(c["nombre"]) > 14]


@sin_clon
def test_las_29_luts_se_leen_con_el_lector_tolerante():
    for c in OF.catalogo():
        tab, _lo, _hi = OF.lee_cube(CLON / "host/films/luts" / c["lut"])
        assert tab.shape == (64, 64, 64, 3), c["lut"]


def test_la_fila_of_se_anade_solo_con_la_variable_y_deja_las_propias_intactas(tmp_path, monkeypatch):
    import importlib
    import json

    import film_userland as FU
    propias = FU.FILAS
    assert FU._fila_of() == ()
    cat = tmp_path / "catalogo.json"
    cat.write_text(json.dumps([{"id": "of_a", "nombre": "OF A"}, {"id": "of_b", "nombre": "OF B"}]))
    monkeypatch.setenv("A6000_FILM_OF", str(cat))
    try:
        FU = importlib.reload(FU)
        assert FU.FILAS[:len(propias)] == propias and FU.FILAS[-1] == ("OpenFilm", (("of_a", "OF A"), ("of_b", "OF B")))
        assert FU.orden()[-2:] == ["of_a", "of_b"] and len(FU.orden()) == len(propias_ids(propias)) + 2
        assert len(FU.ajustes()) == len(propias) + 2 and FU.bases()[-1] == len(propias_ids(propias))
        assert FU.ajustes()[len(propias)].etiqueta == "OpenFilm" if hasattr(FU.ajustes()[0], "etiqueta") else True
    finally:
        monkeypatch.delenv("A6000_FILM_OF")
        importlib.reload(FU)
    assert FU.FILAS == propias


def propias_ids(filas):
    return [i for _, looks in filas for i, _ in looks]
