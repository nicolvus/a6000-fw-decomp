#!/usr/bin/env python3
"""G127 — el vigilante del de-squeeze en la cámara emulada, con lo que hay hoy (04-12-2026).

Arranca la cámara con la NAND sellada que existe y la SD del vigilante (`LUT/desqueeze`, `desqueeze.sh`,
`desqueeze_watch.sh` y un clip de muestra), y pide consola de invitado por el socket serie (`A6K_SHELL`,
función del motor documentada en `docs/reference/RE_GUEST_SHELL.md`):

* **si hay consola** (hará falta una NAND que arranque Linux en frío): prueba completa.
  1. controles del mecanismo de G29: un hijo `&` muere con SIGHUP y con `trap '' HUP` no;
  2. lanza **la línea del paquete** (extraída del `s_start_android.sh` que viaja en el `.dat`) desde un
     `sh -c` que termina enseguida —la condición de G29— y comprueba `/ps` y `/proc/<pid>`;
  3. copia el clip de muestra a `DCIM/` (aparece con la cámara ya arriba) y espera la ronda del vigilante;
  4. lee log y estado, y saca el clip por el shell serie para medirlo con `ffprobe`/`valida_pasp.py`.

* **si no la hay** (lo que pasa con la NAND sellada: reanuda la instantánea WBI, `/sbin/init` no corre y su
  `shell_loop` de ttyAM1 no abre nada): deja en `sin-shell.txt` el `dmesg` vacío y el anillo de la cámara
  (`entry_resume`, `PM: resume of devices complete`, `Restarting tasks ... done`) y sale con 0. Es la
  alternativa más cercana: el script no hay que tocarlo el día que exista una NAND que arranque en frío.

Uso: `python3 sesion.py` (emulador montado, `mtools`). Deja `sesion.json` y los `NN-*.txt`.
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

CARPETA = ROOT / "build/emu/desqueeze-auto"
NAND = ROOT / "build/emu/SA3-iconos/escalera/escalera.nand"
PAQUETE = ROOT / "build/cfw428-auto/s_start_android.paquete.sh"
MUESTRA = CARPETA / "C0001.crudo.mp4"
PUERTO = int(os.environ.get("A6K_SHELL") or 46423)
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
    """Un comando en el invitado; devuelve la transcripción (comando + salida + código)."""
    r = a6k("run", cmd, timeout=timeout, wait=wait)
    texto = f"$ {cmd}\n{r.stdout}{r.stderr}[rc={r.returncode}]\n"
    apunta(texto.rstrip())
    return texto


def cuenta(transcripcion: str, etiqueta: str) -> int | None:
    """Último valor de `<etiqueta>: <n>` impreso por el invitado (el del comando no trae número)."""
    m = re.findall(rf"{etiqueta}: (\d+)", transcripcion)
    return int(m[-1]) if m else None


def prepara_sd(sd: Path) -> None:
    """Imagen de SD con `LUT/` (binario, lote, vigilante y muestra) y `DCIM/` vacío, por mtools."""
    K.sd_crea(sd)
    stage = CARPETA / "sd"
    shutil.rmtree(stage, ignore_errors=True)
    (stage / "LUT").mkdir(parents=True)
    (stage / "DCIM/100MSDCF").mkdir(parents=True)
    shutil.copyfile(ROOT / "build/desqueeze/desqueeze", stage / "LUT/desqueeze")
    shutil.copyfile(ROOT / "scripts/video/userland/desqueeze.sh", stage / "LUT/desqueeze.sh")
    shutil.copyfile(ROOT / "scripts/video/userland/desqueeze_watch.sh", stage / "LUT/desqueeze_watch.sh")
    shutil.copyfile(MUESTRA, stage / "LUT/muestra.mp4")
    subprocess.run(["mcopy", "-i", f"{sd}@@{K.SD_OFFSET}", "-s", "-Q", str(stage / "LUT"), str(stage / "DCIM"),
                    "::"], check=True)
    apunta("sd: " + " ".join(K.sd_lista(sd)))


def completa(c: Camara, resumen: dict, vivo: str) -> None:
    """La prueba de verdad, cuando el invitado tiene shell."""
    guarda("01-base.txt", sh("date; /bin/busybox uname -a; /bin/ps; /bin/busybox ls -l /android/mnt/sdcard/LUT"))
    a = sh("sh -c '( exec /bin/busybox sleep 600 ) >/tmp/ctlA.log 2>&1 & echo $! >/tmp/ctlA.pid; sleep 1; "
           "kill -HUP $(/bin/busybox cat /tmp/ctlA.pid); sleep 1'; p=$(/bin/busybox cat /tmp/ctlA.pid); "
           "[ -d /proc/$p ] && echo \"CTLA: 1\" || echo \"CTLA: 0\"")
    b = sh("sh -c '( trap \"\" HUP; exec /bin/busybox sleep 601 ) >/tmp/ctlB.log 2>&1 & echo $! >/tmp/ctlB.pid; "
           "sleep 1; kill -HUP $(/bin/busybox cat /tmp/ctlB.pid); sleep 1'; p=$(/bin/busybox cat /tmp/ctlB.pid); "
           "[ -d /proc/$p ] && echo \"CTLB: 1\" || echo \"CTLB: 0\"")
    guarda("02-control-hup.txt", a + "\n" + b)
    resumen["control_A_sin_trap_procesos"] = cuenta(a, "CTLA")          # esperado 0: muere
    resumen["control_B_con_trap_procesos"] = cuenta(b, "CTLB")          # esperado 1: sobrevive

    subprocess.run([sys.executable, str(K.E / "tools/a6kshell.py"), "--port", str(PUERTO), "push",
                    str(PAQUETE), "/android/a6k/s_start_android.sh"], check=True, capture_output=True)
    guarda("03-linea-del-paquete.txt", sh("/bin/busybox sha256sum /android/a6k/s_start_android.sh; "
                                          "/bin/busybox grep -n desqueeze_watch /android/a6k/s_start_android.sh"))
    sh("sh -c \"$(/bin/busybox sed -n '/desqueeze_watch.sh/p' /android/a6k/s_start_android.sh)\"; sleep 3")
    tras = sh(f"date; /bin/ps; echo \"VIVO: $({vivo})\"; /bin/busybox cat /tmp/desqueeze_watch.log")
    guarda("04-vigilante-vivo.txt", tras)
    resumen["procesos_del_vigilante_tras_arrancar"] = cuenta(tras, "VIVO")
    resumen["log_de_arranque"] = "watch: inicio" in tras

    guarda("05-clip-aparece.txt", sh("/bin/busybox md5sum /android/mnt/sdcard/LUT/muestra.mp4; "
                                     "/bin/busybox cp /android/mnt/sdcard/LUT/muestra.mp4 "
                                     "/android/mnt/sdcard/DCIM/100MSDCF/C0001.MP4; date"))
    apunta("esperando 50 s a la ronda del vigilante…")
    time.sleep(50)
    despues = sh(f"date; /bin/ps; echo \"VIVO: $({vivo})\"; /bin/busybox cat /tmp/desqueeze_watch.estado; "
                 "echo ---; /bin/busybox cat /android/mnt/sdcard/LUT/desqueeze.log; echo ---; /bin/busybox ls -l "
                 "/android/mnt/sdcard/DCIM/100MSDCF /tmp; /bin/busybox md5sum "
                 "/android/mnt/sdcard/DCIM/100MSDCF/C0001.MP4")
    guarda("06-clip-despues.txt", despues)
    resumen["procesos_del_vigilante_tras_procesar"] = cuenta(despues, "VIVO")
    resumen["estado_en_tmp"] = "/tmp/desqueeze_watch.estado" in despues
    resumen["lote_lo_registro"] = "desqueeze : 1 clips, 0 fallos" in despues

    r = a6k("pull", "/android/mnt/sdcard/DCIM/100MSDCF/C0001.MP4", str(CARPETA / "C0001.MP4"), timeout=600)
    apunta(f"pull rc={r.returncode} {r.stdout}{r.stderr}")
    resumen["clip_local"] = str(CARPETA / "C0001.MP4")


def main() -> int:
    CARPETA.mkdir(parents=True, exist_ok=True)
    os.environ["A6K_SHELL"] = str(PUERTO)
    resumen: dict = {"puerto": PUERTO, "nand": str(NAND), "pasos": {}}
    with bloqueo():
        c = Camara(CARPETA, sd=True, nand=NAND, traza=False, sonda_lente=False, agente="video-desqueeze")
        resumen["sd"] = str(c.sd)
        prepara_sd(c.sd)
        c.arranca()
        try:
            resumen["pasos"]["arranque_a_live_view"] = c.listo()
            resumen["tiempos_s"] = c.tiempos
            apunta(f"live view tras {c.tiempos.get('listo_s')} s")
            prueba = a6k("run", "[ -d /android/mnt/sdcard/DCIM ] && echo SDOK", wait=20)
            if "SDOK" in prueba.stdout:
                resumen["shell"] = "sí"
                completa(c, resumen["pasos"], "grep -l 'desqueeze[_]watch' /proc/[0-9]*/cmdline 2>/dev/null | "
                                               "/bin/busybox wc -l")
            else:
                resumen["shell"] = "no"
                dm = [l for l in c.sesion.dmesg() if "console" in l.lower() or "ttyAM" in l]
                klog = c.sesion.klog()[-8:]
                guarda("sin-shell.txt", f"dmesg (consola): {len(dm)} líneas\n" + "\n".join(dm) +
                       "\nklog:\n" + "\n".join(klog) + "\na6kshell: " + (prueba.stdout + prueba.stderr).strip() + "\n")
                apunta("SIN SHELL en el invitado: " + (prueba.stderr.strip() or prueba.stdout.strip()))
                resumen["pasos"]["klog_reanuda"] = any("resume" in l for l in klog)
        finally:
            c.para()
    (CARPETA / "sesion.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False))
    (CARPETA / "sesion.log").write_text("\n".join(TRAZA) + "\n")
    apunta(json.dumps(resumen, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
