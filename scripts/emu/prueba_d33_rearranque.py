"""D-33: el aviso de fecha no sale ni en la foto ni al rearrancar (dos arranques, misma NAND y mismo RTC).

Arranque 1: NAND sellada copiada + `rtc-persist=FILE`; el diálogo se cierra con Abajo+Intro, que es lo
que hace el invitado cuando fija la hora: el modelo guarda el desfase en FILE y la NAND queda con el
perfil ya arrancado (D-21: el invitado escribe en la NAND).
Arranque 2: la **misma** copia de NAND y el **mismo** FILE; se mide que no hay diálogo y se dispara.
"""
import io
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = ["scripts/emu", "scripts"]
import completa as K
from PIL import Image

RAIZ = Path("/home/nicolas/.cache/a6000-emu/emu-fidelidad")
carpeta = RAIZ / "runs" / "d33-reboot"
carpeta.mkdir(parents=True, exist_ok=True)
nand = carpeta / "perfil.nand"
if not nand.exists():
    shutil.copyfile(RAIZ / "runs/esc-usb/escalera.nand", nand)
sd = carpeta / "sd.img"
if not sd.exists():
    K.sd_crea(sd)
rtc = carpeta / "reloj.bin"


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


def arranque(tag, cerrar_dialogo, disparar):
    s = K.Sesion(nand, carpeta / f"vm-{tag}", sd=sd,
                 extra=("-M", f"sony-a6000,rtc-persist={rtc}"))
    try:
        time.sleep(140)
        png = carpeta / f"{tag}-antes.png"
        dialogo = K.dialogo(s.captura(png))
        print(f"{tag}: dialogo al arrancar = {dialogo}", flush=True)
        if cerrar_dialogo:
            # el mismo lazo que usa la aceptación: `m` es Cancelar y `down`+`ret` cae en Cancelar
            for i in range(12):
                if not dialogo:
                    break
                for k in (("m",) if i % 2 == 0 else ("down", "ret")):
                    s.tecla(k)
                    time.sleep(1.0)
                time.sleep(1.5)
                dialogo = K.dialogo(s.captura(carpeta / f"{tag}-tras-cerrar-{i}.png"))
                print(f"{tag}: intento {i}, dialogo = {dialogo}", flush=True)
        log = s.qemu_log()
        print(f"{tag}: rtc conservado = {'RTC conservado' in log}", flush=True)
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
            print(f"{tag}: dialogo despues de la foto = {K.dialogo(s.captura(carpeta / f'{tag}-tras-foto.png'))}",
                  flush=True)
        return {"tag": tag, "dialogo": dialogo, "foto": foto}
    finally:
        s.para()


r1 = arranque("arranque1", cerrar_dialogo=True, disparar=False)
print("reloj guardado:", rtc.is_file(), rtc.stat().st_size if rtc.is_file() else 0, flush=True)
print("nand cambiada:", nand.stat().st_size, flush=True)
r2 = arranque("arranque2", cerrar_dialogo=False, disparar=True)
print("RESUMEN:", r1, r2, flush=True)
