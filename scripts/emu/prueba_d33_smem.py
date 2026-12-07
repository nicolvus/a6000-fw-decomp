"""D-33 con la memoria del sub-micro persistida (parche `187`).

Arranque 1: NAND sellada copiada, `rtc-persist` con desfase 0 y `submicro-mem=FILE`; se cierra el aviso
y se apaga con la palanca (el invitado guarda lo suyo y el modelo escribe FILE con la memoria del micro).
Arranque 2: mismo par NAND+ficheros. Se mide si el aviso sale y, si no sale, se dispara y se cronometra.
"""
import io
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = ["scripts/emu", "scripts"]
import completa as K
from PIL import Image

RAIZ = Path("/home/nicolas/.cache/a6000-emu/emu-fidelidad")
carpeta = RAIZ / "runs" / "d33-smem"
carpeta.mkdir(parents=True, exist_ok=True)
nand = carpeta / "camara.nand"
if not nand.is_file():
    subprocess.run(["cp", "--reflink=auto", str(RAIZ / "runs/esc-usb/escalera.nand"), str(nand)], check=True)
sd = carpeta / "sd.img"
if not sd.is_file():
    K.sd_crea(sd)
rtc = carpeta / "reloj.bin"
smem = carpeta / "micro.bin"
rtc.write_bytes(b"A6KRTC01" + struct.pack("<q", 0))


def lista():
    out = subprocess.run(["mdir", "-b", "-i", f"{sd}@@{K.SD_OFFSET}", "::/DCIM/10040101"],
                         capture_output=True, text=True, check=False).stdout
    return [x.split("/")[-1] for x in out.split() if x.upper().endswith(".JPG")]


def completo(nombre):
    d = subprocess.run(["mtype", "-i", f"{sd}@@{K.SD_OFFSET}", f"::/DCIM/10040101/{nombre}"],
                       capture_output=True, check=False).stdout
    try:
        im = Image.open(io.BytesIO(d))
        im.draft("RGB", (64, 64))
        im.load()
        return True
    except OSError:
        return False


def arranque(tag, aceptar, disparar):
    s = K.Sesion(nand, carpeta / f"vm-{tag}", sd=sd,
                 extra=("-M", f"sony-a6000,rtc-persist={rtc},submicro-mem={smem}"))
    try:
        time.sleep(140)
        dialogo = K.dialogo(s.captura(carpeta / f"{tag}-antes.png"))
        print(f"{tag}: dialogo al arrancar = {dialogo}", flush=True)
        for i in range(8):
            if not dialogo:
                break
            for k in (("m",) if i % 2 == 0 else ("down", "ret")):
                s.tecla(k)
                time.sleep(1.0)
            time.sleep(1.5)
            dialogo = K.dialogo(s.captura(carpeta / f"{tag}-cierre-{i}.png"))
        print(f"{tag}: dialogo tras cerrarlo = {dialogo}", flush=True)
        print(f"{tag}: micro.bin = {smem.stat().st_size if smem.is_file() else 'no'}", flush=True)
        foto = None
        if disparar:
            antes = set(lista())
            t0 = time.time()
            s.tecla("spc", 1500)
            while time.time() - t0 < 60:
                nuevos = [x for x in lista() if x not in antes]
                if nuevos and completo(nuevos[0]):
                    foto = (nuevos[0], round(time.time() - t0, 3))
                    break
                time.sleep(0.05)
            print(f"{tag}: foto = {foto}", flush=True)
            tras = s.captura(carpeta / f"{tag}-tras-foto.png")
            print(f"{tag}: dialogo tras la foto = {K.dialogo(tras)}; "
                  f"colores = {len(Image.open(tras).convert('RGB').getcolors(1 << 20) or [])}", flush=True)
        if aceptar:
            print(f"{tag}: apagado limpio = {s.apaga()}", flush=True)
            print(f"{tag}: micro.bin despues = {smem.stat().st_size if smem.is_file() else 'no'}", flush=True)
        return foto
    finally:
        s.para()


print("arranque 1 (acepta y apaga):", arranque("uno", aceptar=True, disparar=False), flush=True)
print("arranque 2:", arranque("dos", aceptar=False, disparar=True), flush=True)
