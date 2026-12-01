"""Diff del registro de arranque (boottime y klog): extracción, normalización y divergencia 4.11 vs 4.19.

Verifica `scripts/wbi/diff_boottime.py` contra los volcados de la cámara ya versionados en `analysis/camera-dumps/`
y contra un monitor HMP de mentira (para el volcado del emulador, sin arrancar QEMU).
"""
from __future__ import annotations

import importlib.util
import socket
import sys
import threading
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
D411 = ROOT / "analysis/camera-dumps/20261128-reanudacion-normal"
D419 = ROOT / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730"


@pytest.fixture(scope="module")
def db() -> ModuleType:
    spec = importlib.util.spec_from_file_location("diff_boottime", ROOT / "scripts/wbi/diff_boottime.py")
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["diff_boottime"] = modulo      # las dataclasses buscan el módulo por nombre
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize("binario,texto", [
    (D411 / "bt-0.bin", D411 / "boottime.txt"),
    (D411 / "klog-0.bin", D411 / "klog.txt"),
    (D419 / "bt.bin", D419 / "bt.txt"),
    (D419 / "kl.bin", D419 / "kl.txt"),
])
def test_cadenas_reproduce_los_txt_de_la_camara(db: ModuleType, binario: Path, texto: Path) -> None:
    """Los `.txt` de la cámara son `strings -n 4` del anillo: la extracción tiene que dar lo mismo, byte a byte."""
    assert db.cadenas(binario.read_bytes()) == texto.read_text(errors="replace").splitlines()


@pytest.mark.parametrize("linea,clase", [
    ("0:   92 M  EV OFF IM_RES_CMP -> ACT_ALL", "EV OFF:ACT_ALL"),
    ("3:   92 M  EV OFF ON_CMP -> APP_ON, go active(res)", "EV OFF:APP_ON"),
    ("2:   92 M  EV OFF add_off_factor: 0x13", "EV OFF:factor"),
    ("1:   94 M  EV OFF: act_cmp: 155, act_count:1", "EV OFF:contador"),
    ("3:   92 M  EV OFF go inact_app(active) by check: 0x1", "EV OFF:inact_app"),
    ("1:   92 M  EV OFF setting SUS_ERROR", "EV OFF:SUS_ERROR"),
    ("3:   29 B  EV PIN_NOTIFY", "PIN_NOTIFY"),
    ("0:   31 B  MediaMount /dev/mmca", "MEDIA_MOUNT"),
    ("L: Kernel Jump[MODE#11 NR_RES#0]", "LOADER"),
    ("3:   87 B  Os 002_ObjAudioProcessor", "OBJETO"),
    ("0:   83 B  Md 008_libObj.so", "MODULO"),
    ("0: 008E B unified drivers", "DRIVER"),
    ("[    2.808932] WARMBOOT", "KERNEL:resume"),
    ("[    2.809094] klog: initialize logging buffer: 0x00020000@0x834e0000", "KERNEL"),
    ("WCUN", "CABECERA"),
])
def test_clasifica(db: ModuleType, linea: str, clase: str) -> None:
    assert db.clase(linea) == clase


def test_normaliza_lo_que_cambia_entre_arranques(db: ModuleType) -> None:
    a = "2:   92 M  EV OFF add_off_factor: 0x13"
    b = "3:   92 M  EV OFF add_off_factor: 0x13"
    assert db.normaliza(a) == db.normaliza(b)            # el núcleo no cuenta
    assert db.normaliza(a, nucleo=False) != db.normaliza(b, nucleo=False)
    assert db.normaliza("[    2.808932] WARMBOOT") == "[T] WARMBOOT"
    assert db.normaliza("freeing section_data: 0x434c1000 sc 0xc3271000") == \
        "freeing section_data: <heap> sc <heap>"
    assert db.normaliza("task pid=1234 tid: 99") == "task pid=N tid=N"
    assert db.normaliza("EV OFF (sus) Unk: cmd:0x92016e") == "EV OFF (sus) Unk: cmd:0x92016e"  # no es una dirección
    assert db.normaliza("EV OFF add_off_factor: 0x13") == "EV OFF add_off_factor: 0x13"


def test_divergencia_en_la_ventana_de_act_all(db: ModuleType) -> None:
    """4.11 (no falla) vs 4.19 (falla): en la ventana de `ACT_ALL`, la 4.19 mete un arranque de LC y el
    factor 0x13 antes de que ACABEN los contadores de actividad; la 4.11 no tiene ninguno de los dos."""
    a = db.Registro.carga(D411 / "boottime.txt", "bt", desde="act_cmp: 155")
    b = db.Registro.carga(D419 / "bt.txt", "bt", desde="act_cmp: 155")
    _ops, divs = db.compara(a, b)
    assert divs, "tienen que divergir"
    solo_b = [ln.texto for d in divs for ln in d.solo_b]
    assert solo_b[0].endswith("LC start. ")
    assert any("EV OFF add_off_factor: 0x13" in t for t in solo_b[:3])
    assert not any("0x13" in ln.texto for ln in a.hitos)           # la 4.11 no ve ese factor en todo el ciclo
    assert any("add_off_factor: 0x7" in ln.texto for ln in a.hitos)   # su primer factor es el 0x7, mucho después


def test_la_camara_que_falla_es_la_que_llega_a_sus_error(db: ModuleType) -> None:
    a = db.Registro.carga(D411 / "boottime.txt", "bt", desde="Kernel Jump")
    b = db.Registro.carga(D419 / "bt.txt", "bt", desde="Kernel Jump")
    _ops, divs = db.compara(a, b)
    solo_a = [ln.texto for d in divs for ln in d.solo_a]
    solo_b = [ln.texto for d in divs for ln in d.solo_b]
    assert any("EV OFF go inact_app(active) by off: 0x7" in t for t in solo_a)
    assert any("EV OFF go inact_app(active) by check: 0x1" in t for t in solo_b)
    assert any("setting SUS_ERROR" in t for t in solo_b)
    assert not any("SUS_ERROR" in t for t in solo_a)
    assert any("add_off_factor: 0x1d" in t for t in solo_b)


def test_ciclo_parte_el_boottime_por_arranques(db: ModuleType) -> None:
    textos = db.lee(D419 / "bt.txt")
    assert sum(1 for t in textos if t.startswith("L: BOOT")) == 2
    primero = db.ciclo(textos, 1)
    segundo = db.ciclo(textos, 2)
    assert primero[0].startswith("L: BOOT") and segundo[0].startswith("L: BOOT")
    assert len(primero) + len(segundo) + 1 == len(textos)      # +1: la cabecera `WCUN`
    assert any("log escape" in t for t in segundo)      # el 2.º arranque no reinicia el registro


def _hmp_falso(ruta: Path, datos: bytes) -> threading.Thread:
    """Monitor HMP mínimo: contesta `(qemu) ` y escribe DATOS cuando llega `pmemsave`."""
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(str(ruta))
    srv.listen(1)

    def atiende() -> None:
        for _ in range(2):                       # volcar() abre una conexión por registro
            con, _ = srv.accept()
            con.sendall(b"(qemu) ")
            pendiente = b""
            while True:
                trozo = con.recv(4096)
                if not trozo:
                    break
                pendiente += trozo
                while b"\n" in pendiente:
                    orden, pendiente = pendiente.split(b"\n", 1)
                    if orden.startswith(b"pmemsave"):
                        Path(orden.decode().split('"')[1]).write_bytes(datos)
                    con.sendall(b"(qemu) ")
            con.close()
        srv.close()

    hilo = threading.Thread(target=atiende, daemon=True)
    hilo.start()
    return hilo


def test_volcar_escribe_bin_y_txt_como_la_camara(db: ModuleType, tmp_path: Path) -> None:
    anillo = bytearray(b"\0" * db.TAM)
    anillo[0:0x20] = b"WCUN" + (0x18).to_bytes(4, "little") * 2 + (0x1FFF8).to_bytes(4, "little") + \
        (0x40).to_bytes(4, "little") + (1).to_bytes(4, "little") + b"\0" * 8
    texto_entrada = b"0:   92 M  EV OFF \0\0\0"
    anillo[0x20:0x20 + len(texto_entrada)] = texto_entrada
    sock = tmp_path / "mon.sock"
    _hmp_falso(sock, bytes(anillo))
    hechos = db.volcar(tmp_path / "volcado", sock)
    assert [p.name for p in hechos] == ["bt.bin", "bt.txt", "klog.bin", "klog.txt"]
    assert (tmp_path / "volcado" / "bt.bin").read_bytes() == bytes(anillo)
    texto = (tmp_path / "volcado" / "bt.txt").read_text(encoding="latin1").splitlines()
    assert texto[0] == "WCUN"
    assert texto[1].startswith("0:   92 M  EV OFF")
    assert db.clase(texto[1]) == "EV OFF:otro"


def test_ficheros_iguales_no_divergen(db: ModuleType) -> None:
    a = db.Registro.carga(D411 / "boottime.txt", "bt")
    b = db.Registro.carga(D411 / "boottime.txt", "bt")
    _ops, divs = db.compara(a, b)
    assert divs == []
    assert len(a.hitos) > 20 and a.hitos[0].clase == "LOADER"
