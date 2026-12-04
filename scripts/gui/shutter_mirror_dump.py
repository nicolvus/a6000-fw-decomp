#!/usr/bin/env python3
"""F5 — ¿está vivo el espejo de la AE (`G = 0x43edf684`) en modo A? Volcado dinámico en el arnés.

Por qué existe: el traspaso de F5 dejó la hipótesis «limitar en el emisor de `libObj` (`0x6fc210`
y `0x6fc730`, ids `0x4060`/`0x4072`) hace que OSD y foto coincidan». Esa hipótesis solo se sostiene
si el espejo `G` de `av-cam` —lo único que escriben esos mensajes— alimenta algo. En bytes, los
seis campos de la velocidad de `G` (`+0x1f8`, `+0x29c`, `+0x2a0`, `+0x2e4`, `+0x514`, `+0x51c`)
solo tienen **escritores** (`shutter_limit_scan.py campos 0x43edf684 ...`), ninguno lector.

Esta sonda lo comprueba en la máquina emulada: arranca la NAND sellada, se queda en el modo que se
pida (dial por QOM, que no necesita reiniciar), y guarda el valor de esos seis campos junto al OCR
de la pantalla. Si en modo A el OSD pinta una velocidad y los seis campos siguen a cero, el espejo
no participa: limitar en `libObj` no puede pintar ni exponer nada.

No parchea nada y no escribe en la cámara: solo lee memoria física y pulsa teclas.

Uso (siempre dentro del bloqueo del arnés):

    P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
    $P scripts/gui/shutter_mirror_dump.py build/emu/SA4/f5-espejo [--modos P,A,S,M]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu"), str(ROOT / "scripts/gui")]

from harness import Camara, bloqueo
from shutter_limit_probe import despeja

PHP = 0x40000000                    # el userland de BIONZ corre en +0x40000000 (VA→PA)
G = 0x43EDF684                      # objeto-espejo de la AE en av-cam 3.21
LARGO = 0x580                       # hasta +0x54c, el último campo que se toca
CAMPOS = {                          # nombre → desplazamiento en G (bytes comprobados en el binario)
    "vel_num": 0x1F8,
    "vel_den": 0x29C,
    "min_num": 0x2A0,
    "min_den": 0x2E4,
    "max_num": 0x514,
    "max_den": 0x51C,
    "estado_544": 0x544,
}
DIAL = {"P": 3, "A": 5, "S": 4, "M": 6}                 # posiciones del modelo sony-a6000


def campos(datos: bytes) -> dict[str, int]:
    """Los campos de `CAMPOS` leídos del volcado, como enteros de 32 bits (el `str.w` los escribe así)."""
    return {k: int.from_bytes(datos[o:o + 4], "little") for k, o in CAMPOS.items()
            if o + 4 <= len(datos)}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("carpeta", type=Path)
    p.add_argument("--modos", default="P,A", help="modos a medir, separados por coma (P,A,S,M)")
    p.add_argument("--nand", type=Path, default=None)
    p.add_argument("--espera", type=float, default=8.0, help="s tras girar el dial")
    args = p.parse_args(argv[1:])
    args.carpeta.mkdir(parents=True, exist_ok=True)
    salida: dict = {"carpeta": str(args.carpeta), "G": hex(G), "medidas": []}
    with bloqueo(), Camara(args.carpeta, sd=False, nand=args.nand) as c:
        c.listo()
        salida["ocr_arranque"] = despeja(c, args.carpeta)
        for modo in [m.strip().upper() for m in args.modos.split(",") if m.strip()]:
            if modo not in DIAL:
                print(f"modo desconocido: {modo}", file=sys.stderr)
                continue
            c.sesion.hmp(f"qom-set /machine mode-dial {DIAL[modo]}")
            time.sleep(args.espera)
            png = c.captura(args.carpeta / f"espejo-{modo}.png")
            uno = c.memoria(G + PHP, LARGO)
            time.sleep(4)
            dos = c.memoria(G + PHP, LARGO)
            medida = {
                "modo": modo,
                "png": str(png),
                "ocr": c.ocr(png),
                "campos": campos(uno),
                "campos_4s": campos(dos),
                "bytes_distintos_4s": [i for i in range(len(uno)) if uno[i] != dos[i]],
            }
            salida["medidas"].append(medida)
            (args.carpeta / f"espejo-{modo}.bin").write_bytes(uno)
        salida["backup_modo"] = (c.backup(0x01070104) or b"").hex()   # por si el modo vive ahí
    (args.carpeta / "espejo.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    for m in salida["medidas"]:
        print(m["modo"], m["campos"], "| dist4s:", len(m["bytes_distintos_4s"]))
        print("  OCR:", " ".join(m["ocr"].split())[:160])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
