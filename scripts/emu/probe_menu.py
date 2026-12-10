#!/usr/bin/env python3
"""Sondea los tres niveles del MENÚ (iconos de pestaña, barra de páginas, renglones).

Deja una captura por pulsación para fijar de una vez qué hace `up` desde los renglones y quién mueve
pestaña y quién mueve página. Uso: probe_menu.py SALIDA [--teclas up,up,right,right,down,down]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import camara as C
import completa as K

NAND = K.nand_sellada()      # runs/esc184/escalera.nand (184, chip de la cámara)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", type=Path)
    ap.add_argument("--teclas", default="up,up,right,right,down,down,down")
    ap.add_argument("--nand", type=Path, default=NAND)
    a = ap.parse_args()
    carpeta = a.salida.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    copia, sd = carpeta / "camara.nand", carpeta / "sd.img"
    subprocess.run(["cp", "--reflink=auto", str(a.nand), str(copia)], check=True)
    K.sd_crea(sd)
    s = K.Sesion(copia, carpeta / "vm", sd=sd)
    fuera: list = []
    try:
        fin = time.time() + 240
        while time.time() < fin and s.vivo() and not (any("init (1)" in ln for ln in s.klog()) or s.ulog()):
            time.sleep(5)
        C.listo(s, carpeta)
        s.tecla("m")
        time.sleep(3)
        png = s.captura(carpeta / "00-menu.png")
        fuera.append({"tecla": "m", "png": png.name, "pestana": C.pestana_resaltada(png),
                      "filas": [r["texto"] for r in C.filas_ocr(png)]})
        for i, k in enumerate(a.teclas.split(","), start=1):
            s.tecla(k)
            time.sleep(1.8)
            png = s.captura(carpeta / f"{i:02d}-{k}.png")
            fuera.append({"tecla": k, "png": png.name, "pestana": C.pestana_resaltada(png),
                          "resaltado": C.etiqueta_en(png),
                          "filas": [r["texto"] for r in C.filas_ocr(png)]})
    finally:
        fuera.append({"apagado": s.apaga()})
        (carpeta / "probe.json").write_text(json.dumps(fuera, ensure_ascii=False, indent=1))
        print(json.dumps(fuera, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
