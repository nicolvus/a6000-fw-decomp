#!/usr/bin/env python3
"""G127 — el vigilante del de-squeeze **arranca solo** en la cámara emulada, en frío (04-12-2026).

NAND: volcado real de la cámara + el paquete `build/cfw428-auto/package-4.28/firmware_packed.dat`
programada con `instala_paquete_nand.instala` + `provision.sh` (sin actualizador). El paquete ya trae
`nflasha5` con la cabecera `invl` (0x40000 B, el `ud_wbi_drop` del instalador), así que Loader3 **no**
restaura la instantánea WBI y el arranque es **en frío**: corre `/sbin/init` → `/usr/bin/s_start_android.sh`
→ la línea del gancho → el vigilante.

SD: `LUT/{desqueeze,desqueeze.sh,desqueeze_watch.sh,muestra.mp4}` y **un clip OpenGate sin `pasp`** en
`DCIM/100MSDCF/C0001.MP4` (el «clip del arranque»). Después, con la cámara ya arriba, se copia otro clip
(el caso diferido) y se espera una vuelta del vigilante. Nadie ordena el de-squeeze: solo se mira.

Uso: `python3 sesion_frio.py` (emulador montado, mtools, NAND en `build/emu/frio/frio.nand`). Deja
`frio-sesion.json`, `frio-sesion.log`, los `NN-*.txt` y los clips en `build/emu/desqueeze-auto-frio/`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
import completa as K
from harness import Camara, bloqueo

CARPETA = ROOT / "build/emu/desqueeze-auto-frio"
NAND = ROOT / "build/emu/frio/frio.nand"
MUESTRA = ROOT / "build/emu/desqueeze-auto/C0001.crudo.mp4"     # 1920×1080 sin pasp (Sony no lo escribe)
PUERTO = int(os.environ.get("A6K_SHELL") or 46533)
TRAZA: list[str] = []


def apunta(texto: str) -> None:
    print(texto, flush=True)
    TRAZA.append(texto)


def guarda(nombre: str, texto: str) -> None:
    (CARPETA / nombre).write_text(texto)


def a6k(*args: str, timeout: float = 180, wait: float = 0) -> subprocess.CompletedProcess:
    espera = ["--wait", str(wait)] if wait else []
    return subprocess.run([sys.executable, str(K.E / "tools/a6kshell.py"), "--port", str(PUERTO),
                           "--timeout", str(timeout), *espera, *args], capture_output=True, text=True,
                          timeout=timeout + wait + 60, check=False)


def sh(cmd: str, timeout: float = 180, wait: float = 0) -> str:
    r = a6k("run", cmd, timeout=timeout, wait=wait)
    texto = f"$ {cmd}\n{r.stdout}{r.stderr}[rc={r.returncode}]\n"
    apunta(texto.rstrip())
    return texto


def cuenta(transcripcion: str, etiqueta: str) -> int | None:
    m = re.findall(rf"{etiqueta}: (\d+)", transcripcion)
    return int(m[-1]) if m else None


VIVO = ("echo \"VIVO: $(/bin/busybox grep -l 'desqueeze[_]watch' /proc/[0-9]*/cmdline 2>/dev/null | "
        "/bin/busybox wc -l)\"")


def prepara_sd(sd: Path) -> None:
    """SD con `LUT/` (binario, lote, vigilante y muestra) y el clip del arranque en `DCIM/`."""
    K.sd_crea(sd)
    stage = CARPETA / "sd"
    shutil.rmtree(stage, ignore_errors=True)
    (stage / "LUT").mkdir(parents=True)
    (stage / "DCIM/100MSDCF").mkdir(parents=True)
    shutil.copyfile(ROOT / "build/desqueeze/desqueeze", stage / "LUT/desqueeze")
    shutil.copyfile(ROOT / "scripts/video/userland/desqueeze.sh", stage / "LUT/desqueeze.sh")
    shutil.copyfile(ROOT / "scripts/video/userland/desqueeze_watch.sh", stage / "LUT/desqueeze_watch.sh")
    shutil.copyfile(MUESTRA, stage / "LUT/muestra.mp4")
    shutil.copyfile(MUESTRA, stage / "DCIM/100MSDCF/C0001.MP4")
    subprocess.run(["mcopy", "-i", f"{sd}@@{K.SD_OFFSET}", "-s", "-Q", str(stage / "LUT"), str(stage / "DCIM"),
                    "::"], check=True)
    apunta("sd: " + " ".join(K.sd_lista(sd)))


def main() -> int:
    CARPETA.mkdir(parents=True, exist_ok=True)
    os.environ["A6K_SHELL"] = str(PUERTO)
    res: dict = {"puerto": PUERTO, "nand": str(NAND), "pasos": {}}
    with bloqueo():
        c = Camara(CARPETA, sd=True, nand=NAND, traza=False, sonda_lente=False, arranque=240,
                   agente="video-desqueeze")
        res["sd"] = str(c.sd)
        prepara_sd(c.sd)
        c.arranca()
        try:
            # 1) el shell del invitado es la señal de que Linux/init arrancaron EN FRÍO
            t0 = time.monotonic()
            listo = a6k("run", "echo SHELL_OK; /bin/busybox cat /proc/uptime", wait=900)
            res["pasos"]["shell_a_los_s"] = round(time.monotonic() - t0, 1)
            res["pasos"]["shell"] = "SHELL_OK" in listo.stdout
            if not res["pasos"]["shell"]:
                guarda("00-sin-shell.txt", listo.stdout + listo.stderr)
                apunta("sin shell: " + (listo.stderr or listo.stdout).strip())
                return 1
            # 2) el vigilante, ya arrancado por s_start_android.sh (nadie lo ha lanzado a mano)
            arranque = sh(f"date; /bin/busybox cat /proc/uptime; /bin/ps; {VIVO}; "
                          "/bin/busybox cat /tmp/desqueeze_watch.log; /bin/busybox ls -l "
                          "/android/mnt/sdcard/LUT /android/mnt/sdcard/DCIM/100MSDCF")
            guarda("01-vigilante-al-arrancar.txt", arranque)
            res["pasos"]["vivos_al_arrancar"] = cuenta(arranque, "VIVO")
            res["pasos"]["log_watch_inicio"] = "watch: inicio" in arranque

            # 3) el clip del arranque: su fecha es la del PC (futuro para la cámara), se pone al día y se espera
            sh("touch /android/mnt/sdcard/DCIM/100MSDCF/C0001.MP4; /bin/busybox ls -l "
               "/android/mnt/sdcard/DCIM/100MSDCF/C0001.MP4; date")
            apunta("esperando 50 s a la vuelta del vigilante (clip del arranque)…")
            time.sleep(50)
            uno = sh(f"/bin/ps; {VIVO}; /bin/busybox cat /tmp/desqueeze_watch.estado; echo ---; "
                     "/bin/busybox cat /android/mnt/sdcard/LUT/desqueeze.log; echo ---; /bin/busybox ls -l "
                     "/android/mnt/sdcard/DCIM/100MSDCF")
            guarda("02-clip-del-arranque.txt", uno)
            res["pasos"]["estado_tras_el_primero"] = "/android/mnt/sdcard/DCIM/100MSDCF/C0001.MP4" in uno
            res["pasos"]["lote_una_vez"] = "desqueeze : 1 clips, 0 fallos" in uno
            a6k("pull", "/android/mnt/sdcard/DCIM/100MSDCF/C0001.MP4", str(CARPETA / "C0001.MP4"), timeout=600)

            # 4) el caso diferido: un clip nuevo con la cámara ya arriba, sin ordenar nada
            sh("/bin/busybox cp /android/mnt/sdcard/LUT/muestra.mp4 "
               "/android/mnt/sdcard/DCIM/100MSDCF/C0002.MP4; /bin/busybox ls -l "
               "/android/mnt/sdcard/DCIM/100MSDCF/C0002.MP4")
            apunta("esperando 50 s al clip diferido…")
            time.sleep(50)
            dos = sh(f"{VIVO}; /bin/busybox cat /tmp/desqueeze_watch.estado; echo ---; /bin/busybox cat "
                     "/android/mnt/sdcard/LUT/desqueeze.log; echo ---; /bin/busybox ls -l "
                     "/android/mnt/sdcard/DCIM/100MSDCF")
            guarda("03-clip-diferido.txt", dos)
            res["pasos"]["estado_tras_el_diferido"] = "/android/mnt/sdcard/DCIM/100MSDCF/C0002.MP4" in dos
            res["pasos"]["vigilante_sigue_vivo"] = (cuenta(dos, "VIVO") or 0) >= 1
            a6k("pull", "/android/mnt/sdcard/DCIM/100MSDCF/C0002.MP4", str(CARPETA / "C0002.MP4"), timeout=600)

            # 5) live view (la UI, con todo lo anterior ya medido)
            res["pasos"]["live_view_dialogos"] = c.listo()
            res["tiempos_s"] = c.tiempos
        finally:
            c.para()
    (CARPETA / "frio-sesion.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    (CARPETA / "frio-sesion.log").write_text("\n".join(TRAZA) + "\n")
    apunta(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
