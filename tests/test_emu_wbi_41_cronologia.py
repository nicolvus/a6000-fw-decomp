"""Tema 41 (EMU-WBI-100) — normalización de la cronología de la reanudación.

Fija en un test lo que el informe `reports/emu-wbi-100/tema-41-cronologia.md` mide a mano sobre
los volcados ya en disco:

1. Estructura del anillo `boottime` (`WCUN`, registros de `0x48` B `{u64 t, char txt[0x40]}`),
   orden cronológico real (rotación por el cursor `wpos`) y separación de ciclos de encendido
   (cada reset reinicia `t`).
2. Unidad y época de `t`: nanosegundos desde el reset del SoC; se contrasta con el reloj de
   `klog` (`[ s.mmmuuu] WARMBOOT`), que coincide a +0,11 ms.
3. Los hitos medidos: `LC start.` -> `add_off_factor: 0x13` (+36,0/+36,1 ms), el orden de la
   reanudación buena (4.11: sin `LC start.`, sin `0x13`, sin `SUS_ERROR`) y los tiempos del
   apagado (0x13 -> APP_ON -> `by check` -> 0x1d -> `SUS_ERROR`).
4. En bytes, que el primer muestreo térmico del arranque es `k_upm_init_battery`
   (petición síncrona `0x2802DF`, único sitio de `upm.ko` que la nombra) y **no** el bracket
   `008E B/E UPM` (`k_upm_resume` no la pide), y qué manejador tiene registrada cada cola.

Sólo lectura de ficheros del repo: sin cámara, sin SWD, sin QEMU.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest
from elftools.elf.elffile import ELFFile

RAIZ = Path(__file__).resolve().parents[1]
MUESTRA_411 = RAIZ / "analysis/camera-dumps/20261128-reanudacion-normal"
MUESTRA_419 = RAIZ / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730"
UPM_KO = RAIZ / "analysis/camera-extract/usr/kmod/upm.ko"

TAM_REG = 0x48
TEXTO = 0x40


# --- 1. normalización del anillo -------------------------------------------


def registros(ruta: Path) -> tuple[dict[str, int], list[tuple[int, int, str]]]:
    """`(cabecera, registros en orden cronológico)` de un anillo `boottime` volcado."""
    d = ruta.read_bytes()
    assert d[:4] == b"WCUN", f"{ruta.name}: falta la firma WCUN"
    ini, wpos, fin, texto, cuenta = struct.unpack_from("<5I", d, 4)
    hdr = {"ini": ini, "wpos": wpos, "fin": fin, "texto": texto, "cuenta": cuenta}
    filas = []
    for i in range((len(d) - ini) // TAM_REG):
        off = ini + i * TAM_REG
        (t,) = struct.unpack_from("<Q", d, off)
        txt = d[off + 8:off + 8 + TEXTO].split(b"\0")[0].decode("latin1")
        if t == 0xFFFFFFFFFFFFFFFF:  # ranura virgen
            continue
        filas.append((i, t, txt))
    viejo = max(0, (wpos - ini) // TAM_REG)
    return hdr, [f for f in filas if f[0] >= viejo] + [f for f in filas if f[0] < viejo]


def ciclos(filas: list[tuple[int, int, str]]) -> list[list[tuple[int, int, str]]]:
    """Parte el anillo en ciclos de encendido: cada reset reinicia el contador."""
    salida: list[list[tuple[int, int, str]]] = []
    actual: list[tuple[int, int, str]] = []
    for fila in filas:
        if actual and fila[1] < actual[-1][1]:
            salida.append(actual)
            actual = []
        actual.append(fila)
    if actual:
        salida.append(actual)
    return salida


def hito(ciclo: list[tuple[int, int, str]], patron: str) -> list[tuple[int, float]]:
    """`(índice, ms)` de las líneas del ciclo que casan con `patron`."""
    rx = re.compile(patron)
    return [(i, t / 1e6) for i, t, txt in ciclo if rx.search(txt)]


def uno(ciclo: list[tuple[int, int, str]], patron: str) -> float:
    hs = hito(ciclo, patron)
    assert len(hs) == 1, f"{patron!r}: {len(hs)} marcas"
    return hs[0][1]


def klog_warmboot(ruta: Path, ms: float, ventana: float = 20.0) -> float:
    """`WARMBOOT` del `klog` del mismo arranque que `ms` (ms); único en la ventana."""
    rx = re.compile(r"^\[\s*(\d+\.\d+)\]\s*WARMBOOT")
    cands = [float(m.group(1)) * 1000.0
             for m in (rx.match(l) for l in ruta.read_text(encoding="latin1").splitlines())
             if m and abs(float(m.group(1)) * 1000.0 - ms) <= ventana]
    assert len(cands) == 1, (ruta.name, ms, cands)
    return cands[0]


# --- 2. fixture y contrastes ------------------------------------------------


@pytest.fixture(scope="module")
def d411():
    hdr, filas = registros(MUESTRA_411 / "bt-0.bin")
    return hdr, filas, ciclos(filas)


@pytest.fixture(scope="module")
def d419():
    hdr, filas = registros(MUESTRA_419 / "bt.bin")
    return hdr, filas, ciclos(filas)


def test_anillo_y_ciclos(d411, d419):
    hdr411, filas411, ciclos411 = d411
    hdr419, filas419, ciclos419 = d419
    for hdr in (hdr411, hdr419):
        assert hdr["ini"] == 0x18 and hdr["fin"] == 0x1FFF8 and hdr["texto"] == 0x40
    assert len(filas411) == 704 and len(ciclos411) == 1
    assert len(filas419) == 1576 and len(ciclos419) == 3
    # tras rotar por `wpos` el tiempo nunca retrocede dentro de un ciclo
    for ciclo in ciclos411 + ciclos419:
        ts = [t for _, t, _ in ciclo]
        assert ts == sorted(ts)
    assert ciclos411[0][0][1] / 1e6 == pytest.approx(366.644, abs=1e-3)
    assert ciclos411[0][-1][1] / 1e6 == pytest.approx(19263.993, abs=1e-3)


def test_unidad_nanosegundos_y_misma_epoca_que_klog(d411, d419):
    """`t` es ns desde el reset: el `WARMBOOT` del klog cae +0,11 ms tras `L: Kernel Jump`."""
    for ciclo, kl in (
        (d411[2][0], MUESTRA_411 / "klog.txt"),
        (d419[2][1], MUESTRA_419 / "kl.txt"),
        (d419[2][2], MUESTRA_419 / "kl.txt"),
    ):
        salto = uno(ciclo, r"L: Kernel Jump")
        arranque = klog_warmboot(kl, salto)
        assert 0.05 <= arranque - salto <= 0.20, (salto, arranque)


def test_reanudacion_buena_411(d411):
    ciclo = d411[2][0]
    assert hito(ciclo, r"LC start\.") == []
    assert hito(ciclo, r"add_off_factor: 0x13") == []
    assert hito(ciclo, r"SUS_ERROR") == []
    assert hito(ciclo, r"by check") == []
    act_all = uno(ciclo, r"IM_RES_CMP -> ACT_ALL")
    app_on = uno(ciclo, r"ON_CMP -> APP_ON")
    factor = uno(ciclo, r"add_off_factor: 0x7")
    assert app_on - act_all == pytest.approx(9416.6, abs=0.1)
    assert factor - app_on == pytest.approx(783.6, abs=0.1)
    assert uno(ciclo, r"go inact_app\(active\) by off: 0x7") > factor


def test_fallo_419_orden_y_tiempos(d419):
    """Los dos ciclos que fallan: mismo orden y mismos deltas (ms), valores distintos."""
    esperado = (
        # LC start -> 0x13 ; APP_ON -> by check ; by check -> 0x1d ; SUS_ERROR -> 0x13 (2.º)
        {"lc13": 36.1, "unset13": 5.0, "appcheck": 0.4, "check1d": 820.1, "sus13": 156.8},
        {"lc13": 36.0, "unset13": 2.76, "appcheck": 13.1, "check1d": 840.1, "sus13": 150.8},
    )
    for ciclo, espera in zip(d419[2][1:], esperado):
        lc = uno(ciclo, r"LC start\.")
        factor = hito(ciclo, r"add_off_factor: 0x13")[0][1]
        act_all = uno(ciclo, r"IM_RES_CMP -> ACT_ALL")
        app_on = uno(ciclo, r"ON_CMP -> APP_ON")
        comp_f8 = uno(ciclo, r"EV OFF: act_cmp: f8")
        check = uno(ciclo, r"by check: 0x1")
        f29 = uno(ciclo, r"add_off_factor: 0x1d")
        sus = uno(ciclo, r"setting SUS_ERROR")
        assert factor - lc == pytest.approx(espera["lc13"], abs=0.15)
        # orden: ACT_ALL < LC start < 0x13 < act_cmp: f8 < APP_ON < by check < 0x1d < SUS_ERROR
        assert act_all < lc < factor < comp_f8 < app_on < check < f29 < sus
        assert check - app_on == pytest.approx(espera["appcheck"], abs=0.15)
        assert f29 - check == pytest.approx(espera["check1d"], abs=0.15)
        assert sus - f29 == pytest.approx(0.03, abs=0.01)
        repes = hito(ciclo, r"add_off_factor: 0x13")
        assert len(repes) == 2
        assert repes[1][1] - sus == pytest.approx(espera["sus13"], abs=0.15)
        # nunca falta ninguno de los cinco hitos de CAM-418 (UNSET_TIMEOUT del apagado)
        assert hito(ciclo, r"UNSET_TIMEOUT")[0][1] - factor == pytest.approx(
            espera["unset13"], abs=0.15)


def test_411_resume_mas_lento_que_419(d411, d419):
    lento = uno(d411[2][0], r"IM_RES_CMP -> ACT_ALL") and (
        uno(d411[2][0], r"ON_CMP -> APP_ON") - uno(d411[2][0], r"IM_RES_CMP -> ACT_ALL"))
    rapidos = [uno(c, r"ON_CMP -> APP_ON") - uno(c, r"IM_RES_CMP -> ACT_ALL") for c in d419[2][1:]]
    assert lento == pytest.approx(9416.6, abs=0.1)
    assert rapidos[0] == pytest.approx(1523.1, abs=0.2)
    assert rapidos[1] == pytest.approx(1713.6, abs=0.2)


# --- 3. en bytes: quién muestrea, quién lee ---------------------------------


@pytest.fixture(scope="module")
def upm():
    f = UPM_KO.open("rb")
    e = ELFFile(f)
    symtab = e.get_section_by_name(".symtab")
    texto = e.get_section_by_name(".text")
    syms = {s.name: s["st_value"] for s in symtab.iter_symbols() if s["st_value"]}
    yield texto.data(), texto["sh_addr"], syms
    f.close()


def test_primer_muestreo_termico_es_k_upm_init_battery(upm):
    data, base, syms = upm
    sincrona = struct.pack("<I", 0x002802DF)
    asincrona = struct.pack("<I", 0x002802E0)
    sitios = [i for i in range(len(data)) if data.startswith(sincrona, i)]
    ini = syms["k_upm_init_battery"]
    res = syms["k_upm_resume"]
    assert len(sitios) == 1  # único sitio de upm.ko que nombra 0x2802DF
    # cae en el pool de `k_upm_init_battery` (la función acaba en 0x8198 y el pool sigue detrás)
    assert ini <= sitios[0] - base <= ini + 0x700
    # el bracket `008E B/E UPM` es `k_upm_resume` (Backup + batería), no un muestreo térmico
    assert sincrona not in data[res:res + 68]
    assert asincrona not in data[res:res + 68]


def test_colas_de_la_cadena_termica(upm):
    """Tabla de registro de upm: quién publica, quién recomputa y quién lee el nivel."""
    data, base, syms = upm
    ini = syms["k_upm_init_battery"]
    tabla = data[ini:ini + 0x64C]
    pares = {}
    for off in range(0, len(tabla) - 8, 4):
        (v,) = struct.unpack_from("<I", tabla, off)
        if 0x00280000 <= v <= 0x00290000 or 0x00920000 <= v <= 0x00930000:
            pares.setdefault(v, off)
    for cola in (0x002802DF, 0x002802E0, 0x924126):
        assert cola in pares, hex(cola)
    # la tabla es {puntero a manejador, id de cola}: quien publica y quien lee el nivel
    tabla_va = base + ini
    for manejador, cola in (("k_upm_apicb_box_temperature", 0x002802E0),
                            ("k_upm_apicb_heat_alert_self_get", 0x924126)):
        (sitio,) = [i for i in range(ini, ini + 0x700)
                    if struct.unpack_from("<I", data, i + 4)[0] == cola]
        assert tabla_va <= base + sitio <= tabla_va + 0x700
        assert syms[manejador]  # el símbolo existe y es el de la tabla (VA en el volcado)
