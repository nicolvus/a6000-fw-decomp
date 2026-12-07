"""Dónde escribe el invitado al aceptar el aviso de área/fecha/hora: 1 GiB de RAM antes y después.

Se vuelca DDR entera (0x80000000, 1 GiB) con el aviso delante, se pulsa Intro y se vuelve a volcar.
El diff dice qué zonas toca el invitado al dar por puesta la fecha; si el estado cae en una zona que el
modelo no conserva entre arranques (la RAM se recarga desde la imagen WBI de la NAND), ahí está el porqué
del aviso repetido (D-33).
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = ["scripts/emu", "scripts"]
import completa as K

RAIZ = Path("/home/nicolas/.cache/a6000-emu/emu-fidelidad")
carpeta = RAIZ / "runs" / "d33-ram"
carpeta.mkdir(parents=True, exist_ok=True)
nand = carpeta / "camara.nand"
if not nand.is_file():
    subprocess.run(["cp", "--reflink=auto", str(RAIZ / "runs/esc-usb/escalera.nand"), str(nand)], check=True)
sd = carpeta / "sd.img"
if not sd.is_file():
    K.sd_crea(sd)

PA, TAM = 0x80000000, 1 << 30
antes, despues = carpeta / "ram-antes.bin", carpeta / "ram-despues.bin"

s = K.Sesion(nand, carpeta / "vm", sd=sd)
try:
    time.sleep(140)
    print("dialogo antes:", K.dialogo(s.captura(carpeta / "antes.png")), flush=True)
    print("volcado 1:", repr(s.hmp(f'pmemsave {PA} {TAM} "{antes}"')[-60:]), flush=True)
    s.tecla("ret")
    time.sleep(5)
    print("dialogo despues:", K.dialogo(s.captura(carpeta / "despues.png")), flush=True)
    time.sleep(20)
    print("volcado 2:", repr(s.hmp(f'pmemsave {PA} {TAM} "{despues}"')[-60:]), flush=True)
finally:
    s.para()

print("tamanos:", antes.stat().st_size, despues.stat().st_size, flush=True)
B = 1 << 20
rangos = []
ini = fin = None
with antes.open("rb") as fa, despues.open("rb") as fb:
    off = 0
    while True:
        x = fa.read(B)
        y = fb.read(B)
        if not x and not y:
            break
        if x != y:
            for k in range(0, max(len(x), len(y)), 4096):
                if x[k:k + 4096] != y[k:k + 4096]:
                    p = off + k
                    if ini is not None and p == fin:
                        fin = p + 4096
                    else:
                        if ini is not None:
                            rangos.append((ini, fin))
                        ini, fin = p, p + 4096
        off += len(x)
if ini is not None:
    rangos.append((ini, fin))
print("rangos:", len(rangos), "bytes:", sum(f - s for s, f in rangos), flush=True)
for s0, f0 in rangos[:30]:
    print(f"  0x{PA + s0:08x}..0x{PA + f0:08x}  ({f0 - s0} B)", flush=True)
