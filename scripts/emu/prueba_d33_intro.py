"""D-33: el asistente de área/fecha/hora se **completa** (no se cancela) y no vuelve al rearrancar.

Las corridas anteriores cerraban el aviso con `m`/Abajo+Intro, que cae en **Cancelar**, y con eso la
fecha queda «No ajustado» (lo dice la propia pantalla «Ajuste fecha/hora»): la cámara real también
vuelve a preguntar en el siguiente encendido. Aquí el arranque 1 recorre el asistente como un usuario
(Intro → área → Fecha/Hora → cambiar el día → Intro → botón Intro → PlayMemories Aceptar), se apaga con
la palanca, y el arranque 2 —misma NAND, mismo `rtc-persist` y misma memoria del sub-micro (`submicro-mem`, parche 187)— mide el aviso y dispara.

**El arranque 2 se mide a los 45 s, no a los 140** (07-12-2026): a partir de ~1 min sin teclas el propio
invitado hace su autoapagado (`[M_ROOT] setCautionOffFactor() OffFactor : OFF_BY_APO1`, `factor 8` en la
trama del sub-micro) y la pantalla queda negra; medido a 140 s eso parecía «pide apagarse y no llega a la
imagen», y era el APO de la cámara por falta de teclas (`runs/d33f1`: a 45 s pantalla de disparo, aviso no,
foto 6000×4000 con la hora puesta). La carpeta de la SD la nombra el invitado con su fecha
(`10140102`), así que se buscan todas las de `DCIM`.

Uso: prueba_d33_intro.py [carpeta] [--solo-dos]   (por defecto RAIZ/runs/d33-intro)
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
args = [a for a in sys.argv[1:] if not a.startswith("--")]
carpeta = Path(args[0]) if args else RAIZ / "runs" / "d33-intro"
carpeta.mkdir(parents=True, exist_ok=True)
nand, sd, rtc, smem = (carpeta / "perfil.nand", carpeta / "sd.img", carpeta / "reloj.bin",
                       carpeta / "micro.bin")
if not nand.exists():
    shutil.copyfile(K.nand_sellada(), nand)
if not sd.exists():
    K.sd_crea(sd)

# aviso: Intro · área: Intro · lista: Abajo (Fecha/Hora), Intro · editor: Arriba (día 2), Intro ·
# lista: Abajo, Abajo (botón Intro), Intro · PlayMemories: Aceptar
ASISTENTE = ("ret", "ret", "down", "ret", "up", "ret", "down", "down", "ret", "ret")


def oscura(png: Path) -> bool:
    return max(Image.open(png).convert("L").getextrema()) < 16


def carpetas() -> list[str]:
    """Las carpetas de `DCIM`: el invitado nombra la suya con SU fecha (p. ej. `10140102`)."""
    out = subprocess.run(["mdir", "-b", "-i", f"{sd}@@{K.SD_OFFSET}", "::/DCIM"],
                         capture_output=True, text=True, check=False).stdout
    return [x.split("/")[-2] for x in out.split() if x.startswith("::/DCIM/") and not x.endswith("/.")]


def ficheros() -> dict[str, str]:
    """`{nombre: ::/DCIM/<carpeta>/<nombre>}` de los JPEG que hay ahora en la tarjeta."""
    out = {}
    for c in carpetas():
        d = subprocess.run(["mdir", "-b", "-i", f"{sd}@@{K.SD_OFFSET}", f"::/DCIM/{c}"],
                           capture_output=True, text=True, check=False).stdout
        for x in d.split():
            if x.upper().endswith(".JPG"):
                out.setdefault(x.split("/")[-1], f"::/DCIM/{c}/{x.split('/')[-1]}")
    return out


def lista() -> set[str]:
    return set(ficheros())


def completo(nombre: str) -> bool:
    d = subprocess.run(["mtype", "-i", f"{sd}@@{K.SD_OFFSET}", ficheros()[nombre]],
                       capture_output=True, check=False).stdout
    try:
        im = Image.open(io.BytesIO(d))
        im.draft("RGB", (64, 64))
        im.load()
        return True
    except OSError:
        return False


# a los ~1 min sin teclas el invitado hace su autoapagado (APO1) y la pantalla queda negra: el frío se
# mide antes. El arranque del asistente sí necesita el minuto largo (kernel + WBI + userland).
ESPERA_FRIO, ESPERA_FRIO_MAX, ESPERA_ASISTENTE = 45, 80, 140


def arranque(tag: str, completar: bool) -> dict:
    s = K.Sesion(nand, carpeta / f"vm-{tag}", sd=sd, extra=("-M", f"sony-a6000,rtc-persist={rtc},submicro-mem={smem}"))
    try:
        png, t_ini = None, time.time()
        if completar:
            time.sleep(ESPERA_ASISTENTE)
        else:
            # A los 45 s se mide, salvo que la pantalla siga negra: tras un ciclo en caliente el arranque
            # en frío puede tardar más (mantenimiento de la NAND) y esperar de más es peor (APO a ~90 s).
            while True:
                time.sleep(5)
                png = s.captura(carpeta / f"{tag}-0.png")
                if (time.time() - t_ini >= ESPERA_FRIO and not oscura(png)) \
                        or time.time() - t_ini >= ESPERA_FRIO_MAX:
                    break
        if png is None:
            png = s.captura(carpeta / f"{tag}-0.png")
        r = {"tag": tag, "dialogo": K.dialogo(png), "negra": oscura(png), "ulog": len(s.ulog()),
             "medido_a_los_s": round(time.time() - t_ini, 1)}
        if completar:
            for i, k in enumerate(ASISTENTE, 1):
                s.tecla(k)
                time.sleep(3 if i >= len(ASISTENTE) - 1 else 1.5)
                s.captura(carpeta / f"{tag}-{i}.png")
            png = carpeta / f"{tag}-{len(ASISTENTE)}.png"
            r["tras_asistente"] = {"dialogo": K.dialogo(png), "negra": oscura(png)}
            r["apagado_limpio"] = s.apaga()
            # la cámara con la batería puesta: palanca a ON otra vez, reanudación en caliente
            desde = s.marca()
            time.sleep(5)
            s.tecla("o", 600)
            r["encendido"] = bool(s.espera("power-on|hot|resume|Kernel Jump", tope=60, desde=desde))
            time.sleep(60)
            png = s.captura(carpeta / f"{tag}-caliente.png")
            r["caliente"] = {"dialogo": K.dialogo(png), "negra": oscura(png),
                             "lineas": [x.split("sony-a6000: ")[-1] for x in s.qemu_log()[desde:].splitlines()
                                        if "power" in x or "RTC" in x or "DATE" in x][:12]}
            r["apagado_final"] = s.apaga()     # sin esto el arranque 2 sería «batería fuera con la cámara encendida»
        else:
            antes, t0, foto = lista(), time.time(), None
            s.tecla("spc", 1500)
            while time.time() - t0 < 60:
                nuevos = [x for x in lista() if x not in antes]
                if nuevos and completo(nuevos[0]):
                    foto = (nuevos[0], round(time.time() - t0, 3))
                    break
                time.sleep(0.05)
            r["foto"] = foto
            r["dialogo_tras_foto"] = K.dialogo(s.captura(carpeta / f"{tag}-tras-foto.png"))
        log = s.qemu_log()
        r["rtc"] = [x.split("sony-a6000: ")[-1] for x in log.splitlines() if "RTC" in x]
        # el autoapagado del invitado: si sale, la corrida se midió después del APO y no vale
        r["apo"] = [x for x in s.ulog() if "OFF_BY_APO" in x or "factor 8" in x]
        return r
    finally:
        s.para()


r1 = None if "--solo-dos" in sys.argv else arranque("uno", completar=True)
print("arranque 1:", r1, flush=True)
r2 = arranque("dos", completar=False)
print("arranque 2:", r2, flush=True)
print("RESUMEN:", {"uno": r1, "dos": r2,
                   "fiel": not r2["dialogo"] and not r2["negra"] and not r2["dialogo_tras_foto"] and bool(r2["foto"])},
      flush=True)
