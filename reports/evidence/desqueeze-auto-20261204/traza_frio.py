#!/usr/bin/env python3
"""¿Dónde se queda el init en frío? Arranca la NAND fría con las trazas del modelo de NAND encendidas.

Si el invitado pide bloques de NAND después de que arranque `/sbin/init`, la última traza dice qué leyó
(bloque, página, tamaño) y si la petición se quedó sin respuesta. Si no hay ninguna, el init está esperando
otra cosa. Deja `build/emu/frio-traza/{klog.txt,traza.txt}`.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
from harness import Camara, bloqueo

CARPETA = ROOT / "build/emu/frio-traza"
FRIO = ROOT / "build/emu/frio/frio.nand"
SEGUNDOS = int(sys.argv[1]) if len(sys.argv) > 1 else 90


def main() -> int:
    with bloqueo():
        c = Camara(CARPETA, sd=False, nand=FRIO, sonda_lente=False, arranque=240, traza=False,
                   agente="traza-frio",
                   extra=("-trace", "enable=cxd_nand_op", "-trace", "enable=cxd_nand_arm7_cmd"))
        c.arranca()
        try:
            time.sleep(SEGUNDOS)
            k = c.sesion.klog()
            log = c.sesion.qemu_log().splitlines()
            traza = [ln for ln in log if "cxd_nand" in ln]
            (CARPETA / "klog.txt").write_text("\n".join(k) + "\n")
            (CARPETA / "traza.txt").write_text("\n".join(traza) + "\n")
            print("klog:", len(k), "| trazas:", len(traza))
            for ln in traza[-12:]:
                print(ln)
            print("--- klog últimas 3 ---")
            for ln in k[-3:]:
                print(ln)
        finally:
            c.para()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
