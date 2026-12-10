"""`restaura.espera` — la espera por condición de una restauración de snapshot, sin QEMU.

Por qué existe esta prueba: el humo del 12-12 perdió un punto por leer la RAM antes de que la
migración `-incoming` la hubiera cargado (`no hay cabecera BK4 en 0x82EC0000` con 16 B a cero), hoy
perdió tres por dar por buena una base guardada con la cámara dormida y otros dos por disparar sobre
el **fotograma restaurado** mientras el vigilante del SoC reiniciaba al invitado.  Las tres cosas las
decide `espera`, y aquí se prueban con sondas falsas.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
GUION = RAIZ / "scripts/emu_pruebas/restaura.py"
LINEA_WDT = ("qemu-system-arm: warning: cxd4115-wdt: watchdog expired at 90401 ms, 500 ms after the "
             "last restart (cmp 500500 at 1000000 Hz); CPU0 pc 0x4004ec8c, resetting system")


def modulo():
    sys.path.insert(0, str(RAIZ / "scripts/emu_pruebas"))
    spec = importlib.util.spec_from_file_location("restaura", GUION)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Sonda:
    """Sonda falsa: cada condición se cumple cuando su reloj de muestras llega al umbral.

    `wdt_desde` mete la línea del vigilante en el log a partir de esa muestra (simula el reinicio);
    `log_muestras` es el contador propio de la sonda, porque `log()` se llama una vez por vuelta.
    """

    def __init__(self, *, inmigrate=2, bk4=3, pantalla=4, sin_backup=False, sin_pantalla=False,
                 wdt_desde: int | None = None):
        self.n = 0
        self.inmigrate, self.bk4_desde, self.pantalla_desde = inmigrate, bk4, pantalla
        self.sin_backup, self.sin_pantalla = sin_backup, sin_pantalla
        self.wdt_desde = wdt_desde
        self.despiertas = 0
        self.teclas: list[str] = []

    def status(self):
        return "VM status: paused (inmigrate)" if self.n < self.inmigrate else "VM status: running"

    def bk4(self):
        return False if self.sin_backup else self.n >= self.bk4_desde

    def brillo(self):
        if self.sin_pantalla:
            return 0.3
        return 181.6 if self.n >= self.pantalla_desde else 0.0

    def despierta(self):
        self.despiertas += 1

    def tecla(self, k, ms=300):
        self.teclas.append(k)

    def log(self):
        """El invitado sano **escribe** en su log: una línea nueva por vuelta (más la del vigilante)."""
        self.n += 1
        lineas = [f"qemu-system-arm: info: sony-a6000: medida {self.n}"] * self.n
        if self.wdt_desde is not None and self.n >= self.wdt_desde:
            lineas.append(LINEA_WDT)
        return "\n".join(lineas) + "\n"


def test_sale_cuando_las_tres_condiciones_se_sostienen() -> None:
    m = modulo()
    s = Sonda(inmigrate=2, bk4=3, pantalla=4)
    r = m.espera(s, tope=2.0, dormir=False, sosten=0.01)
    assert r["ok"] is True
    assert r["t_migracion"] is not None and r["t_backup"] is not None and r["t_pantalla"] is not None
    assert r["t_log"] is not None
    assert r["motivo"] is None and r["reinicios"] == 0
    # las tres condiciones no se dan por buenas en la primera muestra: hay que verlas sostenerse
    assert r["muestras"] >= 6


def test_sin_backup_no_da_por_buena_la_restauracion() -> None:
    m = modulo()
    r = m.espera(Sonda(sin_backup=True), tope=0.2, dormir=False, sosten=0.01)
    assert r["ok"] is False
    assert "Backup" in r["motivo"]


def test_pantalla_negra_no_da_por_buena_la_restauracion() -> None:
    m = modulo()
    r = m.espera(Sonda(sin_pantalla=True), tope=0.2, dormir=False, sosten=0.01)
    assert r["ok"] is False
    assert "pantalla" in r["motivo"]


def test_despierta_y_late_desde_la_primera_muestra() -> None:
    m = modulo()
    s = Sonda()
    m.espera(s, tope=1.0, dormir=False, sosten=0.01)
    assert s.despiertas >= 1
    assert s.teclas and set(s.teclas) == {"s"}


def test_vigilante_del_so_cuenta_como_evidencia_y_la_espera_sigue() -> None:
    """Si el `cxd4115-wdt` reinicia el invitado, la espera no se rinde: el reinicio tarda ~90 s."""
    m = modulo()
    r = m.espera(Sonda(inmigrate=1, bk4=2, pantalla=6, wdt_desde=1), tope=2.0, dormir=False, sosten=0.01)
    assert r["ok"] is True
    assert any("watchdog expired" in ln for ln in r["vigilante"])


def test_el_fotograma_restaurado_no_es_la_camara() -> None:
    """Pantalla y Backup buenos en la muestra 0, y el vigilante vence en la 1: no se puede dar por listo."""
    m = modulo()
    s = Sonda(inmigrate=0, bk4=0, pantalla=0, wdt_desde=1)
    r = m.espera(s, tope=2.0, dormir=False, sosten=0.05)
    assert r["reinicios"] >= 1
    assert r["ok"] is True            # tras el reinicio vuelve sola y entonces sí
    assert r["t_pantalla"] is not None


def test_estado_maquina_y_inmigrando() -> None:
    m = modulo()
    assert m.estado_maquina("(qemu) VM status: running\n") == "VM status: running"
    assert m.estado_maquina("VM status: paused (inmigrate)") == "VM status: paused (inmigrate)"
    assert m.inmigrando("VM status: paused (inmigrate)") is True
    assert m.inmigrando("VM status: running") is False


def test_vigilante_ignora_lo_que_no_es_del_vigilante() -> None:
    m = modulo()
    assert m.vigilante("info: mode dial A\ninfo: LD3: Load Image WBI1\n") == []


def test_cliente_espera_a_que_el_socket_aparezca(tmp_path) -> None:
    """El `api.sock` no existe hasta que el servidor ha restaurado: conectar de una vez mataba la corrida.

    Medido el 13-12-2026: `humo-snap1-verifica` (servidor con `RESTAURA=` esperando la restauración) dio
    `ConnectionRefusedError` en `SondaApi` y se llevó por delante el bloque de
    Min.SS de la corrida `r2o`, con su QEMU dentro (`build/emu434/humo-snap1-verifica/vm/qemu.log`).
    """
    import socket
    import threading
    import time

    m = modulo()
    sock = tmp_path / "api.sock"
    listo = threading.Event()

    def sirve() -> None:
        time.sleep(0.4)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(str(sock))
        s.listen(1)
        listo.set()
        con, _ = s.accept()
        con.close()
        s.close()

    h = threading.Thread(target=sirve, daemon=True)
    h.start()
    c = m.Cliente(sock, tope=5)
    try:
        assert listo.is_set() is True     # existía el socket cuando conectó
    finally:
        c.cierra()
    h.join(timeout=5)


def test_espera_aguanta_una_sonda_que_se_cae(tmp_path) -> None:
    """Un `OSError` de la sonda (servidor muerto, socket cortado) no tumba la espera: se cuenta y sigue."""
    m = modulo()

    class SondaRota(Sonda):
        def __init__(self, **kw) -> None:
            super().__init__(**kw)
            self.caidas = 0

        def status(self) -> str:
            self.caidas += 1
            if self.caidas <= 2:
                raise ConnectionResetError("el servidor se murió")
            return super().status()

    s = SondaRota(inmigrate=1, bk4=2, pantalla=3)
    r = m.espera(s, tope=2.0, dormir=False, sosten=0.01)
    assert r["ok"] is True
    assert r["fallos_sonda"] == 2
    assert "ConnectionResetError" in (r["error_sonda"] or "")


def test_mig_ok_no_se_fia_de_completado(tmp_path) -> None:
    """`Status: completed` con el `.mig` borrado: la base no vale (pasó en `humo-snap1`)."""
    m = modulo()
    mig = tmp_path / "estado.mig"
    assert m.mig_ok(mig) is False
    mig.write_bytes(b"\0" * 16)
    assert m.mig_ok(mig) is False
    assert m.mig_ok(mig, minimo=8) is True


def test_un_invitado_que_no_escribe_no_es_un_invitado_vivo() -> None:
    """`running` con la pantalla restaurada y el log sin crecer: la cámara no ejecuta (medido en `r3c`).

    La sesión de `humo-clara-1000` del 13-12-2026 decía `VM status: running`, tenía la cabecera `BK4`,
    brillo 181 (el fotograma guardado) y **17** líneas de log, ninguna de la AE; las seis pulsaciones de
    S2 se perdieron (0 `S2REQ`).  `espera` tiene que decir que no.
    """
    m = modulo()

    class SondaMuda(Sonda):
        def log(self):
            return "qemu-system-arm: info: sony-a6000: stage 1 (loader)\n" * 17

    r = m.espera(SondaMuda(inmigrate=0, bk4=0, pantalla=0), tope=0.3, dormir=False, sosten=0.01)
    assert r["ok"] is False
    assert "escribiendo" in r["motivo"]
    assert r["lineas_nuevas"] == 0


def test_no_espera_240_s_a_un_invitado_mudo() -> None:
    """Sin una línea nueva en `mudo_s` segundos tras el `load`, se sale y se dice: otra sesión, no un tope."""
    m = modulo()

    class SondaMuda(Sonda):
        def log(self):
            return "qemu-system-arm: info: sony-a6000: stage 1 (loader)\n" * 17

    r = m.espera(SondaMuda(inmigrate=0, bk4=0, pantalla=0), tope=30, dormir=False, sosten=0.01, mudo_s=0)
    assert r["ok"] is False
    assert "no escribió ni una línea" in r["motivo"]
    assert r["segundos"] < 5          # no se agotan los 30 s del tope
