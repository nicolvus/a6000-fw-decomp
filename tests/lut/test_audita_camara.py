"""Auditoría «igual a cámara» de los Film (`scripts/lut/audita_camara.py`): la medida, la regla y los datos.

Lo que se comprueba, por orden de importancia: que la reducción es **la misma** que la de `scripts/emu/serie_color.py`
(su ΔE76 publicado para `base`/`base_final` sale idéntico) y que el ΔE2000 propio es **el del proyecto**
(`cube_a6000.de2000`); que la cadena no deforma si el look es la identidad; que el veredicto sigue la regla escrita
(≤ ruido ⇒ `igual`); y, sobre la serie del 06-12-2026, los dos hechos que sostienen el informe: los looks **sin
curva T** pasan por debajo del ruido de la serie y los **con T** no, con la cámara mucho más oscura.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/lut"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/gui")]
import audita_camara as A
import cube_a6000 as C
import film_userland as FU
import serie_color as SC

SERIE = A.DEFECTO_SERIE
sin_serie = pytest.mark.skipif(not (SERIE / "film").is_dir(), reason="falta la serie de color de la cámara (volcado, no versionado)")


# ---------- la medida es comparable con la de serie_color ----------
def _pseudo_lab(a: np.ndarray) -> np.ndarray:
    """La cuenta de `serie_color.lab` (sRGB sin linealizar): sirve para comprobar que la reducción es la misma."""
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    t = (a.reshape(-1, 3) @ m.T) / np.array([0.95047, 1.0, 1.08883])
    f = np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16 / 116)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)


@sin_serie
def test_la_reduccion_es_la_de_la_serie_color():
    """Mi imagen a 400 px es exactamente la suya (mismos píxeles) y su ΔE76 publicado (7,27) sale idéntico."""
    base, final = SERIE / "film/base_DSC04319.JPG", SERIE / "film/base_final_DSC04363.JPG"
    if not final.exists():
        pytest.skip("falta base_final")
    assert np.abs(_pseudo_lab(A.rgb(base)) - SC.lab(base)).max() < 1e-9
    assert SC.delta(SC.lab(base), SC.lab(final))["media"] == pytest.approx(A.RUIDO_DE76, abs=0.01)   # lo publicado
    assert float(A.de76_lab(SC.lab(base), SC.lab(final)).mean()) == pytest.approx(A.RUIDO_DE76, abs=0.01)


def test_el_de2000_es_el_del_proyecto():
    """Mi ΔE2000 (sobre Lab) tiene que ser el mismo que `cube_a6000.de2000` (sobre RGB), al bit."""
    rng = np.random.default_rng(7)
    a, b = rng.random((500, 3)), rng.random((500, 3))
    assert np.abs(A.de2000(a, b) - C.de2000(a, b)).max() < 1e-9


def test_la_cadena_no_deforma_si_el_look_es_la_identidad():
    """T identidad + LUT a ceros = la imagen de entrada (si no, el control «sin look» no valdría)."""
    rng = np.random.default_rng(3)
    x = rng.random((2000, 3))
    y = A.render({"T": None, "q": np.zeros((405, 3), int)}, x)
    assert np.abs(y - x).max() < 1e-9


def test_el_bn_se_pinta_en_monocromo_antes_de_la_curva():
    """Los tres B/N entran a la cadena en gris BT.601 (el monocromo lo pone el estilo nativo, `bn.py`)."""
    x = np.array([[0.8, 0.2, 0.4], [0.1, 0.5, 0.9]])
    gris = A.render({"T": None, "q": np.zeros((405, 3), int)}, x, "bn_trix400")
    assert np.allclose(gris[:, 0], gris[:, 1]) and np.allclose(gris[:, 1], gris[:, 2])
    assert gris[0, 0] == pytest.approx(0.8 * 0.299 + 0.2 * 0.587 + 0.4 * 0.114, abs=1e-9)


# ---------- la regla del veredicto ----------
def test_veredicto_sigue_la_regla_del_ruido():
    igual = A.veredicto(5.0, 8.72, 20.0)
    assert igual["veredicto"] == "igual" and igual["exceso_sobre_ruido"] == pytest.approx(-3.72)
    assert igual["reproducido_del_look"] == pytest.approx(0.75)
    fuera = A.veredicto(12.0, 8.72, 30.0)
    assert fuera["veredicto"] == "se_desvia" and fuera["exceso_sobre_ruido"] == pytest.approx(3.28)
    assert fuera["veces_el_ruido"] == pytest.approx(1.38) and fuera["desplazamiento_del_look"] == 30.0
    assert A.veredicto(12.0, None, 30.0)["veredicto"] == "sin_ruido"       # sin toma de ruido, no se inventa


# ---------- el catálogo ----------
def test_los_41_looks_y_sus_grupos():
    looks, ids = A.carga_looks(), FU.orden()
    assert len(ids) == 41 and set(ids) == set(looks)
    fam = A.familias()
    assert [sum(1 for i in ids if fam[i] == f) for f in ("Kodak", "Fujifilm", "Fujifilm Sim", "B/N")] == [15, 14, 9, 3]
    assert {i for i in ids if looks[i]["curva"] == "sin_T"} == {i for i in ids if looks[i]["T"] is None}
    assert len([i for i in ids if looks[i]["T"] is None]) == 10           # los 10 que pasan el listón son éstos
    assert A.CINE <= set(ids) and A.RETRATO <= set(ids)
    assert A.CURVA_EJEMPLOS <= set(ids)


# ---------- la serie real ----------
@pytest.fixture(scope="module")
def informe():
    if not (SERIE / "film").is_dir():
        pytest.skip("falta la serie de color de la cámara")
    return A.mide(SERIE, matriz=False, ganancia=False)          # sin matriz ni ganancia: 20 s en vez de 80


@sin_serie
def test_ruido_y_controles(informe):
    r = informe["ruido"]["de2000"]
    assert 8.0 < r["media"] < 9.5 and r["p95"] > r["media"], r              # ΔE2000; ΔE76 de serie_color da 7,27
    assert informe["ruido"]["de76_serie_color"]["media"] == pytest.approx(A.RUIDO_DE76, abs=0.01)
    assert informe["controles"]["identidad_de2000"] < 0.05                  # la cadena vacía no toca nada
    assert informe["controles"]["look_medio_de2000"]["media"] > r["media"]  # el look medio no es la línea base


@sin_serie
def test_los_sin_T_pasan_y_los_con_T_no(informe):
    filas = {f["id"]: f for f in informe["looks"]}
    ruido = informe["ruido"]["de2000"]["media"]
    sin_t = [f for f in informe["looks"] if f["curva"] == "sin_T"]
    con_t = [f for f in informe["looks"] if f["curva"] != "sin_T"]
    assert len(sin_t) == 10 and len(con_t) == 31
    assert all(f["veredicto"] == "igual" and f["de_modelo"] <= ruido for f in sin_t), [f["de_modelo"] for f in sin_t]
    assert all(f["veredicto"] == "se_desvia" for f in con_t)
    # la desviación es tono, no croma: la cámara sale mucho más oscura sólo en los que llevan curva T
    assert np.mean([f["dL"] for f in con_t]) < -15 and np.mean([f["dC"] for f in con_t]) > -15
    assert abs(np.mean([f["dL"] for f in sin_t])) < 5
    assert filas["fuji_sim_astia"]["de_modelo"] == max(f["de_modelo"] for f in informe["looks"])


@sin_serie
def test_la_fuente_del_modelo_es_el_jpeg_estandar(informe):
    """La entrada es `base` (render Estándar): la vista previa de un ARW de look ya lleva el look y no vale."""
    p = informe["fuente"]["pruebas"]
    if isinstance(p.get("preview_base"), str):
        pytest.skip("no se pudo leer la vista previa del ARW")
    assert p["preview_base"]["de2000_preview_vs_jpeg_base"] < 1.0
    for etiqueta, v in p["preview_de_una_toma_de_look"].items():
        assert v["de2000_preview_vs_su_jpeg"] < 1.0, etiqueta
        assert v["de2000_preview_vs_base"] > 10.0, etiqueta           # esa vista previa YA es el look


@sin_serie
def test_los_bn_de_la_serie_no_eran_monocromos(informe):
    """Caveat que hay que declarar: las tomas B/N son de color, así que no ejercitan el camino B/N del CFW."""
    bn = [f for f in informe["looks"] if f["bn"]]
    assert [f["n"] for f in bn] == [39, 40, 41]
    assert all(f["cam_C"] > 10 for f in bn), [f["cam_C"] for f in bn]


# ---------- las salidas ----------
@sin_serie
def test_las_tres_salidas(informe, tmp_path):
    (tmp_path / "auditoria.json").write_text(json.dumps(informe, indent=1, ensure_ascii=False))
    A.escribe_csv(informe, tmp_path / "tabla.csv")
    (tmp_path / "RESUMEN.md").write_text(A.resumen_md(informe))
    filas = list(csv.DictReader((tmp_path / "tabla.csv").open()))
    assert len(filas) == 41 and set(filas[0]) == set(A.COLUMNAS)
    assert {f["veredicto"] for f in filas} == {"igual", "se_desvia"}
    md = (tmp_path / "RESUMEN.md").read_text()
    assert md.count("\n| ") >= 41 and "ΔE ruido" in md and "no se miden" in md
    assert json.loads((tmp_path / "auditoria.json").read_text())["agregados"]["looks"] == 41


# ---------- el dominio de la curva T ----------
def test_el_srgb_del_medidor_es_el_del_modelo_del_isp():
    """`srgb_a_lineal` tiene que ser la de `scripts/gui/isp/modelo.py`: si no, la variante del dominio de 10 bits no vale."""
    sys.path.insert(0, str(RAIZ / "scripts/gui/isp"))
    import modelo
    v = np.linspace(0, 1, 257)
    assert np.abs(A.srgb_a_lineal(v) - modelo.srgb_a_lineal(v)).max() < 1e-12
    assert np.abs(A.srgb_de_lineal(A.srgb_a_lineal(v)) - v).max() < 1e-6


def test_la_curva_del_firmware_es_monotona_y_su_inversa_vuelve():
    """96 palabras medidas → curva de 2048 puntos, monótona, con la inversa exacta por debajo del blanco.

    La cola se satura (25,4 % de la luz lineal cae en blanco) por la rejilla de abscisas sin verificar de `tabla_hw`:
    se comprueba el recorte en vez de taparlo, porque es lo que arrastra la variante (b).
    """
    c, inv = A.curva_firmware()
    assert len(A.GAMMA_96) == 96 and c.shape == (2048,) and np.all(np.diff(c) >= 0)
    assert c[0] == pytest.approx(0.0) and c[-1] == pytest.approx(1.0)
    rec = A.recorte_de_la_curva_firmware()
    assert 20 < rec["pct_de_la_luz_lineal_recortada"] < 30, rec
    sanos = np.linspace(0, c[rec["primer_indice_en_blanco"] - 20], 100)          # todo lo que no está recortado
    assert np.abs(np.asarray(inv(sanos)) - np.interp(sanos, c, np.arange(2048)) / 2047).max() < 2 / 2047


def test_cada_variante_reproduce_la_identidad_si_la_curva_es_la_identidad():
    """Con T = identidad, (a) y (c) devuelven la entrada exacta y (b) también salvo el recorte a blanco de su cola."""
    rng = np.random.default_rng(11)
    T = np.arange(1024, dtype=float)
    x = rng.random((500, 3))
    for v in ("a_srgb8_actual", "c_luz_lineal"):
        assert np.abs(A.aplica_T(x, T, v) - x).max() < 1e-6, v
    bajo = x * 0.8                                                                  # por debajo del blanco de la curva del firmware
    assert np.abs(A.aplica_T(bajo, T, "b_isp10_firmware") - bajo).max() < 2e-3      # ida y vuelta: 1 código de 1023
    alto = np.full((3, 3), 0.95)                                                    # por encima, su curva recorta a blanco
    assert np.abs(A.aplica_T(alto, T, "b_isp10_firmware") - alto).max() > 0.05
    # las de la escala de 255 sí cambian el tono: por eso son candidatas y no identidades
    assert np.abs(A.aplica_T(x, T, "d2_8bit_salida1023") - x).max() > 0.1


def test_la_variante_a_es_la_cuenta_de_la_cadena():
    """La variante (a) es T+LUT, igual que `sosang_a6000.aplica_hw`: los números de la tabla de dominio cuadran con los de cada look."""
    import sosang_a6000 as S
    looks = A.carga_looks()
    T = looks["kodak_ektachrome_100"]["T"]
    rng = np.random.default_rng(5)
    x = rng.random((3000, 3))
    assert np.abs(A.aplica_T(x, T, "a_srgb8_actual") - S.aplica_hw({"T": T, "q": np.zeros((405, 3), int)}, x)).max() < 1e-9


@sin_serie
def test_las_siete_variantes_sobre_los_11_primeros_looks():
    """Barrido corto y real: 10 looks con T entran (look11 es sin T y se salta) y ninguna variante baja del ruido."""
    cam = SC.por_etiqueta(SERIE / "film")
    b = A.rgb(cam["base"])
    cams = {f"look{k:02d}": A.rgb(cam[f"look{k:02d}"]) for k in range(1, 12)}
    var = A.variantes_T(A.carga_looks(), b, b.reshape(-1, 3), cams, FU.orden(), 8.72, limite=11)
    assert set(var["variantes"]) == set(A.VARIANTES_T)
    assert all(v["looks"] == 10 for v in var["variantes"].values())          # los 11 primeros menos el sin T
    assert var["alguna_bajo_el_ruido"] == [] and "NO" not in var["mejor_por_forma"]
    # la forma se mide y hay una ganadora clara: la actual (a) es de las peores
    rmse = {k: v["rmse_curva_codigos"] for k, v in var["variantes"].items()}
    assert rmse[var["mejor_por_forma"]] == min(rmse.values())
    assert rmse["a_srgb8_actual"] > rmse[var["mejor_por_forma"]]


# ---------- la cadena del tramo D (gamma del ISP → T → LUT) ----------
def test_la_gamma_del_tramo_d_es_la_misma_que_la_del_medidor():
    """Las 96 palabras de `foto_film.GAMMA_96` y las de aquí son las mismas (si no, la comparación no vale)."""
    F = A.foto_film()
    if F is None:
        pytest.skip("falta scripts/emu_pruebas/foto_film.py (tramo D)")
    assert tuple(F.GAMMA_96) == tuple(A.GAMMA_96)


def test_aplica_isp_sin_look_devuelve_la_entrada_y_con_look_no():
    """El contrato del tramo D que uso: sin T ni LUT devuelve la entrada intacta; con la gamma sola, la mueve."""
    F = A.foto_film()
    if F is None:
        pytest.skip("falta scripts/emu_pruebas/foto_film.py (tramo D)")
    rng = np.random.default_rng(13)
    x = rng.random((400, 3))
    assert np.abs(F.aplica_isp(x) - x).max() < 1e-12                                  # Off = tal cual
    g = F.aplica_isp(x, gamma=A.GAMMA_96, T=np.arange(1024), lut=np.zeros((405, 3), int))
    assert float(np.abs(g - x).max()) > 0.1                                           # la gamma sola sí mueve
    assert np.abs(g - F.aplica_gamma(x, F.gamma_curva(A.GAMMA_96))).max() < 1e-12      # y es `aplica_gamma`


@sin_serie
def test_la_gamma_no_es_la_pieza_que_falta():
    """Con la gamma del ISP delante, el modelo empeora en las dos lecturas y ningún look cruza el ruido.

    El JPEG `base` ya sale de la cámara con la gamma del firmware aplicada: volver a aplicarla la pone dos veces y
    aclara la imagen (+29 de L*), al revés que la cámara (−29). Se mide con 11 looks para que la prueba sea corta.
    """
    F = A.foto_film()
    if F is None:
        pytest.skip("falta scripts/emu_pruebas/foto_film.py (tramo D)")
    looks, ids = A.carga_looks(), FU.orden()
    cam = SC.por_etiqueta(SERIE / "film")
    b = A.rgb(cam["base"])
    cams = {f"look{k:02d}": A.rgb(cam[f"look{k:02d}"]) for k in range(1, 12)}
    previo = {}
    for k in range(1, 12):
        i = ids[k - 1]
        previo[i] = round(float(A.de2000(A.render({"T": looks[i]["T"], "q": looks[i]["q"]}, b.reshape(-1, 3), i)
                                           .reshape(b.shape), cams[f"look{k:02d}"]).mean()), 2)
    r = A.modelo_con_gamma(looks, b, b.reshape(-1, 3), cams, ids[:11], 8.72, previo)
    ag = r["agregados"]["todos"]
    assert ag["con_gamma_codigo"] > ag["sin_gamma"] and ag["con_gamma_lineal"] > ag["sin_gamma"], ag
    assert ag["igual_con_gamma_codigo"] == 0 and ag["igual_con_gamma_lineal"] == 0
    assert r["solo_gamma"]["de2000_vs_base_codigo"] == pytest.approx(r["solo_gamma"]["de2000_vs_base_real_de_la_gamma"])
    assert r["solo_gamma"]["L_con_gamma_codigo"] > r["solo_gamma"]["L_base"] + 10      # la gamma aclara, no oscurece
    assert r["por_look"]["kodak_ektachrome_100"]["mejor"] == "sin_gamma"


@sin_serie
def test_las_tablas_del_firmware_son_las_del_npz():
    """La T del look 1 que programó el firmware y la del npz, mismo sha256 (tramo C, `reports/evidence/isp-film-20261211`)."""
    tb = A.tablas_verificadas(A.carga_looks())
    if tb.get("NO_VERIFICADO"):
        pytest.skip(tb["NO_VERIFICADO"])
    assert tb["iguales"] and tb["bytes_distintos"] == 0
    assert tb["T_npz"]["sha256"] == tb["T_firmware"]["sha256"]
    assert (tb["T_firmware"]["primero"], tb["T_firmware"]["ultimo"]) == (5, 843)
    assert all(tb["flags_del_tramo_C"].values())
    assert tb["look_42"]["lleva_T"] is False                                          # el OF 42 no lleva T
