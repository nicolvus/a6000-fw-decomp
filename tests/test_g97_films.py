"""G97 — simulaciones de película: userland (selección y blob «FILM») y cuevas de av-cam (LUT + curva tras la gamma) en Unicorn sobre el código real."""
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts/gui"), str(ROOT / "scripts")]
import cube_a6000 as C
import film_userland as FU

NPZ = ROOT / "analysis/lut/g97/looks.npz"
pytestmark = pytest.mark.skipif(not (C.BIN.exists() and NPZ.exists()), reason="falta av-cam.bin o looks.npz")


@pytest.fixture(scope="module")
def compilado():
    return FU.compila(NPZ)


@pytest.fixture(scope="module")
def parcheado():
    import film_patch as FP
    return FP.apply_bytes(C.BIN.read_bytes())


def _fila(bk, r, v):
    bk.ids[FU.ajustes()[r].backup] = bytes([v]) + bytes(7)


def _todas(bk, v):
    bk.ids[FU.ajuste_todas().backup] = bytes([v]) + bytes(7)


def _filas(bk):
    return [bk.lee(a.backup)[0] for a in (*FU.ajustes(), FU.ajuste_todas())]


def test_menu_una_fila_por_marca_y_numera_los_41():
    """G102: carpeta «Film Simulation» con una fila por marca y todos sus estilos (la lista vertical no tiene tope de 7, medido en el arnés).
    FILM-5: cuarta fila «B/N» con los tres monocromos (curva 1D, estilo nativo intacto)."""
    a = FU.ajustes()
    assert len(FU.orden()) == 41 == len(set(FU.orden())) and FU.CARPETA == "Film Simulation"
    assert [x.label for x in a] == ["Kodak", "Fujifilm", "Fujifilm Sim", "B/N", "Grano"]
    assert [len(x.opciones) for x in a] == [16, 15, 10, 4, 4]
    assert len({x.backup for x in a} | {FU.ACK_ID}) == len(a) + 1
    assert a[-1].backup == FU.ID_GRANO and [v for _, v in a[-1].opciones] == [0, 20, 50, 100]   # G123/F3: intensidad de textura 0…100
    assert all(len(t) <= 12 for x in a for t, _ in x.opciones)


def test_userland_primera_vez_limpia_y_elige_la_ultima_fila(compilado):
    bk = FU.Backup()
    for r in range(len(FU.FILAS)):
        _fila(bk, r, 3 % len(FU.ajustes()[r].opciones))           # restos de otro CFW en los ids libres
    pasos = [None, lambda b: _fila(b, 1, 3), None, lambda b: _fila(b, 0, 2), None, lambda b: _fila(b, 0, 0), None, lambda b: _todas(b, 1), None]
    vistos = []

    def mira(b):
        vistos.append((b.lee(FU.ACK_ID)[0], b.lee(FU.BK_ID)[5]))
    pasos = [p for q in pasos for p in (q, mira)]
    bk = FU.emula(bk, compilado, pasos)
    assert all(bk.lee(FU.ajustes()[r].backup)[0] == 0 for r in range(2, len(FU.FILAS)))   # primera vez: filas a 0
    b1 = FU.bases()[1]
    esperado = [(0, 0), (b1 + 3, b1 + 3), (b1 + 3, b1 + 3), (2, 2), (2, 2), (0, 0), (0, 0), (1, 1), (1, 1)]   # un solo look activo: Off en su fila = Off
    assert vistos == esperado
    assert bk.lee(FU.BK_ID) == FU.blob_esperado(1, NPZ)


def test_userland_blob_de_un_look_y_sin_reescrituras(compilado):
    bk = FU.Backup()
    bk.ids[FU.BK_ID] = FU.blob_esperado(0, NPZ)                     # ya hay blob FILM: no es la primera vez
    _fila(bk, 2, 2)                                                 # Fujifilm Sim → Classic Chr.
    bk = FU.emula(bk, compilado, [None, None, None])
    look = FU.bases()[2] + 2
    assert FU.orden()[look - 1] == "fuji_sim_classic_chrome"
    assert bk.lee(FU.BK_ID) == FU.blob_esperado(look, NPZ) and bk.lee(FU.ACK_ID)[0] == look
    assert bk.escrituras.count(FU.BK_ID) == 1                       # sondeos sin cambios no escriben la NVRAM


def test_avcam_lut_del_blob_y_fabrica_si_no(parcheado):
    import film_patch as FP
    look = 7
    blob = FU.blob_esperado(look, NPZ)
    z = np.load(NPZ)
    k = [str(i) for i in z["ids"]].index(FU.orden()[look - 1])
    hw = C.empaqueta_hw(z["q"][k], C.BIN.read_bytes())
    for g in (0, 1):
        r, tabla = FP.emula_lut(parcheado, g, look, blob)
        assert r == 0x31000000 and tabla == hw
        assert FP.emula_lut(parcheado, g, 0, blob)[0] == 0x11223344                 # Off
        assert FP.emula_lut(parcheado, g, look + 1, blob)[0] == 0x11223344          # el blob es de otro look
        malo = bytearray(blob)
        malo[0] ^= 1
        assert FP.emula_lut(parcheado, g, look, bytes(malo))[0] == 0x11223344       # sin magia


def test_avcam_curva_por_gamma_extendida_llega_a_la_rejilla_del_hw(parcheado):
    """G98: la curva del look la aplican la rejilla de 96 nodos (FUN_43853200, la que va al HW) y la curva de 512 (FUN_438538e4), por c68[8] + bd5/be1."""
    import film_patch as FP
    import tono_post
    img = C.BIN.read_bytes()
    z = np.load(NPZ)
    look = next(n for n, i in enumerate(FU.orden(), 1) if str(z["curva"][[str(x) for x in z["ids"]].index(i)]) != "sin_T")
    blob = FU.blob_esperado(look, NPZ)
    T = struct.unpack_from("<1024H", blob, FU.OFF_T)
    fab = FP.emula_tono(img, 0, None, entrada=None)
    assert fab["ok"] and FP.emula_tono(parcheado, 0, blob) == fab                      # Off: idéntico a fábrica (Black Gamma incluida)
    sin_bg = FP.emula_tono(img, 0, None, entrada=None, bd1=0)
    on = FP.emula_tono(parcheado, look, blob)
    assert on["ok"] and on["rejilla"] == [T[min(v, 1023)] for v in sin_bg["rejilla"]]
    assert on["curva"] == tono_post.emula(img, 0, tabla=np.array(T), bd5=1, be1=8).tolist()
    sin_t = bytearray(blob)
    sin_t[9] = 0
    assert FP.emula_tono(parcheado, look, bytes(sin_t)) == fab                              # look sin curva: tono de fábrica
    assert FP.emula_tono(parcheado, look + 1, blob) == fab                               # blob de otro look: fábrica


def test_avcam_lut_reintenta_si_el_blob_llega_tarde(parcheado):
    """G98: si el ACK llega antes que el blob, la máquina sigue forzando la recarga (cada 32 pasadas) hasta aplicar el look; luego se queda quieta."""
    import film_patch as FP
    b7, b0 = FU.blob_esperado(7, NPZ), FU.blob_esperado(0, NPZ)
    pasos = [(0, b0)] * 3 + [(7, b0)] * 40 + [(7, b7)] * 45 + [(0, b0)] * 3
    forzadas = [i for i, f in enumerate(FP.emula_maquina(parcheado, pasos)) if f]
    assert forzadas[0] == 3 and any(43 <= i < 43 + 32 for i in forzadas)
    llegada = next(i for i in forzadas if i >= 43)
    assert [i for i in forzadas if llegada < i < 88] == [] and forzadas[-1] == 88


def test_userland_no_da_el_ack_hasta_que_el_blob_esta_escrito(compilado):
    bk = FU.Backup(pierde=2)
    bk.ids[FU.BK_ID] = FU.blob_esperado(0, NPZ)
    _fila(bk, 0, 4)                                                 # Kodak → Kodachrome (look 4)
    vistos = []
    bk = FU.emula(bk, compilado, [lambda b: vistos.append(b.lee(FU.ACK_ID)[0])] * 4)
    assert vistos[0] == 0 and vistos[-1] == 4                      # primer sondeo: blob perdido → sin ACK; después se reintenta
    assert bk.lee(FU.BK_ID) == FU.blob_esperado(4, NPZ)


def test_avcam_solo_ganchos_y_zona_g18(parcheado):
    """G108: `ZONA_A` es la tabla T1 que el núcleo lee al arrancar (con el código de Film dentro, av-cam se atasca en el arnés): todo va al hueco G18."""
    import avcam_dinamico as D
    import film_patch as FP
    img = C.BIN.read_bytes()
    dif = [i + FP.BASE for i, (a, b) in enumerate(zip(img, parcheado)) if a != b]
    ganchos = [h[0] for h in FP.L.HOOKS] + [FP.L.HOOK_MAQ[0], *FP.SITIOS_T]
    assert all(D.ZONA_G18[0] <= a < D.ZONA_G18[1] or any(g <= a < g + 4 for g in ganchos) for a in dif)


def test_recetas_nativas_cubren_los_38_y_van_en_los_parametros_de_la_gui():
    """G110/G119: la receta va en los parámetros de los setters de vu2 (modo WB 1 = AWB / 0xc = K, K, A-B, G-M, estilo, con, sat, nitidez, DRO); sin EV.
    G119: color y tono neutros (AWB 5500, A-B = G-M = 0, Estándar, con/sat 0, DRO Off) — la premisa sobre la que se ajustaron la LUT y la curva —; la
    nitidez sí es la de RecipeLab."""
    assert set(FU.orden()) - set(FU.RECETA_DE) == {"bn_trix400", "bn_hp5", "bn_acros"}   # FILM-5: los B/N no llevan receta
    assert set(FU.RECETA_DE) <= set(FU.orden()) and set(FU.RECETA_DE.values()) <= set(FU.RECIPELAB)
    r = {n: FU.receta_gui(n) for n in FU.RECIPELAB}
    assert all(v[:7] == [1, 5500, 0, 0, FU.ESTANDAR, 0, 0] and v[8] == 0 for v in r.values())
    assert [v[7] for n, v in r.items()] == [FU.RECIPELAB[n][3] for n in FU.RECIPELAB]       # nitidez conservada
    assert r["Kodak Ektar 100"] == [1, 5500, 0, 0, 1, 0, 0, 1, 0]                          # nitidez +1 de RecipeLab
    assert r["Kodak Vision3 500T (daylight)"] == [1, 5500, 0, 0, 1, 0, 0, 0, 0]             # sin 3200 K ni DRO Lv3


def test_userland_no_escribe_la_receta_y_conserva_la_copia_del_usuario(compilado):
    """G110: el hilo ya no toca ajustes nativos (eso lo hace la GUI); al reescribir el blob conserva la copia que dejó la GUI en OFF_REC."""
    bk = FU.Backup()
    copia = bytes(range(1, FU.COPIA_TAM + 1))
    bk.ids[FU.BK_ID] = FU.blob_esperado(0, NPZ, copia)
    bk = FU.emula(bk, compilado, [lambda b: _fila(b, 0, 6), None, lambda b: _fila(b, 0, 0), None, None])
    assert set(bk.escrituras) <= {FU.BK_ID, FU.ACK_ID, *(a.backup for a in (*FU.ajustes(), FU.ajuste_todas()))}
    assert bk.lee(FU.BK_ID) == FU.blob_esperado(0, NPZ, copia) and bk.escrituras.count(FU.BK_ID) == 2


@pytest.mark.skipif(not (ROOT / "luts/vlog-alchemy/Fujifilm/FLog2C_to_ACROS_VLog.cube").exists(), reason="falta la referencia Acros de V-Log Alchemy (licencia: no versionada)")
def test_film5_los_tres_bn_son_curva_1d_a_ceros_y_entregan_su_objetivo():
    """FILM-5: cada B/N va en el npz con la LUT a ceros (identidad), curva `T_grises` monótona igual a la calculada, y el ΔE de la curva
    entregada frente a su objetivo es de cuantización (≤0,05). La receta no fija estilo, así que el B/N nativo del usuario se conserva."""
    import bn
    z = np.load(NPZ)
    ids, q, T, cur = [str(i) for i in z["ids"]], z["q"], z["T"], [str(c) for c in z["curva"]]
    assert len(set(ids)) == len(ids) and len(ids) == 41                      # sin duplicados: `amplia` es idempotente
    for lid in ("bn_trix400", "bn_hp5", "bn_acros"):
        i = ids.index(lid)
        assert cur[i] == "T_grises" and not q[i].any()                    # LUT identidad: el look es solo tono
        assert T[i].dtype == np.uint16 and np.all(np.diff(T[i].astype(int)) >= 0) and T[i].max() > 0.8 * 1023
        assert np.array_equal(T[i], bn.curva(lid))                        # la tabla es exactamente la del objetivo
        assert bn.mide([lid])[lid]["dE_medio"] <= 0.05
    assert FU.receta_gui("bn_acros")[:5] == [FU.WB_AWB, FU.K_AWB, 0, 0, 0]  # estilo 0 = no se toca el nativo


def test_fila_todas_tiene_off_y_los_38_en_orden_y_un_id_propio():
    t = FU.ajuste_todas()
    assert [x for x, _ in t.opciones] == ["Off"] + [n for _, looks in FU.FILAS for _, n in looks]
    assert t.backup not in {a.backup for a in FU.ajustes()} | {FU.ACK_ID} and t.pid not in {a.pid for a in FU.ajustes()}


def test_userland_lista_unica_y_filas_sincronizadas(compilado):
    bk = FU.Backup()
    bk.ids[FU.BK_ID] = FU.blob_esperado(0, NPZ)
    look = FU.bases()[2] + 2                                        # Classic Chrome, elegido desde la lista única (Fn)
    vistos = []
    pasos = [lambda b: _todas(b, look), lambda b: vistos.append(_filas(b)), lambda b: _fila(b, 0, 14), lambda b: vistos.append(_filas(b)),
             lambda b: _todas(b, 0), lambda b: vistos.append(_filas(b))]
    bk = FU.emula(bk, compilado, pasos)
    filas = [0] * len(FU.ajustes())                                  # 4 marcas + la fila de grano, que el hilo no toca
    filas[2] = 2
    assert vistos[0] == filas + [look]                              # la fila de su marca lo muestra; las demás en Off
    v5 = FU.bases()[0] + 14                                         # Vision3 500T
    filas = [0] * len(FU.ajustes())
    filas[0] = 14
    assert vistos[1] == filas + [v5]                                # elegido por categoría: la lista única lo sigue
    assert vistos[2] == [0] * (len(FU.ajustes()) + 1) and bk.lee(FU.ACK_ID)[0] == 0


def test_userland_arranque_ignora_restos_en_la_lista_unica(compilado):
    bk = FU.Backup()
    bk.ids[FU.BK_ID] = FU.blob_esperado(4, NPZ)
    bk.ids[FU.ACK_ID] = bytes([4]) + bytes(7)
    _fila(bk, 0, 4)
    _todas(bk, 24)                                                  # valor de otro CFW (Color Chrome) en el mismo id
    bk = FU.emula(bk, compilado, [None, None])
    assert bk.lee(FU.ACK_ID)[0] == 4 and _filas(bk)[-1] == 4



def test_cfw_film_390_lleva_film_con_los_42_en_el_menu_fn_y_las_12_ranuras():
    """Ficheros del 3.90 construido: ranura Fn → valor 0x26 → hijo 39 → nodo «Film» con pid/Backup de la lista única y Off + los 41 en orden."""
    import add_menu_entry as A
    import build_pp_gamma_menu as G
    import fn_lut_menu as F
    import test_g86_fn_lut as T
    import test_g87_fn_asignacion as T87
    import uxc_strings
    d = ROOT / "build/cfw_film390/files"
    if not (d / "lib/viewUnified4.so").is_file():
        pytest.skip("CFW 3.90 sin construir (build_cfw_film.py build/cfw_film390 --version 3.90)")
    cau_b, vu4, vu2 = ((d / f"lib/{n}.so").read_bytes() for n in ("CautionConfig", "viewUnified4", "viewUnified2"))
    en = uxc_strings.parse((d / "share/app/string_english.uxc").read_bytes())[2]
    segs = A._segments(cau_b)
    _, dyn = A._dynamic(cau_b, segs)
    ref = G.sym(cau_b, segs, dyn, "cmnViewSettingNodeRootMemoryRecallFn")[2][0]
    lit = ((F.LIT_LDR + 4) & ~3) + 0xBC
    arr = (struct.unpack_from("<I", vu4, lit)[0] + F.LIT_ADD + 4) & 0xFFFFFFFF
    nodo = ref + struct.unpack_from("<i", vu4, A._off(A._segments(vu4), arr + 4 * 41))[0]
    rd = lambda va, n: struct.unpack_from(f"<{n}I", cau_b, A._off(segs, va))
    _, kids, n, props = rd(nodo, 4)
    tri = [rd(rd(props, 2)[0] + 12 * i, 3) for i in range(rd(props, 2)[1])]
    t = FU.ajuste_todas()
    assert n == 42 and (0xE, 1, 0xF1) in tri and en[tri[0][2] & 0xFFFF] == "Film"   # 3.90: pid 0xF1 (8 filas por categoría + la lista única) y carpeta «Film»
    ops = []
    for k in rd(kids, n):
        lst, nt = rd(rd(k, 4)[3], 2)
        m = {a: v for a, _, v in (rd(lst + 12 * i, 3) for i in range(nt))}
        ops.append((en[m[0] & 0xFFFF], m[0xF]))
    assert ops == [(x, i) for i, (x, _) in enumerate(t.opciones)]
    cau = T87.Lib(cau_b)
    pat = lambda tab: b"".join(struct.pack("<I", x) for x in tab)
    t1 = struct.unpack_from("<37I", vu2, vu2.index(pat([*T87.TABLA_1[:-1], F.VALOR_LUT])))
    tn = struct.unpack_from("<37I", vu2, vu2.index(pat([F.VALOR_LUT, *T87.TABLA_N[1:]])))
    orig = T87.Lib((T.LIB / "CautionConfig.so").read_bytes())
    for r in range(1, 13):
        i = orig.sym[f"cmnViewSettingNodesCustomFunction{r}Type08"][0]
        got = next(o for o, inf in orig.rel.items() if inf >> 8 == i and inf & 0xFF == 21)   # misma palabra del GOT, ahora RELATIVE a la matriz nueva
        assert cau.rel[got] == 23
        fila = cau.u(cau.u(got)[0], 27)[25]
        m = {a: v for a, _, v in (cau.u(cau.u(cau.u(fila + 12)[0])[0] + 12 * j, 3) for j in range(6))}
        assert en[m[0] & 0xFFFF] == "Film" and (t1 if r == 1 else tn)[m[0xF]] == F.VALOR_LUT
    assert T._srnum(vu4, F.VALOR_LUT) == F.SRNUM_LUT

def test_g123_grano_en_fichero_para_lutjpg(compilado):
    """G123: la fila «Grano» no es un look; el hilo deja su intensidad en /tmp/film_grano (texto) para `lutjpg -t` y no toca la película activa."""
    bk = FU.emula(FU.Backup(), compilado, [None, lambda b: _fila(b, 4, 1), None, lambda b: _fila(b, 4, 3), None])
    assert bk.fich.get("/tmp/film_grano", b"").strip() == b"100"                # Fuerte = 100 (F3: 0…100, tres dígitos)
    assert [bk.lee(a.backup)[0] for a in FU.ajustes()[:4]] == [0, 0, 0, 0]      # el grano no cambia la película
    assert FU.ajustes()[4].backup == FU.ID_GRANO and bk.lee(FU.ID_GRANO)[0] == 3


def test_g124_video_igual_que_foto_y_off_sin_tocar_bd6(parcheado):
    """G124: con look activo, en vídeo (`bd6 = 1`) la cadena da EXACTAMENTE lo mismo que en foto (rejilla de 96 nodos y curva de 512 puntos) porque el
    gancho pasa la cadena a la gamma de foto; con Off el tono es el de fábrica, sin tocar `bd6`."""
    import film_patch as FP
    img = C.BIN.read_bytes()
    z = np.load(NPZ)
    look = next(n for n, i in enumerate(FU.orden(), 1) if str(z["curva"][[str(x) for x in z["ids"]].index(i)]) != "sin_T")
    blob = FU.blob_esperado(look, NPZ)
    fab_video = FP.emula_tono(img, 0, None, entrada=None, foto=1)
    on_foto, on_video = FP.emula_tono(parcheado, look, blob), FP.emula_tono(parcheado, look, blob, foto=1)
    assert on_video["ok"] and (on_video["rejilla"], on_video["curva"]) == (on_foto["rejilla"], on_foto["curva"])
    assert max(abs(a - b) for a, b in zip(fab_video["curva"], on_video["curva"])) > 100     # de fábrica la diferencia es grande: no es un no-op
    assert FP.emula_tono(parcheado, 0, None, foto=1) == fab_video                           # Off: fábrica


def test_contador_de_reintentos_no_pisa_el_bd6_guardado(parcheado):
    """La máquina cuenta reintentos en CELDA+0xb; CELDA+0xa es el bd6 de fábrica que Off devuelve al vídeo."""
    import film_patch as FP
    b0 = FU.blob_esperado(0, NPZ)
    celda = bytearray()
    FP.emula_maquina(parcheado, [(0, b0)] * 3 + [(7, b0)] * 10, celda)
    assert celda[0xa] == 0 and celda[0xb] == 9
