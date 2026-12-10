#!/usr/bin/env python3
"""menu_cfw.py CARPETA --nand NAND — el menú de la 4.35 en pantalla: Film, PP y las filas del CFW.

Abre el menú en la cámara emulada y **captura** lo que hace falta para el punto 5 del humo:

* `menu.png` — el menú abierto (OCR completo);
* `02-carpeta-film.png`, `03-carpeta-pp.png`, `04-carpeta-cfw.png` — las carpetas que se abren al buscar
  «Film Simulation», «Picture Profile» y «CFW»;
* `06-filas-cfw.png` — la carpeta del CFW con las etiquetas de sus filas leídas una a una;
* `05-ajuste-focus-bracket.png` — la lista de opciones de «Focus Bracket».

La navegación es la del arnés SA-0 (`build/emu425/harness.py`): busca por **OCR** en pestañas, páginas y
renglones, no por coordenadas.

**Aviso medido el 12-12-2026**: el recorrido de renglones se desfasa **una fila** de vez en cuando porque
la pantalla emulada repinta con ~1 s de retraso; en la pasada buena de esa fecha
(`build/emu435/humo-final/menu-intento1/`) la búsqueda de «Film Simulation» entró en la carpeta del CFW
(por eso `02-carpeta-film.png` enseña el CFW: se llama así por la búsqueda, no por lo que contiene) y la de
«CFW» se quedó en una página.  Es un límite del arnés, no del menú: el menú y sus filas están en la
pantalla y en los bytes (`reports/evidence/humo-435-20261212/filas-menu.json`).

Uso:
  sh scripts/agent/pesado.sh -m 4G /home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python \\
      scripts/emu_pruebas/menu_cfw.py build/emu435/humo-final/menu --nand build/emu435/usb2/escalera.nand
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "build/emu425")]
import camara as C
from harness import Camara, bloqueo


def busca(c: Camara, etiqueta: str, pestanas: int) -> dict:
    """`abre_carpeta` con el menú cerrado: la primera pestaña entera y, si no está, las demás."""
    d = c.abre_carpeta(etiqueta, pestanas=1, renglones=12)
    if not d.get("ok") and pestanas > 1:
        d = c.abre_carpeta(etiqueta, pestanas=pestanas, renglones=12)
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--nand", type=Path, default=RAIZ / "build/emu435/usb2/escalera.nand")
    ap.add_argument("--pestanas", type=int, default=7)
    a = ap.parse_args()
    carpeta = a.carpeta.resolve()          # QEMU abre el monitor con esta ruta: absoluta o nada
    carpeta.mkdir(parents=True, exist_ok=True)
    res: dict = {"nand": str(a.nand), "carpetas": {}, "ajustes": {}}
    with bloqueo():
        with Camara(carpeta, sd=True, nand=a.nand, arranque=170, lente=None, sonda_lente=False) as c:
            res["listo"] = {"dialogos": c.listo(), "ocr": c.pantalla_final[:300], "ok": c.pantalla_ok,
                            "segundos": c.tiempos.get("arranque_s")}
            png, txt = c.abre_menu(espera=15)
            res["menu"] = {"png": str(png), "ocr": C.normaliza(txt)[:400]}
            for etiqueta, archivo in (("Film Simulation", "02-carpeta-film"),
                                      ("Picture Profile", "03-carpeta-pp"), ("CFW", "04-carpeta-cfw")):
                d = busca(c, etiqueta, a.pestanas)
                res["carpetas"][etiqueta] = {k: d.get(k) for k in
                                             ("ok", "pestana", "renglon", "vacia", "destino", "renglones")}
                res["carpetas"][etiqueta]["png"] = str(c.captura(archivo))
                if etiqueta == "CFW" and d.get("ok"):
                    filas = []
                    for n in range(4):        # una lectura por fila resaltada: las etiquetas del CFW
                        if n:
                            c.tecla("down")
                            time.sleep(1.8)
                        filas.append(c.resaltado(f"fila-cfw-{n}"))
                    png2, _ = c.pantalla("06-filas-cfw")
                    res["cfw"] = {"filas": filas, "png": str(png2), "filas_ocr": d.get("renglones")}
                    aj = c.abre_ajuste("Focus Bracket", menu_abierto=True)
                    res["ajustes"]["Focus Bracket"] = {k: aj.get(k) for k in
                                                       ("ok", "renglon", "vacia", "destino", "renglones")}
                    res["ajustes"]["Focus Bracket"]["png"] = str(c.captura("05-ajuste-focus-bracket"))
                else:
                    c.tecla("m")            # cerrar el menú para buscar la siguiente carpeta
                    time.sleep(8)
            (carpeta / "menu.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False)[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
