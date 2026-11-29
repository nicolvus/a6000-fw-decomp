"""Vuelve a poner la cabecera BIS `invl` en nflasha5 desde la shell del actualizador (cámara ya en el actualizador,
p. ej. por R48), sin reinstalar el paquete: escribe el miembro `nflasha5` del tar BIS (0x40000 B, lo mismo que escribe
la instalación), lo relee y compara, y borra /setting/init_bk.bak. La siguiente vez que arranque, Loader3 elige BIS 1st
y la escalera empieza desde el paso 0.
Uso: python -u reinicia_escalera.py <raiz-repo> <firmware.tar BIS>"""
import hashlib
import io
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT, TAR = sys.argv[1:3]
sys.path[:0] = [ROOT + "/references/pmca", ROOT + "/scripts"]
from e25_27 import tarball
from pmca.commands import usb as U
from pmca.platform.backend.usb import UsbPlatformBackend

CAB = {e.name: e.data for e in tarball.parse(Path(TAR).read_bytes())[0]}["0700_part_image/dev/nflasha5"]
assert len(CAB) == 0x40000 and CAB[:4] == b"invl", "el tar no trae la cabecera BIS"
MD5 = hashlib.md5(CAB).hexdigest()


def shell(be, cmd, wait=120):
    a, b = socket.socketpair()
    threading.Thread(target=be.interactiveShell, args=(a,), daemon=True).start()
    time.sleep(2)
    b.sendall((cmd + "; echo __F$((1+1))__\n").encode())
    b.settimeout(wait)
    buf = b""
    while b"__F2__\n" not in buf.replace(b"\r", b""):
        d = b.recv(65536)
        if not d:
            break
        buf += d
    b.sendall(b"exit\n")
    time.sleep(2)
    b.close()
    return buf.decode("latin1")


def complete(device):
    be = UsbPlatformBackend(device)
    for _ in range(8):
        try:
            be.start()
            break
        except Exception as e:  # noqa: BLE001
            print("[start]", repr(e))
            time.sleep(3)
    be.writeFile("/tmp_updater/invl.bin", io.BytesIO(CAB))
    print(shell(be, "ls -l /tmp_updater/invl.bin; busybox md5sum /tmp_updater/invl.bin"), flush=True)
    print(shell(be, "busybox dd if=/tmp_updater/invl.bin of=/dev/nflasha5 bs=65536 count=4 2>&1; sync; "
                    "busybox dd if=/dev/nflasha5 of=/tmp_updater/rb.bin bs=65536 count=4 2>&1; sync"), flush=True)
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "rb.bin")
        with open(p, "wb") as f:
            be.readFile("/tmp_updater/rb.bin", f, lambda s: None)
        leido = Path(p).read_bytes()
    print("RELEIDO", "OK" if leido == CAB else f"DISTINTO ({len(leido)} B, md5 {hashlib.md5(leido).hexdigest()})",
          "esperado", MD5, flush=True)
    print(shell(be, "ls -l /setting; rm -f /setting/init_bk.bak; sync; echo __TRAS__; ls -l /setting; "
                    "busybox rm -f /tmp_updater/invl.bin /tmp_updater/rb.bin"), flush=True)
    try:
        be._req(b"EXIT")
    except Exception as e:  # noqa: BLE001
        print("[EXIT]", repr(e))


U.updaterShellCommand(model="ILCE-6000", complete=complete)
