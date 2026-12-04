"""Navega el menú del CFW en el arnés hasta la fila «Film Simulation» y prueba Off ↔ 2 ↔ 1, y PP.

Uso: menu_film.py CARPETA_ABSOLUTA [--sd] [--nand RUTA] [--solo-menu]
Un solo QEMU, siempre dentro de `with bloqueo()` (arnés de SA-0).
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path[:0] = ["build/emu425", "scripts", "scripts/emu", "scripts/lut", "scripts/gui"]
from harness import Camara, bloqueo  # noqa: E402

DIALOGO = ("Ajustar area", "Configuraci", "Nueva York", "Bogot", "verano", "01-01-2014", "Seleccionar")


def snip(t: str, n: int = 130) -> str:
    return " ".join(t.split())[:n]


def main(carpeta: Path, sd: bool, nand: str | None, solo_menu: bool) -> None:
    log, res = [], {"pasos": []}
    with bloqueo():
        with Camara(carpeta, sd=sd, nand=nand or None) as c:
            t0 = time.monotonic()

            def paso(nombre, *teclas, pausa=2.2):
                for t in teclas:
                    c.tecla(t)
                    time.sleep(pausa)
                png = c.captura(nombre)
                txt = c.ocr(png)
                log.append(f"{nombre:>26} [{' '.join(teclas) or '-':>10}] {snip(txt)}")
                print(log[-1], flush=True)
                res["pasos"].append({"paso": nombre, "teclas": list(teclas), "texto": snip(txt, 400)})
                return txt

            # 1. arranque: quitar el reloj/área de una NAND sin pila («Intro» acepta; si no, «Cancelar»)
            for k in range(20):
                txt = paso("00-arranque.png")
                if not any(s in txt for s in DIALOGO):
                    break
                c.tecla("ret" if k % 2 else "down")
                time.sleep(2)
                c.tecla("ret")
                time.sleep(6)
            res["arranque_s"] = round(time.monotonic() - t0, 1)
            res["dialogos"] = k

            paso("01-live.png")
            paso("10-menu.png", "m", pausa=6)
            paso("11-up1.png", "up", pausa=2)
            paso("12-up2.png", "up", pausa=2)
            for k in range(1, 7):
                paso(f"13-tab{k}.png", "right", pausa=2.5)
            if solo_menu:
                res["log"] = log
                (carpeta / "menu.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
                (carpeta / "traza.txt").write_text("\n".join(log))
                return
            # 2. páginas dentro de la pestaña
            for k in range(1, 7):
                paso(f"20-pag{k}.png", "down", pausa=2.0)
            res["log"] = log
            res["resumen"] = c.resumen()
            (carpeta / "menu.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
            (carpeta / "traza.txt").write_text("\n".join(log))
            print(json.dumps(res["resumen"], indent=1, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    c = Path(args[0])
    nand = None
    if "--nand" in args:
        nand = args[args.index("--nand") + 1]
    main(c, "--sd" in args, nand, "--solo-menu" in args)
