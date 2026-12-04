#!/usr/bin/env python3
"""Arranque en frío CON la SD del vigilante puesta: ¿pasa de `/sbin/init` o se queda esperándola?

Igual que `vivo_frio.py` (misma NAND en frío) pero con la SD de verdad: `LUT/desqueeze_watch.sh`,
`LUT/desqueeze.sh`, `LUT/desqueeze` y un clip sin `pasp` en `DCIM/100MSDCF/`. Solo mira: klog + pantalla.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
import completa as K
from harness import Camara, bloqueo

CARPETA = ROOT / "build/emu/frio-sd"
FRIO = ROOT / "build/emu/frio/frio.nand"
MUESTRA = ROOT / "build/emu/desqueeze-auto/C0001.crudo.mp4"
PASOS = int(sys.argv[1]) if len(sys.argv) > 1 else 12


def sh(*a: str) -> None:
    subprocess.run(list(a), check=True)


def prepara_sd(sd: Path) -> None:
    K.sd_crea(sd)
    stage = CARPETA / "sd"
    shutil.rmtree(stage, ignore_errors=True)
    (stage / "LUT").mkdir(parents=True)
    (stage / "DCIM/100MSDCF").mkdir(parents=True)
    for origen, destino in ((ROOT / "build/desqueeze/desqueeze", "LUT/desqueeze"),
                            (ROOT / "scripts/video/userland/desqueeze.sh", "LUT/desqueeze.sh"),
                            (ROOT / "scripts/video/userland/desqueeze_watch.sh", "LUT/desqueeze_watch.sh"),
                            (MUESTRA, "LUT/muestra.mp4"), (MUESTRA, "DCIM/100MSDCF/C0001.MP4")):
        shutil.copyfile(origen, stage / destino)
    sh("mcopy", "-i", f"{sd}@@{K.SD_OFFSET}", "-s", "-Q", str(stage / "LUT"), str(stage / "DCIM"), "::")
    print("sd:", " ".join(K.sd_lista(sd)), flush=True)


def brillo(png: Path) -> float:
    from PIL import Image, ImageStat
    return round(ImageStat.Stat(Image.open(png).convert("L")).mean[0], 2)


def main() -> int:
    with bloqueo():
        c = Camara(CARPETA, sd=True, nand=FRIO, sonda_lente=False, arranque=240, traza=False,
                   agente="vivo-frio-sd")
        c.arranca()
        prepara_sd(c.sd)
        filas = []
        try:
            for i in range(PASOS):
                time.sleep(20)
                k = c.sesion.klog()
                png = c.sesion.captura(CARPETA / f"{i:02d}.png")
                fila = {"t": round(time.monotonic() - c.t0, 0), "klog": len(k), "brillo": brillo(png),
                        "ult": k[-1][:120] if k else ""}
                filas.append(fila)
                print(json.dumps(fila, ensure_ascii=False), flush=True)
                if "partitions" in "\n".join(k[-3:]):
                    pass
        finally:
            (CARPETA / "klog.txt").write_text("\n".join(c.sesion.klog()) + "\n")
            (CARPETA / "muestras.json").write_text(json.dumps(filas, indent=1, ensure_ascii=False))
            c.para()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
