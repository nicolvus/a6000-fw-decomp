#!/usr/bin/env python3
"""SA-0 — barrido del menú en una sola sesión: dónde está la carpeta Film y qué muestra cada fila.

Herramienta de investigación (la usa `prueba_film.py` para fijar su ruta). Arranca la cámara
emulada, abre el menú, recorre las filas de la primera página con OCR, barre las pestañas y abre
cada fila para ver qué hay dentro; deja todas las capturas y un `barrido.json`.

Uso: barrido.py CARPETA [--sd] [--filas 8] [--pestanas 5]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import harness


def captura_ocr(c: harness.Camara, nombre: str) -> str:
    txt = c.ocr(c.captura(nombre))
    print(f"--- {nombre}\n{txt[:400]}", flush=True)
    with (c.carpeta / "ocr.txt").open("a") as f:
        f.write(f"== {nombre}\n{txt}\n")
    return txt


def arriba(c: harness.Camara, n: int = 9) -> None:
    for _ in range(n):
        c.tecla("up")
        time.sleep(0.25)


def main(carpeta: Path, sd: bool, filas: int, pestanas: int) -> dict:
    out: dict = {"filas": {}, "pestanas": {}, "abre": {}}
    carpeta.mkdir(parents=True, exist_ok=True)
    with harness.bloqueo(), harness.Camara(carpeta, sd=sd) as c:
        c.listo()
        out["dialogos"] = c.dialogos_aceptados
        out["live"] = captura_ocr(c, "00-live")
        c.tecla("m")
        time.sleep(10)
        out["menu"] = captura_ocr(c, "01-menu")
        for n in range(1, filas + 1):
            c.tecla("down")
            time.sleep(1.2)
            out["filas"][n] = captura_ocr(c, f"1{n}-fila-{n}")
        for t in range(1, pestanas + 1):
            arriba(c)
            c.tecla("right")
            time.sleep(1.5)
            out["pestanas"][t] = captura_ocr(c, f"2{t}-pestana-{t}")
        for n in range(filas + 1):
            arriba(c)
            for _ in range(n):
                c.tecla("down")
                time.sleep(0.8)
            c.tecla("ret")
            time.sleep(5)
            out["abre"][n] = captura_ocr(c, f"3{n}-abre-{n}")
            c.tecla("m")          # cierra el menú (o la lista) y vuelve a la vista
            time.sleep(8)
            c.tecla("m")
            time.sleep(10)
        out["backup"] = {hex(k): (c.backup(k) or b"").hex() for k in
                         (0x1070210, 0x1070211, 0x107020C, 0x107020D, 0x1070216, 0x107021A,
                          0x107020E, 0x107020F, 0x1070107)}
        out["resumen"] = c.resumen()
    (carpeta / "barrido.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    carpeta = Path(args[0])
    filas = int(args[args.index("--filas") + 1]) if "--filas" in args else 8
    pestanas = int(args[args.index("--pestanas") + 1]) if "--pestanas" in args else 5
    res = main(carpeta, "--sd" in args, filas, pestanas)
    print(json.dumps({"filas": list(res["filas"]), "resumen": res.get("resumen")}, indent=1, ensure_ascii=False))
