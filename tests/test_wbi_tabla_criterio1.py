"""EMU-WBI-100 tema 64 — el runner de la tabla del criterio 1 y su veredicto, sin QEMU.

Acompaña a `reports/emu-wbi-100/tema-64-tabla-criterio1.md` y a `scripts/wbi/tabla_criterio1.py`. Se
comprueba, sobre ficheros versionados del repo:

1. el registro de corridas cubre las cinco filas del criterio (4.20/4.19/4.11 de la cámara y 4.20/4.11
   del arnés) con la expectativa declarada de cada una;
2. cada lector saca los números que ya estaban medidos: `hitos.csv` y `propias.md` del tema 53 (los
   anillos de la cámara **no** están en este repo) y la tabla §4 del informe 55 (los del arnés tampoco);
3. las dos fuentes de la cámara **coinciden** en `ACT_ALL` y `LC` — cruce independiente, a 0,1 ms;
4. un `no` sólo es MEDIDA si la ventana del volcado pasa del ancla + 500 ms (si no, PENDIENTE): es lo
   que separa «no aparece» de «no llegamos a mirar», y se prueba con un anillo sintético;
5. el veredicto de hoy es **NO CUMPLIDO**, y lo es con las celdas MEDIDAS (no por falta de datos).
"""
from __future__ import annotations

import importlib.util
import struct
import sys
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[1]                       # …/arnes
MODULO = RAIZ / "scripts/wbi/tabla_criterio1.py"
INFORME = RAIZ / "reports/emu-wbi-100/tema-55-despacho.md"
BT_ARNES_TXT = RAIZ / "analysis/emu-wbi-100/tema-34/bt.txt"


def _carga(nombre: str, ruta: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def tc() -> ModuleType:
    return _carga("tabla_criterio1", MODULO)


@pytest.fixture(scope="module")
def filas(tc: ModuleType) -> dict[str, ModuleType]:
    return {f.id: f for f in tc.filas()}


# --- 1. el registro -----------------------------------------------------------

def test_el_registro_cubre_las_cinco_filas_del_criterio(tc: ModuleType) -> None:
    """5 corridas del criterio, cada una con su sello, su máquina y (si la hay) su fila del informe 55."""
    vistas = {(c.sello, c.maquina) for c in tc.CORRIDAS}
    assert len(tc.CORRIDAS) == 5
    assert vistas == {("4.20", "camara"), ("4.19", "camara"), ("4.11", "camara"),
                      ("4.20", "arnes"), ("4.11", "arnes")}
    assert set(tc.ESPERADO) == vistas
    # el criterio son exactamente las dos filas del arnés
    assert set(tc.PAREJAS_CRITERIO) == {("4.20", "arnes"), ("4.11", "arnes")}
    # la NAND 4.11 del arnés es la de la cámara, y su anillo es el 411-bis (corrección C-2)
    cam411 = next(c for c in tc.CORRIDAS if c.id == "cam-411")
    assert "411-bis" in cam411.evidencias[0].fuentes[0].ruta
    assert "C-2" in cam411.nota


# --- 2. los lectores ----------------------------------------------------------

def test_hitos_csv_da_los_instantes_de_la_camara_420(filas) -> None:
    """`4.20 c1` del artefacto del tema 53: la cadena completa, con instantes, y su ventana."""
    f = filas["cam-420"]
    assert f.valor("ACT_ALL") == pytest.approx(3452.633, abs=1e-3)
    assert f.valor("LC") == pytest.approx(4926.595, abs=1e-3)
    assert f.valor("LC_MINUS_ACT") == pytest.approx(1473.962, abs=1e-3)
    assert f.valor("F13") == pytest.approx(4962.722, abs=1e-3)
    assert f.valor("F13_MINUS_LC") == pytest.approx(36.127, abs=1e-3)
    assert f.valor("BY_CHECK") is True and f.valor("F1D") is True and f.valor("SUS_ERROR") is True
    assert f.valor("CADENA") is True
    assert f.valor("CAMINO") == "app"                       # el LC entra después de ACT_ALL
    assert all(f.etiqueta(k) == "MEDIDA" for k in ("ACT_ALL", "LC", "F13", "BY_CHECK", "CADENA"))


def test_propias_md_da_la_411_de_la_camara_con_el_lc_antes_de_act_all(filas) -> None:
    """`4.11 bis, frío MODE#11`: LC 926 ms **antes** de ACT_ALL y cero factores en la ventana."""
    f = filas["cam-411"]
    assert (f.valor("LC"), f.valor("ACT_ALL")) == (pytest.approx(3053.755, abs=1e-3),
                                                   pytest.approx(3979.902, abs=1e-3))
    assert f.valor("LC_MINUS_ACT") == pytest.approx(-926.147, abs=1e-3)
    assert f.valor("CAMINO") == "PM"
    assert f.valor("F13") is False                          # MEDIDA: 0 marcas en una ventana de 13,4 s
    assert f.celdas["F13"].etiqueta == "MEDIDA" and "ventana" in f.celdas["F13"].nota
    assert f.valor("CADENA") is False
    assert f.valor("VENTANA") == (pytest.approx(371.5, abs=0.1), pytest.approx(13815.5, abs=0.1))


def test_el_informe_55_se_parsea_celda_a_celda(tc: ModuleType) -> None:
    """Tabla §4 del informe 55: los cinco sellados, su camino de despacho y los deltas del 0x13."""
    inf = tc.informe_55(INFORME)
    assert sorted(inf) == [1, 2, 3, 4, 5]
    assert [(inf[n]["sello"], inf[n]["maquina"]) for n in sorted(inf)] == [
        ("4.20", "camara"), ("4.19", "camara"), ("4.11", "camara"), ("4.20", "arnes"), ("4.11", "arnes")]
    assert inf[1]["camino"] == "app" and inf[3]["camino"] == "PM" and inf[5]["camino"] == "PM"
    assert inf[4]["lc"] == pytest.approx(3300.506, abs=1e-3)
    assert inf[4]["lc_act"] == pytest.approx(-1092.2, abs=0.1)
    assert (inf[4]["f13"], inf[4]["d13"]) == (True, pytest.approx(146.4, abs=0.1))
    assert inf[5]["d13"] == pytest.approx(182.9, abs=0.1)
    assert inf[3]["f13"] is False and inf[3]["f1d"] is False and inf[3]["sus"] is False
    # el `by check` no tiene columna: sale de la prosa «Filas 4-5 con la cadena completa»
    assert inf[4]["completa"] and inf[5]["completa"] and not inf[1]["completa"]


def test_las_dos_fuentes_de_la_camara_coinciden_en_act_all_y_lc(tc: ModuleType, filas) -> None:
    """El artefacto del tema 53 y la tabla del informe 55 son independientes: tienen que cuadrar.

    Cuadran en `LC` y en `ACT_ALL` (calculado al revés desde `LC − ACT_ALL`) a 0,1 ms. La única
    discrepancia es el `+36,0` del informe para la 4.19, que redondeó de más: el artefacto da 36,112 ms
    y el runner lo deja como aviso en vez de taparlo.
    """
    inf = tc.informe_55(INFORME)
    for corrida, n in (("cam-420", 1), ("cam-419", 2)):
        f = filas[corrida]
        assert inf[n]["lc"] == pytest.approx(f.valor("LC"), abs=tc.TOLERANCIA)
        assert inf[n]["lc"] - inf[n]["lc_act"] == pytest.approx(f.valor("ACT_ALL"), abs=2 * tc.TOLERANCIA)
        assert f.valor("F13_MINUS_LC") == pytest.approx(inf[n]["d13"], abs=0.2)
    assert not filas["cam-420"].avisos
    assert len(filas["cam-419"].avisos) == 1 and "F13_MINUS_LC" in filas["cam-419"].avisos[0]
    assert filas["cam-419"].valor("F13_MINUS_LC") == pytest.approx(36.112, abs=1e-3)


# --- 3. la regla de la ventana (núcleo metodológico) --------------------------

def _anillo(ruta: Path, registros: list[tuple[int, str]], virgen: int = 1) -> Path:
    """Anillo `WCUN` sintético: cabecera de 0x18 B y ranuras de 0x48 B (`{u64 t, char txt[0x40]}`)."""
    ini, tam = 0x18, 0x48
    slots = len(registros) + virgen
    datos = bytearray(ini + slots * tam)
    wpos = ini + len(registros) * tam
    struct.pack_into("<4s5I", datos, 0, b"WCUN", ini, wpos, wpos, 0x40, len(registros))
    for i in range(slots):
        off = ini + i * tam
        if i < len(registros):
            t, txt = registros[i]
            struct.pack_into("<Q", datos, off, t)
            datos[off + 8: off + 8 + len(txt)] = txt.encode("latin1")
        else:
            struct.pack_into("<Q", datos, off, 0xFFFFFFFFFFFFFFFF)
    ruta.write_bytes(bytes(datos))
    return ruta


def test_anillo_bin_da_marcas_y_camino_por_orden(tc: ModuleType, tmp_path: Path) -> None:
    """Un anillo con LC antes de ACT_ALL: tiempos en ms y camino de PM, medido."""
    ruta = _anillo(tmp_path / "bt.bin", [
        (366_644_000, "L: BOOT (VER 01.90)"),
        (3_053_755_000, "2:    3 B  LC start. "),
        (3_979_902_000, "0:   92 M  EV OFF IM_RES_CMP -> ACT_ALL"),
    ])
    cics = tc.ciclos_anillo(ruta)
    assert len(cics) == 1 and len(cics[0]) == 3
    celdas = tc.celdas_de_marcas([(t / 1e6, txt) for t, txt in cics[0]], "sintético",
                                 (cics[0][0][0] / 1e6, cics[0][-1][0] / 1e6))
    assert celdas["LC"].valor == pytest.approx(3053.755, abs=1e-6)
    assert celdas["LC_MINUS_ACT"].valor == pytest.approx(-926.147, abs=1e-6)
    assert celdas["CAMINO"].valor == "PM"
    # la ventana acaba en ACT_ALL y el ancla es el LC: 926 ms > 500 ⇒ la ausencia de 0x13 sí es MEDIDA
    assert celdas["F13"].valor is False and celdas["F13"].etiqueta == "MEDIDA"


def test_ventana_corta_deja_la_ausencia_en_pendiente(tc: ModuleType, tmp_path: Path) -> None:
    """Un anillo que se corta antes de ancla+500 ms **no** puede afirmar que el 0x13 no llegó."""
    ruta = _anillo(tmp_path / "bt.bin", [
        (3_053_755_000, "2:    3 B  LC start. "),
        (3_100_000_000, "0:  100 M  otro evento"),
    ])
    cics = tc.ciclos_anillo(ruta)
    celdas = tc.celdas_de_marcas([(t / 1e6, txt) for t, txt in cics[0]], "sintético",
                                 (cics[0][0][0] / 1e6, cics[0][-1][0] / 1e6))
    assert celdas["F13"].etiqueta == "PENDIENTE" and celdas["F13"].valor is None
    assert "no se puede afirmar la ausencia" in celdas["F13"].nota


def test_anillo_en_texto_da_orden_pero_no_instantes(tc: ModuleType, filas) -> None:
    """`tema-34/bt.txt` (strings del anillo, sin marcas) sólo deja el orden: camino PM, tiempos PENDIENTE."""
    control = {f.id: f for f in tc.filas(tc.CONTROLES)}
    f = control["emu-419a"]
    assert f.valor("CAMINO") == "PM"                     # `LC start.` va antes de `ACT_ALL` en el volcado
    assert f.etiqueta("LC") == "PENDIENTE" and f.etiqueta("ACT_ALL") == "PENDIENTE"
    assert f.etiqueta("F13") == "PENDIENTE"              # sin ventana no se firma ninguna ausencia
    assert any(BT_ARNES_TXT.name in x for x in f.fuentes())


# --- 4. el veredicto ----------------------------------------------------------

def test_el_criterio_1_hoy_no_se_cumple_y_es_por_medida(tc: ModuleType, filas) -> None:
    """Veredicto 1 = no cumplido, con la fila que falla MEDIDA (no PENDIENTE): no es falta de datos."""
    codigo, lineas = tc.verifica(tc.filas())
    assert codigo == 1
    assert "NO CUMPLIDO" in lineas[0]
    fallas = [ln for ln in lineas if ln.strip().startswith("FALLA")]
    assert len(fallas) == 1 and "4.11 en arnes" in fallas[0]
    f = filas["emu-411"]
    assert f.valor("CADENA") is True and f.celdas["CADENA"].etiqueta == "MEDIDA"
    assert f.valor("F13_MINUS_LC") == pytest.approx(182.9, abs=0.1)


def test_la_fase_del_lc_es_la_que_cambia_entre_camara_y_arnes(tc: ModuleType, filas) -> None:
    """4.20: +1 474 ms (app) en la cámara frente a −1 092 ms (PM) en el arnés; 4.11: PM en las dos."""
    cam, emu = filas["cam-420"], filas["emu-420"]
    assert cam.valor("CAMINO") == "app" and emu.valor("CAMINO") == "PM"
    assert cam.valor("LC_MINUS_ACT") > 0 > emu.valor("LC_MINUS_ACT")
    assert filas["cam-411"].valor("CAMINO") == "PM"
    # la ventana del 0x13 sobre el LC es 4-5 veces mayor en el arnés que en la cámara
    assert emu.valor("F13_MINUS_LC") / cam.valor("F13_MINUS_LC") > 4


def test_la_reanudacion_del_arnes_se_mide_en_las_klogs_del_repo(tc: ModuleType) -> None:
    """`entry_resume` → `liro resume complete` en las tres klogs que sobreviven: 87-266 ms."""
    rean = {nombre: b - a for nombre, _s, a, b, _r in tc.reanudaciones()}
    assert set(rean) == {"tema 21", "tema 31", "tema 34"}
    assert rean["tema 31"] == pytest.approx(87.3, abs=0.1)
    assert rean["tema 21"] == pytest.approx(159.7, abs=0.1)
    assert rean["tema 34"] == pytest.approx(266.2, abs=0.1)
    assert min(rean.values()) > 6 * 13.2                 # la cámara hace 13,0-13,2 ms


def _tabla(texto: str, inicio: str) -> list[list[str]]:
    """Filas de datos (sin cabecera ni separador) de la primera tabla tras `inicio`."""
    filas: list[list[str]] = []
    for ln in texto.split(inicio, 1)[1].splitlines():
        if ln.startswith("|"):
            filas.append([c.strip() for c in ln.strip().strip("|").split("|")])
        elif filas:
            break
    return filas[2:]


def test_cada_celda_de_la_tabla_lleva_medida_o_pendiente(tc: ModuleType) -> None:
    """La tabla publicada marca cada casilla como MEDIDA o PENDIENTE: ni un número suelto ni un `—`."""
    texto = tc.markdown()
    tiempos = _tabla(texto, "**Tiempos del anillo")
    cadenas = _tabla(texto, "**Cadena de CAM-418")
    assert len(tiempos) == 5 and len(cadenas) == 5
    for fila in tiempos:
        for celda in fila[3:]:                       # ACT_ALL … ventana
            assert celda.endswith(("MEDIDA", "PENDIENTE")), fila
    for fila in cadenas:
        for celda in fila[3:9]:                      # camino … cadena (la última columna es el juicio)
            assert celda.endswith(("MEDIDA", "PENDIENTE")), fila
        assert fila[9] in ("sí", "**NO**", "—"), fila
    # hay las dos cosas: no es una tabla de MEDIDA por castigo
    plano = [c for fila in tiempos + cadenas for c in fila]
    assert sum(c.endswith("MEDIDA") for c in plano) > 20
    assert sum(c.endswith("PENDIENTE") for c in plano) >= 3
    # y el JSON trae la misma etiqueta por celda
    datos = tc.a_json(list(tc.filas()), list(tc.filas(tc.CONTROLES)))
    assert '"etiqueta": "MEDIDA"' in datos and '"etiqueta": "PENDIENTE"' in datos
