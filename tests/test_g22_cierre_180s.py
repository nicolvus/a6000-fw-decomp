"""Cierre de la ventana en vivo visto desde fuera: qué puede quedarse esperando y hacer que `live.py` no termine.

El síntoma medido es «guarda estado pero no termina en 180 s tras /salir»: el `p.wait(180)` de
`lanzador.Emulador.parar` no vuelve porque el proceso de `live.py` sigue vivo. Aquí se reproducen, sin QEMU ni
binarios del equipo, los sitios donde ese proceso puede quedarse: el drenado de la cola AVQ con el reloj de la
LIRO VM dentro, la espera sin plazo al hilo del puente, la parada de QEMU y el `TimeoutExpired` del lanzador.
Las dos pruebas del servidor HTTP comprueban que `/eventos` en vuelo NO bloquea el cierre (los hilos de
peticiones son daemon y `server_close` no los une): esa hipótesis queda descartada y se guarda la propiedad.

Los dobles conservan el coste medido de lo que sustituyen (20 M instrucciones por entrega, `SIGTERM` ignorado)
y los plazos largos se modelan con dobles que responden como si se hubieran agotado, para que la prueba sea
determinista y corta. Con el cierre de 7bac9b2c estas cuatro pruebas fallan; el arreglo debe pasarlas.

Origen: copiada de la revisión independiente `/home/nicolas/h-vibe-revisor-cierre`, commit `d1354086`
(`tests/test_g22_cierre_180s.py`), tal cual: es la suite que el arreglo del cierre debe pasar.
"""
from __future__ import annotations

import queue
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "scripts/gui/harness"


def _live():
    sys.path.insert(0, str(HARNESS))
    import live
    return live


def _lanzador():
    sys.path.insert(0, str(HARNESS))
    import lanzador
    return lanzador


class _Qemu:
    """`Popen` de QEMU sin QEMU: anota si se paró y si se esperó."""

    def __init__(self) -> None:
        self.terminado = self.esperado = False

    def poll(self):
        return None

    def terminate(self) -> None:
        self.terminado = True

    def wait(self, *_a) -> int:
        self.esperado = True
        return 0


class _QemuDuro(_Qemu):
    """QEMU que ignora `SIGTERM` (pasa: el invitado está en una ruta larga del kernel). Solo muere con `kill()`.

    El plazo no se paga: `wait` con plazo responde en el acto como si se hubiera agotado, que es el dato que
    necesita el cierre para escalar. `muere` existe para que una espera sin plazo no cuelgue la suite.
    """

    def __init__(self) -> None:
        super().__init__()
        self.muere, self.matado = threading.Event(), False

    def poll(self):
        return -9 if self.muere.is_set() else None

    def kill(self) -> None:
        self.matado = True
        self.muere.set()

    def wait(self, timeout=None) -> int:
        if self.muere.is_set():
            return -9
        if timeout is None:  # el fallo: esperar sin plazo a un proceso que no muere
            self.muere.wait()
            return -9
        raise subprocess.TimeoutExpired("qemu-falso", timeout)


class _CV:
    """`Condition` mínima de la VM: no hay fotogramas nuevos, así que `wait_for` vuelve pronto con False.

    Es lo que hace el hilo de `/eventos` cuando la pantalla ya no cambia: vuelve cada 15 s a mandar un latido.
    """

    def __enter__(self):
        return self

    def __exit__(self, *_a: object) -> None:
        return None

    def wait_for(self, _pred, timeout: float | None = None) -> bool:
        time.sleep(min(0.05, timeout or 0.05))
        return False


class _Puente:
    """`puente.Puente` con el coste real de una entrega mientras el reloj de la LIRO VM sigue vivo.

    `desde_invitado` hace `_avanza()` = 20 M instrucciones por mensaje: MEDIDO con el av-cam real y mensajes
    reales de una sesión, 0,60 s/mensaje con el reloj en marcha y 0,33 s con el reloj ya parado (HEAD sigue
    avanzando aunque `cierra` haya parado el hilo). Con el reloj parado y sin avanzar, la entrega cuesta lo que
    dos `mem_write` (≈2 ms).
    """

    COSTE = 0.02  # s por mensaje con el reloj vivo (3 % de lo medido, para que la prueba dure segundos)

    def __init__(self) -> None:
        self.fin, self.cerrado = threading.Event(), False
        self.entregas = 0
        self.despues: list[str] = []
        self.reloj_parado_en: float | None = None

    def desde_invitado(self, linea: str) -> None:
        if self.cerrado:
            self.despues.append(linea)
        if not self.fin.is_set():
            time.sleep(self.COSTE)
        self.entregas += 1

    def cabecera_desde_invitado(self, linea: str) -> None:
        pass

    def para_reloj(self) -> None:
        self.reloj_parado_en = self.reloj_parado_en if self.reloj_parado_en else time.monotonic()
        self.fin.set()

    def cierra(self) -> None:
        self.cerrado = True
        self.fin.set()


class _ListoQueNunca:
    """`puente_listo` que no se pone nunca (la LIRO VM se quedó en `arranca()`): cuenta lo que se le pidió esperar
    y vuelve en 0,2 s, para no pagar el `wait(60)` real dentro de la prueba."""

    def __init__(self) -> None:
        self.pedidos: list[float | None] = []

    def set(self) -> None:  # la firma que usa `Vm.arranca_puente`
        pass

    def is_set(self) -> bool:
        return False

    def wait(self, timeout: float | None = None) -> bool:
        self.pedidos.append(timeout)
        time.sleep(min(0.2, timeout) if timeout else 0.2)
        return False


def _vm_de_cierre(live, ordenes: int = 0, qemu=None):
    """`Vm` en el momento del cierre: pantalla ya pintada, QEMU vivo y `ordenes` mensajes AVQ sin entregar."""
    vm = live.Vm.__new__(live.Vm)
    vm.restaurado, vm.seq = True, 1
    vm.captura = SimpleNamespace(grabando=False, estado=lambda: {"grabando": False, "segundos": 0, "ultimo": None, "aviso": ""},
                                 video_para=lambda: "")
    vm.p = qemu or _Qemu()
    vm.guardadas = 0

    def guardar() -> str:
        vm.guardadas += 1
        return "estado guardado"

    vm.guardar = guardar
    vm.puente, vm.hilo_avq = None, None
    vm.puente_listo = threading.Event()
    vm.puente_listo.set()
    vm.avq_cola = queue.Queue()
    for i in range(ordenes):
        vm.avq_cola.put(("AVQ", f"56000f 8 cab00000000000000000000000 cue{i}"))
    return vm


def _vm_http(live, ordenes: int = 0):
    """`Vm` que además tiene lo que leen `/eventos` y `/estado` del servidor real."""
    vm = _vm_de_cierre(live, ordenes)
    vm.cv, vm.png, vm.fps, vm.coste = _CV(), b"", 0.0, ""
    vm.red, vm.t0 = {}, time.time()
    vm.listas = vm.listas_total = 0
    vm.opacos = 0.0
    return vm


def _main_de_prueba(live, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, vm, crea_servidor=None) -> None:
    """`main()` con `Vm` y `servidor` falsos: ejercita el cierre real, sin QEMU ni puerto fijo."""
    monkeypatch.setenv("LIVE_REINTENTOS", "0")
    monkeypatch.setattr(live, "avcam_disponible", lambda: True)
    monkeypatch.setattr(live, "Vm", lambda *_a, **_k: vm)
    monkeypatch.setattr(live, "servidor", crea_servidor or (lambda *_a, **_k: nullcontext(
        SimpleNamespace(serve_forever=lambda: None, shutdown=lambda: None))))
    monkeypatch.setattr(sys, "argv", ["live.py", str(tmp_path / "work")])
    previos = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        live.main()
    finally:
        for s, h in previos.items():
            signal.signal(s, h)


def _abre_eventos(puerto: int) -> socket.socket:
    """Abre `/eventos` como la pestaña del navegador y no la cierra: el hilo del SSE sigue dentro del bucle."""
    s = socket.create_connection(("127.0.0.1", puerto), timeout=5)
    s.sendall(b"GET /eventos HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
    assert b"200" in s.recv(256)  # el hilo ya está atendiendo la petición
    return s


def _post(puerto: int, ruta: str) -> bytes:
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read()
    except urllib.error.URLError:
        return b""


def test_el_cierre_no_espera_a_un_eventos_en_vuelo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`/salir` con la pestaña en vivo abierta (`/eventos` en vuelo) sí termina: el cierre llega a guardar y a
    parar QEMU aunque el SSE siga conectado.

    `ThreadingMixIn.server_close` hace `self._threads.join()`, pero `_Threads.append` ignora los hilos daemon y
    `ThreadingHTTPServer.daemon_threads` es True (medido en el intérprete de la suite): el `/eventos` no se une.
    Esta prueba guarda esa propiedad; el cierre no puede empezar a depender de que la pestaña se cierre.
    """
    live = _live()
    vm = _vm_http(live)
    srv = live.servidor(vm, 0)
    puerto = srv.server_address[1]
    navegador: dict = {}

    def pide_salir() -> None:
        navegador["socket"] = _abre_eventos(puerto)
        navegador["recibido"] = _post(puerto, "/salir")
        navegador["socket"].settimeout(1)
        try:
            navegador["latido"] = navegador["socket"].recv(64)  # el hilo sigue vivo: otro latido
        except OSError:  # el cierre ya cerró la conexión: no es el objeto de la prueba
            navegador["latido"] = b""

    hilo = threading.Thread(target=pide_salir, daemon=True)
    hilo.start()

    def cierra_pestana() -> None:
        if navegador.get("socket"):
            navegador["socket"].close()

    vigilante = threading.Timer(6.0, cierra_pestana)
    vigilante.daemon = True
    vigilante.start()
    t0 = time.monotonic()
    try:
        _main_de_prueba(live, monkeypatch, tmp_path, vm, lambda *_a: srv)
        transcurrido = time.monotonic() - t0
    finally:
        vigilante.cancel()
        if navegador.get("socket"):
            navegador["socket"].close()
        hilo.join(5)
    assert navegador.get("recibido") == b"saliendo"
    assert transcurrido < 3.0, (
        f"live.py tardó {transcurrido:.1f} s en salir: el cierre espera al /eventos en vuelo "
        "(server_close une los hilos de las peticiones)")


def test_server_close_no_espera_a_un_eventos_en_vuelo() -> None:
    """El mecanismo, aislado: con un `/eventos` abierto, `server_close()` vuelve igual (el hilo es daemon)."""
    live = _live()
    srv = live.servidor(_vm_http(live), 0)
    servir = threading.Thread(target=srv.serve_forever, daemon=True)
    servir.start()
    cliente = _abre_eventos(srv.server_address[1])
    cerrado = threading.Event()

    def cierra() -> None:
        srv.server_close()
        cerrado.set()

    try:
        srv.shutdown()
        threading.Thread(target=cierra, daemon=True).start()
        assert cerrado.wait(2.0), "server_close no vuelve mientras un /eventos sigue abierto (el hilo se está uniendo)"
    finally:
        cliente.close()
        cerrado.wait(5)
        if not cerrado.is_set():
            srv.server_close()


def test_el_cierre_no_paga_20_millones_de_instrucciones_por_cada_avq_pendiente(tmp_path: Path,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """Con la cola AVQ cargada, el consumidor la drena con el reloj de la LIRO VM todavía dentro: cada mensaje
    avanza 20 M instrucciones (≈0,4 s medido) y compite por el cerrojo con el reloj, que avanza 20 M más cada
    20 ms. El `join()` del cierre no tiene plazo, así que con ≈450 mensajes pendientes no se sale en 180 s.

    El mensaje pendiente se puede entregar sin avanzar la VM: no se pierde nada y el cierre deja de pagarlo.
    """
    live = _live()
    puente = _Puente()
    vm = _vm_de_cierre(live, ordenes=200)
    vm.puente = puente
    vm.hilo_avq = threading.Thread(target=vm.avq_hilo, args=(vm.avq_cola, puente), daemon=True)
    vm.hilo_avq.start()
    t0 = time.monotonic()
    _main_de_prueba(live, monkeypatch, tmp_path, vm)
    transcurrido = time.monotonic() - t0
    assert puente.entregas == 200 and puente.despues == []  # se entrega todo, y antes de cerrar
    assert transcurrido < 1.0, (
        f"el cierre tardó {transcurrido:.1f} s con 200 AVQ pendientes ({puente.entregas} entregados): "
        "el drenado se paga a 20 M instrucciones por mensaje")


def test_el_cierre_no_espera_sin_plazo_a_un_puente_que_no_arranca(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Si la LIRO VM se queda en `arranca()` (Unicorn lento, colgado o con la caché de colas rota), el hilo del
    puente nunca llega a consumir la cola: el `join()` sin plazo del cierre no vuelve nunca y `live.py` no
    termina. Un cierre que no ocurre si el puente nunca arranca es un fallo, no un caso raro.

    Presupuesto: 10 s (el arranque de la LIRO VM son 3–6 s en la doc). El vigilante suelta el hilo a los 12 s
    para que la prueba termine aunque el cierre no acote.
    """
    live = _live()
    vm = _vm_de_cierre(live, ordenes=1)
    vm.puente_listo = _ListoQueNunca()
    suelta = threading.Event()

    def arranca_colgado() -> None:  # lo que hace `arranca_puente`, pero la LIRO VM no acaba de arrancar
        suelta.wait()

    vm.hilo_avq = threading.Thread(target=arranca_colgado, daemon=True)
    vm.hilo_avq.start()
    vigilante = threading.Timer(12.0, suelta.set)
    vigilante.daemon = True
    vigilante.start()
    t0 = time.monotonic()
    try:
        _main_de_prueba(live, monkeypatch, tmp_path, vm)
        transcurrido = time.monotonic() - t0
    finally:
        vigilante.cancel()
        suelta.set()
    assert transcurrido < 10.0, (
        f"el cierre esperó {transcurrido:.1f} s a un hilo del puente que no arranca: el `join()` no tiene plazo")


def test_un_qemu_que_ignora_sigterm_no_sobrevive_al_cierre(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`p.terminate()` y `p.wait()` sin plazo: si QEMU no muere con SIGTERM, `live.py` se queda esperándolo para
    siempre (y QEMU, vivo, se come el 2 GiB de RAM del perfil). Hay que acotar la espera, escalar a `kill()` y
    decirlo en el log; el código de salida no puede quedar en «no sé».
    """
    live = _live()
    qemu = _QemuDuro()
    vm = _vm_de_cierre(live, qemu=qemu)
    vigilante = threading.Timer(3.0, qemu.muere.set)  # solo por si el cierre no acota: la prueba no se cuelga
    vigilante.daemon = True
    vigilante.start()
    t0 = time.monotonic()
    try:
        _main_de_prueba(live, monkeypatch, tmp_path, vm)
        transcurrido = time.monotonic() - t0
    finally:
        vigilante.cancel()
    assert qemu.terminado and qemu.matado, "el cierre dejó QEMU vivo: no se escaló de SIGTERM a SIGKILL"
    assert transcurrido < 1.0, f"el cierre tardó {transcurrido:.1f} s en parar QEMU: espera sin plazo"


def test_el_cierre_escribe_cuanto_tardo_cada_fase(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                 capsys: pytest.CaptureFixture[str]) -> None:
    """Sin números por fase no hay diagnóstico: los dos ciclos que fallaron no dejaron ni una línea que dijera en
    qué se fueron los 180 s (¿el guardado?, ¿la cola?, ¿QEMU?), y por eso (a) y (b) son conjeturas.

    El cierre tiene que dejar por escrito las fases con sus segundos: guardado, parada de QEMU y drenado de la
    cola (con cuántos mensajes había). El texto es libre; los números no.
    """
    live = _live()
    puente = _Puente()
    vm = _vm_de_cierre(live, ordenes=5)
    vm.puente = puente
    vm.hilo_avq = threading.Thread(target=vm.avq_hilo, args=(vm.avq_cola, puente), daemon=True)
    vm.hilo_avq.start()
    _main_de_prueba(live, monkeypatch, tmp_path, vm)
    salida = capsys.readouterr().out
    fases = [ln for ln in salida.splitlines() if re.search(r"\d+(?:[.,]\d+)?\s*s\b", ln)]
    assert fases, f"el cierre no escribió ninguna fase con sus segundos; salida: {salida!r}"
    assert any("cola" in ln.lower() or "avq" in ln.lower() for ln in fases), f"falta la fase del drenado: {fases!r}"


def test_un_clip_que_falla_no_deja_qemu_vivo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`video_para()` lanzando (SD llena, ffmpeg muerto) se saltaba `terminate()`/`wait()`: QEMU vivo y el error
    perdido. El cierre limpia siempre y conserva la excepción."""
    live = _live()
    vm = _vm_de_cierre(live)
    def video_para() -> str:
        raise OSError("SD llena")

    vm.captura = SimpleNamespace(grabando=True, estado=dict, video_para=video_para)

    with pytest.raises(OSError, match="SD llena"):
        _main_de_prueba(live, monkeypatch, tmp_path, vm)
    assert vm.p.terminado and vm.p.esperado, "QEMU quedó vivo tras fallar el cierre del clip"


def test_dos_salir_guardan_una_vez_y_no_cuelgan_el_cierre(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`/salir` es idempotente: dos peticiones (doble clic, reintento del lanzador) no guardan dos veces, no
    hacen dos `join` del mismo hilo y no se quedan esperando a la segunda.
    """
    live = _live()
    vm = _vm_http(live)
    srv = live.servidor(vm, 0)
    puerto = srv.server_address[1]
    respuestas: list[bytes] = []

    def dos_veces() -> None:
        hilos = [threading.Thread(target=lambda: respuestas.append(_post(puerto, "/salir"))) for _ in range(2)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(10)

    threading.Thread(target=dos_veces, daemon=True).start()
    t0 = time.monotonic()
    _main_de_prueba(live, monkeypatch, tmp_path, vm, lambda *_a: srv)
    transcurrido = time.monotonic() - t0
    assert vm.guardadas == 1, f"se guardó {vm.guardadas} veces con dos /salir"
    assert transcurrido < 5.0, f"el cierre tardó {transcurrido:.1f} s con dos /salir"


def test_el_cierre_sin_puente_no_pierde_ni_espera_la_sentinela(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """El puente no arrancó (`puente_error`): no hay consumidor, la cola tiene mensajes y `Vm.puente` es None.
    El cierre mete su `None` en una cola que ya nadie lee y no puede quedarse esperando ni reventar.
    """
    live = _live()
    vm = _vm_de_cierre(live, ordenes=50)
    vm.puente_listo = threading.Event()
    vm.puente_listo.set()  # `arranca_puente` marcó listo aunque fallara; `puente` se queda None
    termino: list[bool] = []

    def consumidor_muerto() -> None:  # el hilo existió y murió al fallar el arranque del puente
        termino.append(True)

    vm.hilo_avq = threading.Thread(target=consumidor_muerto)
    vm.hilo_avq.start()
    vm.hilo_avq.join()
    t0 = time.monotonic()
    _main_de_prueba(live, monkeypatch, tmp_path, vm)
    transcurrido = time.monotonic() - t0
    assert termino == [True]
    assert transcurrido < 1.0, f"el cierre tardó {transcurrido:.1f} s sin puente"


class _Hijo:
    """`Popen` de `live.py` visto por el lanzador: ignora SIGTERM; solo muere con `kill()`."""

    def __init__(self, muere_con_sigkill: bool = True) -> None:
        self.vivo = True
        self.terminado = self.matado = False
        self.sigkills = muere_con_sigkill
        self.returncode: int | None = None

    def poll(self):
        return None if self.vivo else self.returncode

    def terminate(self) -> None:
        self.terminado = True  # SIGTERM: el cierre de live.py puede tenerlo secuestrado

    def kill(self) -> None:
        self.matado = True
        if self.sigkills:
            self.vivo, self.returncode = False, -9

    def wait(self, timeout=None) -> int:
        if not self.vivo:
            return self.returncode or 0
        raise subprocess.TimeoutExpired("live.py-falso", timeout)


def test_el_lanzador_informa_si_la_vm_no_se_para(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`parar()` de `lanzador.py`: `/salir`, `wait(180)`, `terminate()`, `wait(30)` y, si tampoco muere, hoy sale
    un `TimeoutExpired` sin capturar (500 en la página) con el proceso todavía vivo y `t0` sin limpiar.

    Lo exigible: no lanzar, escalar a `kill()` y devolver qué pasó.
    """
    lanzador = _lanzador()
    emu = lanzador.Emulador(tmp_path / "work", tmp_path / "config.json", 0, 1, "sony")  # puerto 1: nadie escucha
    hijo = _Hijo()
    emu.p, emu.t0 = hijo, time.monotonic()
    assert emu.corriendo()
    salida = emu.parar()
    assert hijo.terminado and hijo.matado, "el lanzador no escaló a SIGKILL: el proceso queda vivo"
    assert isinstance(salida, str) and salida.strip(), "`parar()` debe decir qué pasó, no solo devolver un estado"
    assert "no" in salida.lower() or "sigkill" in salida.lower(), salida
    assert not emu.corriendo() and emu.t0 is None
