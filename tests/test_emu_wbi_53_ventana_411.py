"""EMU-WBI-100 tema 53 — ¿la captura de la 4.11 terminó antes de la fase LC?

Acompaña a `reports/emu-wbi-100/tema-53-ventana-411.md`. Todo se mide sobre volcados ya en disco
(`analysis/camera-dumps/`), leyendo el anillo `0x834C0000` como lo que es —registros de
`{u64 t, char txt[0x40]}`— y no como el `.txt` de `strings`, que pierde la marca:

1. **La ventana real de la 4.11** llega a **19 263,993 ms** (último registro del anillo), no a los
   15 827 ms del último `EV OFF`: `bt-0..bt-5.bin` son el mismo volcado (6 lecturas seguidas) y
   después del `0x7` de la palanca el anillo sigue recibiendo **225** registros.
2. **Dónde entra la fase LC en la 4.19/4.20** (4 ciclos que fallan): `LC start.` va **+1 473,962 …
   +1 676,562 ms** después de `ACT_ALL`, **39-41 ms antes** de `APP_ON` y al **97,3-97,8 %** de la fase.
3. **Predicción** con esos tres anclajes: 7 101-7 304 ms, 15 003-15 005 ms y 14 789-14 831 ms; y con
   el desfase nativo de la propia cámara (`Kernel Jump` + 126,7…127,7 ms, medido en los anillos de la
   4.11): **2 768,0 ms**. Las cuatro caen **dentro** de la captura, la más tardía con **4 258,8 ms** de
   margen ⇒ la ausencia de `LC start.` **no** se explica por el final del volcado.
4. **La captura citada como 4.11 no es de la 4.11**: es la reanudación de las 09:38 del paquete 4.09 (la
   4.10 se instala a las 10:34 y la 4.11 a las 19:02, con su WBI volcada a las 19:41). Los anillos de la
   4.11 de verdad (`20261128-411-bis`) y los de la 4.12 **sí** traen `LC start.`, 58,8-127,7 ms después
   de `Kernel Jump` y **antes** de `ACT_ALL`, y ningún `0x13`.
"""
from __future__ import annotations

import importlib.util
import itertools
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[1]
D411 = RAIZ / "analysis/camera-dumps/20261128-reanudacion-normal"
D419 = RAIZ / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730"
D420 = RAIZ / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628"
EXTRAE = RAIZ / "analysis/emu-wbi-100/tema-53/extrae_hitos.py"

TOL = 0.002            # ms; las marcas son enteras en ns


def _carga(nombre: str, ruta: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo          # las dataclasses buscan el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def eh() -> ModuleType:
    """Extractor del tema (una sola implementación: la de la evidencia)."""
    return _carga("extrae_hitos", EXTRAE)


@pytest.fixture(scope="module")
def db() -> ModuleType:
    """`scripts/wbi/diff_boottime.py`, para comprobar que su vista de cadenas coincide con el `.txt`."""
    return _carga("diff_boottime", RAIZ / "scripts/wbi/diff_boottime.py")


def _ciclo(eh: ModuleType, ruta: Path, n: int = 1) -> list[tuple[int, str]]:
    _hdr, regs = eh.registros(ruta)
    return eh.ciclos(regs)[n - 1]


# --- 1. la ventana de la 4.11 -------------------------------------------------

def test_cabecera_411_sin_vuelta(eh: ModuleType) -> None:
    """El anillo de la 4.11 no ha dado la vuelta: `wpos` (0xC618) < `fin` (0x1FFF8)."""
    hdr, regs = eh.registros(D411 / "bt-0.bin")
    assert hdr == {"ini": 0x18, "wpos": 0xC618, "fin": 0x1FFF8, "texto": 0x40, "cuenta": 0x2BF}
    assert len(regs) == 704                       # 0xC618-0x18 = 704 × 0x48 exactos
    assert regs[0][1].startswith("L: BOOT")      # el registro más antiguo es el del cargador


def test_ventana_411_llega_a_19_264_ms(eh: ModuleType) -> None:
    """La captura cubre 366,644 → 19 263,993 ms en un solo ciclo (el reset del SoC)."""
    ciclo = _ciclo(eh, D411 / "bt-0.bin")
    assert (eh.ms(ciclo[0][0]), eh.ms(ciclo[-1][0])) == pytest.approx((366.644, 19263.993), abs=TOL)
    assert all(b[0] >= a[0] for a, b in itertools.pairwise(ciclo))   # un solo ciclo, monótono
    assert ciclo[-1][1].strip() == "0:   87 E  Os 014_ObjMedia"


def test_el_anillo_sigue_escribiendo_tras_el_factor_0x7(eh: ModuleType) -> None:
    """Tras el `0x7` de la palanca (15 827,437 ms) hay **226** registros y ninguno es de la fase LC."""
    ciclo = _ciclo(eh, D411 / "bt-0.bin")
    cola = [(t, txt) for t, txt in ciclo if t > 15_827_437_000]
    assert len(cola) == 226
    assert cola[-1][0] == 19_263_992_500
    assert not [txt for _t, txt in cola if "LC start" in txt]
    # el último `EV OFF` del volcado no es el `0x7` sino la inactivación, 121,2 ms después
    assert [eh.ms(t) for t, x in ciclo if "EV OFF" in x][-1] == pytest.approx(15948.626, abs=TOL)


def test_las_seis_lecturas_son_el_mismo_volcado() -> None:
    """`bt-0.bin` … `bt-5.bin` son idénticas: la captura no se cortó a mitad, se repitió 6 veces."""
    datos = {p.read_bytes() for p in sorted(D411.glob("bt-?.bin"))}
    assert len(datos) == 1


def test_el_txt_pierde_la_marca_y_por_eso_la_premisa_falla(db: ModuleType) -> None:
    """El `.txt` es `strings` del anillo: sin `t`, y su último `EV OFF` está 3,4 s antes del final."""
    lineas = (D411 / "boottime.txt").read_text(encoding="latin1").splitlines()
    assert db.cadenas((D411 / "bt-0.bin").read_bytes()) == lineas       # misma vista, sin marcas
    assert len(lineas) == 707
    assert not any(re.match(r"^\d{6,}$", x) for x in lineas)            # ningún `t` en claro
    ev = [i for i, x in enumerate(lineas) if "EV OFF" in x]
    assert ev == [114, 116, 216, 228, 229, 230, 231, 232, 480, 481, 482, 651]
    assert "I_INV_CMP go inact_app2" in lineas[ev[-1]]                 # 15 948,626 ms, no el `0x7`
    assert "add_off_factor: 0x7" in lineas[480]                        # 15 827,437 ms: donde para la premisa
    assert "by off: 0x7" in lineas[482]
    assert len(lineas) - 1 - 482 == 224                                # 224 líneas mudas detrás del `0x7`


# --- 2. dónde entra la fase LC en las capturas que fallan ---------------------

@pytest.mark.parametrize("nombre,ruta,n,act,lc,app", [
    ("4.19 c1", D419, 2, 3451.573, 4933.488, 4974.667),
    ("4.19 c2", D419, 3, 3334.254, 5009.047, 5047.858),
    ("4.20 c1", D420, 2, 3452.633, 4926.595, 4966.185),
    ("4.20 c2", D420, 3, 3335.151, 5011.714, 5050.400),
])
def test_lc_start_en_las_que_fallan(eh: ModuleType, nombre: str, ruta: Path, n: int,
                                    act: float, lc: float, app: float) -> None:
    """Un `LC start.` por ciclo, y en las tres posiciones medidas (absoluta, respecto a APP_ON, fracción)."""
    hs = eh.hitos(_ciclo(eh, ruta / "bt.bin", n))
    assert [eh.ms(t) for t, _x in hs["LC start"]] == pytest.approx([lc], abs=TOL), nombre
    assert eh.ms(hs["ACT_ALL"][0][0]) == pytest.approx(act, abs=TOL), nombre
    assert eh.ms(hs["APP_ON"][0][0]) == pytest.approx(app, abs=TOL), nombre
    assert lc - act == pytest.approx({"4.19 c1": 1481.915, "4.19 c2": 1674.793,
                                      "4.20 c1": 1473.962, "4.20 c2": 1676.562}[nombre], abs=0.01)
    assert app - lc == pytest.approx({"4.19 c1": 41.179, "4.19 c2": 38.811,
                                      "4.20 c1": 39.591, "4.20 c2": 38.686}[nombre], abs=0.01)


def test_rango_del_desfase(eh: ModuleType) -> None:
    """Los cuatro ciclos acotan el desfase: +1 473,96…+1 676,56 ms tras ACT_ALL y 97,30-97,75 % de la fase."""
    act, app, lc = [], [], []
    for _nombre, ciclo in eh.fallos():
        hs = eh.hitos(ciclo)
        act.append(eh.ms(hs["ACT_ALL"][0][0]))
        app.append(eh.ms(hs["APP_ON"][0][0]))
        lc.append(eh.ms(hs["LC start"][0][0]))
    desde_act = [b - a for a, b in zip(act, lc)]
    desde_app = [b - a for a, b in zip(app, lc)]
    frac = [d / (c - a) for d, a, c in zip(desde_act, act, app)]
    assert min(desde_act) == pytest.approx(1473.962, abs=0.01) and max(desde_act) == pytest.approx(1676.562, abs=0.01)
    assert min(desde_app) == pytest.approx(-41.179, abs=0.01) and max(desde_app) == pytest.approx(-38.686, abs=0.01)
    assert min(frac) == pytest.approx(0.97296, abs=1e-5) and max(frac) == pytest.approx(0.97745, abs=1e-5)


# --- 3. la 4.11 no la tiene, y la ventana no lo explica ----------------------

def test_411_sin_fase_lc_ni_cadena_termica(eh: ModuleType) -> None:
    """0 `LC start.`, 0 `0x13`, 0 `by check`, 0 `SUS_ERROR`; sólo el `0x7` de la palanca."""
    hs = eh.hitos(_ciclo(eh, D411 / "bt-0.bin"))
    for clave in ("LC start", "by check", "SUS_ERROR"):
        assert hs[clave] == [], clave
    assert [x.strip() for _t, x in hs["add_off_factor"]] == ["0:   92 M  EV OFF add_off_factor: 0x7"]
    assert eh.ms(hs["ACT_ALL"][0][0]) == pytest.approx(5627.214, abs=TOL)
    assert eh.ms(hs["APP_ON"][0][0]) == pytest.approx(15043.849, abs=TOL)
    assert eh.ms(hs["add_off_factor"][0][0]) == pytest.approx(15827.437, abs=TOL)


def test_prediccion_dentro_de_la_ventana(eh: ModuleType) -> None:
    """Las tres predicciones caen dentro de la captura; la más tardía deja 4 258,8 ms de margen."""
    fin = eh.ms(_ciclo(eh, D411 / "bt-0.bin")[-1][0])
    ini = eh.ms(_ciclo(eh, D411 / "bt-0.bin")[0][0])
    previsto = {nombre: (lo, hi) for nombre, lo, hi in eh.modelos()}
    assert previsto["desfase desde ACT_ALL"] == pytest.approx((7101.176, 7303.776), abs=0.01)
    assert previsto["desfase desde APP_ON"] == pytest.approx((15002.669, 15005.162), abs=0.01)
    assert previsto["fracción de la fase"] == pytest.approx((14789.256, 14831.461), abs=0.01)
    tardio = max(hi for _lo, hi in previsto.values())
    assert ini < tardio < fin
    assert fin - tardio == pytest.approx(4258.831, abs=0.01)          # margen hasta el último registro
    for lo, hi in previsto.values():                                  # y el `0x13` que la sigue (+36 ms)
        assert lo + 36.0 < fin and hi + 36.0 < fin


def test_el_final_de_la_captura_lo_confirma_el_klog(eh: ModuleType) -> None:
    """Dos sumideros independientes: el anillo acaba en 19 263,993 ms y el `klog` en 19 249,873 ms."""
    marcas = [float(m.group(1)) for m in
              (re.match(r"^\[\s*(\d+\.\d+)\]", ln) for ln in
               (D411 / "klog.txt").read_text(encoding="latin1").splitlines()) if m]
    assert len(marcas) == 126
    assert marcas[0] == pytest.approx(2.641378, abs=1e-6)             # WARMBOOT: mismo reloj monótono
    assert marcas[-1] == pytest.approx(19.249873, abs=1e-6)
    fin_klog = marcas[-1] * 1000.0
    fin_anillo = eh.ms(_ciclo(eh, D411 / "bt-0.bin")[-1][0])
    assert 0 < fin_anillo - fin_klog < 20.0


def test_el_klog_no_es_testigo_de_lc_start(eh: ModuleType) -> None:
    """`LC start.` sólo va al anillo: el `klog` de la 4.19 que sí la tiene no la trae (límite del método)."""
    kl = (D419 / "kl.txt").read_text(encoding="latin1")
    assert "LC start" not in kl
    assert "LC start." in (D419 / "bt.txt").read_text(encoding="latin1")


# --- 4. la evidencia se regenera con una orden -------------------------------

def test_la_evidencia_se_regenera() -> None:
    """El extractor de la evidencia imprime las tres predicciones y las da por dentro."""
    import subprocess

    salida = subprocess.run([sys.executable, str(EXTRAE), "--modelos"], cwd=RAIZ,
                            capture_output=True, text=True, check=True).stdout
    filas = [ln for ln in salida.splitlines() if ln.startswith("| ") and "sí" in ln]
    assert len(filas) == 4
    assert "7101.176 … 7303.776" in salida and "15002.669 … 15005.162" in salida
    assert "14789.256 … 14831.461" in salida


# --- 5. la propia cámara sí entra en la fase LC, y antes de ACT_ALL ----------

PROPIAS = [
    # nombre, ruta, ciclo, Kernel Jump, LC start, ACT_ALL
    ("4.11 bis frío 1", RAIZ / "analysis/camera-dumps/20261128-411-bis/bt-encendio.bin", 1, 2927.067, 3053.755, 3979.902),
    ("4.11 bis frío 2", RAIZ / "analysis/camera-dumps/20261128-411-bis/bt-bateria.bin", 1, 2872.613, 3000.302, 3920.529),
    ("4.11 bis caliente 1", RAIZ / "analysis/camera-dumps/20261128-411-bis/bt-caliente1.bin", 2, 40.565, 99.329, 233.144),
    ("4.11 bis caliente 2", RAIZ / "analysis/camera-dumps/20261128-411-bis/bt-video.bin", 2, 40.536, 99.632, 235.571),
    ("4.12 frío", RAIZ / "analysis/camera-dumps/20261128-412-lista/bt-enc1.bin", 1, 2878.742, 2984.030, 4040.935),
]


@pytest.mark.parametrize("nombre,ruta,n,kj,lc,act", PROPIAS)
def test_la_camara_entra_en_la_fase_lc_antes_de_act_all(eh: ModuleType, nombre: str, ruta: Path,
                                                        n: int, kj: float, lc: float, act: float) -> None:
    """En los anillos de la propia cámara `LC start.` va 58,8-127,7 ms tras `Kernel Jump` y **antes** de `ACT_ALL`."""
    hs = eh.hitos(_ciclo(eh, ruta, n))
    assert eh.ms(hs["Kernel Jump"][0][0]) == pytest.approx(kj, abs=TOL), nombre
    assert eh.ms(hs["LC start"][0][0]) == pytest.approx(lc, abs=TOL), nombre
    assert eh.ms(hs["ACT_ALL"][0][0]) == pytest.approx(act, abs=TOL), nombre
    assert 58.0 < lc - kj < 128.0 and lc < act, nombre
    assert not [x for _t, x in hs["add_off_factor"] if "0x13" in x or "0x1d" in x], nombre


def test_modelo_nativo_dentro_de_la_ventana(eh: ModuleType) -> None:
    """Con el desfase de la propia 4.11 (MODE#11) la LC caería en 2 768,0 ms: **16 495,0 ms** de margen."""
    nat = eh.modelo_nativo()
    assert nat == pytest.approx((2767.956, 2768.957), abs=0.01)
    fin = eh.ventana_411()[1]
    assert fin - nat[1] == pytest.approx(16495.035, abs=0.02)


def test_el_anillo_loguea_justo_donde_caeria_la_lc(eh: ModuleType) -> None:
    """Entre 2 600 y 3 000 ms hay 113 registros; a 2 768,097 ms —dentro de la predicción— ya hay uno de `liro`."""
    ciclo = _ciclo(eh, D411 / "bt-0.bin")
    seg = [(eh.ms(t), x) for t, x in ciclo if 2600_000_000 <= t <= 3000_000_000]
    assert len(seg) == 113
    hueco = [(eh.ms(t), x) for t, x in ciclo if 2767 <= eh.ms(t) <= 2785]
    assert hueco[0][0] == pytest.approx(2768.097, abs=TOL) and "liro thread_resume end" in hueco[0][1]
    despues = [(eh.ms(t), x) for t, x in ciclo if eh.ms(t) > 2768.957]
    assert despues[0][0] == pytest.approx(2772.258, abs=TOL)      # 1,3 ms después del tope previsto


# --- 6. la captura que se cita como 4.11 no es de la 4.11 -------------------

def test_la_captura_no_puede_ser_de_la_4_11() -> None:
    """La 4.11 se instala a las 19:02 y su WBI se vuelca a las 19:41; la captura es la reanudación de las 09:38."""
    cuatro_diez = (RAIZ / "analysis/gui/install-r48-410-20261128.log").read_text(encoding="latin1")
    cuatro_once = (RAIZ / "analysis/camera-dumps/20261128-411-bis/install.log").read_text(encoding="latin1")
    wbi = (RAIZ / "analysis/camera-dumps/20261128-411-wbi1/pull.log").read_text(encoding="latin1")
    traspaso = (RAIZ / "reports/film-pb-1-traspaso-escalera-camara-20261128.md").read_text(encoding="utf-8")
    assert cuatro_diez.splitlines()[0].startswith("10:34:18 DAT") and "3d5d6976" in cuatro_diez
    assert cuatro_once.splitlines()[0].startswith("19:02:09 DAT") and "e71115c5" in cuatro_once
    assert wbi.splitlines()[0].startswith("19:41:28")
    assert "Resultado final (09:38, reanudación normal)" in traspaso and "4.09 instalado" in traspaso
