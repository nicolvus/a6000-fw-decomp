"""Vuelca el Backup de la RAM antes y después de aceptar el aviso, con la respuesta del monitor a la vista."""
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = ["scripts/emu", "scripts"]
import completa as K

RAIZ = Path("/home/nicolas/.cache/a6000-emu/emu-fidelidad")
carpeta = RAIZ / "runs" / "d33-bk4"
carpeta.mkdir(parents=True, exist_ok=True)
nand = carpeta / "perfil.nand"
if not nand.is_file():
    subprocess.run(["cp", "--reflink=auto", str(RAIZ / "runs/esc-usb/escalera.nand"), str(nand)], check=True)
sd = carpeta / "sd.img"
if not sd.is_file():
    K.sd_crea(sd)

PA, TAM = 0x82EC0000, 852647
antes, despues = carpeta / "bk4-antes.bin", carpeta / "bk4-despues.bin"

s = K.Sesion(nand, carpeta / "vm", sd=sd)
try:
    time.sleep(140)
    print("dialogo antes:", K.dialogo(s.captura(carpeta / "antes.png")), flush=True)
    print("respuesta pmemsave 1:", repr(s.hmp(f'pmemsave {PA} {TAM} "{antes}"')[-80:]), flush=True)
    print("existe:", antes.is_file(), flush=True)
    s.tecla("ret")
    time.sleep(4)
    print("dialogo despues:", K.dialogo(s.captura(carpeta / "despues.png")), flush=True)
    time.sleep(20)
    print("respuesta pmemsave 2:", repr(s.hmp(f'pmemsave {PA} {TAM} "{despues}"')[-80:]), flush=True)
    print("existe:", despues.is_file(), flush=True)
finally:
    s.para()

if not (antes.is_file() and despues.is_file()):
    raise SystemExit("pmemsave no dejó los ficheros")

a, b = antes.read_bytes(), despues.read_bytes()
cambios = [(i, a[i], b[i]) for i in range(min(len(a), len(b))) if a[i] != b[i]]
print("bytes distintos:", len(cambios), flush=True)
for i, x, y in cambios[:40]:
    print(f"  +0x{i:06x}: {x:02x} -> {y:02x}", flush=True)
import struct

h = a[:0x24]
print("cabecera:", h.hex(" "), flush=True)
if h[0xc:0xe] == b"BK":
    ns, np_ = struct.unpack_from("<II", h, 0x10)
    doff, dsz = struct.unpack_from("<II", h, 0x18)
    es = 6 if h[0xe] == ord("4") else 5
    print(f"BK{h[0xe:0xf].decode()} ns={ns} np={np_} datos=+0x{doff:x} ({dsz} B) entrada={es} B", flush=True)
    for n in range(np_):
        campo = a[0x100 + n * es:0x100 + (n + 1) * es]
        if es == 6:
            ident, off = struct.unpack("<HI", campo)
        else:
            ident, off = campo[0], struct.unpack("<I", campo[1:5])[0]
        for i, _, _ in cambios:
            if doff + off <= i < doff + off + 4:
                print(f"  cambio en la propiedad 0x{ident:06X} (+0x{off:x})", flush=True)
