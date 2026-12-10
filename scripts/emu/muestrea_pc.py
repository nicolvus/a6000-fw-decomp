"""Dónde gira el invitado mientras la foto tarda (ficha EMU-FID-FOTO-RAPIDA).

`mide_foto.py` dice *cuánto* consume; esto dice **dónde**: dispara como la cámara y muestrea el PC
del invitado (`info registers` del monitor HMP, `R15` del núcleo 0) cada `--cada` segundos durante
la ventana de la foto. Devuelve el histograma de PCs y la serie temporal en `pc.json`.

Con los PCs calientes se identifica la función: el kernel arranca en `0x80038000` y los módulos se
cargan en `0x3f000000-0x3fffffff` (`/proc/modules`, volcado `modules.txt`), así que basta
`llvm-objdump -d --triple=armv7 <modulo>.ko` y restar la base. Un PC que se repite sobre el mismo
registro MMIO del modelo es un sondeo que se puede terminar al instante; un PC que salta entre
decenas de direcciones es cómputo real.

    python3 muestrea_pc.py NAND CARPETA [--cada 0.5] [--espera 180]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from completa import Sesion, dialogo, listo, negra, sd_crea, sd_lista  # noqa: E402

def copia(origen: Path, destino: Path) -> None:
    """`cp --reflink=auto`: una NAND de 512 MiB no se duplica por cada corrida."""
    destino.unlink(missing_ok=True)
    subprocess.run(["cp", "--reflink=auto", str(origen), str(destino)], check=True)


def muestrea(nand: Path, carpeta: Path, *, cada: float = 0.5, espera: int = 180,
             segundos: int = 120, sensor: Path | None = None) -> dict:
    carpeta.mkdir(parents=True, exist_ok=True)
    imagen, sd = carpeta / "pc.nand", carpeta / "sd.img"
    copia(nand, imagen)
    sd_crea(sd)
    s = Sesion(imagen, carpeta / "vm", sd=sd, sensor=sensor)
    serie: list[dict] = []
    try:
        time.sleep(segundos)
        # El diálogo de primera vez («Ajuste fecha/hora») no se cierra con Intro —que entra en el
        # renglón resaltado— sino con MENÚ (`m`), como en `explora_menu.despeja`.
        for i in range(10):
            png = s.captura(carpeta / "antes.png")
            if not dialogo(png):
                break
            # Dos formas de diálogo: el de «Ajuste fecha/hora» (renglones, se sale con MENÚ) y el
            # de «Ajustar área/fecha/hora.» (dos botones: Abajo + Intro sobre Cancelar). Se prueban
            # las dos sin mirar el texto, una vuelta cada una.
            for k in (("m",) if i % 2 == 0 else ("down", "ret")):
                s.tecla(k)
                time.sleep(1.5)
            time.sleep(3)
        listo(s, carpeta, 0)
        png = s.captura(carpeta / "antes.png")
        if negra(png):
            raise RuntimeError("la cámara no está en la pantalla de disparo")
        antes = sd_lista(sd)
        t0 = time.time()
        s.tecla("spc", 1500)
        fotos: list[str] = []
        while time.time() - t0 < espera:
            pc = s.pc()
            serie.append({"t": round(time.time() - t0, 2),
                          "pc": f"{pc:08x}" if pc is not None else None})
            if len(serie) % 8 == 0:          # la lista de la SD es cara: no en cada muestra
                fotos = [f for f in sd_lista(sd) if f.upper().startswith("DCIM/") and f not in antes]
                if fotos:
                    serie[-1]["fotos"] = len(fotos)
                    break
            time.sleep(cada)
    finally:
        s.para()
    cuentas = Counter(m["pc"] for m in serie if m["pc"])
    res = {"segundos_hasta_la_foto": (serie[-1]["t"] if serie and serie[-1]["fotos"] else None),
           "muestras": len(serie), "histograma": cuentas.most_common(24), "serie": serie}
    (carpeta / "pc.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nand", type=Path)
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--cada", type=float, default=0.5)
    ap.add_argument("--espera", type=int, default=180)
    ap.add_argument("--segundos", type=int, default=120)
    ap.add_argument("--sensor", type=Path)
    x = ap.parse_args()
    r = muestrea(x.nand, x.carpeta, cada=x.cada, espera=x.espera, segundos=x.segundos, sensor=x.sensor)
    print(json.dumps({k: r[k] for k in ("segundos_hasta_la_foto", "muestras", "histograma")},
                     indent=1, ensure_ascii=False))
    return 0 if r["segundos_hasta_la_foto"] else 1


if __name__ == "__main__":
    os.environ.setdefault("A6K_AUDIO", "none")
    raise SystemExit(main())
