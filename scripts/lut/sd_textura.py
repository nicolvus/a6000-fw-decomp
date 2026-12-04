#!/usr/bin/env python3
"""F3 — deja lista la carpeta que hay que copiar a la raíz de la SD para que el grano llegue al JPEG.

En la cámara el grano lo aplica `lutjpg -t`, que corre desde el shell (lo llama `lutdcim.sh`): no hay nada de
esto en el firmware, así que la tarjeta tiene que llevar las tres piezas. Este script las copia y compila:

    LUT/lutjpg       binario ARM estático (`lutjpg.py`, zig + libjpeg-turbo estática; ~430 KB)
    LUT/LUT1.cube    la LUT 3D que se aplica (por defecto una identidad 17³: deja el color como está y solo añade el grano)
    LUT/lutdcim.sh   el lote: `DCIM/*/*.JPG` → `LUT_OUT/<lut>/g<grano>/<carpeta>_<foto>.JPG`

El grano es el modelo `pelicula` de `textura.c` (FILM-16): ruido de banda limitada en dos escalas, σ(l) con meseta en
medios tonos y caída en sombras y luces, monocromo (sin croma inventado). La intensidad la da el menú Film → Grano y el
tamaño, `FILM_GRANO_TAM` (1 = fino de ~2 px, 4 = grueso, 8 = sólo grumos); ni una cosa ni otra necesitan ficheros.

Después, con la tarjeta en la cámara y el menú Film → Grano en Suave/Medio/Fuerte, se lanza desde telnet:

    sh /android/mnt/sdcard/LUT/lutdcim.sh

Uso: sd_textura.py SALIDA [--cube LUT.cube] [--lutjpg BINARIO]
     sd_textura.py SALIDA --lista          (qué debe llevar la SD, sin escribir nada)
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT / "scripts")]

import cube_a6000 as C
import lutjpg as J

SCRIPT = Path(__file__).parent / "userland/lutdcim.sh"
VIGILANTE = Path(__file__).parent / "userland/grano_watch.sh"
IDENTIDAD = 17           # nodos por eje: suficiente para una identidad exacta y 4 KB de fichero
QUE_LLEVAR = (
    ("LUT/lutjpg", "binario ARM estático; lo compila `lutjpg.py` (zig + libjpeg-turbo estática)"),
    ("LUT/LUT1.cube", "LUT 3D (cualquier `LUT_3D_SIZE` 2…129); la identidad deja el color y solo pone el grano"),
    ("LUT/lutdcim.sh", "el lote que llama a `lutjpg -r -n <tamaño> -t <grano>,0,0,0`"),
    ("LUT/grano_watch.sh", "el vigilante que lanza `lutdcim.sh … ultima` solo, al arrancar (FILM-16)"),
    ("(entorno)", "`FILM_GRANO_TAM=1…16` ajusta el tamaño del grano por lote; por defecto 1, sin fichero"),
    ("DCIM/<carpeta>/*.JPG", "las fotos de la cámara (las escribe ella); los originales no se tocan"),
    ("LUT_OUT/…", "lo crea `lutdcim.sh`: `LUT_OUT/<lut>/g<grano>/<carpeta>_<foto>.JPG`"),
    ("/tmp/film_grano", "NO va en la SD: lo escribe el hilo de la GUI (`films.c`) con la intensidad del menú"),
)


def main(destino: Path, cube: Path | None = None, binario: Path | None = None) -> dict:
    lut = destino / "LUT"
    lut.mkdir(parents=True, exist_ok=True)
    if binario is None:
        binario = J.compila() if J.disponible() else J.SALIDA
    if not Path(binario).exists():
        raise SystemExit(f"falta el binario ARM {binario}: compílalo con `python3 scripts/lut/lutjpg.py`")
    shutil.copyfile(binario, lut / "lutjpg")
    (lut / "lutjpg").chmod(0o755)
    if cube is None:
        C.escribe_cube(lut / "LUT1.cube", lambda x: x, IDENTIDAD, "identidad")
        origen_cube = "identidad 17³"
    else:
        shutil.copyfile(cube, lut / "LUT1.cube")
        origen_cube = str(cube)
    shutil.copyfile(SCRIPT, lut / "lutdcim.sh")
    (lut / "lutdcim.sh").chmod(0o755)
    shutil.copyfile(VIGILANTE, lut / "grano_watch.sh")
    (lut / "grano_watch.sh").chmod(0o755)
    return {"carpeta": str(destino), "lutjpg": str(lut / "lutjpg"), "cube": origen_cube,
            "tamano_lutjpg": (lut / "lutjpg").stat().st_size, "script": str(lut / "lutdcim.sh")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("salida", type=Path, nargs="?")
    ap.add_argument("--cube", type=Path, help="LUT 3D a copiar como LUT/LUT1.cube (por defecto, identidad)")
    ap.add_argument("--lutjpg", type=Path, help="binario ya compilado (por defecto build/lutjpg/lutjpg)")
    ap.add_argument("--lista", action="store_true", help="solo imprimir qué debe llevar la SD")
    a = ap.parse_args()
    if a.lista or a.salida is None:
        for ruta, que in QUE_LLEVAR:
            print(f"{ruta:24s} {que}")
        raise SystemExit(0)
    print(main(a.salida, a.cube, a.lutjpg))
