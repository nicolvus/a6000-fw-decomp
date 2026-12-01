"""EMU-WBI-100 tema 19 — estrictez y diagnóstico del emulador.

Comprueba, sin arrancar QEMU, que:

1. `scripts/emu/maquina/119-estrictez.patch` trae los cinco ficheros y su `tools/traza.py` es Python válido.
2. Una condición **fatal medida en la cámara** (CAM-418, 4.20: `add_off_factor: 0x13` → `check 0x1` → `0x1d` →
   `setting SUS_ERROR`) también lo es para el emulador: el veredicto sale FALLO con los bytes reales del volcado.
3. El mismo veredicto con la cámara sana (4.11) no da ninguna condición fatal.
4. El volcado del emulador de hoy no trae `EV OFF` y el detector lo marca como divergencia (no lo inventa).
5. La detección del watchdog (warn_report del modelo) y de `pm.sus_error` en RAM son fatales.
6. La lectura por el monitor de QEMU usa **solo** `pmemsave`: un servidor HMP falso comprueba que no se escribe
   nada en el invitado y que las direcciones son las del cmdline (`boottime`, `klog`).
7. Sin `-M trazas=`/`estricto=` el modelo no cambia: la traza es nop y la trampa de MMIO no se crea.

Evidencia de los volcados: `analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt:229-332`
(cámara que se apaga) y `analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt` (cámara sana).
"""
from __future__ import annotations

import importlib.util
import re
import socket
import struct
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/119-estrictez.patch"
CAM420 = ROOT / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628"
CAM411 = ROOT / "analysis/camera-dumps/20261128-reanudacion-normal"
EMU420 = Path.home() / ".cache/a6000-emu/completo/arnes/bt420"


def _secciones() -> dict[str, str]:
    """Reconstruye el fichero *resultante* de cada sección del parche: `b/<ruta>` → contenido nuevo."""
    out: dict[str, list[str]] = {}
    actual = None
    for linea in PARCHE.read_text().splitlines(keepends=True):
        if linea.startswith("--- "):
            actual = None                       # cabecera de fichero: la siguiente +++ abre sección
        elif linea.startswith("+++ "):
            actual = linea[4:].split("\t")[0].strip().removeprefix("b/")
            out[actual] = []
        elif actual is None or linea.startswith("@@"):
            continue
        elif linea.startswith("+"):
            out[actual].append(linea[1:])
        elif linea.startswith(" "):
            out[actual].append(linea[1:])       # contexto: ya está en el fichero de origen
    return {k: "".join(v) for k, v in out.items()}


@pytest.fixture(scope="module")
def traza():
    """El `tools/traza.py` que entrega el parche, importado como módulo."""
    secciones = _secciones()
    assert "tools/traza.py" in secciones, "el parche debe traer tools/traza.py"
    fuente = secciones["tools/traza.py"]
    compile(fuente, "traza.py", "exec")          # el entregable tiene que ser Python válido
    destino = ROOT / "tests" / "_t19_traza.py"
    destino.write_text(fuente)
    try:
        espec = importlib.util.spec_from_file_location("traza_t19", destino)
        modulo = importlib.util.module_from_spec(espec)
        sys.modules["traza_t19"] = modulo
        espec.loader.exec_module(modulo)
        yield modulo
    finally:
        destino.unlink(missing_ok=True)


def _veredicto(traza, **kw):
    """Ejecuta `traza.py veredicto` con las fuentes dadas y devuelve (código, texto)."""
    import argparse

    campos = {"socket": None, "sesion": None, "bt": None, "kl": None, "alog": None, "handoff": None,
              "sus_error": None, "maquina": None, "qemu_log": None}
    campos.update(kw)
    x = argparse.Namespace(**campos)
    fuentes, maquina, qlog, sus_error, hay = traza.fuentes_de(x)
    d = traza.diagnostico(fuentes, maquina, qlog, sus_error, hay)
    return d.codigo(), d


# --- 1. el parche ------------------------------------------------------------

def test_parche_completo_y_aplicable():
    secciones = _secciones()
    assert set(secciones) == {"qemu/hw/arm/sony_a6000.c", "qemu/hw/timer/cxd4115_timer.c",
                              "qemu/hw/misc/cxd90014_sysctl.c", "qemu/include/hw/arm/a6k_traza.h",
                              "tools/traza.py"}
    # Las dos propiedades nuevas y las dos condiciones fatales que el modelo detecta.
    arm = secciones["qemu/hw/arm/sony_a6000.c"]
    for aguja in ('"trazas"', '"estricto"', "a6k_traza(", "A6K_TRAMPA_BASE", "a6k_trampa_anota"):
        assert aguja in arm, aguja
    assert 'a6k_traza("wdt"' in secciones["qemu/hw/timer/cxd4115_timer.c"]
    assert 'a6k_traza("reset_soc"' in secciones["qemu/hw/misc/cxd90014_sysctl.c"]


# --- 2 y 3. la condición fatal de la cámara ---------------------------------

@pytest.mark.skipif(not (CAM420 / "bt.bin").is_file(), reason="falta el volcado de la cámara 4.20")
def test_camara_420_fatal(traza):
    codigo, d = _veredicto(traza, bt=CAM420 / "bt.bin", kl=CAM420 / "kl.bin", sus_error=1)
    assert codigo == 1, "la cámara que se apaga tiene que salir FALLO"
    reglas = {f["regla"] for f in d.fatal}
    assert {"sus_error_marca", "sus_error_ram"} <= reglas
    # La cadena medida en cámara, en orden, decodificada de los bytes del anillo.
    tipos = [e.tipo for e in d.timeline]
    assert "off_otros" in tipos and "off_factor" in tipos and "inact_app" in tipos
    factores = [e.dato for e in d.timeline if e.tipo == "off_factor"]
    assert "0x13" in factores and "0x1d" in factores
    assert any("by check: 0x1" in e.texto for e in d.timeline if e.tipo == "inact_app")
    assert tipos.index("inact_app") > tipos.index("off_factor"), "0x13 antes de check 0x1, como en cámara"


@pytest.mark.skipif(not (CAM411 / "bt-5.bin").is_file(), reason="falta el volcado de la cámara 4.11")
def test_camara_411_sana(traza):
    codigo, d = _veredicto(traza, bt=CAM411 / "bt-5.bin")
    assert codigo == 0 and not d.fatal, "la 4.11 que reanuda bien no puede salir FALLO"


# --- 4. el emulador de hoy no escribe EV OFF --------------------------------

@pytest.mark.skipif(not (EMU420 / "bt.bin").is_file(), reason="falta el volcado del emulador")
def test_emulador_no_reproduce_la_traza(traza):
    codigo, d = _veredicto(traza, bt=EMU420 / "bt.bin")
    assert codigo == 0 and not d.fatal
    assert not [e for e in d.timeline if e.tipo == "off_factor"], "hoy el emulador no escribe add_off_factor"


def test_divergencia_cuando_el_modelo_apaga_y_el_invitado_no(traza, tmp_path):
    """Traza del modelo con datos de apagado del micro y boottime sin `EV OFF`: divergencia explícita."""
    bt = tmp_path / "bt.bin"
    bt.write_bytes(b"WCUN" + b"\0" * 28 + b"2:   29 E  EV PIN_NOTIFY\0" + b"\0" * 64)
    maquina = tmp_path / "maquina.trazas"
    maquina.write_text("t=12 ev=off_datos factor=0x13 next=0x21 off warm wake=000000\n"
                       "t=12 ev=decision_off accion=apagado next=0x21 sus_error=0\n"
                       "t=12 ev=poff factor=19 valid=1\n")
    codigo, d = _veredicto(traza, bt=bt, maquina=maquina)
    assert codigo == 0
    assert any("no escribió" in v for v in d.divergencias), d.divergencias


# --- 5. WDT y sus_error en RAM ----------------------------------------------

def test_wdt_del_modelo_es_fatal(traza, tmp_path):
    log = tmp_path / "qemu.log"
    log.write_text("qemu-system-arm: warning: cxd4115-wdt: watchdog expired at 2000 ms, 500 ms after the "
                   "last restart (cmp 500 at 1000 Hz); CPU0 pc 0x4004f3e4, resetting system\n")
    codigo, d = _veredicto(traza, qemu_log=log)
    assert codigo == 1
    assert [f["regla"] for f in d.fatal] == ["maquina_wdt"]


def test_sus_error_en_ram_es_fatal(traza, tmp_path):
    pagina = bytearray(0x1000)
    pagina[0x60:0x64] = struct.pack("<I", 1)          # 0x80021060 = pm.sus_error
    handoff = tmp_path / "handoff.bin"
    handoff.write_bytes(bytes(pagina))
    codigo, d = _veredicto(traza, handoff=handoff)
    assert codigo == 1 and [f["regla"] for f in d.fatal] == ["sus_error_ram"]


def test_bug_wdt_del_invitado_es_fatal(traza, tmp_path):
    kl = tmp_path / "kl.txt"
    kl.write_text("3:  123 B  BUG wdt.c:182\n")
    codigo, d = _veredicto(traza, kl=kl)
    assert codigo == 1 and [f["regla"] for f in d.fatal] == ["bug_wdt"]


# --- 6. lecturas por el monitor: solo pmemsave ------------------------------

def test_lectura_por_monitor_solo_lee(traza, tmp_path):
    bt = (CAM420 / "bt.bin").read_bytes() if (CAM420 / "bt.bin").is_file() else b"WCUN" + b"\0" * 60
    kl = (CAM420 / "kl.bin").read_bytes() if (CAM420 / "kl.bin").is_file() else b"\0" * 64
    ordenes: list[str] = []
    sock = tmp_path / "mon.sock"
    servidor = socket.socket(socket.AF_UNIX)
    servidor.bind(str(sock))
    servidor.listen(1)
    datos = {0x834C0000: bt, 0x834E0000: kl}

    def atiende():
        """Una conexión por orden, como el monitor de verdad (`hmp_pmemsave` abre y cierra cada vez)."""
        while True:
            try:
                conexion, _ = servidor.accept()
            except OSError:
                return
            conexion.sendall(b"QEMU 8.2.0 monitor\r\n(qemu) ")
            while True:
                orden = b""
                while not orden.endswith(b"\n"):
                    c = conexion.recv(4096)
                    if not c:
                        break
                    orden += c
                if not orden:
                    conexion.close()
                    break
                texto = orden.decode().strip()
                ordenes.append(texto)
                m = re.fullmatch(r'pmemsave (0x[0-9a-f]+) (0x[0-9a-f]+) "(.*)"', texto)
                if m:
                    pa, n, ruta = int(m[1], 16), int(m[2], 16), m[3]
                    Path(ruta).write_bytes((datos.get(pa, b"\0" * n))[:n].ljust(n, b"\0"))
                conexion.sendall(b"(qemu) ")

    hilo = threading.Thread(target=atiende, daemon=True)
    hilo.start()
    try:
        codigo, d = _veredicto(traza, socket=sock, sus_error=1)
    finally:
        servidor.close()
    assert ordenes, "el monitor recibió órdenes"
    assert all(o.startswith("pmemsave ") for o in ordenes), f"nada más que lecturas: {ordenes}"
    assert any("0x834c0000 0x20000" in o for o in ordenes), "anillo boottime del cmdline"
    assert any("0x834e0000 0x20000" in o for o in ordenes), "anillo klog del cmdline"
    # y el veredicto decodifica lo leído de verdad (el anillo de la cámara)
    if (CAM420 / "bt.bin").is_file():
        assert codigo == 1 and any(f["regla"] == "sus_error_marca" for f in d.fatal)


# --- 7. sin las propiedades nuevas el modelo no cambia ----------------------

def test_estrictez_no_cambia_nada_por_omision():
    arm = _secciones()["qemu/hw/arm/sony_a6000.c"]
    assert "    if (!a6k_traza_f) {\n        return;\n    }" in arm, "la traza es nop sin trazas="
    assert "    if (s->estricto_modo != A6K_ESTRICTO_NO) {\n        memory_region_init_io" in arm, \
        "la trampa de MMIO solo se crea si se pide"
    assert ".read_with_attrs = a6k_trampa_read" in arm
    # el valor por omisión es 0 = A6K_ESTRICTO_NO y no hay otro sitio que lo cambie
    assert arm.count("s->estricto_modo = A6K_ESTRICTO_NO") == 1
