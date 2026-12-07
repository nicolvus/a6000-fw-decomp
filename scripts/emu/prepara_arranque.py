#!/usr/bin/env python3
"""Fabrica una **imagen de partida**: la NAND sellada, ya fuera de la app de PlayMemories y apagada limpia.

Medido el 06-12 (D-24): la NAND que sella la escalera por USB arranca dentro de la aplicación de
PlayMemories y no en la pantalla de disparo, así que cada prueba paga el desvío (o se queda mirando el
aviso). Basta con salir **una vez**, llegar a la vista en vivo y apagar con la palanca: la cámara
guarda su estado y la NAND resultante arranca lista. Es el «estado de partida predefinido» de la Fase 3.

Uso: prepara_arranque.py CARPETA [--nand NAND] [--pasos 40]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent)]

import camara as C
import completa as K

SELLADA = K.nand_sellada()      # runs/esc184/escalera.nand (184, chip de la cámara)
VIVO = re.compile(r"\bISO\b|FINE|AWB|24M", re.IGNORECASE)


def es_vivo(png: Path) -> bool:
    """Vista en vivo: no es negra, no hay fila de pestañas y el OCR trae las siglas del disparo."""
    return (not K.negra(png)) and C.pestana_resaltada(png) is None and bool(VIVO.search(C.texto(png)))


def tecla_para(png: Path) -> str:
    txt = C.texto(png)
    if re.search(r"aceptar", txt, re.IGNORECASE):
        return "ret"
    if re.search(r"introducci|disponibilidad|servicio", txt, re.IGNORECASE):
        return "m"
    if K.negra(png):
        return "f"
    return "m"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--nand", type=Path, default=SELLADA)
    ap.add_argument("--pasos", type=int, default=40)
    a = ap.parse_args()
    out = a.carpeta.resolve()
    out.mkdir(parents=True, exist_ok=True)
    nand, sd = out / "camara.nand", out / "sd.img"
    subprocess.run(["cp", "--reflink=auto", str(a.nand), str(nand)], check=True)
    K.sd_crea(sd)
    s = K.Sesion(nand, out / "vm", sd=sd)
    fuera: dict = {"teclas": [], "nand_origen": str(a.nand)}
    try:
        fin = time.time() + 240
        while time.time() < fin and s.vivo() and not (any("init (1)" in ln for ln in s.klog()) or s.ulog()):
            time.sleep(5)
        C.listo(s, out)
        for n in range(a.pasos):
            png = s.captura(out / "paso.png")
            if es_vivo(png):
                fuera["vivo_en_paso"] = n
                break
            k = tecla_para(png)
            fuera["teclas"].append(k)
            s.tecla(k)
            time.sleep(2.5)
        else:
            png = s.captura(out / "paso.png")
        fuera["vivo"] = es_vivo(png)
        if fuera["vivo"]:
            (out / "vivo.png").write_bytes(png.read_bytes())
            fuera["apagado"] = bool(s.apaga())        # guarda ajustes: la NAND queda «lista»
            time.sleep(3)
            fuera["nand"] = str(out / "camara.nand")
            fuera["sha256"] = subprocess.run(["sha256sum", str(out / "camara.nand")], capture_output=True,
                                             text=True, check=True).stdout.split()[0]
    finally:
        s.para()
        (out / "prepara.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
        print(json.dumps(fuera, indent=1, ensure_ascii=False))
    return 0 if fuera.get("vivo") else 1


if __name__ == "__main__":
    raise SystemExit(main())
