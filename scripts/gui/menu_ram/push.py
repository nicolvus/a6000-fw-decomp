"""Sesión telnet con el invitado del arnés (busybox telnetd, puerto del config «red») y subida de binarios sin adb.

Uso: push.py ORIGEN DESTINO_EN_INVITADO   (echo -ne con octales en trozos de 120 B; compara md5 al final)
"""
import hashlib
import socket
import sys
import time
from pathlib import Path

PUERTO = 2391


def sesion(puerto: int = PUERTO) -> socket.socket:
    s = socket.create_connection(("127.0.0.1", puerto), timeout=5)
    s.settimeout(1)
    return s


def drain(s: socket.socket, t: float = 20) -> bytes:
    """Lee hasta el siguiente prompt «# » o hasta `t` s."""
    out, t0 = b"", time.time()
    while time.time() - t0 < t:
        try:
            b = s.recv(65536)
        except TimeoutError:
            continue
        if not b:
            break
        out += b
        if out.rstrip().endswith(b"#"):
            break
    return out


def cmd(s: socket.socket, c: str, t: float = 30) -> str:
    s.sendall(c.encode() + b"\n")
    return drain(s, t=t).decode("latin-1")


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    d = Path(src).read_bytes()
    s = sesion()
    drain(s, t=5)
    cmd(s, f": > {dst}")
    for i in range(0, len(d), 120):
        cmd(s, "echo -ne '" + "".join(f"\\0{b:03o}" for b in d[i:i + 120]) + f"' >> {dst}")
    print(cmd(s, f"chmod 755 {dst}; md5sum {dst}"), hashlib.md5(d).hexdigest())
