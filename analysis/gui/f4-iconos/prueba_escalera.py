"""F4/ICON-1 — escalera BIS en la máquina completa para un paquete dado, **dentro del bloqueo del arnés**.

Uso: prueba_escalera.py PAQUETE_TAR CARPETA [--minutos N]

Deja en CARPETA: `escalera.nand` (NAND sellada), `escalera.json`, `escalera.log` y, si sella, `nflasha5.bin`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts")]

import completa as K
import harness


def main(paquete: Path, carpeta: Path, minutos: float, dump: Path | None) -> dict:
    carpeta = carpeta.resolve()      # `completa.Sesion` abre el monitor con esta ruta y QEMU corre con otro cwd: tiene que ser absoluta
    carpeta.mkdir(parents=True, exist_ok=True)
    with harness.bloqueo():
        res = K.escalera(paquete.resolve(), carpeta / "escalera", minutos=minutos, dump=None if dump is None else dump.resolve(),
                         setting=[K.Servicio.DMM] if K.Servicio.DMM.is_file() else [])
    (carpeta / "escalera.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("paquete", type=Path)
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--minutos", type=float, default=25)
    ap.add_argument("--sintetica", action="store_true", help="NAND sin volcado de cámara (mknand_synth)")
    a = ap.parse_args()
    main(a.paquete, a.carpeta, a.minutos, None if a.sintetica else K.DUMP)
