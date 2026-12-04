"""Escalera BIS de la 4.28 (sella la WBI) dentro del bloqueo del emulador: deja una NAND que arranca.

Uso: escalera_428.py TAR  CARPETA  [--minutos N]
"""
import json
import sys
from pathlib import Path

sys.path[:0] = ["build/emu425", "scripts", "scripts/emu"]
from harness import bloqueo  # noqa: E402
import completa as K  # noqa: E402

if __name__ == "__main__":
    a = sys.argv[1:]
    tar, carpeta = Path(a[0]), Path(a[1])
    minutos = float(a[a.index("--minutos") + 1]) if "--minutos" in a else 45
    with bloqueo():
        dump = Path(a[a.index("--dump") + 1]) if "--dump" in a else K.DUMP
        res = K.escalera(tar, carpeta, minutos=minutos, dump=dump)
    print(json.dumps(res, indent=1, ensure_ascii=False), flush=True)
