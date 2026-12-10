#!/usr/bin/env python3
"""Lee ids del `Backup.bin` REAL de la cámara desde un volcado de NAND (sin cámara, sin QEMU).

Los volcados de `analysis/camera-dumps/nand-*/dev_nflasha2.bin` son la partición `/setting` de la A6000 real (FAT12 desde el offset 0);
su `Backup.bin` (852 647 B, `BK4`) es el NVRAM que la cámara guardó al apagar. Sirve para cerrar «el valor en la cámara» de un ajuste
sin pedirlo a la cámara.

Uso:
  backup_real.py DIRECTORIO_DEL_VOLCADO ID [ID…]      # ids en hexadecimal, p. ej. 0107010E 920020
  backup_real.py --todos DIRECTORIO_DEL_VOLCADO       # un id por línea con su valor
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "emu")]
import ajustes_nand as A
import camara as C


def backup_real(volcado: Path) -> C.Backup:
    """`Backup` del volcado (carpeta con `dev_nflasha2.bin`, o el propio fichero)."""
    p = volcado / "dev_nflasha2.bin" if volcado.is_dir() else volcado
    return C.Backup(A.lee(p, inicio=0))


def main(argv: list[str]) -> int:
    if len(argv) < 3 and "--todos" not in argv:
        print(__doc__)
        return 2
    todos = "--todos" in argv
    resto = [a for a in argv[1:] if a != "--todos"]
    bk = backup_real(Path(resto[0]))
    if todos:
        for pid in sorted(getattr(bk, "ids", list)()):
            v = bk.get(pid)
            print(f"{pid:#010x} {v.hex() if v else ''}")
        return 0
    for s in resto[1:]:
        pid = int(s, 16)
        v = bk.get(pid)
        print(f"{pid:#010x} = {v.hex() if v is not None else 'AUSENTE'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
