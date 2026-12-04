#!/usr/bin/env python3
"""¿El arranque EN FRÍO llega a userland? Muestrea klog + pantalla cada 20 s (04-12-2026).

NAND `build/emu/frio/frio.nand` (volcado + nflasha15 del paquete + `invl` + BIS=0: frío de verdad).
No lanza nada a mano: solo mira. Si la pantalla se pinta como en la NAND sellada, el invitado está vivo.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
from harness import Camara, bloqueo

CARPETA = ROOT / "build/emu/frio-vivo"
FRIO = ROOT / "build/emu/frio/frio.nand"


def brillo(png: Path) -> float:
    from PIL import Image, ImageStat
    return round(ImageStat.Stat(Image.open(png).convert("L")).mean[0], 2)


def main() -> int:
    with bloqueo():
        c = Camara(CARPETA, sd=False, nand=FRIO, sonda_lente=False, arranque=240, traza=False,
                   agente="vivo-frio")
        c.arranca()
        filas = []
        try:
            for i in range(12):
                time.sleep(20)
                k = c.sesion.klog()
                png = c.sesion.captura(CARPETA / f"{i:02d}.png")
                fila = {"t": round(time.monotonic() - c.t0, 0), "klog": len(k), "brillo": brillo(png),
                        "ult": k[-1][:110] if k else ""}
                filas.append(fila)
                print(json.dumps(fila, ensure_ascii=False), flush=True)
        finally:
            (CARPETA / "klog.txt").write_text("\n".join(c.sesion.klog()) + "\n")
            (CARPETA / "muestras.json").write_text(json.dumps(filas, indent=1, ensure_ascii=False))
            c.para()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
