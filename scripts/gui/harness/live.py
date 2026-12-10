#!/usr/bin/env python3
"""Ventana en vivo del arnés de la UI (G22-D): la pantalla de im.elf en el navegador, con teclado y una imagen de «sensor» debajo.

uso: live.py DIR_TRABAJO [--pkg OVERLAY2] [--puerto 8600]
  Abre http://127.0.0.1:8600. La primera vez arranca en frío (≈ 2 min hasta el menú) y, 20 s después de la primera pantalla (no antes de GUARDA_MIN s), guarda el
  estado de la VM en DIR/live/<sony|paquete>/estado.zst; las siguientes lo restauran (≈ 7 s). Se guarda también al salir (Ctrl+C, SIGTERM,
  POST /salir) y con «Guardar estado»; el guardado es atómico. El estado se invalida solo si cambia el shim, im.sh, run.py, SHIMENV o el overlay.
  Persistencia: la hora local del anfitrión se envía al invitado («T») al conectar y cada 30 s (sobrevive a restaurar un estado viejo);
  las escrituras de la UI a la NVRAM («NV») van a nvram.json del perfil y se aplican sobre la copia de bk.tbl en cada arranque en frío.
  --pkg = salida de pkg_usr.py (CFW). Teclas: flechas, Intro, Esc/M = MENU, espacio = disparador; botones en la página.
Cadena: el shim dibuja cada lista de la GPU en el búfer de color (gpu_draw), la copia a pantalla (0xb4…) marca el fotograma y el hilo LIVE
lo envía por virtio-serial (RGBA4444) solo si cambió; aquí se pasa a PNG y se empuja al navegador por SSE. Teclas al revés: «K clave valor índice».
Límite: la imagen del sensor solo se compone debajo de la OSD; ningún ajuste (Picture Profile, modos) la procesa: el proceso de imagen es de
av-cam, que el arnés no ejecuta.
"""
import argparse
import base64
import faulthandler
import hashlib
import io
import json
import os
import queue
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import captura
import emu_config
import isp_web
import run
import sd_emu
import sd_image
import sensor_web
import camara_web  # G22-E: batería y jack USB del invitado (modelo del anfitrión + órdenes del shim)

# Posición inicial del dial de modo (KEY_POS_MODE_DIAL 0x7025, índice físico 0x27) que el driver informa a InputService al activarse (se envía con el toActive: antes se perdía).
# VERIFICADO (E2E-13): getExposureMode (viewUnified2+0x18e454) convierte el estado 2 → auto (0), 3 → P (0x15), 4 → A (0x17), 5 → S (0x16), 6 → M (0x18); MEDIDO (§5.31 e icono): el mismo número es el modo de la vista (2 = iAUTO+, 3 = P, 4 = A, 5 = S, 6 = M).
# Arrancar en P (3) deja coherentes el icono de la pantalla y lo que consultan las funciones vía getExposureMode (antes: dial 2 = auto con la vista forzada a P).
# La vista rica iAUTO+ de §5.23–§5.24 no depende del dial sino de pasar antes por la pantalla gráfica (DISP, §5.26), así que el estado 3 no la pierde.
DIAL_INICIAL = 3
# Giro a P tras el arranque (/modo p=3, MEDIDO en §5.24: desde la vista iAUTO+ la vista pasa a «P»; como estado inicial 3 da la vista de película).
# shortcut: es un giro automático del dial, no la posición real de arranque; mejorar cuando se encuentre el estado inicial de P (0–15 probados: solo 2 da vista rica).
MODO_TRAS_ARRANQUE = int(os.environ["LIVE_MODO_TRAS"]) if os.environ.get("LIVE_MODO_TRAS") else None  # LIVE_MODO_TRAS=3: giro automático a P tras la primera pantalla (opt-in; §5.29)
# Modo de grabación con el que se abre view/STLREC EN EL ARRANQUE (segundo argumento de viewManagerIf::openView = parámetro de vista).
# MEDIDO (§5.31, icono de modo en pantalla): 2 = iAUTO+, 3 = P, 4 = A, 5 = S, 6 = M (1: sin icono; 0 = antes, setInitForRec recibía int=0 y el modelo nunca recibía modo).
# En el arranque el dial aún no tiene estado (OPENVIEWAT=40 s, el toActive lo informa ≈ 118 s), así que el valor es el medido; en caliente
# (/modo) el modo lo da el firmware con OPENVIEWDIAL (getRecViewFromDial), que sí lee el estado del dial (G22-DIAL-FN).
VISTA_REC = DIAL_INICIAL
# escenario sin volcados: ciclo de modelos, pantalla de disparo (view/STLREC, §5.18z¹²), cola de teclas 0x7a0020
SHIMENV_BASE = ("WAIT=999999 CVWAIT=0 POKE=fef348 OPENVIEW=view/ROOT,view/STLREC OPENVIEWAT=40 OPENVIEWGAP=14 CALMA=4 CALMA0=10 "
           "STARTEV=11004002:100,11004012,11004013 POSTROOTEV=11004002:e3 STARTGAP=f SALVAGE=0 SKIPFN=7fa3d4=0 ACKQ0=58003f "
           f"KEYQ=7a0020 KEYONACTIVE=0 KEYINIT=7000001:1:177,7025:{DIAL_INICIAL:x}:27 KEYINITON= KEYINITAFTER=not_user_operation OPENVIEWARG={VISTA_REC:x} OPENVIEWDIAL=1 LIVE=auto NO4015E=1 ")  # NO4015E: libObj habla con el CapIdTblMgr real de av-cam (cola 0x4015e); el atajo del shim lo contestaba él y av-cam nunca recibía InitEnd (G75 T12)

SHIMEXTRA = os.environ.get("SHIMEXTRA", "")  # SHIMEXTRA="WAITLOG=3000": variables de diagnóstico del shim
# Tarjeta SD emulada (G22-E §5.5–§5.15): conjunto mínimo para que ModelMedia vea una SD montada, salga EEStart sin PATCHFN y la pantalla de grabación se dibuje (--sin-sd lo apaga).
# Incluye atajos (shortcut: comentados en sonyshim.c): INSHORT (inserción forzada), NULLMWF/TABLE0 (objetos de ObjCntMgr sin crear) y SKIPFN de métodos de ObjCntMgr/ObjMedia.
# §5.35–§5.37: ObjCntMgr::onStarting llama a SendDbCommand (libObj+0x826ed0), cuya cola 0x37807c es la de InfraDatabase, que arranca al cerrar Ii 0c7 libmprctrl (MprCtrl::Init espera el
# CBID_GET_PRE_FIRST_MOUNT_INFO del hilo de órdenes del MPR). El hilo no se creaba (libmpr pide prioridad RT 117–123 y el kernel del invitado admite 99; la cámara usa CONFIG_MAX_USER_RT_PRIO=160): el shim
# mapea las prioridades de forma monótona (RTMAP, por defecto; shimlogic.h), y UpmWrapper recibe su contexto correcto (REGARG0=1 lo desactiva). Ii 0c7 cierra ≈ 60 s después de empezar, ~25 s después de onStarting.
# shortcut: SYNCWAIT reintenta cada 250 ms (hasta 300 s) los envíos síncronos a la cola 0x37807c sin receptor, en vez de acelerar MprCtrl::Init; la respuesta es la real de InfraDatabase (ya no hay SKIPFN de SendDbCommand).
TARJETA_SKIPFN = "7fa3d4=0"
TARJETA_ENV = ("BKMULTIPTR=1 FRONTRM=3 FRONTARG2=1 FRONTRMDELAY=3 INSHORT=1 SDIMG=1 SDSECT=8388608 NULLMWF=1 SYNCWAIT=37807c:300 ")


def nflash4_img() -> Path | None:
    return Path(os.environ["LIVE_NFLASH4"]) if os.environ.get("LIVE_NFLASH4") else None


def construye_shimenv(tarjeta: bool = True, extra: str | None = None, quita: str | None = None) -> str:
    """SHIMENV del arnés: base + (con `tarjeta`) SD emulada y sus atajos + SHIMEXTRA (que manda si repite variables).
    `quita` (LIVE_QUITA, diagnóstico opt-in): «NOMBRE,SKIPFN:dir» retira variables o direcciones de SKIPFN para medir sin ese atajo."""
    base = SHIMENV_BASE.replace("SKIPFN=7fa3d4=0 ", f"SKIPFN={TARJETA_SKIPFN} " if tarjeta else "SKIPFN=7fa3d4=0 ")
    env = base + (TARJETA_ENV if tarjeta else "") + (SHIMEXTRA if extra is None else extra)
    if nflash4_img():  # opt-in (§5.43): LIVE_NFLASH4=volcado de /dev/nflasha4; la huella hace que cambiar de imagen invalide el estado guardado
        env += f" NFLASH4={hashlib.sha256(nflash4_img().read_bytes()).hexdigest()[:12]}"
    for q in filter(None, (quita if quita is not None else os.environ.get("LIVE_QUITA", "")).split(",")):
        if q.startswith("SKIPFN:"):
            env = re.sub(rf"(SKIPFN=[^ ]*?)(?:,|(?<==)){q[7:]}=0(?=,| )", lambda m: m.group(1), env).replace("SKIPFN=,", "SKIPFN=")
        else:
            env = re.sub(rf"(?:^| ){q}=\S*", "", env)
    return env


SHIMENV = construye_shimenv()
# SD_MEDIA entra en el SHIMENV solo como marca: la huella del estado guardado incluye SHIMENV, y cambiar la tarjeta
# (que va dentro del initrd) tiene que invalidar el snapshot. El shim no lee esta variable.
if os.environ.get("SD_MEDIA") == "1":
    SHIMENV += " SDMEDIA=1"
# {clave KEY_*, índice físico[, paso del dial]}: tabla del driver de InfraInput volcada en el arranque (§5.18z¹²; las 7 primeras, también §5.18z′).
# Los diales no tienen suelta: cada pulsación es un paso con signo (callback_dial_signed_speed); dial = 0x15070030, rueda = 0x15070040.
# reproduccion: 0x1f7 = KEY_TACT_PLAY (libObj VA 0x10a6054) → evento 0x150100f0 (viewUnified2 .data VA 0x4aa844) → acción 4 (tabla .rodata 0x3a03d4, búsqueda 0x1906a8); G22-REPRO-2.
TECLAS = {"arriba": (0x3, 0x1), "abajo": (0x30, 0x5), "izquierda": (0x15, 0x3), "derecha": (0x1AF, 0x14), "menu": (0x1AB, 0x11),
          "intro": (0xE000000, 0x1BC), "disparador": (0xA7, 0xE), "semipulsacion": (0x1F1, 0x1B), "movie": (0x1F0, 0x1A),
          "fn": (0x70A1, 0x95), "disp": (0x1F9, 0x21), "c1": (0x66, 0xD), "ael": (0x7090, 0x84), "reproduccion": (0x1F7, 0x1F),
          "borrar": (0x1F8, 0x20), "rueda_izq": (0x10000015, 0x1E5, -1), "rueda_der": (0x10000015, 0x1E5, 1),
          "dial_izq": (0x10000014, 0x1E4, -1), "dial_der": (0x10000014, 0x1E4, 1)}
DIAL_MODO = (0x7025, 0x27)  # KEY_POS_MODE_DIAL → evento 0x15070050 → InputService::callback_mode_dial (valor = posición)
# (nombre, estado del dial). MEDIDO por la ruta real con `OPENVIEWDIAL` y captura (G22-DIAL-POS, docs/gui/g22-dial-fn-rueda.md §9):
# el firmware devuelve la posición tal cual y la vista pinta el modo. 2 = Auto, 3 = P, 4 = A, 5 = S y 6 = M (letra en la
# esquina); 8 = película (cambia al diseño de película) y 0xb = SCN (icono de SCN arriba y rótulo «SCN» abajo).
# NO_VERIFICADO, y por eso no están: 1 = MR y 0x10 = panorámica — devuelven su posición, pero dan la MISMA pantalla byte a
# byte y sin indicador de modo, así que no se pueden distinguir ni comparar con la cámara (medir con cámara y/o con av-cam).
POSICIONES_MODO = (("Auto", 2), ("P", 3), ("A", 4), ("S", 5), ("M", 6), ("Película", 8), ("SCN", 0xB))


def pulsa(vm: "Vm", nombre: str, v: int) -> None:
    k, i, *paso = TECLAS[nombre]
    if not paso:
        vm.tecla(k, v, i)
    elif v:
        vm.tecla(k, paso[0] & 0xFFFFFFFF, i)
    if (cap := getattr(vm, "captura", None)):  # la foto/clip los dispara la tecla de la cámara igual que el botón (T4b)
        cap.tecla(nombre, v)


def rgba4444_png(w: int, h: int, raw: bytes) -> bytes:
    v = np.frombuffer(raw, "<u2").reshape(h, w)
    img = np.dstack([((v >> s) & 15).astype(np.uint8) * 17 for s in (12, 8, 4, 0)])
    out = io.BytesIO()
    Image.fromarray(img, "RGBA").save(out, "PNG", compress_level=1)
    return out.getvalue()


MAC_CAMARA = "fc:c2:de:3a:5d:5c"  # la que muestra «Mostr. Direcc. MAC» (PsmNsGetMacAddress, NVRAM del volcado); ath0 la lleva como en la cámara


def estado_json(vm: "Vm") -> dict:
    """Parte numérica de `GET /estado` (G22-CUELGUE): fotogramas presentados y listas de GPU.

    `listas` son las listas que dibujó la GPU en el último fotograma y `listas_total` las acumuladas;
    si el invitado sigue vivo pero no llega ningún fotograma nuevo, ambas se quedan quietas (el
    síntoma «0 listas» del cuelgue de navegación). Se separa del texto para poder probarlo sin QEMU.
    """
    return {"fotogramas": vm.seq, "listas": vm.listas, "listas_total": vm.listas_total, "opacos": round(vm.opacos, 4)}


def red_args(red: dict | None) -> tuple[str, list[str]]:
    """(NET para SHIMENV, args de QEMU) de la config red: slirp (red local del anfitrión) + virtio-net; telnet = hostfwd 127.0.0.1:puerto → 23 del invitado."""
    red = red or {}
    modos = [m for m in ("telnet", "wifi") if red.get(m)]
    if not modos:
        return "", []
    fwd = f",hostfwd=tcp:127.0.0.1:{red.get('puerto', 2323)}-:23" if "telnet" in modos else ""
    return " NET=" + ",".join(modos), ["-netdev", "user,id=n0" + fwd, "-device", f"virtio-net-device,netdev=n0,mac={MAC_CAMARA}"]


def huella(work: Path, pkg: str, shimenv: str, avcam_sha: str = "") -> str:
    """Hash de todo lo que fija el initrd y la RAM guardada: shim (overlay), im.sh, run.py, SHIMENV, el overlay del paquete y el av-cam cargado."""
    h = hashlib.sha256((shimenv + "|avcam=" + avcam_sha).encode())
    ficheros = [HERE / "im.sh", HERE / "run.py"]
    for raiz in (work / "overlay", Path(pkg) if pkg else None):
        if raiz and raiz.is_dir():
            ficheros += sorted(f for f in raiz.rglob("*") if f.is_file())
    for f in ficheros:
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def escribe_atomico(destino: Path, datos: bytes) -> None:
    tmp = destino.with_name(destino.name + ".tmp")
    tmp.write_bytes(datos)
    tmp.replace(destino)


# shortcut: con CALMA la primera pantalla llega ≈ 60 s antes y un estado guardado entonces no vuelve a pintar al restaurar (medido 2 de 2; la causa, algo del
# arranque que sigue en curso, no está localizada): se guarda como muy pronto cuando lo hacía el arranque lento (≈ 190 s); quitarlo al localizarla.
GUARDA_MIN = 190.0

# Plazos del cierre (ninguna espera sin tope: agotado, se informa y el proceso sale con rc ≠ 0).
# El peor caso —90 + 30 + 8 + 8 s— queda por debajo del `wait(180)` del lanzador; medido, el cierre normal son ≈10 s.
ESPERA_GUARDADO = 90.0  # migración del cierre (`guardar()`); medido 8 s
ESPERA_QEMU = 30.0  # que QEMU atienda SIGTERM; agotado, SIGKILL y se informa del código de salida real
ESPERA_CIERRE = 8.0  # hilos del puente: el arranque de la LIRO VM son 3–6 s (docs/gui/g22-arranque-paralelo.md)


def plazo_guardado(t0: float, t_primera: float) -> float:
    """Instante del autoguardado: 20 s después de la primera pantalla y no antes de GUARDA_MIN s desde que arrancó QEMU (t0)."""
    return max(t_primera + 20, t0 + GUARDA_MIN)


def msg_hora(ahora: float) -> bytes:
    """«T época_local_hex»: hora local del anfitrión (UTC + zona); el shim la avanza con su reloj monotónico."""
    return f"T {int(ahora) + time.localtime(ahora).tm_gmtoff:x}\n".encode()


class Vm:
    def __init__(self, work: Path, pkg: str, perfil: str = "", red: dict | None = None, avcam: bool = False, tarjeta: bool = True, ae: bool = False, avcam_de: str = "") -> None:
        net, net_args = red_args(red)
        self.red = red if net else {}
        shimenv = construye_shimenv(tarjeta) + net
        self.dir = work / "live" / (perfil or (Path(pkg).name if pkg else "sony"))
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cfg_ruta = CONFIG["ruta"]  # el config activo (--config), no el de ~/.config: lo usan captura y /camara/*
        self.avcam_ruta, avcam_sha = None, ""
        if avcam and avcam_de:  # E2E-1: av-cam del artefacto que se instalaría; se guarda en el perfil y su sha entra en la huella
            sys.path.insert(0, str(HERE.parent / "avcam"))
            import avcam_fuente
            img = avcam_fuente.avcam_de(Path(avcam_de))
            self.avcam_ruta, avcam_sha = self.dir / "av-cam.bin", avcam_fuente.sha(img)
            if not self.avcam_ruta.exists() or self.avcam_ruta.read_bytes() != img:
                escribe_atomico(self.avcam_ruta, img)
            idt = avcam_fuente.idt_de(Path(avcam_de))
            if not (self.dir / "idt_cam.bin").exists() or (self.dir / "idt_cam.bin").read_bytes() != idt:
                escribe_atomico(self.dir / "idt_cam.bin", idt)
            avcam_sha += avcam_fuente.sha(idt)
        self.puente = None
        self.puente_error: BaseException | None = None
        # El cierre espera a este consumidor antes de cerrar Unicorn.
        self.hilo_avq: threading.Thread | None = None
        self.puente_listo = threading.Event()  # la LIRO VM arranca en un hilo: al restaurar iba en el camino crítico (el lector esperaba al Puente)
        if not avcam:
            self.puente_listo.set()  # sin LIRO VM no hay nada que esperar al cerrar
        self.avq_cola: queue.Queue | None = queue.Queue() if avcam else None  # invitado → av-cam; se encola hasta que la LIRO VM está lista
        mod_puente = None
        if avcam:  # av-cam (LIRO VM, scripts/gui/avcam) atiende las colas de kernel que im.elf le envía; ver puente.py
            sys.path.insert(0, str(HERE.parent / "avcam"))
            import puente
            mod_puente = puente
            shimenv += " AVQ=" + ",".join(f"{q:x}" for q in puente.colas_avcam(self.avcam_ruta) if q > 0x100)
        self.estado, self.ui, self.mon = self.dir / "estado.zst", self.dir / "ui.sock", self.dir / "mon.sock"
        initrd, sello = self.dir / "initrd.gz", self.dir / "huella.txt"
        self.nvram_f = self.dir / "nvram.json"
        self.nvram = {int(k, 16): bytes.fromhex(v) for k, v in self.carga(self.nvram_f).items()}
        # Foto y clip (G22-E/T4b): la tecla del disparador y la de MOVIE escriben en la SD como el botón de la página.
        self.captura = captura.Captura(self.dir, lambda: emu_config.carga_config(Path(CONFIG["ruta"])) if CONFIG["ruta"] else emu_config.valida_config({}))
        actual = huella(work, pkg, shimenv, avcam_sha)
        if not sello.exists() or sello.read_text() != actual:  # cambió el shim, im.sh, run.py, SHIMENV u overlay: el estado ya no vale
            for f in (self.estado, initrd, sello):
                f.unlink(missing_ok=True)
        restaurar = self.estado.exists() and initrd.exists()
        if not restaurar:  # el estado guardado solo vale con el mismo initrd (tamaño de las ROM de QEMU); en frío se rehace con la NVRAM actual
            import tempfile
            with tempfile.TemporaryDirectory() as t:
                cabeza = None
                if "SDIMG=1" in shimenv:  # SD legible: imagen FAT32 de la carpeta de sd_emu (sectores en SDSECT, que ya va en shimenv)
                    # SD_MEDIA=1 (G22-PBMEDIA): foto JPEG real + índice AVF_INFO coherente con ella (sd_media.py);
                    # implica la estructura de SD_ESTRUCTURA. Sin la variable, la imagen es la de siempre.
                    cabeza = Path(t) / "sd.head"; sd_image.construye(sd_emu.raiz_sd(""), cabeza, 4.0,
                                                                    completa=os.environ.get("SD_ESTRUCTURA") == "1",
                                                                    media=os.environ.get("SD_MEDIA") == "1")
                escribe_atomico(initrd, run.build_initrd(work, HERE / "im.sh", Path(t), shimenv, pkg, self.nvram, cabeza, nflash4_img()).read_bytes())
            sello.write_text(actual)
        for s in (self.ui, self.mon):
            s.unlink(missing_ok=True)
        extra = ["-chardev", f"socket,id=ui,path={self.ui},server=on,wait=off", "-device", "virtio-serial-device",
                 "-device", "virtserialport,chardev=ui,name=a6000ui,nr=1", "-monitor", f"unix:{self.mon},server=on,wait=off", *net_args]
        if restaurar:
            extra += ["-incoming", f"exec:zstd -dc {self.estado}"]
        self.cmd = run.qemu_cmd(work, initrd, extra, ["-display", "none", "-serial", f"file:{self.dir / 'consola.log'}"])
        self.p = subprocess.Popen(self.cmd, stdin=subprocess.DEVNULL)
        self.t0, self.restaurado = time.time(), restaurar
        self.png, self.seq, self.cv = b"", 0, threading.Condition()
        self.sock: socket.socket | None = None
        self.cerrojo = threading.Lock()  # un solo guardado a la vez
        self.cerrojo_dial = threading.Lock()  # un giro del dial a la vez
        self.fps, self.coste = 0.0, ""
        self.listas, self.listas_total = 0, 0  # listas de GPU del último fotograma y acumuladas (G22-CUELGUE: /estado las da en números)
        self.opacos = 0.0  # fracción de píxeles con alfa ≠ 0 del último fotograma (distingue OSD pintada de pantalla vacía)
        if avcam:
            # G22-ARR2: en un hilo, para que el lector conecte con QEMU mientras la LIRO VM arranca (≈3 s que al restaurar eran el 70 % del tiempo).
            self.hilo_avq = threading.Thread(target=self.arranca_puente, args=(mod_puente, ae), daemon=True)
            self.hilo_avq.start()
            if not restaurar:  # en frío no cuesta nada (≈3 s frente a 111 s) y el arranque queda igual: los avisos de arranque salen antes de la «R»
                self.puente_listo.wait()
                if self.puente_error:
                    self.hilo_avq.join()
                    self.p.terminate()
                    self.p.wait()
                    raise self.puente_error
        threading.Thread(target=self.lector, daemon=True).start()
        threading.Thread(target=self.gira_dial, daemon=True).start()
        threading.Thread(target=self.reloj, daemon=True).start()
        if not restaurar:
            threading.Thread(target=self.autoguardado, daemon=True).start()

    def arranca_puente(self, puente, ae: bool) -> None:  # `puente` = módulo (import diferido: necesita unicorn)
        """Arranca la LIRO VM y sigue en este mismo hilo entregando, en orden, lo que el invitado manda a av-cam.
        G22-ARR2: antes bloqueaba `__init__` (5–6 s en la máquina de la doc) y el lector no conectaba con QEMU hasta terminar, así que al
        restaurar sumaba al tiempo hasta el primer fotograma."""
        try:
            p = puente.Puente(self.envia, self.dir / "avcam.jsonl", puente.A.Emisor(None) if ae else None, self.avcam_ruta)
            p.vm.bk.update(self.nvram)  # E2E-2: el av-cam lee el mismo Backup que escribe la UI (la VM solo tenía el volcado estático bk.tbl)
        except BaseException as e:  # noqa: BLE001 - en frío se relanza en __init__ (como antes); al restaurar se informa y el invitado sigue sin av-cam
            print(f"puente: no arrancó la LIRO VM: {e!r}", flush=True)
            self.puente_error, self.puente = e, None
            self.puente_listo.set()
            return
        self.puente = p
        self.puente_listo.set()
        self.avq_hilo(self.avq_cola, p)

    @staticmethod
    def carga(f: Path) -> dict:
        try:
            return json.loads(f.read_text())
        except (OSError, ValueError):
            return {}

    def envia(self, datos: bytes) -> None:
        if self.sock:
            try:
                self.sock.sendall(datos)
            except OSError:
                pass

    def gira_dial(self) -> None:
        """Con la primera pantalla dibujada gira el dial a MODO_TRAS_ARRANQUE (None = no)."""
        while not self.seq:
            time.sleep(1)
        time.sleep(10)
        if MODO_TRAS_ARRANQUE is not None and not self.restaurado:
            self.tecla(DIAL_MODO[0], MODO_TRAS_ARRANQUE, DIAL_MODO[1])

    def avq_hilo(self, cola, puente) -> None:
        """Mensajes del invitado a av-cam, en orden y fuera del hilo lector (se encolan hasta que la LIRO VM está lista: G22-ARR2).
        Un `None` en la cola termina el hilo (el cierre lo para antes de cerrar el Puente: G22-ARR3)."""
        while (msg := cola.get()) is not None:
            clase, linea = msg
            try:
                if clase == "AVH":  # AVH w1 w2 w3 wf: campos de libObj del encabezado del anillo de av-cam
                    puente.cabecera_desde_invitado(linea)
                else:  # AVQ qid tam cabecera cuerpo
                    puente.desde_invitado(linea)
            except Exception as e:  # noqa: BLE001 - un mensaje ilegible (con `sz == 0` llega sin cuerpo: 3 campos) no puede matar el puente el resto de la sesión
                print(f"puente: mensaje descartado ({linea!r}): {e!r}", flush=True)

    def reloj(self) -> None:
        """Pone la hora real en el invitado al conectar (también tras restaurar un estado de hace días) y la reajusta cada 30 s."""
        while True:
            if self.sock:
                self.envia(msg_hora(time.time()))
            time.sleep(30 if self.sock else 0.5)

    def autoguardado(self) -> None:
        """Arranque en frío: guarda el estado 20 s después de la primera pantalla (el menú ya pintado) para que el siguiente arranque sea inmediato."""
        with self.cv:
            self.cv.wait_for(lambda: self.seq > 0)
        time.sleep(max(0.0, plazo_guardado(self.t0, time.time()) - time.time()))
        print(self.guardar(), flush=True)

    def lector(self) -> None:
        while not self.ui.exists():
            time.sleep(0.1)
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(self.ui))
        if self.puente and not self.restaurado:
            self.sock = s
            self.puente.reenvia_arranque()
        s.sendall(b"N\n")  # el menú no está abierto al conectar (G22-MENU: el interruptor vive en el shim y se restauraba desincronizado)
        s.sendall(b"R\n")  # tras restaurar, el invitado reenvía la pantalla actual aunque no haya cambiado
        self.sock, buf, marcas, prev = s, b"", [], None
        while True:
            d = s.recv(1 << 20)
            if not d:
                return
            buf += d
            while True:
                if buf.startswith(b"\x01NV "):  # NV id hex: la UI escribió un registro de backup
                    j = buf.find(b"\n")
                    if j < 0:
                        break
                    self.nv(buf[4:j].decode())
                    buf = buf[j + 1:]
                    continue
                if buf.startswith(b"\x01AVH "):  # AVH w1 w2 w3 wf: campos de libObj del encabezado del anillo de av-cam (shim: hdr_sync)
                    j = buf.find(b"\n")
                    if j < 0:
                        break
                    if self.avq_cola:  # se aplica cuando la LIRO VM esté lista, en orden con los AVQ (antes se perdía si llegaba antes)
                        self.avq_cola.put(("AVH", buf[5:j].decode()))
                    buf = buf[j + 1:]
                    continue
                if buf.startswith(b"\x01AVQ "):  # AVQ qid tam cabecera cuerpo: mensaje de im.elf a una cola de av-cam
                    j = buf.find(b"\n")
                    if j < 0:
                        break
                    if self.avq_cola:
                        self.avq_cola.put(("AVQ", buf[5:j].decode()))
                    buf = buf[j + 1:]
                    continue
                if buf.startswith((b"\x01SDI ", b"\x01SDE")):  # volcado de /sd.img (orden «D» de /sd-volcado): trozos con datos → sd-volcado.img (disperso)
                    j = buf.find(b"\n")
                    if j < 0:
                        break
                    self.sd_volcado(buf[1:j].decode())
                    buf = buf[j + 1:]
                    continue
                if buf.startswith(b"\x01WL "):  # línea de diagnóstico del shim (WAITLOG): va a shim.log
                    j = buf.find(b"\n")
                    if j < 0:
                        break
                    with (self.dir / "shim.log").open("ab") as f:
                        f.write(f"{time.time() % 1000:.2f} ".encode() + buf[4:j + 1])  # hora del anfitrión (mod 1000 s) delante, para comparar con la del invitado
                    buf = buf[j + 1:]
                    continue
                i = buf.find(b"A6KF")
                if i < 0 or len(buf) < i + 24:
                    break
                wh, *cont = struct.unpack_from("<5I", buf, i + 4)
                w, h = wh & 0xFFFF, wh >> 16
                n = w * h * 2
                if len(buf) < i + 24 + n:
                    break
                png = rgba4444_png(w, h, buf[i + 24:i + 24 + n])
                self.opacos = float((np.frombuffer(buf[i + 24:i + 24 + n], "<u2") & 0xF).astype(bool).mean())  # G22-CUELGUE: fracción de píxeles opacos (OSD sana ≈ 0,09; cuelgue ≈ 0,005)
                buf = buf[i + 24 + n:]
                now = time.time()
                marcas = [t for t in marcas if now - t < 2] + [now]
                if prev:  # coste en el invitado desde el fotograma anterior: listas, ms de dibujo, relleno/copias y LDEC
                    dl, *dt = ((a - b) & 0xFFFFFFFF for a, b in zip(cont, prev, strict=True))
                    self.coste = f"{dl} listas · dibujo {dt[0] / 1000:.0f} ms · copias {dt[1] / 1000:.0f} ms · LDEC {dt[2] / 1000:.0f} ms"
                    self.listas, self.listas_total = dl, self.listas_total + dl
                prev = cont
                with self.cv:
                    self.png, self.seq, self.fps = png, self.seq + 1, len(marcas) / 2
                    self.cv.notify_all()

    def sd_volcado(self, linea: str) -> None:
        """«SDI off hex» escribe el trozo en `sd-volcado.img`; «SDE ok» marca el fin (fichero `sd-volcado.ok`)."""
        if linea.startswith("SDE"):
            (self.dir / "sd-volcado.ok").write_text(linea)
            return
        _, off, datos = linea.split(" ")
        with (self.dir / "sd-volcado.img").open("r+b" if (self.dir / "sd-volcado.img").exists() else "wb") as f:
            f.seek(int(off, 16))
            f.write(bytes.fromhex(datos))

    def nv(self, texto: str) -> None:
        i, _, datos = texto.partition(" ")
        self.nvram[int(i, 16)] = bytes.fromhex(datos)
        if self.puente:
            with self.puente.cerrojo:
                self.puente.vm.bk[int(i, 16)] = self.nvram[int(i, 16)]
        escribe_atomico(self.nvram_f, json.dumps({f"{k:x}": v.hex() for k, v in self.nvram.items()}).encode())

    def gira(self, estado: int) -> None:
        """Gira el dial de modo: solo se manda la tecla del driver (KEY_POS_MODE_DIAL 0x7025) con la posición.
        El repintado del icono de modo lo hace el INVITADO: el shim, al ver esa tecla, vuelve a activar la vista de disparo con el modo que
        da el firmware (REDIAL → openView sin argumento → CmnViewBigModelUtil::getRecViewFromDial, OPENVIEWDIAL). En la cámara el icono es
        el parámetro de apertura de la vista y el evento 0x15070050 no tiene manejador en viewUnified* (G22-OSD-REFRESCO, g22-osd-refresco.md).
        El anfitrión ya no reabre ninguna vista; `reabre_vista()` queda solo para diagnóstico manual (POST /linea «O view/…»)."""
        self.tecla(DIAL_MODO[0], estado, DIAL_MODO[1])

    def reabre_vista(self) -> None:
        with self.cerrojo_dial:
            self.envia(b"O view/ROOT 0\n")
            time.sleep(4)
            self.envia(b"O view/STLREC\n")
            time.sleep(4)

    def tecla(self, k: int, v: int, i: int) -> None:
        if self.sock:
            self.sock.sendall(f"K {k:x} {v:x} {i:x}\n".encode())

    def monitor(self, orden: str) -> str:
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(self.mon))
        s.settimeout(2)
        s.sendall(orden.encode() + b"\n")
        time.sleep(0.3)
        out = b""
        try:
            while d := s.recv(65536):
                out += d
        except TimeoutError:
            pass
        s.close()
        return out.decode(errors="replace")

    def guardar(self, tope: float = ESPERA_GUARDADO) -> str:
        """Guarda el estado en `self.estado` (migración a un .tmp atómico), como mucho `tope` s: las 600 vueltas de
        0,3 s de antes eran ≈20 min de reloj y el cierre no puede pasar del plazo del lanzador."""
        with self.cerrojo:
            tmp = self.estado.with_suffix(".tmp")  # se escribe aparte y se renombra al terminar: un corte no deja un estado a medias
            tmp.unlink(missing_ok=True)
            limite = time.monotonic() + tope
            self.monitor(f'migrate "exec:zstd -1 -T0 > {tmp}"')
            for _ in range(600):
                info = self.monitor("info migrate")
                if re.search(r"status:\s*completed", info, re.IGNORECASE):  # QEMU 11: «Status: completed»; antes «Migration status: completed»
                    tmp.replace(self.estado)
                    self.monitor("cont")
                    return f"estado guardado ({self.estado.stat().st_size >> 20} MiB)"
                if re.search(r"status:\s*(failed|cancelled)", info, re.IGNORECASE):
                    tmp.unlink(missing_ok=True)
                    self.monitor("cont")
                    return "fallo al guardar: " + info[-300:]
                if time.monotonic() > limite:
                    tmp.unlink(missing_ok=True)
                    self.monitor("cont")
                    return f"tiempo agotado al guardar ({tope:.0f} s sin «completed»)"
                time.sleep(0.5)
            tmp.unlink(missing_ok=True)
            return "tiempo agotado al guardar"


PAGINA = """<!doctype html><html lang="es"><head><meta charset="utf-8"><title>A6000 en vivo</title><style>
:root{--bg:#111;--fg:#ddd;--mut:#888;--acc:#e8732a}body{margin:0;background:var(--bg);color:var(--fg);font:14px system-ui,sans-serif}
main{display:flex;gap:16px;padding:16px;flex-wrap:wrap;align-items:flex-start}canvas{width:640px;height:auto;max-width:100%;image-rendering:pixelated;background:#000;border:1px solid #333;outline:none}
aside{width:280px}button{background:#222;color:var(--fg);border:1px solid #444;border-radius:4px;padding:6px 10px;margin:2px;cursor:pointer}
button:active{background:var(--acc)}.pad{display:grid;grid-template-columns:repeat(3,64px);gap:4px;margin:8px 0}.pad button{margin:0}.fila{display:flex;gap:4px;align-items:center;flex-wrap:wrap;margin:4px 0}h3{margin:12px 0 4px;font-size:13px;color:var(--mut)}#modo{min-width:9em;text-align:center}
.evf{display:flex;flex-direction:column;gap:4px;margin:8px 0}.evfno{width:256px;height:192px;border:1px dashed #444;color:#777;font:12px system-ui;display:flex;align-items:center;justify-content:center;text-align:center}
small,#st{color:var(--mut)}label{display:block;margin:10px 0 4px}</style></head><body><main>
<canvas id="c" width="640" height="480" tabindex="0"></canvas><aside>
<div id="st">conectando…</div>
<div class="evf"><span class="evfno">visor: no emulado (G22 fila 14)<br>panel/visor lo decide el firmware</span><button id="ojo" aria-pressed="false" disabled title="visor: no emulado (G22 fila 14)">👁 Ojo en el visor</button></div>
<h3>Arriba</h3>
<div class="fila"><button data-k="semipulsacion" title="semipulsación (S1)">½ Disparo</button><button data-k="disparador">Disparador</button><button data-k="c1">C1</button></div>
<div class="fila">Modo <button id="modo_izq">⟲</button><b id="modo">?</b><button id="modo_der">⟳</button></div>
<div class="fila">Dial <button data-k="dial_izq">⟲</button><button data-k="dial_der">⟳</button></div>
<h3>Detrás</h3>
<div class="fila"><button data-k="movie">● MOVIE</button><button data-k="menu">MENU</button><button data-k="ael">AEL</button><button data-k="fn">Fn</button></div>
<div class="pad"><button data-k="rueda_izq" title="girar la rueda">⟲</button><button data-k="arriba">▲</button><button data-k="rueda_der" title="girar la rueda">⟳</button><button data-k="izquierda">◀</button>
<button data-k="intro">OK</button><button data-k="derecha">▶</button><button data-k="disp">DISP</button><button data-k="abajo">▼</button><span></span></div>
<div class="fila"><button data-k="reproduccion">▶ Reprod.</button><button data-k="borrar">C2 / 🗑</button></div>
<!--SENSOR-->
<label>Escala <select id="esc"><option selected>1</option><option>1.5</option><option>2</option></select></label>
<p><button id="guardar">Guardar estado</button> <a id="volver" href="#" hidden>⚙ Configurador</a></p><small>Teclado: flechas, Intro, Esc/M = MENU, espacio = disparador S = ½ disparo, R = MOVIE, F = Fn, D = DISP, Q/E = rueda, Z/X = dial, P = reproducir, Supr = C2, V = ojo en el visor (cámbialas en el configurador). «Guardar estado» hace que el
próximo arranque empiece en esta pantalla. La imagen no se procesa con los ajustes de la cámara (av-cam no se emula).</small></aside></main>
<script>
const c=document.getElementById('c'),x=c.getContext('2d'),st=document.getElementById('st');let osd=new Image(),info={};/*SENSORJS*/
const es=new EventSource('/eventos');es.onmessage=e=>{const i=new Image();i.onload=()=>{osd=i;pinta()};i.src='data:image/png;base64,'+e.data};
setInterval(async()=>{try{info=await (await fetch('/estado')).json();st.textContent=info.texto}catch(e){st.textContent='sin conexión'}},1000);
const tecla=(k,v)=>{if(k=='disparador'&&v==1)disparo();return fetch('/tecla',{method:'POST',body:JSON.stringify({k,v})})};
document.querySelectorAll('[data-k]').forEach(b=>{b.onpointerdown=()=>tecla(b.dataset.k,1);b.onpointerup=b.onpointerleave=e=>{if(e.type=='pointerup'||e.buttons)tecla(b.dataset.k,0)}});
let mapa={ArrowUp:'arriba',ArrowDown:'abajo',ArrowLeft:'izquierda',ArrowRight:'derecha',Enter:'intro',Escape:'menu',KeyM:'menu',Space:'disparador',KeyS:'semipulsacion',KeyR:'movie',KeyF:'fn',KeyD:'disp',Digit1:'c1',KeyA:'ael',KeyP:'reproduccion',Delete:'borrar',KeyQ:'rueda_izq',KeyE:'rueda_der',KeyZ:'dial_izq',KeyX:'dial_der'};
fetch('/config').then(r=>r.json()).then(c=>{if(c.mapa)mapa=c.mapa;sensorInicio(c.sensor);if(c.lanzador){const a=document.getElementById('volver');a.href=c.lanzador;a.hidden=false;
a.onclick=async e=>{e.preventDefault();st.textContent='guardando y cerrando…';await fetch('/salir',{method:'POST'});setTimeout(()=>location.href=c.lanzador,1500)}}}).catch(()=>{});
addEventListener('keydown',e=>{const k=mapa[e.code];if(!k||e.target.tagName=='INPUT'&&e.target.type!='checkbox')return;e.preventDefault();if(!e.repeat)tecla(k,1)});
addEventListener('keyup',e=>{const k=mapa[e.code];if(k){e.preventDefault();tecla(k,0)}});
/* sensor de ojo: NO emulado (G22 fila 14 sigue NO). El firmware no recibe la señal y este anfitrión no puede conmutar panel/visor;
   antes se oscurecía el lienzo para «simularlo», que no prueba nada y tapaba el fotograma real (§8.3 de docs/gui/g22-visor-contrato.md). */
const ojoB=document.getElementById('ojo');ojoB.disabled=true;
ojoB.title='visor: no emulado (G22 fila 14); el firmware no conmuta panel/visor';
const MODOS=__MODOS__;let modo=__MODO0__;const pm=d=>{modo=(modo+d+MODOS.length)%MODOS.length;document.getElementById('modo').textContent=MODOS[modo];
return fetch('/modo',{method:'POST',body:JSON.stringify({p:modo})})};document.getElementById('modo').textContent=MODOS[modo];
document.getElementById('modo_izq').onclick=()=>pm(-1);document.getElementById('modo_der').onclick=()=>pm(1);
document.getElementById('ver').onchange=pinta;document.getElementById('esc').onchange=e=>c.style.width=640*e.target.value+'px';
document.getElementById('guardar').onclick=async()=>{st.textContent='guardando…';alert(await (await fetch('/guardar',{method:'POST'})).text())};
</script></body></html>"""


CONFIG: dict = {"ruta": "", "lanzador": ""}  # lo fija main (--config, --lanzador)
_CFG: dict[str, tuple[float, int, dict]] = {}  # config.json validada por (ruta) → (mtime, tamaño, config)


def configuracion() -> dict:
    """Mapa de teclas del config.json del configurador (se relee en cada carga de la página; sin config, la página usa su mapa fijo).
    Validarla cuesta ≈15 ms (`emu_config.valida_config` analiza `live.py` para conocer los botones), así que se cachea por mtime y tamaño:
    el configurador puede cambiarla y la siguiente carga de página la ve."""
    from emu_config import carga_config, mapa_inverso
    cfg = None
    if CONFIG["ruta"]:
        f, clave = Path(CONFIG["ruta"]), None
        try:
            st = f.stat()
            clave = (st.st_mtime, st.st_size)
        except OSError:
            pass  # sin fichero: `carga_config` da los valores por defecto y no se cachea
        guardada = _CFG.get(CONFIG["ruta"])
        if clave and guardada and guardada[:2] == clave:
            cfg = guardada[2]
        else:
            cfg = carga_config(f)
            if clave:
                _CFG[CONFIG["ruta"]] = (clave[0], clave[1], cfg)
    return {"mapa": mapa_inverso(cfg["teclas"]) if cfg else None, "lanzador": CONFIG["lanzador"], "sensor": cfg["sensor"] if cfg else None}


def servidor(vm: Vm, puerto: int) -> ThreadingHTTPServer:
    srv: ThreadingHTTPServer
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a: object) -> None:
            pass

        def responde(self, cuerpo: bytes, tipo: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self) -> None:
            if sensor_web.maneja(self, "GET", self.path, b"", CONFIG["ruta"]):  # sensor, SD y grabación (T4); con la consulta, la galería pide /sd/fichero?r=
                return
            if isp_web.maneja(self, "GET", self.path, b"", vm):  # ISP emulado (T9)
                return
            if camara_web.maneja(self, "GET", self.path, b"", vm):  # batería, jack USB y HDMI (G22-E)
                return
            if self.path == "/":
                self.responde(PAGINA.replace("<!--SENSOR-->", sensor_web.HTML).replace("/*SENSORJS*/", sensor_web.JS).replace("__MODOS__", json.dumps([n for n, _ in POSICIONES_MODO], ensure_ascii=False)).replace("__MODO0__", str([e for _, e in POSICIONES_MODO].index(DIAL_INICIAL))).encode(), "text/html; charset=utf-8")
            elif self.path == "/estado":
                t = time.time() - vm.t0
                fase = ("restaurado" if vm.restaurado else "arranque en frío") + f", {t:.0f} s"
                texto = f"{fase} · {vm.seq} fotogramas · {vm.fps:.1f} fps · último: {vm.coste}" if vm.seq else f"{fase}: esperando la primera pantalla…"
                if vm.red.get("telnet"):
                    texto += f" · telnet 127.0.0.1:{vm.red['puerto']}"
                c = vm.captura.estado()
                if c["grabando"]:
                    texto += f" · grabando clip {c['segundos']} s"
                elif c["ultimo"]:
                    texto += f" · último {c['ultimo']['tipo']}: {c['ultimo']['ruta']}"
                if c["aviso"]:
                    texto += f" · aviso: {c['aviso']}"
                if vm.p.poll() is not None:
                    texto = f"QEMU terminó (código {vm.p.returncode})"
                self.responde(json.dumps({"texto": texto, **estado_json(vm)}).encode(), "application/json")
            elif self.path.startswith("/avmem") and vm.puente:  # E2E-15: /avmem?a=43ede338:4,43e81240:8 → memoria de la LIRO VM en vivo
                self.responde(json.dumps(vm.puente.vuelca(parse_qs(urlparse(self.path).query).get("a", [""])[0])).encode(), "application/json")
            elif self.path.startswith("/avinyecta") and vm.puente:  # DIAGNÓSTICO E2E-3: /avinyecta?l=«qid tam cab cuerpo» (hex) entrega un mensaje a av-cam como si viniera del invitado (queda en avcam.jsonl)
                vm.puente.desde_invitado(parse_qs(urlparse(self.path).query).get("l", [""])[0])
                self.responde(b"ok", "text/plain")
            elif self.path == "/config":  # mapa de teclado {KeyboardEvent.code: botón} y enlace al configurador (lanzador.py)
                self.responde(json.dumps(configuracion()).encode(), "application/json")
            elif self.path == "/eventos":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                visto = -1
                try:
                    while True:
                        with vm.cv:
                            nuevo = vm.cv.wait_for(lambda v=visto: vm.seq != v, timeout=15)
                            png, visto = vm.png, vm.seq
                        # sin fotograma nuevo en 15 s solo un comentario de vida: reenviar el último hacía que parecieran fotogramas nuevos
                        self.wfile.write(b"data: " + base64.b64encode(png) + b"\n\n" if nuevo and png else b": vivo\n\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            cuerpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if sensor_web.maneja(self, "POST", self.path, cuerpo, CONFIG["ruta"]):
                return
            if isp_web.maneja(self, "POST", self.path, cuerpo, vm):
                return
            if camara_web.maneja(self, "POST", self.path, cuerpo, vm):  # batería, jack USB y HDMI (G22-E)
                return
            if self.path == "/tecla":
                d = json.loads(cuerpo)
                pulsa(vm, d["k"], int(d["v"]))
                self.responde(b"ok", "text/plain")
            elif self.path == "/modo":  # dial de modos: índice de POSICIONES_MODO
                p = int(json.loads(cuerpo)["p"])
                if not 0 <= p < len(POSICIONES_MODO):
                    self.send_error(400)
                    return
                vm.gira(POSICIONES_MODO[p][1])
                self.responde(b"ok", "text/plain")
            elif self.path == "/refrescar":  # pide al invitado el fotograma actual (aunque no haya cambiado): sirve para comprobar si una tecla cambió la pantalla
                if vm.sock:
                    vm.sock.sendall(b"R\n")
                self.responde(b"ok", "text/plain")
            elif self.path == "/linea":  # diagnóstico: una línea cruda al invitado (p. ej. «Y 3» = tipo de fecha del shim)
                vm.envia(cuerpo.strip() + b"\n")
                self.responde(b"ok", "text/plain")
            elif self.path == "/salir":  # guarda el estado y cierra (main lo hace al salir de serve_forever)
                self.responde(b"saliendo", "text/plain")
                threading.Thread(target=srv.shutdown, daemon=True).start()
            elif self.path == "/sd-volcado":  # pide al invitado los datos de /sd.img (se reciben en live/<perfil>/sd-volcado.img; fin = sd-volcado.ok)
                for f in ("sd-volcado.img", "sd-volcado.ok"):
                    (vm.dir / f).unlink(missing_ok=True)
                vm.envia(b"D\n")
                self.responde(b"ok", "text/plain")
            elif self.path == "/guardar":
                self.responde(vm.guardar().encode(), "text/plain; charset=utf-8")
            else:
                self.send_error(404)

    sensor_web.registra_captura(vm.captura)  # los puntos /captura/* y /sd/* comparten la captura de esta VM
    srv = ThreadingHTTPServer(("127.0.0.1", puerto), H)
    return srv


# LISTAS_OK: un invitado que arranca de verdad compone la OSD (25-1400 listas por fotograma); el cuelgue conocido deja el
# fotograma de «2 listas» y no crece nunca (G22-CUELGUE, medido 4 de 4 en docs/gui/g22-cuelgue-navegacion.md). Por eso el
# vigilante no da el arranque por bueno con el primer fotograma, sino con listas de verdad.
LISTAS_OK = int(os.environ.get("LIVE_LISTAS_OK", "20"))


def arranque_fallido(consola: str, transcurrido: float, listas: int, limite: float) -> bool:
    """Un arranque en frío fallido: im.elf murió («IMEXIT» de im.sh, SEGV intermitente) o se quedó en el cuelgue de «2 listas» pasado `limite` s."""
    return listas < LISTAS_OK and ("IMEXIT " in consola or transcurrido > limite)


def supervisa(argv: list[str], consola: Path, avcam: Path, puerto: int, intentos: int, limite: float) -> int:
    """shortcut: el SEGV silencioso de im.elf al arrancar (no localizado, §5.41) se esquiva repitiendo el arranque en frío hasta `intentos` veces; mejorar al hallar su causa.
    El hijo es este mismo script con LIVE_HIJO=1; el padre solo vigila y reenvía SIGTERM/SIGINT."""
    import urllib.request
    hijo: subprocess.Popen | None = None
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: hijo and hijo.send_signal(signal.SIGTERM))
    for n in range(1, intentos + 1):
        consola.unlink(missing_ok=True); avcam.unlink(missing_ok=True); (consola.parent / "shim.log").unlink(missing_ok=True)
        t0 = time.time()
        hijo = subprocess.Popen([sys.executable, *argv], env={**os.environ, "LIVE_HIJO": "1"})
        listas = 0
        while hijo.poll() is None and listas < LISTAS_OK:  # el primer fotograma no basta: el cuelgue también pinta 1-2
            time.sleep(3)
            try:
                listas = int(json.load(urllib.request.urlopen(f"http://127.0.0.1:{puerto}/estado", timeout=3))["listas"])
            except (OSError, ValueError, KeyError):
                pass
            txt = consola.read_text(errors="replace") if consola.exists() else ""
            if arranque_fallido(txt, time.time() - t0, listas, limite) and n < intentos:
                print(f"arranque {n}/{intentos} fallido a los {time.time() - t0:.0f} s ({listas} listas): se repite", flush=True)
                hijo.send_signal(signal.SIGTERM); hijo.wait(60)
                (consola.parent / "estado.zst").unlink(missing_ok=True)  # el cuelgue se guarda solo a mitad de arranque: restaurarlo repetiría el cuelgue
                break
        else:
            return hijo.wait()
    return hijo.wait() if hijo else 1


def avcam_disponible() -> bool:
    """unicorn + av-cam.bin + liro.ko (los dos binarios no se versionan): sin ellos el arnés sigue funcionando como antes."""
    try:
        import unicorn  # noqa: F401
    except ImportError:
        return False
    return all((HERE.parent.parent.parent / r).exists() for r in ("analysis/rea-independent/input/av-cam.bin", "analysis/camera-extract/usr/kmod/liro.ko"))


def para_proceso(p: subprocess.Popen, tope: float) -> tuple[int | None, bool]:
    """SIGTERM y espera `tope` s; si no muere, SIGKILL y otra espera corta. Devuelve (código de salida, si hubo que matarlo)."""
    p.terminate()
    try:
        return p.wait(tope), False
    except subprocess.TimeoutExpired:
        p.kill()
    try:
        return p.wait(30), True
    except subprocess.TimeoutExpired:
        return None, True  # ni con SIGKILL: se informa con rc None, no se da por parado


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", type=Path)
    ap.add_argument("--pkg", default="", help="overlay de pkg_usr.py (CFW)")
    ap.add_argument("--puerto", type=int, default=8600)
    ap.add_argument("--perfil-dir", default="", help="nombre del directorio de perfil en live/ (por defecto sony o el nombre del overlay)")
    ap.add_argument("--config", default="", help="config.json del configurador (mapa de teclas)")
    ap.add_argument("--avcam", action=argparse.BooleanOptionalAction, default=None,
                    help="conecta im.elf con av-cam ejecutado en la LIRO VM (puente.py); por defecto se activa si hay unicorn, av-cam.bin y liro.ko")
    ap.add_argument("--avcam-de", default="", help="carga el av-cam de este .dat, tar de firmware o nflasha3 (el artefacto que se instalaría); por defecto el de fábrica 3.21")
    ap.add_argument("--sin-sd", action="store_true", help="no emula la tarjeta SD (arranque anterior: ModelMedia sin soporte, sin EEStart); por defecto hay una SD FAT32 montada")
    ap.add_argument("--sin-ae", action="store_true", help="no emite el AE de escena constante a ObjCamera (atajo de ae.py; av-cam no lo genera); por defecto se emite")
    ap.add_argument("--lanzador", default="", help="URL del configurador (enlace «volver»)")
    a = ap.parse_args()
    perfil = a.perfil_dir or (Path(a.pkg).name if a.pkg else "sony")
    intentos = int(os.environ.get("LIVE_REINTENTOS", "6"))  # 0/1: sin reintentos
    if intentos > 1 and not os.environ.get("LIVE_HIJO") and not (a.work.resolve() / "live" / perfil / "estado.zst").exists():
        d = a.work.resolve() / "live" / perfil
        sys.exit(supervisa(sys.argv, d / "consola.log", d / "avcam.jsonl", a.puerto, intentos, float(os.environ.get("LIVE_ARRANQUE_MAX", "260"))))
    CONFIG.update(ruta=a.config, lanzador=a.lanzador)
    if a.avcam is None:
        a.avcam = avcam_disponible()
    from emu_config import carga_config
    red = carga_config(Path(a.config))["red"] if a.config else None
    vm = Vm(a.work.resolve(), str(Path(a.pkg).resolve()) if a.pkg else "", a.perfil_dir, red, a.avcam, not a.sin_sd, not a.sin_ae, str(Path(a.avcam_de).resolve()) if a.avcam_de else "")
    fallos: list[str] = []  # lo que impidió un cierre limpio: se informa y el proceso sale con rc ≠ 0, nunca en silencio

    def fase(nombre: str, desde: float, nota: str = "") -> None:
        """Una línea por fase del cierre con sus segundos (y el `qsize` del drenado): es el dato que faltaba en los ciclos que se fueron a 180 s."""
        print(f"cierre: {nombre} en {time.monotonic() - desde:.1f} s{nota}", flush=True)

    try:
        with servidor(vm, a.puerto) as srv:
            print(f"http://127.0.0.1:{a.puerto}  ({'restaurando estado' if vm.restaurado else 'arranque en frío, ≈ 2 min hasta el menú'})", flush=True)
            for sig in (signal.SIGINT, signal.SIGTERM):  # salir = guardar el estado y cerrar QEMU
                signal.signal(sig, lambda *_: threading.Thread(target=srv.shutdown, daemon=True).start())
            srv.serve_forever()
    finally:
        # Incluso si falla el guardado, limpia los procesos propios y conserva la excepción.
        t_cierre = time.monotonic()  # entrada al cierre: «cierre total» mide el cierre, no la sesión (267,9 s en el ciclo c1 con 7,4 s de fases)
        for sig in (signal.SIGINT, signal.SIGTERM):  # el cierre ya no secuestra las señales: si se atasca, el proceso debe poder morir
            signal.signal(sig, signal.SIG_DFL)
        try:  # si el cierre pasa de 60 s: pilas de todos los hilos al registro, cada 60 s (sin fileno, p. ej. pytest capturando, no hay volcado)
            faulthandler.dump_traceback_later(60, repeat=True)
        except (OSError, ValueError):
            pass
        try:
            try:
                desde = time.monotonic()
                if vm.captura.grabando:  # un clip en curso se cierra y se guarda en la SD antes de parar
                    print(vm.captura.video_para(), flush=True)
                    fase("clip cerrado", desde)
            finally:
                try:
                    desde = time.monotonic()
                    if vm.p.poll() is None:
                        try:
                            if vm.seq:  # solo hay estado válido si ya se pintó una pantalla
                                guardado = vm.guardar()  # tope propio: `guardar()` no espera más de ESPERA_GUARDADO s
                                print(guardado, flush=True)
                                if not guardado.startswith("estado guardado"):
                                    fallos.append(guardado)
                        finally:
                            desde_qemu, rc, matado = time.monotonic(), *para_proceso(vm.p, ESPERA_QEMU)
                            fase("QEMU parado", desde_qemu, f" (rc {rc}{', hizo falta SIGKILL' if matado else ''})")
                            if rc != 0:
                                fallos.append(f"QEMU salió con rc {rc} (SIGKILL: {matado})")
                    else:
                        fase("QEMU ya terminado", desde, f" (rc {vm.p.returncode})")
                    fase("guardar", desde)
                finally:
                    desde = time.monotonic()
                    pend = vm.avq_cola.qsize() if vm.avq_cola else 0
                    if vm.puente_listo.wait(ESPERA_CIERRE):  # el Puente arranca en un hilo (G22-ARR2): se espera si aún no está
                        parar_reloj = getattr(vm.puente, "para_reloj", None) if vm.puente else None
                        if parar_reloj is not None and parar_reloj() is False:  # sin el reloj, el drenado no avanza la LIRO VM
                            fallos.append(f"el reloj de la LIRO VM no se paró en {ESPERA_CIERRE:.0f} s")
                    else:
                        fallos.append(f"el puente no arrancó en {ESPERA_CIERRE:.0f} s")
                    if vm.avq_cola and vm.hilo_avq:  # Unicorn no se cierra mientras este hilo entrega una orden.
                        vm.avq_cola.put(None)
                        vm.hilo_avq.join(ESPERA_CIERRE)
                        if vm.hilo_avq.is_alive():
                            fallos.append(f"el consumidor AVQ no paró en {ESPERA_CIERRE:.0f} s")
                    quedan = vm.avq_cola.qsize() if vm.avq_cola else 0
                    fase("cola AVQ drenada", desde, f" ({pend} pendientes al empezar, {pend - quedan} entregados)")
                    desde_puente = time.monotonic()
                    if vm.puente and vm.puente.cierra() is False:
                        fallos.append("el reloj de la LIRO VM seguía dentro de Unicorn al cerrar el puente")
                    fase("puente cerrado", desde_puente)
                    fase("cierre total", t_cierre)
                    for fallo in fallos:
                        print(f"cierre: FALLO {fallo}", flush=True)
        finally:
            faulthandler.cancel_dump_traceback_later()
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
