#!/usr/bin/env python3
"""Barre el MENÚ de la cámara emulada y localiza una función del CFW por su rótulo.

Recorre las seis pestañas y, en cada una, baja por los renglones leyendo **solo el resaltado**
(`camara.etiqueta_en`), que es lo que cuesta una captura corta. Sirve para encontrar la carpeta
«Picture Profile» que inserta `add_menu_entry.py` sin dar por hecha una posición fija: la posición
depende de la construcción del CFW.

Medido (06-12): el MENÚ solo abre cuando el userland ha terminado de pintar; por eso se espera a que
la pantalla se quede quieta (`camara.espera_pantalla`) y se reintenta la tecla, en vez de dormir.

Uso: explora_menu.py SALIDA [--busca REGEX] [--filas 12] [--nand NAND] [--segundos 240]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import camara as C
import completa as K

NAND = K.nand_sellada()      # runs/esc184/escalera.nand (184, chip de la cámara)


def filas(png: Path) -> list[str]:
    return [r["texto"] for r in C.filas_ocr(png)]


AVISOS = r"sony\.net/pm|playmemories|introducci|disponibilidad"


def despeja(s, carpeta: Path, tope: int = 8) -> Path:
    """Cierra los avisos de PlayMemories y los diálogos antes de leer el menú.

    Medido el 06-12: con esta NAND el aviso «www.sony.net/pm» (un solo botón, «Aceptar») sale **en cada
    arranque** y detrás viene la aplicación «Introducción al servicio»; `pestana_resaltada` daba un
    número también en esas pantallas, así que el barrido creía estar en el menú y pulsaba `up`/`right`
    sobre el aviso. Se cierran por texto: «Aceptar» → `ret`, la aplicación → `m`.
    """
    png = s.captura(carpeta / "despeja.png")
    for _ in range(tope):
        txt = C.texto(png)
        if not re.search(AVISOS, txt, re.IGNORECASE):
            return png
        s.tecla("ret" if re.search(r"aceptar", txt, re.IGNORECASE) else "m")
        time.sleep(2.5)
        png = s.captura(carpeta / "despeja.png")
    return png


def abre_menu(s, carpeta: Path, intentos: int = 6) -> Path:
    """Pulsa MENÚ hasta que esté el menú de verdad.

    Un diálogo de primera vez también tiene dos renglones («Intro / Cancelar»), así que el criterio no
    es «hay texto» sino «hay fila de iconos de pestaña» (`pestana_resaltada`), que solo pinta el menú.
    Medido el 06-12: tras un ciclo BIS de la NAND sellada reaparece «Ajustar área/fecha/hora» y se
    cerraba con `m`, pero el barrido seguía creyendo que estaba en el menú.
    """
    for _ in range(intentos):
        png = despeja(s, carpeta)
        png = C.espera_pantalla(s, carpeta)
        if (C.pestana_resaltada(png) is not None and len(filas(png)) >= 2
                and not re.search(AVISOS, C.texto(png), re.IGNORECASE)):
            return png
        s.tecla("m")
        time.sleep(2.5)
    return s.captura(carpeta / "menu.png")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", type=Path)
    ap.add_argument("--busca", default=r"erfil|rofile")
    ap.add_argument("--filas", type=int, default=12)
    ap.add_argument("--nand", type=Path, default=NAND)
    ap.add_argument("--segundos", type=int, default=240)
    a = ap.parse_args()
    carpeta = a.salida.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    copia, sd = carpeta / "camara.nand", carpeta / "sd.img"
    subprocess.run(["cp", "--reflink=auto", str(a.nand), str(copia)], check=True)
    K.sd_crea(sd)
    s = K.Sesion(copia, carpeta / "vm", sd=sd)
    patron = re.compile(a.busca, re.IGNORECASE)
    fuera: dict = {"pestanas": []}
    try:
        fin = time.time() + a.segundos
        while time.time() < fin and s.vivo() and not (any("init (1)" in ln for ln in s.klog()) or s.ulog()):
            time.sleep(5)
        C.listo(s, carpeta)
        png = abre_menu(s, carpeta)
        fuera["menu_abierto"] = len(filas(png)) >= 2
        for tab in range(6):
            for _ in range(6):                       # a la fila de iconos (arriba del todo)
                s.tecla("up")
                time.sleep(0.4)
            time.sleep(1.0)
            png = despeja(s, carpeta)
            png = s.captura(carpeta / f"tab{tab}.png")
            pestana = C.pestana_resaltada(png)
            vista = {"n": tab, "pestana": pestana, "filas": [], "encontrado": None}
            s.tecla("down")                          # de los iconos a los renglones
            time.sleep(1.0)
            for fila in range(a.filas):
                png = s.captura(carpeta / "fila.png")
                etiqueta = C.etiqueta_en(png)
                vista["filas"].append(etiqueta)
                if patron.search(etiqueta or ""):
                    vista["encontrado"] = {"fila": fila, "etiqueta": etiqueta,
                                           "pantalla": str(carpeta / f"tab{tab}-fila{fila}.png")}
                    png.rename(carpeta / f"tab{tab}-fila{fila}.png")
                    fuera["pestanas"].append(vista)
                    raise _Hallado
                s.tecla("down")
                time.sleep(0.5)
            fuera["pestanas"].append(vista)
            # vuelta arriba y pestaña siguiente (la fila de iconos se mueve con left/right)
            for _ in range(6):
                s.tecla("up")
                time.sleep(0.3)
            s.tecla("right")
            time.sleep(1.5)
    except _Hallado:
        fuera["hallado"] = True
    finally:
        if fuera.get("pestanas"):
            fuera["hallado"] = fuera.get("hallado") or any(p["encontrado"] for p in fuera["pestanas"])
        fuera["apagado"] = s.apaga()
        (carpeta / "explora.json").write_text(json.dumps(fuera, ensure_ascii=False, indent=1))
        print(json.dumps(fuera, ensure_ascii=False, indent=1))
    return 0


class _Hallado(Exception):
    pass


if __name__ == "__main__":
    raise SystemExit(main())
