#!/usr/bin/env python3
"""Despierta la 4.35 tras el aviso de PlayMemories y mide qué pantalla queda, sin disparar.

Hipótesis que comprueba: la pantalla negra es el **monitor apagado** con el invitado vivo (D-43x), y
la palanca `o` lo enciende un instante; el medio disparo `s` debería mantenerlo encendido. Se mide el
brillo y el OCR de la captura **inmediatamente** después de cada tecla, no 15 s después (la medida
anterior de `serie_435.hasta_disparo` esperaba 15 s y siempre veía negro).

Uso:
    python3 scripts/g57/despierta_435.py [CARPETA] [--nand NAND] [--intentos 8]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/g57"),
                "/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu"]

import camara as C
import completa as K
import serie_435 as S


def mide(png: Path) -> dict:
    a = np.asarray(Image.open(png).convert("L"))
    return {"media": round(float(a.mean()), 1), "max": int(a.max()),
            "pct40": round(float((a > 40).mean()) * 100, 2),
            "pct120": round(float((a > 120).mean()) * 100, 2),
            "negra": K.negra(png)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta", nargs="?", type=Path, default=RAIZ / "build/emu435/despierta")
    ap.add_argument("--nand", type=Path, default=RAIZ / "build/emu435/usb2/escalera.nand")
    ap.add_argument("--intentos", type=int, default=8)
    a = ap.parse_args(argv)
    carpeta = a.carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    nand = carpeta / "camara.nand"
    if not nand.exists():
        shutil.copyfile(a.nand, nand)
    sd = carpeta / "sd.img"
    if not sd.exists():
        K.sd_crea(sd)
    maquina = (f"sony-a6000,rtc-persist={carpeta / 'reloj.bin'},"
               f"submicro-mem={carpeta / 'micro.bin'},lens=ekit")
    extra = ("-M", maquina,
             "-trace", "enable=a6k_lens_frame", "-D", str(carpeta / "qemu-trace.log"))
    s = K.Sesion(nand, carpeta / "vm", sd=sd, extra=extra, rtc_lost=False)
    diario = (carpeta / "despierta.jsonl").open("a")

    def anota(**kw) -> None:
        kw.setdefault("t", round(time.monotonic(), 1))
        diario.write(json.dumps(kw, ensure_ascii=False) + "\n")
        diario.flush()
        print(json.dumps(kw, ensure_ascii=False), flush=True)

    res: dict = {}
    try:
        time.sleep(55)
        png = s.captura(carpeta / "arranque.png")
        txt = S.ocr(png)
        anota(fase="arranque", **mide(png), ocr=txt[:120])
        if C.aviso_fecha(txt):
            for i, (k, ms) in enumerate(S.ASISTENTE, 1):
                s.tecla(k, ms)
                time.sleep(3.5)
                png = s.captura(carpeta / f"asistente-{i:02d}.png")
                anota(fase="asistente", paso=i, tecla=k, **mide(png), ocr=S.ocr(png)[:100])
        for i in range(1, a.intentos + 1):
            s.tecla("o", 600)
            time.sleep(1.0)
            s.tecla("s", 200)
            time.sleep(1.5)
            png = s.captura(carpeta / f"intento-{i:02d}.png")
            m = mide(png)
            anota(fase="intento", i=i, **m, ocr=S.ocr(png)[:120])
            if m["pct40"] > 1.0:
                res = {"despierta": True, "intento": i, **m, "png": str(png)}
                break
            time.sleep(2)
        res.setdefault("despierta", False)
        res["estado"] = C.estado(s, s.captura(carpeta / "final.png"))
        (carpeta / "despierta.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    finally:
        (carpeta / "klog.txt").write_text("\n".join(s.klog()))
        (carpeta / "ulog.txt").write_text("\n".join(s.ulog()))
        s.para()
        diario.close()
    print(json.dumps(res, ensure_ascii=False, indent=1), flush=True)
    return 0 if res.get("despierta") else 1


if __name__ == "__main__":
    raise SystemExit(main())
