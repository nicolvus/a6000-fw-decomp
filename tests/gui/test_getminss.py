"""`GetMinSS` de fábrica y los enganches que citan los repos de terceros (E26-R95), con los bytes reales del `av-cam` 3.21.

Lo que fija: la función existe donde dice `vasilylun/SonyA6000-MinSS-mod`, la tabla FL→Tv es la regla 1/focal en tercios de
paso, la función de la tabla tiene el atajo de anulación `[obj+0x87]`/`[obj+0x88]` y los escritores del gamma y la matriz del ISP
son los que citan Frame Lab y prism-research.  No prueba el comportamiento de la AE (eso necesita cámara).
"""
from __future__ import annotations

import itertools
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui")]
import getminss as G

pytestmark = pytest.mark.skipif(not G.BIN.exists(), reason="requiere av-cam.bin (no versionado)")


@pytest.fixture(scope="module")
def datos() -> bytes:
    return G.BIN.read_bytes()


def at(datos: bytes, va: int, n: int) -> bytes:
    return datos[va - G.BASE:va - G.BASE + n]


def test_getminss_esta_donde_dicen_y_tiene_los_6_llamadores(datos):
    assert at(datos, 0x438DF240, 8).hex() == "f7b50646" "42f2f3fb"
    llamadores = []
    for off in range(0, len(datos) - 4, 2):
        h1, h2 = struct.unpack_from("<HH", datos, off)
        if (h1 & 0xF800) == 0xF000 and (h2 & 0xD000) in (0xD000, 0xC000):
            s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
            imm = (s << 24) | ((~(j1 ^ s) & 1) << 23) | ((~(j2 ^ s) & 1) << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
            imm -= (1 << 25) if s else 0
            if (G.BASE + off + 4 + imm) & 0xFFFFFFFF == G.GETMINSS:
                llamadores.append(G.BASE + off)
    assert llamadores == [0x438DF8AA, 0x438DFA0A, 0x438DFB94, 0x438DFD72, 0x438DFFD6, 0x43B21F32]


def test_la_tabla_es_la_regla_1_sobre_focal_en_tercios(datos):
    t = G.tabla(datos)
    assert len(t) == 27 and t[0] == (1, 0x1000)
    assert [u for u, _ in t] == sorted(u for u, _ in t)               # umbrales crecientes
    assert [v for _, v in t] == sorted(v for _, v in t)               # Tv crecientes: más focal, más rápido
    pasos = {b - a for (_, a), (_, b) in itertools.pairwise(t)}
    assert pasos <= {0x55, 0x56, 0x100, 0xAA, 0xAB}                   # tercios (0x55/0x56) y 1/2 de paso entre 1 y 4


@pytest.mark.parametrize(("fl", "tv"), [(0, 0x1000), (24, 0x14AA), (35, 0x1555), (50, 0x15AA), (85, 0x16AA),
                                        (135, 0x1755), (200, 0x17AA), (600, 0x1955)])
def test_tv_de_fabrica_por_focal(datos, fl, tv):
    assert G.tv_stock(fl, datos) == tv


def test_el_tv_de_fabrica_es_aproximadamente_1_sobre_la_focal(datos):
    from math import log2
    for fl in (24, 35, 50, 85, 135, 200, 300):
        ideal = 0x1000 + 256 * log2(fl)
        assert 0 <= G.tv_stock(fl, datos) - ideal <= 0x100            # nunca más lento que 1/FL, a lo sumo un paso más rápido


def test_la_funcion_de_la_tabla_tiene_el_atajo_de_anulacion(datos):
    assert G.tv_stock(50, datos, anula=0x1700) == 0x1700              # [obj+0x87] != 0 -> devuelve [obj+0x88]
    assert G.tv_stock(600, datos, anula=0x1234) == 0x1234


def test_los_escritores_del_isp_son_los_de_frame_lab_y_prism(datos):
    assert at(datos, 0x43B67414, 4).hex() == "00f5a830"                # gamma: r0 += 0x15000 + 0x300; r2 = 0x180
    assert at(datos, 0x43B675E0, 4).hex() == "70b50c46"                # matriz
    gamma = at(datos, 0x43B67414, 16).hex()
    assert "4ff4c072" in gamma                                         # mov.w r2,#0x180 (96 palabras)


# --------------------------------------------------------------------------- GetMinSS entera y el prototipo por focal

@pytest.mark.parametrize("fl", [0, 24, 35, 50, 85, 135, 200, 300, 500, 600, 800])
def test_getminss_de_fabrica_es_la_tabla_acotada_a_1_60_y_1_500(datos, fl):
    esperado = min(max(G.tv_stock(max(fl, 30), datos), 0x1600), 0x1900)      # GetMinSS sube el mínimo a 30 mm antes de la tabla
    assert G.get_min_ss(fl, 1, datos) == esperado


def test_getminss_es_igual_en_p_a_s_m(datos):
    assert {G.get_min_ss(100, modo, datos) for modo in (0, 1, 2, 3)} == {0x16AA}


@pytest.fixture(scope="module")
def prototipo():
    import min_ss_focal_patch as P
    return P


def test_la_cueva_cabe_en_la_zona_sin_pisar_otras(prototipo, datos):
    import avcam_dinamico as D
    import min_ss_patch as M
    c = prototipo.cueva()
    assert prototipo.CUEVA2 == M.CUEVA + 0x120                          # justo detrás de la cueva de Min.SS
    D.comprobar_zonas([(prototipo.CUEVA2, prototipo.CUEVA2 + len(c))], (D.ZONA_G18,))
    assert not any(at(datos, prototipo.CUEVA2, len(c)))                 # a cero en el av-cam de fábrica
    assert at(datos, prototipo.HOOK, 4) == prototipo.ORIG
    assert len(c) <= 0x100


@pytest.mark.parametrize("fl", [24, 50, 100, 200, 600])
def test_off_y_las_fijas_no_cambian_nada(prototipo, fl):
    base = prototipo.get_min_ss(fl, 0, con_parche=False)
    assert all(prototipo.get_min_ss(fl, i) == base for i in range(prototipo.FIJAS))     # 0..6
    assert prototipo.get_min_ss(fl, 99) == base                                        # fuera de tabla


@pytest.mark.parametrize("fl", [24, 50, 100, 200, 600])
def test_los_presets_desplazan_el_tv_de_fabrica_en_pasos_enteros(prototipo, fl):
    base = prototipo.get_min_ss(fl, 0, con_parche=False)
    got = [prototipo.get_min_ss(fl, prototipo.FIJAS + i) for i in range(5)]
    assert got == [base - 0x200, base - 0x100, base, base + 0x100, base + 0x200]


def test_el_orden_de_los_presets_es_de_mas_lento_a_mas_rapido(prototipo):
    assert prototipo.PRESETS == ("SLW-", "SLOW", "STD", "FAST", "FST+")
    v = [prototipo.get_min_ss(100, prototipo.FIJAS + i) for i in range(5)]
    assert v == sorted(v)


@pytest.mark.parametrize("modo", [0, 2, 3])
def test_los_presets_solo_actuan_en_modo_a(prototipo, modo):
    base = prototipo.get_min_ss(100, 0, modo=modo, con_parche=False)
    assert all(prototipo.get_min_ss(100, prototipo.FIJAS + i, modo=modo) == base for i in range(5))
    assert prototipo.get_min_ss(100, prototipo.FIJAS + 4, modo=1) == base + 0x200


@pytest.mark.parametrize("opcion", [7, 8, 9, 10, 11])
def test_los_indices_de_preset_dejan_la_decision_en_fabrica(opcion):
    """Convivencia: la cueva de la decisión (`min_ss_patch`) trata los índices ≥ 7 como «fuera de tabla» = Off; así el byte de preset
    solo lo lee la cueva de `GetMinSS` y la decisión conserva el suelo de fábrica."""
    import min_ss_patch as M
    assert opcion >= len(M.OPCIONES)
    assert M.emular(opcion=opcion) == M.emular(opcion=0)
