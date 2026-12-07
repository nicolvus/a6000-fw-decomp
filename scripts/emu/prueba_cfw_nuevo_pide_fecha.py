"""Control de D-33: un CFW nuevo vuelve a pedir la fecha.

La escalera por USB con el chip de la cámara (`184`, la última de `orden.txt`) sella la NAND
(`SSBI Create Completed!`) y la deja como queda una cámara recién actualizada: `rtc-lost=on`, sin hora.
Aquí se arranca una copia de esa NAND con los valores por defecto del modelo (`K.Sesion` pone
`rtc-lost=on`) y se mide que **sí** sale el aviso: si no saliera, el parche `188` estaría conservando una
hora que ese CFW nunca tuvo y la cámara dejaría de pedir la fecha al actualizarla.

Uso: prueba_cfw_nuevo_pide_fecha.py [carpeta]   (por defecto RAIZ/runs/d33-control)
"""
import json
import shutil
import sys
import time
from pathlib import Path

sys.path[:0] = ["scripts/emu", "scripts"]
import completa as K
from PIL import Image

RAIZ = Path("/home/nicolas/.cache/a6000-emu/emu-fidelidad")
args = [a for a in sys.argv[1:] if not a.startswith("--")]
carpeta = Path(args[0]) if args else RAIZ / "runs" / "d33-control"
carpeta.mkdir(parents=True, exist_ok=True)
nand, sd = carpeta / "nand.nand", carpeta / "sd.img"
shutil.copyfile(K.nand_sellada(), nand)
if not sd.exists():
    K.sd_crea(sd)


def oscura(png: Path) -> bool:
    return max(Image.open(png).convert("L").getextrema()) < 16


s = K.Sesion(nand, carpeta / "vm", sd=sd)      # rtc-lost=on: la cámara recién actualizada
try:
    aviso, t0, png = None, time.time(), None
    while time.time() - t0 < 90:
        time.sleep(5)
        png = s.captura(carpeta / f"aviso-{int(time.time() - t0):03d}s.png")
        if K.dialogo(png):
            aviso = round(time.time() - t0, 1)
            break
    r = {"nand_de_partida": str(K.SELLADA_NAND), "aviso_a_los_s": aviso,
         "dialogo": K.dialogo(png) if png else None, "negra": oscura(png) if png else None,
         "ulog": len(s.ulog()),
         "apo": [x for x in s.ulog() if "OffFactor" in x or "OFF_BY_APO" in x]}
    (carpeta / "control.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
    print("CONTROL:", json.dumps(r, ensure_ascii=False), flush=True)
finally:
    s.para()
