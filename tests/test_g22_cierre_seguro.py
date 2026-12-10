"""Regresiones del consumidor AVQ y limpieza de cierre, sin QEMU ni firmware ejecutado.
Los AVQ válidos sin cuerpo se verifican en test_avcam_puente.py. La atribución del SIGSEGV
a este hilo sigue siendo INFERENCIA.
"""
from __future__ import annotations

import errno
import queue
import re
import signal
import socket
import sys
import threading
import time
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "scripts/gui/harness"
sys.path.insert(0, str(ROOT / "scripts/gui/avcam"))  # `puente` real en la regresión del reloj (salta si falta unicorn)


def _live():
    sys.path.insert(0, str(HARNESS))
    import live
    return live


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


class _Puente:
    """`puente.Puente` falso: 20 ms «dentro de Unicorn» por entrega y anota lo que llega después de `cierra()`."""

    abierto = True

    def __init__(self) -> None:
        self.despues: list[str] = []
        self.entregas = 0
        self.cierra_en: float | None = None

    def desde_invitado(self, linea: str) -> None:
        if not self.abierto:
            self.despues.append(linea)
        self.entregas += 1
        time.sleep(0.02)

    def cabecera_desde_invitado(self, linea: str) -> None:
        pass

    def cierra(self) -> None:
        self.cierra_en = time.monotonic()
        self.abierto = False


def _vm_de_cierre(live, guardar, ordenes: int):
    """`Vm` de un cierre: estado ya pintado, QEMU vivo, `puente`/`hilo_avq` los pone cada prueba."""
    vm = live.Vm.__new__(live.Vm)
    vm.restaurado, vm.seq = True, 1
    vm.captura = SimpleNamespace(grabando=False)
    vm.p = _Qemu()
    vm.guardar = guardar
    vm.puente, vm.hilo_avq = None, None
    vm.puente_listo = threading.Event()
    vm.avq_cola = queue.Queue()
    for i in range(ordenes):
        vm.avq_cola.put(("AVQ", f"56000f 8 cab cuerpo{i}"))
    return vm


def _main_de_prueba(live, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, vm, crea_servidor=None) -> None:
    """`main()` con `Vm` y `servidor` falsos: ejercita el cierre real, sin QEMU ni puerto."""
    monkeypatch.setenv("LIVE_REINTENTOS", "0")
    monkeypatch.setattr(live, "avcam_disponible", lambda: True)
    monkeypatch.setattr(live, "Vm", lambda *_a, **_k: vm)
    monkeypatch.setattr(live, "servidor", crea_servidor or (lambda *_a, **_k: nullcontext(SimpleNamespace(serve_forever=lambda: None, shutdown=lambda: None))))
    monkeypatch.setattr(sys, "argv", ["live.py", str(tmp_path / "work")])
    previos = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        live.main()
    finally:
        for s, h in previos.items():
            signal.signal(s, h)


def test_un_mensaje_sin_cuerpo_no_mata_el_hilo_del_puente() -> None:
    """Un mensaje de tamaño no nulo sin cuerpo se descarta y la siguiente orden se entrega."""
    live = _live()
    visto: list[str] = []

    class Puente:  # los 4 campos obligatorios de `puente.Puente.desde_invitado`
        def desde_invitado(self, linea: str) -> None:
            qs, _tam, _cab, _cuerpo = linea.split()
            visto.append(qs)

        def cabecera_desde_invitado(self, linea: str) -> None:
            pass

    v = live.Vm.__new__(live.Vm)
    cola: queue.Queue = queue.Queue()
    threading.Thread(target=v.avq_hilo, args=(cola, Puente()), daemon=True).start()
    cola.put(("AVQ", "30001 1 000000000000000000000000 "))
    cola.put(("AVQ", "56000f 8 cab cuerpo"))
    t0 = time.time()
    while not visto and time.time() - t0 < 5:
        time.sleep(0.02)
    cola.put(None)  # fin del hilo, como en el cierre
    assert visto == ["56000f"]


def test_el_cierre_para_el_hilo_del_puente_antes_de_cerrarlo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """El cierre guarda, termina QEMU y deja el `Puente` cerrado de último: ninguna orden entra después de `cierra()`."""
    live = _live()
    puente = _Puente()
    vm = _vm_de_cierre(live, lambda: "estado guardado", ordenes=5)
    vm.puente, vm.puente_listo = puente, threading.Event()
    vm.puente_listo.set()
    vm.hilo_avq = threading.Thread(target=vm.avq_hilo, args=(vm.avq_cola, puente), daemon=True)
    vm.hilo_avq.start()
    _main_de_prueba(live, monkeypatch, tmp_path, vm)
    assert vm.p.terminado and vm.p.esperado  # QEMU se para igualmente
    assert puente.despues == [] and puente.entregas == 5  # las 5 órdenes se entregaron antes de cerrar
    assert not vm.hilo_avq.is_alive()  # el hilo ya no está dentro de Unicorn al salir


def test_el_cierre_espera_al_puente_que_aun_estaba_arrancando(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """La LIRO VM tarda (3–5 s en la doc): si el cierre llega antes, espera a que arranque, entrega lo pendiente y cierra después."""
    live = _live()
    puente = _Puente()
    vm = _vm_de_cierre(live, lambda: "estado guardado", ordenes=1)

    def arranca_lento() -> None:  # lo que hace `arranca_puente`: cargar la VM y pasar a entregar en este mismo hilo
        time.sleep(0.3)
        vm.puente = puente
        vm.puente_listo.set()
        vm.avq_hilo(vm.avq_cola, puente)

    vm.hilo_avq = threading.Thread(target=arranca_lento, daemon=True)
    vm.hilo_avq.start()
    assert vm.puente is None  # aún arrancando
    t0 = time.monotonic()
    _main_de_prueba(live, monkeypatch, tmp_path, vm)
    assert puente.cierra_en is not None and puente.cierra_en - t0 >= 0.3  # el cierre esperó al arranque
    assert puente.despues == [] and puente.entregas == 1  # la orden pendiente entró antes de cerrar
    assert not vm.hilo_avq.is_alive()


def test_el_cierre_limpia_aunque_falle_el_guardado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Un `guardar()` que lanza no puede saltarse la limpieza: QEMU se para, el puente se cierra y el error sale (no se oculta)."""
    live = _live()
    puente = _Puente()

    def guardar() -> str:
        raise OSError("monitor de QEMU caído")

    vm = _vm_de_cierre(live, guardar, ordenes=2)
    vm.puente, vm.puente_listo = puente, threading.Event()
    vm.puente_listo.set()
    vm.hilo_avq = threading.Thread(target=vm.avq_hilo, args=(vm.avq_cola, puente), daemon=True)
    vm.hilo_avq.start()
    with pytest.raises(OSError, match="monitor de QEMU caído"):
        _main_de_prueba(live, monkeypatch, tmp_path, vm)
    assert vm.p.terminado and vm.p.esperado  # QEMU se paró igualmente
    assert puente.cierra_en is not None and puente.despues == []  # y el puente se cerró sin entregas posteriores
    assert not vm.hilo_avq.is_alive()



def test_puerto_ocupado_no_deja_vm_ni_puente_vivos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    live = _live()
    original = live.servidor
    vm = _vm_de_cierre(live, lambda: "estado guardado", 0)
    puente = _Puente()
    vm.puente = puente
    vm.puente_listo.set()
    vm.hilo_avq = threading.Thread(target=vm.avq_hilo, args=(vm.avq_cola, puente), daemon=True)
    vm.hilo_avq.start()
    try:
        with socket.socket() as ocupado:
            ocupado.bind(("127.0.0.1", 0))
            ocupado.listen()
            puerto = ocupado.getsockname()[1]
            with pytest.raises(OSError) as error:
                _main_de_prueba(live, monkeypatch, tmp_path, vm, lambda v, _p: original(v, puerto))
            assert error.value.errno == errno.EADDRINUSE
        assert vm.p.terminado and vm.p.esperado
        assert not vm.hilo_avq.is_alive()
        assert puente.cierra_en is not None
    finally:
        if vm.hilo_avq.is_alive():
            vm.avq_cola.put(None)
            vm.hilo_avq.join(2)


def test_servidor_http_falla_y_libera_socket_y_vm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    live = _live()
    vm = _vm_de_cierre(live, lambda: "estado guardado", 0)
    vm.puente_listo.set()
    srv = live.servidor(vm, 0)
    fallo = RuntimeError("no arrancó HTTP")

    def falla() -> None:
        raise fallo

    monkeypatch.setattr(srv, "serve_forever", falla)
    try:
        with pytest.raises(RuntimeError) as error:
            _main_de_prueba(live, monkeypatch, tmp_path, vm, lambda *_a: srv)
        assert error.value is fallo
        assert vm.p.terminado and vm.p.esperado
        assert srv.fileno() == -1
    finally:
        srv.server_close()


def test_puente_frio_falla_y_recolecta_qemu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    live = _live()
    qemu = _Qemu()
    fallo = RuntimeError("falló arranque frío del puente")

    class PuenteRoto:
        def __init__(self, *_a) -> None:
            raise fallo

    mod = SimpleNamespace(Puente=PuenteRoto, colas_avcam=lambda _r: [0x30001])
    monkeypatch.setitem(sys.modules, "puente", mod)
    monkeypatch.setattr(live, "construye_shimenv", lambda _tarjeta: "")
    monkeypatch.setattr(live, "huella", lambda *_a: "firma")
    imagen = tmp_path / "initrd.gz"
    imagen.write_bytes(b"initrd falso")
    monkeypatch.setattr(live.run, "build_initrd", lambda *_a: imagen)
    monkeypatch.setattr(live.run, "qemu_cmd", lambda *_a: ["qemu-falso"])
    monkeypatch.setattr(live.subprocess, "Popen", lambda *_a, **_k: qemu)
    with pytest.raises(RuntimeError) as error:
        live.Vm(tmp_path / "work", "", "frio", None, True, False, False, "")
    assert error.value is fallo
    assert qemu.terminado and qemu.esperado



def _puente_con_reloj_real(monkeypatch: pytest.MonkeyPatch, visto: list[tuple[str, bool]]):
    """`Puente` de producción con la LIRO VM doblada (`L.planifica`/`L.entrega`), sin Unicorn ni firmware: el
    cerrojo, el hilo del reloj y `desde_invitado` son los reales, que es donde se atasca el cierre."""
    p = pytest.importorskip("puente")

    class _Uc:  # `_saca` lee el encabezado del anillo del invitado y `desde_invitado` escribe el mensaje
        @staticmethod
        def mem_read(_dir: int, tam: int) -> bytes:
            return bytes(tam)

        @staticmethod
        def mem_write(_dir: int, _datos: bytes) -> None:
            pass

    class _VmLiro:  # solo lo que tocan `_avanza`, `_saca` y `desde_invitado`
        uc, t, limite, heap, bloques, salida_ext, msz = _Uc(), 0.0, 0.0, 0, {}, [], {}

        def malloc(self, _n: int) -> int:
            return 0x50000000

    pu = p.Puente.__new__(p.Puente)
    pu.enviar, pu.registro, pu.ae, pu.escala = (lambda _d: None), None, None, 1.0
    pu.vm = _VmLiro()
    pu.cerrojo, pu.fin = threading.RLock(), threading.Event()
    pu.visto = pu.n_in = pu.n_out = pu.t_heap = 0
    pu.hdr_env, pu.t_real0, pu.t_virt0 = None, 0.0, 0.0

    def planifica(_vm, _pasos: int) -> None:  # un avance son 20 M instrucciones: 0,6 s medidos con el av-cam real
        visto.append(("avance", pu.fin.is_set()))
        time.sleep(0.01)

    def entrega(_vm, _q: int, _m: int) -> None:  # una orden llega a av-cam: ¿el reloj ya estaba parado?
        visto.append(("entrega", pu.fin.is_set()))

    monkeypatch.setattr(p.L, "planifica", planifica)
    monkeypatch.setattr(p.L, "entrega", entrega)
    pu.hilo = threading.Thread(target=pu._reloj, daemon=True)
    pu.hilo.start()
    return pu


class _ColaDeCierre(queue.Queue):
    """Cola real del invitado: abre `entra` cuando el cierre mete el centinela, que es cuando empieza el drenado."""

    def __init__(self, entra: threading.Event) -> None:
        super().__init__()
        self.entra = entra

    def put(self, item, *args, **kwargs):
        super().put(item, *args, **kwargs)
        if item is None:
            self.entra.set()


def test_el_cierre_para_el_reloj_antes_de_drenar_el_backlog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Con el reloj vivo, cada AVQ del backlog avanza la LIRO VM 20 M instrucciones (≈0,6 s medidos) y compite por
    el cerrojo: N mensajes costaban N × eso, sin tope de cola, y el lanzador mataba a los 180 s. El cierre debe
    parar el reloj ANTES de drenar y entregar el backlog entero sin avanzar la LIRO VM."""
    live = _live()
    ordenes = 12
    visto: list[tuple[str, bool]] = []
    puente = _puente_con_reloj_real(monkeypatch, visto)
    entra, drenando = threading.Event(), threading.Event()
    real = puente.desde_invitado

    def desde_invitado(linea: str) -> None:  # el invitado entrega dentro del cierre: hasta el centinela no entra nada
        assert entra.wait(5), "el cierre no llegó a drenar"
        drenando.set()
        real(linea)

    puente.desde_invitado = desde_invitado  # type: ignore[method-assign]
    vm = _vm_de_cierre(live, lambda: "estado guardado", ordenes=0)
    vm.avq_cola = _ColaDeCierre(entra)
    for i in range(ordenes):  # AVQ con cuerpo hexadecimal válido: `desde_invitado` es el real
        vm.avq_cola.put(("AVQ", f"56000f 8 {'00' * 12} {i:016x}"))
    vm.puente, vm.puente_listo = puente, threading.Event()
    vm.puente_listo.set()
    vm.hilo_avq = threading.Thread(target=vm.avq_hilo, args=(vm.avq_cola, puente), daemon=True)
    vm.hilo_avq.start()
    _main_de_prueba(live, monkeypatch, tmp_path, vm)  # cierre real de main(), sin QEMU ni puerto

    assert puente.n_in == ordenes  # el backlog entra entero: no se descarta ni se sale a la fuerza
    assert [c for clase, c in visto if clase == "entrega"] == [True] * ordenes  # el reloj ya estaba parado al drenar
    assert [c for clase, c in visto if clase == "avance"] == []  # drenar no avanza la LIRO VM: coste acotado
    assert not vm.hilo_avq.is_alive() and not puente.hilo.is_alive()  # consumidor y reloj fuera al terminar


def test_el_cierre_total_no_incluye_el_tiempo_de_sesion(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                       capsys: pytest.CaptureFixture[str]) -> None:
    """«cierre total» mide el cierre, no la sesión: con un servidor que sirve 2 s, el total tiene que ser la suma de
    las fases. Medido en el ciclo c1: fases 0,0 + 7,4 + 0,0 + 0,0 s y «cierre total en 267,9 s» (incluía la sesión)."""
    live = _live()
    vm = _vm_de_cierre(live, lambda: "estado guardado", ordenes=0)
    vm.puente_listo.set()
    sesion = 2.0
    srv = SimpleNamespace(serve_forever=lambda: time.sleep(sesion), shutdown=lambda: None)
    _main_de_prueba(live, monkeypatch, tmp_path, vm, lambda *_a, **_k: nullcontext(srv))

    fases = {m.group(1): float(m.group(2)) for m in
             (re.match(r"cierre: (.+?) en (\d+(?:\.\d+)?) s", ln) for ln in capsys.readouterr().out.splitlines()) if m}
    assert "cierre total" in fases, f"el cierre no escribió su total: {fases}"
    suma = sum(s for nombre, s in fases.items() if nombre != "cierre total")
    assert fases["cierre total"] == pytest.approx(suma, abs=0.5), (
        f"«cierre total» ({fases['cierre total']} s) no es la suma de las fases ({suma:.1f} s)")
    assert fases["cierre total"] < sesion, f"«cierre total» ({fases['cierre total']} s) incluye la sesión ({sesion} s)"
