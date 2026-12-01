"""Tema 42 (EMU-WBI-100) — el reinicio del módulo LC de av-cam y el `0x13`.

Fija lo que el informe `reports/emu-wbi-100/tema-42-avcam-lc.md` mide sobre volcados ya en disco
(sin cámara y sin QEMU):

1. Cámara: el anillo `boottime` de la 4.11 (reanudación buena) **no** tiene `LC start.`; los de la
   4.19 y la 4.20 sí, y en los tres casos medibles `LC start.` -> `add_off_factor: 0x13` son
   **36,0–36,2 ms**, siempre antes de cerrar `ACT_ALL` (`act_cmp: f8`).
2. Emulador (captura del tema 21, `emulador-20261130-419-corregido`): imprime `LC start.` pero
   **antes** de `IM_RES_CMP -> ACT_ALL` (no dentro de la fase de activación) y **no** escribe
   ningún `add_off_factor`.
3. El parche `142-termica-instante.patch` (sonda de lectura del `.data` de upm) está en
   `orden.txt` y es inerte sin `A6K_TERMICA_INST`.

Sólo lectura de ficheros del repo.
"""
from __future__ import annotations

import struct
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CAM411 = RAIZ / "analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin"
CAM419 = RAIZ / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin"
CAM420 = RAIZ / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin"
EMU419 = RAIZ / "analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.bin"
PARCHE = RAIZ / "scripts/emu/maquina/142-termica-instante.patch"
ORDEN = RAIZ / "scripts/emu/maquina/orden.txt"


def ciclo_largo(ruta: Path) -> list[tuple[float, str]]:
    """Registros `{u64 t, char txt[0x40]}` del ciclo de encendido más largo del anillo, en ms.

    El anillo se conserva entre etapas (parche 121) y guarda varios ciclos; cada reset reinicia
    `t`, así que el ciclo actual es la secuencia monótona más larga.
    """
    datos = ruta.read_bytes()
    assert datos[:4] == b"WCUN", ruta
    _magic, ini, _wpos, fin, texto, _cuenta = struct.unpack_from("<6I", datos, 0)
    crudos: list[tuple[int, str]] = []
    off = ini
    while off + 8 + texto <= fin:
        t = struct.unpack_from("<Q", datos, off)[0]
        if t not in (0, 0xFFFFFFFFFFFFFFFF):
            txt = datos[off + 8:off + 8 + texto].split(b"\0")[0].decode("latin1")
            if txt.strip():
                crudos.append((t, txt))
        off += 8 + texto
    mejor: list[tuple[int, str]] = []
    actual: list[tuple[int, str]] = []
    for t, txt in crudos:
        if actual and t < actual[-1][0]:
            if len(actual) > len(mejor):
                mejor = actual
            actual = []
        actual.append((t, txt))
    if len(actual) > len(mejor):
        mejor = actual
    return [(t / 1e6, txt) for t, txt in mejor]


def ciclos(ruta: Path) -> list[list[tuple[float, str]]]:
    """Cada ciclo de encendido del anillo (secuencias monótonas de `t`), en ms."""
    datos = ruta.read_bytes()
    assert datos[:4] == b"WCUN", ruta
    _magic, ini, _wpos, fin, texto, _cuenta = struct.unpack_from("<6I", datos, 0)
    crudos: list[tuple[int, str]] = []
    off = ini
    while off + 8 + texto <= fin:
        t = struct.unpack_from("<Q", datos, off)[0]
        if t not in (0, 0xFFFFFFFFFFFFFFFF):
            txt = datos[off + 8:off + 8 + texto].split(b"\0")[0].decode("latin1")
            if txt.strip():
                crudos.append((t, txt))
        off += 8 + texto
    salida: list[list[tuple[float, str]]] = []
    actual: list[tuple[int, str]] = []
    for t, txt in crudos:
        if actual and t < actual[-1][0]:
            salida.append([(x / 1e6, y) for x, y in actual])
            actual = []
        actual.append((t, txt))
    if actual:
        salida.append([(x / 1e6, y) for x, y in actual])
    return [c for c in salida if len(c) > 20]


def instante(lineas: list[tuple[float, str]], patron: str) -> float:
    for t, txt in lineas:
        if patron in txt:
            return t
    raise AssertionError(f"no aparece {patron!r}")


def instantes(lineas: list[tuple[float, str]], patron: str) -> list[float]:
    return [t for t, txt in lineas if patron in txt]


def test_camara_411_no_reinicia_lc() -> None:
    lc = ciclo_largo(CAM411)
    assert instantes(lc, "LC start.") == []
    assert instantes(lc, "add_off_factor: 0x13") == []
    assert "SUS_ERROR" not in " ".join(x for _, x in lc)
    assert instantes(lc, "IM_RES_CMP -> ACT_ALL")


def test_camara_419_y_420_lc_start_antes_del_factor() -> None:
    for ruta, minimo in ((CAM419, 2), (CAM420, 1)):
        con_lc = [c for c in ciclos(ruta) if instantes(c, "LC start.")]
        assert len(con_lc) >= minimo, (ruta, len(con_lc))
        for lc in con_lc:
            arranque = instante(lc, "LC start.")
            factores = [t for t in instantes(lc, "add_off_factor: 0x13") if t > arranque]
            assert factores, (ruta, arranque)
            # LC start. -> 0x13: 36,112 / 36,017 / 36,127 ms medidos
            assert 35.9 <= factores[0] - arranque <= 36.2, (ruta, factores[0] - arranque)
            # y siempre antes de cerrar ACT_ALL (act_cmp f8), a menos de 100 ms
            cierre = [t for t in instantes(lc, "act_cmp: f8") if t > arranque]
            assert cierre and cierre[0] - arranque < 100.0, (arranque, cierre[:2])


def test_camara_411_fase_de_activacion_larga_y_sin_factor() -> None:
    lc = ciclo_largo(CAM411)
    act_all = instante(lc, "IM_RES_CMP -> ACT_ALL")
    f8 = instante(lc, "act_cmp: f8")
    assert 9000.0 < f8 - act_all < 9800.0     # 9416,6 ms medidos


def test_emulador_lc_start_antes_de_act_all_y_sin_factor() -> None:
    emu = ciclo_largo(EMU419)
    lc = instante(emu, "LC start.")
    act_all = instante(emu, "IM_RES_CMP -> ACT_ALL")
    assert act_all - lc > 1000.0, (lc, act_all)     # 1143,4 ms medidos
    assert "add_off_factor" not in " ".join(x for _, x in emu)
    # el hueco act_cmp 155 -> f8 del emulador es el mismo orden que el de la cámara (612 ms)
    c155 = instante(emu, "act_cmp: 155")
    f8 = instante(emu, "act_cmp: f8")
    assert 550.0 < f8 - c155 < 700.0


def test_parche_142_en_orden_y_inerte_por_defecto() -> None:
    texto = PARCHE.read_text()
    assert "A6K_TERMICA_INST" in texto
    assert "EV TEMP_PUB" in texto and "EV TEMP_LVL" in texto
    # sin la variable no se crea el temporizador: el invitado no ve ninguna diferencia
    assert "timer_new_ms" in texto and "!v || !*v" in texto
    lineas = [ln for ln in ORDEN.read_text().splitlines() if ln and not ln.startswith("#")]
    assert lineas.count(PARCHE.name) == 1
