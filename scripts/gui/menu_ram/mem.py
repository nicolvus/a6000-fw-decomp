"""Lee/escribe la memoria de im.elf del invitado del arnés por /proc/PID/mem, por telnet, como en la cámara.

El invitado (busybox de la cámara) no trae od/hexdump: `/tmp/memhex` (memhex.c, subido con push.py) hace la lectura
y escritura en hexadecimal y relee lo escrito. La conexión se abre en la primera llamada.
"""
import re
import struct
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from push import cmd, drain, sesion

_S = None


def sh(c: str) -> str:
    global _S
    if _S is None:
        _S = sesion()
        drain(_S, t=5)
    o = cmd(_S, c)
    return o.split("\n", 1)[1].rsplit("\n", 1)[0] if "\n" in o else o


def pid() -> int:
    return int(re.findall(r"\d+", sh("pidof im.elf"))[-1])


def base(lib: str, P: int) -> int:
    return int(next(l for l in sh(f"cat /proc/{P}/maps").splitlines() if lib in l).split("-")[0], 16)


def rdb(P: int, a: int, n: int) -> bytes:
    o = sh(f"/tmp/memhex r {P} {a:#x} {n}").strip().splitlines()[-1].strip()
    assert re.fullmatch(r"[0-9a-f]+", o) and len(o) == 2 * n, o
    return bytes.fromhex(o)


def rd(P: int, a: int, n: int) -> list[int]:
    return list(struct.unpack(f"<{n // 4}I", rdb(P, a, n)))


def wr(P: int, a: int, words: list[int]) -> None:
    h = struct.pack(f"<{len(words)}I", *words).hex()
    o = sh(f"/tmp/memhex w {P} {a:#x} {h}").strip().splitlines()[-1].strip()
    assert o == h, o  # memhex relee y devuelve lo que quedó en memoria
