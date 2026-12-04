"""Pone a cero la propiedad 0x510027 de `/setting/Backup.bin` (la que hace que Loader3 elija MODE#0c, BIS 1st).

El checksum del Backup BK4 es la suma de bytes con los bytes 0x20..0x23 excluidos (`a6kcopy.c bk_sum`) y se
guarda little-endian en 0x20; se comprueba contra el que trae el fichero antes de tocarlo. La propiedad se
sobrescribe con su MISMO tamaño (1 B), así que el fichero no cambia de longitud.
"""
import struct
import sys
from pathlib import Path

sys.path[:0] = ["scripts/emu"]
from camara import Backup

PID = 0x510027


def suma(d: bytes) -> int:
    return sum(b for i, b in enumerate(d) if not 0x20 <= i < 0x24) & 0xFFFFFFFF


def main(ruta: Path, valor: bytes = b"") -> None:
    d = bytearray(ruta.read_bytes())
    bk = Backup(bytes(d))
    print(f"BK4 PA {bk.pa:#x} ns {bk.ns} np {bk.np} doff {bk.doff:#x} dsz {bk.dsz:#x}")
    print(f"checksum guardado {bk.ck:#010x} | calculado {suma(d):#010x} | "
          f"{'ok' if suma(d) == bk.ck else 'STALE'}")
    e = bk.entrada(PID)
    if e is None:
        raise SystemExit(f"no existe la propiedad {PID:#x}")
    _, ptr = struct.unpack_from("<HI", d, e)
    sz, off = ptr >> 24, ptr & 0xFFFFFF
    print(f"propiedad {PID:#x}: tamaño {sz} datos en {off:#x} = {bytes(d[off:off + sz])!r}")
    antes = bytes(d)
    d[off:off + sz] = valor[:sz].ljust(sz, b"\0")
    assert len(d) == len(antes), "el fichero no debe cambiar de tamaño"
    nck = suma(d)
    struct.pack_into("<I", d, 0x20, nck)
    ruta.write_bytes(d)
    print(f"escrito {bytes(d[off:off + sz])!r}; checksum {bk.ck:#010x} -> {nck:#010x}; "
          f"releído {Backup(bytes(d)).saca(PID)[1]!r}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
