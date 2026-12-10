"""`ae_serie_arranques._base_valida` / `prepara_snap` — la base y su verificación, sin QEMU.

Por qué: la corrida `r2o` del 13-12-2026 se cayó a mitad de Min.SS porque `_base_valida` ignoraba el
resultado de `_arranca` y seguía hasta el `connect` del `api.sock` (`ConnectionRefusedError`), dejando
la QEMU de la verificación viva y el bloque siguiente midiendo con dos máquinas.  Aquí se fija que un
arranque fallido se declara y **se para**, y que una base sin `.mig` no se da por guardada.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
GUION = RAIZ / "scripts/emu_pruebas/ae_serie_arranques.py"


def modulo():
    sys.path.insert(0, str(RAIZ / "scripts/emu_pruebas"))
    spec = importlib.util.spec_from_file_location("ae_serie_arranques", GUION)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_base_valida_no_revienta_si_la_sesion_no_escucha(monkeypatch, tmp_path) -> None:
    m = modulo()
    parados = []
    monkeypatch.setattr(m, "_arranca", lambda *a, **k: False)
    monkeypatch.setattr(m, "_para", lambda nombre: parados.append(nombre))
    monkeypatch.setattr(m.restaura, "SondaApi", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("no se debe abrir la sonda si la sesión no escucha")))
    r = m._base_valida("humo-snap1", {"escena": "x", "k": 113})
    assert r["ok"] is False
    assert "no llegó a escuchar" in r["motivo"]
    assert parados == ["humo-snap1-verifica"]      # se para igual: no queda QEMU viva


def test_prepara_snap_no_da_por_guardada_una_base_sin_mig(monkeypatch, tmp_path) -> None:
    m = modulo()
    monkeypatch.setattr(m, "EMU", tmp_path)
    monkeypatch.setattr(m, "_arranca", lambda *a, **k: True)
    monkeypatch.setattr(m, "_para", lambda nombre: None)
    monkeypatch.setattr(m, "_base_valida", lambda *a, **k: {"ok": True})

    class Sonda:
        def __init__(self, *a, **k) -> None:
            pass

        def cierra(self) -> None:
            pass

    monkeypatch.setattr(m.restaura, "SondaApi", Sonda)
    monkeypatch.setattr(m.restaura, "espera", lambda *a, **k: {"ok": True, "motivo": None})
    # `guardar` dice «completado» pero no escribe el fichero: es lo que medía `Status: completed` de la
    # migración anterior.  `prepara_snap` tiene que reintentar y, agotados los intentos, decir que no.
    monkeypatch.setattr(m.ae_api, "api", lambda *a, **k: (
        {"ok": True, "incompletos": False} if k.get("tope") == 280 and a[1].get("cmd") == "listo"
        else {"ok": True, "completado": True, "bytes": 0, "existe": False}))
    destino = tmp_path / "humo-snap1"
    destino.mkdir()
    diario = tmp_path / "base-humo-snap1.json"
    r = m.prepara_snap({"sesion": "humo", "nombre": "humo-clara-off", "escena": "x"}, "humo-snap1",
                       intentos=2, diario=diario)
    assert r["ok"] is False
    assert len(r["intentos"]) == 2
    assert "no se guardó la base" in r["intentos"][-1]["fallo"]
    assert diario.is_file()      # la evidencia queda en disco aunque se agoten los intentos


def test_zombi_no_cuenta_como_maquina_viva() -> None:
    """Un QEMU muerto sin recoger (`<defunct>`) bloqueaba `_sin_qemu` para siempre: r1b, 13-12-2026."""
    import os
    import subprocess
    import time

    m = modulo()
    assert m._zombi(os.getpid()) is False
    # Hijo que muere y no se recoge: queda en `<defunct>` mientras el padre (esta prueba) no haga `wait`.
    p = subprocess.Popen(["true"])
    try:
        for _ in range(100):
            if m._zombi(p.pid):
                break
            time.sleep(0.02)
        assert m._zombi(p.pid) is True
    finally:
        p.wait()


def test_mata_servidor_solo_el_de_su_carpeta(monkeypatch, tmp_path) -> None:
    """El servidor que se queda en `accept()` con su QEMU muerto se termina **por PID**, y solo el suyo."""
    import subprocess
    import sys

    m = modulo()
    suyo, ajeno = tmp_path / "humo-snap0-base", tmp_path / "otra"
    suyo.mkdir()
    ajeno.mkdir()
    # `sh -c` con arg0 de relleno: la línea de órdenes queda con «srv.py» y la carpeta de la sesión.
    durmiendo = ["-c", "import time; time.sleep(30)", "srv.py"]
    a = subprocess.Popen([sys.executable, *durmiendo, str(suyo)])
    b = subprocess.Popen([sys.executable, *durmiendo, str(ajeno)])
    try:
        monkeypatch.setattr(m, "EMU", tmp_path)
        muertos = m._mata_servidor(suyo, tope=5)
        assert muertos == [a.pid]
        assert a.poll() is not None
        assert b.poll() is None
    finally:
        for p in (a, b):
            p.kill()
            p.wait()


def test_servidores_pids_encuentra_el_del_arnes(monkeypatch, tmp_path) -> None:
    import subprocess
    import sys

    m = modulo()
    monkeypatch.setattr(m, "EMU", tmp_path)
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "srv.py",
                          str(tmp_path / "humo-x")])
    try:
        time_mod = __import__("time")
        for _ in range(50):
            if p.pid in m.servidores_pids():
                break
            time_mod.sleep(0.02)
        assert p.pid in m.servidores_pids()
    finally:
        p.kill()
        p.wait()
