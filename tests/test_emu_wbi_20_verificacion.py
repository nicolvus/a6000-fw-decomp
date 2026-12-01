"""Verificación y regresión cámara↔emulador: `scripts/wbi/audita_wbi.py --veredicto` (tema 20).

Solo lectura de ficheros del PC: no arranca QEMU, no toca la cámara. Las capturas de la cámara son binarios no
versionados, así que las pruebas que dependen de ellas se omiten cuando no están; las de los analizadores y las del
veredicto usan datos sintéticos y una auditoría simulada.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/wbi"))
import audita_wbi as A


def _registro(*lineas: bytes) -> bytes:
    return b"\n".join(lineas) + b"\n"


BT_ARRANCA = _registro(
    b"WCUN",
    b"L: BOOT (VER 01.90)",
    b"L: Kernel Jump[MODE#11 NR_RES#0]",
    b"0:   83 B  Lc Layer",
    b"1:   83 E  Lc Layer",
    b"3:   92 M  EV OFF add_off_factor: 0x13",
)


def _cadena_completa() -> list[str]:
    return list(A.CADENA_CAM418)


def test_eventos_boottime_separa_loader3_app_y_sin_forma():
    b = A.eventos_boottime(BT_ARRANCA + b"ruido sin forma\n")
    assert [e[0] for e in b["eventos"][:2]] == ["L", "L"]
    assert b["eventos"][-1] == ("92", "M", "EV OFF add_off_factor: 0x13")
    assert b["apagado"] == ["EV OFF add_off_factor: 0x13"]
    assert b["sin_forma"] == ["ruido sin forma"]


def test_cadena_cam418_pide_los_cinco_pasos_en_orden():
    completa = A.cadena_apagado(_cadena_completa())
    assert completa["completa"] and completa["pasos"] == 5
    assert completa["factores"] == ["0x13", "0x1d"]
    assert completa["cierre"] == "EV OFF setting SUS_ERROR"
    assert completa["por_check"] is True

    desordenada = A.cadena_apagado(list(reversed(_cadena_completa())))
    assert not desordenada["completa"] and desordenada["cierre"]

    sin_cierre = A.cadena_apagado(_cadena_completa()[:-1])
    assert not sin_cierre["completa"] and sin_cierre["pasos"] == 4 and sin_cierre["cierre"] is None


def test_perfil_distingue_arranque_de_cuelgue_tras_el_salto():
    arranca = A.perfil_boottime(BT_ARRANCA)
    assert arranca["modo"] == "MODE#11" and arranca["arranca"] and arranca["eventos_app"] == 3
    assert arranca["cadena_418"]["completa"] is False

    cuelgue = A.perfil_boottime(_registro(b"WCUN", b"L: BOOT (VER 01.90)", b"L: Kernel Jump[MODE#11 NR_RES#0]"))
    assert cuelgue["modo"] == "MODE#11" and not cuelgue["arranca"] and cuelgue["eventos_app"] == 0


def test_lineas_klog_quita_nivel_y_reloj_y_casa_por_texto():
    datos = _registro(b"<4>[  140.290647] hwtimer_on:   counter(1) has caught up",
                      b"[    0.000000] WARMBOOT",
                      b"basura sin marca")
    assert A.lineas_klog(datos) == ["hwtimer_on: counter(1) has caught up", "WARMBOOT"]
    cmp_ = A.compara_listas(["a", "b"], ["a", "c"])
    assert cmp_["iguales"] == 1 and cmp_["aqui"] == ["1× b"] and cmp_["referencia"] == ["1× c"]


def test_compara_ram_cuenta_paginas_y_mibs():
    a = {0x80000000: "1", 0x80001000: "1", 0x80100000: "1"}
    b = {0x80000000: "1", 0x80001000: "2", 0x80200000: "1"}
    r = A.compara_ram(a, b)
    assert r["paginas_comunes"] == 2 and r["paginas_distintas"] == 1
    assert r["paginas_solo_aqui"] == 1 and r["paginas_solo_referencia"] == 1
    assert r["bloques"] == {0x80001000: 1} and r["paginas"] == ["0x80001000"]


def test_fila_explica_lo_registrado_y_marca_lo_demas():
    reglas = [{"version": "4.11", "comprobacion": "RAM", "patron": r"página 0x8000", "tema": 9, "motivo": "montón"}]
    una_menos = A.fila("4.11", "RAM", ["página 0x80001000 distinta"], reglas)
    assert una_menos["estado"] == "ESPERADA" and "montón" in una_menos["explicadas"][0]
    mixta = A.fila("4.11", "RAM", ["página 0x80001000 distinta", "página 0x81000000 distinta"], reglas)
    assert mixta["estado"] == "DIF" and mixta["no_explicadas"] == ["página 0x81000000 distinta"]
    assert A.fila("4.11", "RAM", [], reglas)["estado"] == "OK"
    assert A.explica("4.20", "RAM", "página 0x80001000 distinta", reglas) is None


def test_matriz_pone_una_columna_por_version():
    filas = [{"version": "4.11", "comprobacion": "estático", "estado": "OK", "no_explicadas": [], "explicadas": [],
              "nota": ""},
             {"version": "4.20", "comprobacion": "estático", "estado": "DIF", "no_explicadas": ["x"], "explicadas": [],
              "nota": ""},
             {"version": "4.20", "comprobacion": "RAM", "estado": "ESPERADA", "explicadas": ["y"], "no_explicadas": [],
              "nota": ""}]
    texto = A.matriz({"filas": filas})
    cabecera, estatico, ram = texto.splitlines()
    assert cabecera.split() == ["comprobación", "4.11", "4.20"]
    assert estatico.split()[1:] == ["OK", "DIF"] and ram.split()[1:] == ["-", "ESPERADA"]


def _auditoria(ram: dict | None = None, ctx: dict | None = None, mods: dict | None = None) -> dict:
    """Informe mínimo con la forma que consumen `fallos()` y `compara_verificacion()`."""
    return {"firma": "WBI1", "stat_vector": 4, "loader3_errores": [], "estado_fabrica": True,
            "sesion_fotografiada": {"ok": True}, "toc_usr_en_ram": ["0x1"],
            "contexto_cpu": ctx or {n: hex(v) for n, v in A._CAM.items()}, "kernel": {"paginas": 1, "iguales": 1, "distintas": 0},
            "modulos": {}, "ficheros": {}, "tareas": 1, "procesos": [], "hilos": [],
            "ram": ram or {0x80000000: "aaa"}, "modulos_datos": mods or {"upm": {"resultado": "leído"}},
            "liro": {k: {"sha256": k, "_datos": b"\0"} for k in ("ft_backup", "cp_backup")}}


def _capturas(tmp: Path, version: str, bt: bytes) -> dict:
    (tmp / "bt").write_bytes(bt)
    (tmp / "kl").write_bytes(_registro(b"[    0.000000] WARMBOOT"))
    return {"paquete": "paquete", "volcado": None, "boottime": str(tmp / "bt"), "klog": str(tmp / "kl"),
            "esperado": {"arranca": True, "cadena_418": False, "modo": "MODE#11"}, "nota": version}


def test_veredicto_sin_contraparte_deja_la_casilla_y_no_inventa_diferencias(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "CAPTURAS", {"4.11": _capturas(tmp_path, "4.11", BT_ARRANCA)})
    monkeypatch.setattr(A, "ROOT", tmp_path)
    informe = A.verificacion(emulador=None, audita_=lambda *_: _auditoria())
    estados = {(f["version"], f["comprobacion"]): f["estado"] for f in informe["filas"]}
    assert estados[("4.11", "estático")] == "OK" and estados[("4.11", "boottime (cámara)")] == "OK"
    assert estados[("4.11", "klog (cámara)")] == "OK" and estados[("4.11", "emulador")] == "SIN-CONTRAPARTE"
    assert informe["no_explicadas"] == 0


def test_veredicto_compara_la_contraparte_del_emulador(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "CAPTURAS", {"4.20": _capturas(tmp_path, "4.20", BT_ARRANCA)})
    monkeypatch.setattr(A, "ROOT", tmp_path)
    emu = tmp_path / "emu" / "4.20"
    emu.mkdir(parents=True)
    (emu / "bt.bin").write_bytes(_registro(b"WCUN", b"L: Kernel Jump[MODE#11 NR_RES#0]"))   # no arranca
    (emu / "kl.bin").write_bytes(_registro(b"[    0.000000] WARMBOOT", b"[  1.000000] solo emulador"))
    (emu / "wbi.bin").write_bytes(b"WBI1")
    informe = A.verificacion(emulador=tmp_path / "emu", audita_=lambda *_: _auditoria())
    estados = {f["comprobacion"]: f["estado"] for f in informe["filas"]}
    assert estados["boottime (emulador)"] == "DIF"          # la cámara arranca y el emulador no
    assert estados["klog"] == "DIF"                          # un mensaje que solo está en el emulador
    assert estados["RAM"] == "OK" and estados["módulos (.data/.bss)"] == "OK"
    assert informe["no_explicadas"] >= 2

    reglas = A.ESPERADAS + [{"version": "*", "comprobacion": "klog", "patron": r"solo emulador", "tema": 13,
                             "motivo": "orden de arranque"}]
    con_reglas = A.verificacion(emulador=tmp_path / "emu", esperadas=reglas, audita_=lambda *_: _auditoria())
    assert {f["comprobacion"]: f["estado"] for f in con_reglas["filas"]}["klog"] == "ESPERADA"


def test_veredicto_detecta_ram_y_contexto_distintos(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "CAPTURAS", {"4.11": _capturas(tmp_path, "4.11", BT_ARRANCA)})
    monkeypatch.setattr(A, "ROOT", tmp_path)
    emu = tmp_path / "emu" / "4.11"
    emu.mkdir(parents=True)
    (emu / "wbi.bin").write_bytes(b"WBI1")
    informe = A.verificacion(emulador=tmp_path / "emu", audita_=lambda *_: _auditoria())
    assert {f["comprobacion"]: f["estado"] for f in informe["filas"]}["RAM"] == "OK"

    def con_otra_contraparte(paquete: Path, volcado: Path | None):
        """La cámara sale de la auditoría base; solo la contraparte del emulador (--volcado) cambia."""
        if volcado is None:
            return _auditoria()
        return _auditoria(ram={0x80000000: "zzz"}, ctx={n: hex(v) for n, v in A._CAM.items()} | {"ACTLR": "0x0"},
                          mods={"upm": {"resultado": "leído", "sha256": "otro"}})

    otra = A.verificacion(emulador=tmp_path / "emu", audita_=con_otra_contraparte)
    estados = {f["comprobacion"]: f["estado"] for f in otra["filas"]}
    # páginas escribibles y datos de módulo: clase explicada (criterio 3). ACTLR: fallo duro, no explicado.
    assert estados["RAM"] == "ESPERADA" and estados["módulos (.data/.bss)"] == "ESPERADA"
    assert estados["contexto de CPU"] == "DIF"


def test_parches_de_maquina_se_comprueban_en_orden_sobre_el_commit_fijado():
    """La comprobación es acumulada: los parches van apilados y cada uno ve los anteriores ya aplicados."""
    maquina = A.parches_maquina()
    if maquina["commit"] is None:
        pytest.skip("no está el clon de a6k-emulator")
    assert maquina["commit"] == A.COMMIT_MAQUINA
    assert maquina["parches"], "scripts/emu/maquina no tiene parches"
    assert all({"parche", "aplica"} <= set(x) for x in maquina["parches"])
    base = next(p for p in maquina["parches"] if p["parche"] == "01-loader3-escalera-wbi.patch")
    assert base["aplica"], base["error"]
    assert maquina["resultado"] in ("aplican limpios", "revisar (commit o parches)")


def test_el_registro_de_capturas_no_se_separa_de_los_bytes():
    """Si están las capturas, lo esperado de cada versión tiene que ser lo que dicen sus bytes."""
    vistas = 0
    for version, cap in A.CAPTURAS.items():
        ruta = A.ROOT / cap["boottime"]
        if not ruta.is_file():
            continue
        perfil = A.perfil_boottime(ruta.read_bytes())
        vistas += 1
        assert perfil["arranca"] == cap["esperado"]["arranca"], version
        if cap["esperado"]["cadena_418"] is not None:
            assert perfil["cadena_418"]["completa"] == cap["esperado"]["cadena_418"], version
        assert perfil["modo"] == cap["esperado"]["modo"], version
        assert (A.ROOT / cap["klog"]).is_file(), version
    if not vistas:
        pytest.skip("capturas de la cámara no versionadas")
