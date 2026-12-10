"""D-33, segundo arranque con el reloj plausible: no sale el aviso, la foto sale y aguanta otro arranque.

Se parte del perfil que dejó el arranque 1 (`runs/d33-reboot/perfil.nand`, la misma NAND ya arrancada
una vez = «perfil guardado tras el primer arranque») y del fichero de reloj que escribió el invitado.
El desfase guardado es el que el invitado fijó (2014), que **no** es un reloj plausible; se pone a 0,
que es la hora del anfitrión —el estado que tiene una cámara con su pila de respaldo— y se arranca dos
veces seguidas con el mismo par NAND+fichero.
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
carpeta = RAIZ / "runs" / "d33-reboot"
nand = carpeta / "perfil.nand"
sd = carpeta / "sd.img"
rtc = carpeta / "reloj.bin"

if not nand.is_file():
    raise SystemExit("falta el perfil del arranque 1: ejecuta antes prueba_d33_rearranque.py")
if not sd.is_file():
    K.sd_crea(sd)

# El invitado fijó 2014 (no es plausible); con desfase 0 lee la hora del anfitrión, como una cámara
# con la pila puesta. Se conserva el fichero original para la evidencia.
original = rtc.read_bytes() if rtc.is_file() else b""
(carpeta / "reloj-que-fijo-el-invitado.bin").write_bytes(original)
rtc.write_bytes(b"A6KRTC01" + struct.pack("<q", 0))
print("reloj original:", original.hex(" "), "-> ahora:", rtc.read_bytes().hex(" "), flush=True)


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


def arranque(tag):
    s = K.Sesion(nand, carpeta / f"vm-{tag}", sd=sd,
                 extra=("-M", f"sony-a6000,rtc-persist={rtc}"))
    try:
        time.sleep(140)
        png = s.captura(carpeta / f"{tag}-antes.png")
        dialogo = K.dialogo(png)
        log = s.qemu_log()
        print(f"{tag}: dialogo = {dialogo}; rtc conservado = {'RTC conservado' in log}; "
              f"stay off = {'stay off' in log}", flush=True)
        antes = set(lista())
        t0 = time.time()
        s.tecla("spc", 1500)
        foto = None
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
        return foto
    finally:
        s.para()


f1 = arranque("b2")
f2 = arranque("b3")
print("RESUMEN: foto en el segundo arranque =", f1, "; en el tercero =", f2, flush=True)
