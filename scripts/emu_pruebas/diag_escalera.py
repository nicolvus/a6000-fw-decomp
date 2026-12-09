"""Diagnóstico de solo lectura desde la shell del actualizador: peldaño de nflasha5, /setting y apps de /android/data.
Uso: python -u diag_escalera.py <raiz-repo>"""
import os, socket, sys, tempfile, threading, time
from pathlib import Path
ROOT = sys.argv[1]
sys.path[:0] = [ROOT + "/references/pmca", ROOT + "/scripts", ROOT + "/scripts/cam"]
from pmca.commands import usb as U
from pmca.platform.backend.usb import UsbPlatformBackend
sys.argv = [sys.argv[0], ROOT, "/dev/null"]
ESTADOS = {(b"invl", None): "invl: escalera sin empezar o reiniciada",
           (b"prof", 0x800523A4): "prof paso 0 (RAM retenida perdida)",
           (b"prof", 0x800523AC): "prof perfil hecho (RAM retenida perdida)",
           (b"WBI0", 0x800523B4): "WBI0 sin sellar",
           (b"WBI1", 0x800523BC): "WBI1 sellada"}


def shell(be, cmd, wait=180):
    a, b = socket.socketpair()
    threading.Thread(target=be.interactiveShell, args=(a,), daemon=True).start()
    time.sleep(2)
    b.sendall((cmd + "; echo __F$((1+1))__\n").encode()); b.settimeout(wait)
    buf = b""
    while b"__F2__\n" not in buf.replace(b"\r", b""):
        d = b.recv(65536)
        if not d:
            break
        buf += d
    b.sendall(b"exit\n"); time.sleep(2); b.close()
    return buf.decode("latin1")


def complete(device):
    be = UsbPlatformBackend(device)
    for _ in range(8):
        try:
            be.start(); break
        except Exception as e:  # noqa: BLE001
            print("[start]", repr(e)); time.sleep(3)
    print(shell(be, "busybox dd if=/dev/nflasha5 of=/tmp_updater/s0.bin bs=512 count=1 2>&1; sync"), flush=True)
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "s0.bin")
        with open(p, "wb") as f:
            be.readFile("/tmp_updater/s0.bin", f, lambda s: None)
        s0 = Path(p).read_bytes()
    firma, vec = s0[:4], int.from_bytes(s0[12:16], "little")
    print("SECTOR0", s0[:44].hex(), "| PELDAÑO", ESTADOS.get((firma, None if firma == b"invl" else vec), f"desconocido {firma!r} {vec:#x}"), flush=True)
    A = "/tmp_updater/ad"
    print(shell(be, "busybox rm -f /tmp_updater/s0.bin; ls -l /setting; ls -l /setting/mode /setting/updater; "
                    f"mkdir -p {A}; mount -t vfat -o ro /dev/nflasha17 {A} && {{ ls -l {A}; ls -l {A}/app; umount {A}; }}"), flush=True)
    be._req(b"EXIT")


U.updaterShellCommand(model="ILCE-6000", complete=complete)
