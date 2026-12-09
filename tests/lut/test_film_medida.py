"""FILM-17 — el ΔE predicho de cada look: reproducción de la medida del 01-12-2026 y la puerta que mantiene el arreglo.

Lo que se fija aquí, con las cifras del informe `reports/film-looks-vs-referencia-20261208.md`:

* la medida se reproduce (la foto frente a la referencia = receta ⊕ cadena, en cuadratura);
* la receta que había en cámara al medir (RecipeLab) **no** es neutra y **sí** movía el tono (DRO) y el b* (A-B);
* lo que la cámara escribe hoy es neutro y está en el paquete 4.34 (bytes), y con ello el ΔE predicho baja en los 38 looks;
* el orden curva → LUT importa (2,8 ΔE si se invierte) y la rejilla 5×9×9 no es el límite (9 % de nodos al tope).
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut")]
import film_medida as M
import film_userland as FU

PAQUETE = ROOT / "analysis/lut/g97/receta-paquete-434.json"
SO = ROOT / "build/cfw434/stage/files/lib/viewUnified2.so"


def test_pitagoras_reproduce_la_medida():
    """La foto real se descompone en cuadratura: receta (real–LUT) y cadena (LUT–ref) → ΔE(real–ref)."""
    r = M.pitagoras()
    assert r["rms"] <= 0.6, r["rms"]
    assert r["max"] <= 1.5, r["max"]
    assert r["corr"] >= 0.9, r["corr"]


def test_la_receta_medida_predice_el_de_de_la_foto():
    """Con la receta que había en cámara, el modelo de la receta + la cadena predice la foto (no solo la ordena)."""
    inf = M.informe()
    r = inf["reproduccion_con_receta"]
    assert abs(r["de_medio"] - r["de_medido"]) <= 0.5, r
    assert r["rms_error"] <= 2.5, r


def test_sin_receta_baja_el_de_en_los_38():
    """El arreglo de G119 (receta neutra) baja el ΔE predicho de cada look, no solo la media."""
    inf = M.informe()
    assert inf["resumen"]["baja_en"] == inf["resumen"]["n"] == 38
    assert inf["resumen"]["de_medio_antes"] - inf["resumen"]["de_medio_despues"] >= 2.0, inf["resumen"]
    assert inf["resumen"]["de_max_despues"] <= 8.0, inf["resumen"]


#: Looks de B/N: `receta_gui` NO escribe estilo (código 0 = no lo toca, FILM-5), así que la premisa «base Estándar» no
#: está forzada para ellos. Ver el informe §6 (queda NO_VERIFICADO si un estilo de usuario cambia su render).
BN = ("bn_trix400", "bn_hp5", "bn_acros")


def test_la_camara_escribe_receta_neutra():
    """G119: con un look activo, color y tono neutros. Si alguien devuelve la receta de RecipeLab, esto se pone rojo."""
    malos = {i: d for i in FU.orden() if i not in BN and (d := M.desvios(M.receta_actual(i)))}
    assert not malos, malos
    bn = {i: M.desvios(M.receta_actual(i)) for i in BN}
    assert bn == {i: {"estilo": -1} for i in BN}, bn


def test_la_receta_medida_no_era_neutra():
    """Premisa de la medida: con la receta de RecipeLab los 38 looks escribían algo no neutro (estilo, saturación, DRO, A-B o G-M)."""
    recs = [M.receta_medida(i) for i in FU.orden()[:38]]
    assert sum(1 for r in recs if M.desvios(r)) == 38
    filas = M.medida()
    for r in filas:                                    # la tabla medida trae el DRO, A-B y G-M que escribía la receta
        rec = M.receta_medida(r["id"])
        assert (r["dro"] == 6, r["ab"], r["gm"]) == (rec[8] == 1, rec[2], rec[3]), r["look"]


def test_la_medida_no_trae_dro_off():
    """Los 38 looks medidos llevan DRO de la receta (13 en nivel 3, 24 en Auto, 1 Off): es lo que se quita."""
    filas = M.medida()
    assert sorted({r["dro"] for r in filas}) == [0, 3, 6]
    assert sum(r["dro"] == 3 for r in filas) == 13
    assert sum(r["dro"] == 6 for r in filas) == 24


def test_paquete_434_lleva_la_receta_neutra():
    """Los bytes del userland del paquete 4.34 llevan la tabla neutra de `receta_gui`, fila por fila."""
    ev = json.loads(PAQUETE.read_text())
    assert ev["filas"] == len(FU.orden())
    assert ev["tabla"] == [FU.receta_gui(FU.RECETA_DE.get(i, i)) for i in FU.orden()]
    if not SO.exists():
        pytest.skip("build/cfw434/stage no está en el árbol")
    d = SO.read_bytes()
    assert hashlib.sha256(d).hexdigest() == ev["sha256_stage"]
    off, salto = ev["offset"], ev["stride"]
    leido = [list(struct.unpack_from("<9h", d, off + salto * k)) for k in range(ev["filas"])]
    assert leido == ev["tabla"]


def test_dro_explica_el_tono():
    """DRO de la receta: +2,7 L* en nivel 3 y −1,2 en Auto frente a la referencia (las dos cifras del informe FILM-11)."""
    d = M.causas()["dro"]
    assert d["n3"] == 13 and d["n6"] == 24
    assert abs(d["dL_3"] - 2.7) <= 0.3, d
    assert abs(d["dL_6"] + 1.2) <= 0.3, d


def test_ab_explica_la_mitad_del_b():
    """A-B: ≈ +2 de b* por unidad con R² 0,48; y con los 38 looks no se puede atribuir por look (LOO ≈ sd)."""
    c = M.causas()["db"]
    assert 1.5 <= c["coef"]["A-B"] <= 2.5, c
    assert 0.35 <= c["r2"] <= 0.6, c
    assert c["loo_rms"] >= 0.9 * c["sd"], c


def test_la_rejilla_no_es_la_causa_pero_el_orden_si():
    """Invertir curva y LUT costaría ~2,8 ΔE (el orden es load-bearing); la rejilla tiene recorrido de sobra."""
    o = M.causas()["orden_y_alcance"]
    assert o["de_orden_invertido_media"] >= 2.0, o
    assert o["fraccion_nodos_al_tope"] <= 0.15, o
    assert o["croma_por_db"]["fraccion_de_0_1875"] <= 0.10, o
