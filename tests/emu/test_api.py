"""La API de control contesta JSON y no se cae con una orden mala (sin QEMU: doble de sesión)."""
from __future__ import annotations

import json

import pytest
from api import cliente, despacha


class Doble:
    """Lo mínimo que usa `despacha`: lo que la cámara emulada ofrece de verdad."""

    dir = None

    def __init__(self, tmp_path):
        self.dir = tmp_path
        self.teclas: list[tuple[str, int]] = []
        self.parada = False
        self.sd = None

    def captura(self, png):
        png.write_bytes(b"\x89PNG\r\n\x1a\n")
        return png

    def tecla(self, k, ms=300):
        self.teclas.append((k, ms))

    def pc(self, cpu=0):
        return 0x40049E9C

    def memoria(self, pa, n):
        return bytes(n)

    def klog(self):
        return ["uno", "dos", "tres"]

    def ulog(self):
        return ["[00049.018668] < c0:: 0> [CLK_CTRL]: Main routine start!!"]

    def espera(self, patron, tope=60, desde=0):
        return "linea que casa" if patron == "init" else None

    def apaga(self, espera=90):
        return True

    def para(self):
        self.parada = True


@pytest.fixture()
def doble(tmp_path):
    return Doble(tmp_path)


def test_tecla_y_pc(doble):
    assert despacha(doble, {"cmd": "tecla", "k": "m"})["ok"]
    assert doble.teclas == [("m", 300)]
    assert despacha(doble, {"cmd": "pc"})["pc"] == 0x40049E9C


def test_klog_recorta(doble):
    assert despacha(doble, {"cmd": "klog", "n": 2})["lineas"] == ["dos", "tres"]


def test_ulog_lee_el_log_del_userland(doble):
    assert "CLK_CTRL" in despacha(doble, {"cmd": "ulog", "n": 1})["lineas"][0]


def test_espera_dice_si_casa(doble):
    assert despacha(doble, {"cmd": "espera", "patron": "init"})["linea"] == "linea que casa"
    assert despacha(doble, {"cmd": "espera", "patron": "otra"})["ok"] is False


def test_sin_tarjeta_lo_dice_y_no_revienta(doble):
    r = despacha(doble, {"cmd": "sd", "accion": "lista"})
    assert r["ok"] is False and "tarjeta" in r["error"]


def test_orden_desconocida_y_campos_que_faltan(doble):
    assert despacha(doble, {"cmd": "volar"})["ok"] is False
    with pytest.raises(KeyError):
        despacha(doble, {"cmd": "tecla"})


def test_parar_apaga_la_sesion(doble):
    assert despacha(doble, {"cmd": "parar"})["parada"] is True
    assert doble.parada is True


def test_cliente_habla_el_protocolo(tmp_path, doble):
    """El cliente real contra un servidor de verdad (socket UNIX), con el doble de cámara."""
    import threading
    import time

    from api import sirve

    ruta = tmp_path / "api.sock"
    hilo = threading.Thread(target=sirve, args=(doble, ruta), daemon=True)
    hilo.start()
    for _ in range(100):
        if ruta.exists():
            break
        time.sleep(0.05)
    assert cliente(ruta, {"cmd": "klog", "n": 1})["lineas"] == ["tres"]
    assert cliente(ruta, {"cmd": "tecla", "k": "r", "ms": 10})["ok"] is True
    assert doble.teclas[-1] == ("r", 10)
    assert cliente(ruta, {"cmd": "volar"})["ok"] is False          # una orden mala no mata el servidor
    cliente(ruta, {"cmd": "parar"})
    hilo.join(timeout=5)
    assert not hilo.is_alive()
    assert json.loads(json.dumps({"ok": True}))["ok"] is True
