#!/usr/bin/env python3
"""Prueba de integración del gancho del arranque: el texto **exacto** que viaja en el firmware, con el
`busybox` real de la cámara y el binario del de-squeeze, bajo `qemu-arm` y un `chroot` sin privilegios.

Qué se ejecuta y con qué
------------------------
* `/usr/bin/s_start_android.sh` se saca del **paquete** (`.dat` → `nflasha15` TPZL → ext2 → `debugfs`), no
  de una copia del árbol de trabajo, y se comprueba que lleva el bloque del generador
  (`scripts/gui/build_cfw_hooks.GANCHO_WATCH`).
* `/bin/busybox` y las libs de `/lib` se sacan del **rootfs de la cámara** (`nflasha7` del firmware 3.21
  que el 4.28 no toca): es el busybox de 91 applets que corre en la cámara, con sus symlinks de applet.
* `LUT/{desqueeze,desqueeze.sh,desqueeze_watch.sh}` van a `/android/mnt/sdcard`, y un MP4 1920×1080 sin
  `pasp` (x264 en el host) a `/android/mnt/sdcard/DCIM/100MSDCF/CLIP.MP4`.

Qué se sustituye (dobles inocuos, **nunca** en el texto del script)
------------------------------------------------------------------
* `/bin/mount`: doble que falla con `exit 32`. En la cámara monta tmpfs/ext2/vfat; aquí no hay dispositivos
  y, si el `tmpfs` de verdad llegara a montarse sobre `/android`, taparía la SD preparada. El resto del
  script corre igual, y el gancho está **antes** de todo lo que depende de esos montajes.
* `/usr/bin/ramdisk.img` (gzip vacío) y `/usr/kmod/usbg_adb.ko` (16 B): existen y no hacen nada.
* `/dev/null` y `/dev/zero`: ficheros vacíos (el kernel no deja crear nodos en un espacio de nombres de
  usuario); sirven para los redirects.
* `/lib64/ld-linux-x86-64.so.2`, `/usr/lib` y `/usr/bin/qemu-arm`: se **montan** desde el host (solo
  lectura de hecho) para que el intérprete x86 de `qemu-arm` pueda arrancar dentro del chroot.

Cómo se corre
-------------
`unshare -r -m` da un espacio de nombres de usuario+montaje: dentro se registra `qemu-arm` en una instancia
privada de `binfmt_misc`, se montan los dobles y se hace `chroot`. El padre del gancho se ejecuta y termina;
el vigilante sigue vivo en el mismo espacio de nombres (pids del host), y desde fuera se le manda `SIGHUP`
para comprobar que `trap '' HUP` hace su trabajo.

Uso
---
    python3 scripts/video/prueba_gancho_arranque.py [--dat DAT] [--salida CARPETA] [--verboso]

Deja `gancho-chroot.txt` (transcripción) y `gancho-chroot.json` (mediciones) en `--salida`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "scripts/video")]

DAT = ROOT / "build/cfw428-auto/package-4.28/firmware_packed.dat"
N7 = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha7"
RAIZ = ROOT / "build/desqueeze/raiz"
CLIPS = ROOT / "build/desqueeze/clips"
SALIDA = ROOT / "reports/evidence/desqueeze-auto-20261204"
DESQ = ROOT / "build/desqueeze/desqueeze"
LUT = ROOT / "scripts/video/userland"

# Applets que usan los scripts (`sh` y sus builtins, `date -r`, `grep`, `sleep`, `cp`, `chmod`) más los que
# toca `s_start_android.sh` antes del gancho y los que hacen falta para mirar por dentro.
APPLETS = [
    "sh", "ash", "date", "grep", "egrep", "fgrep", "sleep", "cp", "chmod", "mkdir", "rmdir", "rm", "mv", "ln",
    "cat", "ls", "touch", "dd", "gzip", "gunzip", "zcat", "cpio", "tar", "insmod", "lsmod", "rmmod", "modprobe",
    "taskset", "chroot", "kill", "killall", "pidof", "sync", "true", "false", "echo", "pwd", "readlink", "sed",
    "sort", "tail", "head", "uniq", "wc", "xargs", "expr", "basename", "dirname", "md5sum", "sha1sum", "usleep",
    "test", "cmp", "cut", "uname", "mktemp", "umount", "pivot_root", "switch_root", "reboot", "poweroff",
    "halt", "stty", "dmesg", "klogd", "syslogd",
]

LIBS = ("ld-2.11.2.so", "libc-2.11.2.so", "libcrypt-2.11.2.so", "libm-2.11.2.so", "libdl-2.11.2.so",
        "libpthread-2.11.2.so", "librt-2.11.2.so", "libresolv-2.11.2.so")
ENLACES_LIB = {"ld-linux.so.3": "ld-2.11.2.so", "libc.so.6": "libc-2.11.2.so",
               "libcrypt.so.1": "libcrypt-2.11.2.so", "libm.so.6": "libm-2.11.2.so",
               "libdl.so.2": "libdl-2.11.2.so", "libpthread.so.0": "libpthread-2.11.2.so",
               "librt.so.1": "librt-2.11.2.so", "libresolv.so.2": "libresolv-2.11.2.so"}

BINFMT = (r":qemu-arm:M::\x7fELF\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\x28\x00:"
          r"\xff\xff\xff\xff\xff\xff\xff\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff:"
          r"/usr/bin/qemu-arm:F")

TRAZA: list[str] = []


def apunta(texto: str = "", *, verboso: bool = True) -> None:
    if verboso:
        print(texto, flush=True)
    TRAZA.append(texto)


def sh(*args: str, check: bool = True, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=check, capture_output=True, text=True, **kw)


# ------------------------------------------------------------------------------------------ piezas


def script_del_paquete(dat: Path) -> bytes:
    """`/bin/s_start_android.sh` tal como viaja en el `nflasha15` del `.dat` (TPZL → ext2 → debugfs)."""
    import completa as K
    from e25_27 import tarball, tpzl

    with tempfile.TemporaryDirectory(dir=ROOT / "build/tmp") as t:
        tmp = Path(t)
        entradas = tarball.parse(K._tar(dat, tmp).read_bytes())[0]
        blob = next((e.data for e in entradas if e.name == "0700_part_image/dev/nflasha15"), None)
        if blob is None:
            raise RuntimeError(f"el paquete {dat} no trae 0700_part_image/dev/nflasha15")
        img = tmp / "usr.ext2"
        img.write_bytes(tpzl.TpzlImage.parse(blob).decompressed())
        return subprocess.run(["debugfs", "-R", "cat /bin/s_start_android.sh", str(img)],
                              capture_output=True, check=True).stdout


def busybox_y_libs(n7: Path) -> tuple[bytes, dict[str, bytes]]:
    """`/bin/busybox` y las libs de `/lib` del rootfs de la cámara (nflasha7 TPZL → ext2 → debugfs)."""
    from e25_27 import tpzl

    with tempfile.TemporaryDirectory(dir=ROOT / "build/tmp") as t:
        tmp = Path(t)
        img = tmp / "rootfs.ext2"
        img.write_bytes(tpzl.TpzlImage.parse(n7.read_bytes()).decompressed())
        bb = subprocess.run(["debugfs", "-R", "cat /bin/busybox", str(img)],
                            capture_output=True, check=True).stdout
        if bb[:4] != b"\x7fELF":
            raise RuntimeError("el /bin/busybox extraído no es un ELF")
        libs = {}
        for nombre in LIBS:
            d = subprocess.run(["debugfs", "-R", f"cat /lib/{nombre}", str(img)], capture_output=True, check=False)
            if d.returncode == 0 and d.stdout:
                libs[nombre] = d.stdout
        return bb, libs


def clip(ruta: Path) -> Path:
    """MP4 1920×1080 (SAR 1:1, sin `pasp`) con x264 en el host; se reutiliza si ya está."""
    if ruta.exists():
        return ruta
    ruta.parent.mkdir(parents=True, exist_ok=True)
    sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1920x1080:rate=25",
       "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "1",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(ruta))
    return ruta


def ffprobe(ruta: Path) -> str:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,sample_aspect_ratio,display_aspect_ratio", "-of", "default=nw=1",
                        str(ruta)], capture_output=True, text=True, check=False)
    return r.stdout.strip()


def sar(ruta: Path) -> str:
    for linea in ffprobe(ruta).splitlines():
        if linea.startswith("sample_aspect_ratio="):
            return linea.split("=", 1)[1]
    return ""


def md5_fotogramas(ruta: Path) -> str:
    """md5 de los fotogramas decodificados (mismo contenido de imagen antes y después)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ruta), "-map", "0:v", "-f", "md5", "-"],
                       capture_output=True, text=True, check=False)
    return r.stdout.strip().split("=")[-1]


# ------------------------------------------------------------------------------------------ raíz falsa


def arma_raiz(script: bytes, bb: bytes, libs: dict[str, bytes], mp4: Path) -> dict[str, str]:
    if RAIZ.exists():
        shutil.rmtree(RAIZ)
    for d in ("bin", "lib", "lib64", "dev", "proc", "etc", "mnt", "sbin", "tmp", "usr/bin", "usr/lib",
              "usr/kmod", "usr/sbin", "android/mnt/sdcard/LUT", "android/mnt/sdcard/DCIM/100MSDCF",
              "android/data", "android/system", "android/tmp"):
        (RAIZ / d).mkdir(parents=True, exist_ok=True)

    (RAIZ / "bin/busybox").write_bytes(bb)
    (RAIZ / "bin/busybox").chmod(0o755)
    for app in APPLETS:
        (RAIZ / "bin" / app).unlink(missing_ok=True)
        (RAIZ / "bin" / app).symlink_to("busybox")
    # doble inocuo de `mount` (ver docstring): sombrea el applet
    (RAIZ / "bin/mount").unlink(missing_ok=True)
    (RAIZ / "bin/mount").write_text(
        "#!/bin/sh\necho \"mount: doble de la prueba (sin dispositivos en la raíz falsa)\" >&2\nexit 32\n")
    (RAIZ / "bin/mount").chmod(0o755)

    for nombre, datos in libs.items():
        (RAIZ / "lib" / nombre).write_bytes(datos)
        (RAIZ / "lib" / nombre).chmod(0o755)
    for enlace, destino in ENLACES_LIB.items():
        if destino in libs:
            (RAIZ / "lib" / enlace).unlink(missing_ok=True)
            (RAIZ / "lib" / enlace).symlink_to(destino)

    (RAIZ / "usr/bin/s_start_android.sh").write_bytes(script)
    (RAIZ / "usr/bin/s_start_android.sh").chmod(0o755)
    ramdisk = subprocess.run(["gzip", "-c"], input=b"", capture_output=True, check=True).stdout
    (RAIZ / "usr/bin/ramdisk.img").write_bytes(ramdisk)
    (RAIZ / "usr/kmod/usbg_adb.ko").write_bytes(b"\0" * 16)
    for d in ("dev/null", "dev/zero"):
        (RAIZ / d).write_bytes(b"")
        (RAIZ / d).chmod(0o666)
    for d in ("lib64/ld-linux-x86-64.so.2", "usr/bin/qemu-arm"):   # puntos de montaje del intérprete x86
        (RAIZ / d).write_bytes(b"")
        (RAIZ / d).chmod(0o755)

    for f in (DESQ, LUT / "desqueeze.sh", LUT / "desqueeze_watch.sh"):
        destino = RAIZ / "android/mnt/sdcard/LUT" / f.name
        shutil.copyfile(f, destino)
        destino.chmod(0o755)
    arranque = RAIZ / "android/mnt/sdcard/DCIM/100MSDCF/CLIP.MP4"
    shutil.copyfile(mp4, arranque)
    os.utime(arranque, (time.time() - 120, time.time() - 120))   # grabado hace dos minutos, no "recién escrito"
    return {"script": hashlib.sha256(script).hexdigest(), "busybox": hashlib.sha256(bb).hexdigest(),
            "desqueeze": hashlib.sha256(DESQ.read_bytes()).hexdigest()}


def corre_unshare(comando: str, segundos: int, raiz: Path = RAIZ) -> subprocess.Popen:
    """Dentro de `unshare -r -m`: binfmt + dobles montados + chroot, y `comando` en segundo plano.

    `comando` es la línea que corre **dentro** del chroot (p. ej. `/bin/busybox sh /usr/bin/s_start_android.sh`);
    el padre de esa línea se ejecuta en un subshell para poder comprobar que el vigilante le sobrevive.
    """
    guion = raiz.parent / f"corre-{raiz.name}.sh"
    guion.write_text(f"""set -e
mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc
printf '%s' '{BINFMT}' > /proc/sys/fs/binfmt_misc/register
mount --bind /usr/lib64/ld-linux-x86-64.so.2 {raiz}/lib64/ld-linux-x86-64.so.2
mount --bind /usr/lib {raiz}/usr/lib
mount --bind /usr/bin/qemu-arm {raiz}/usr/bin/qemu-arm
mount --bind /dev/null {raiz}/dev/null
mount --bind /dev/zero {raiz}/dev/zero
( chroot {raiz} {comando} >{raiz}/tmp/padre.salida 2>&1;
  echo $? >{raiz}/tmp/padre.rc ) &
sleep {segundos}
""")
    return subprocess.Popen(["unshare", "-r", "-m", "--", "sh", str(guion)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, start_new_session=True)


def limpia_restos() -> list[int]:
    """Mata por PID lo que quede de una corrida anterior sobre esta misma raíz (nunca `pkill -f`)."""
    muertos = []
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            cmd = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            cwd = Path(os.readlink(p / "cwd"))
        except OSError:
            continue
        if str(RAIZ) in cmd or str(RAIZ) in str(cwd):
            try:
                os.kill(int(p.name), signal.SIGTERM)
                muertos.append(int(p.name))
            except OSError:
                pass
    return muertos


def espera(cond, segundos: float, cada: float = 0.2):
    t0 = time.monotonic()
    while time.monotonic() - t0 < segundos:
        if cond():
            return True
        time.sleep(cada)
    return False


def vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


# -------------------------------------------------------------------------------------------- prueba


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dat", type=Path, default=DAT)
    ap.add_argument("--n7", type=Path, default=N7)
    ap.add_argument("--salida", type=Path, default=SALIDA)
    ap.add_argument("--segundos", type=int, default=300, help="vida del espacio de nombres de la prueba")
    ap.add_argument("--verboso", action="store_true")
    a = ap.parse_args(argv)
    v = a.verboso
    res: dict = {"ok": False, "comprobaciones": {}, "medidas": {}}
    proceso = None
    vigilante = None
    try:
        restos = limpia_restos()
        if restos:
            apunta(f"procesos de una corrida anterior terminados por PID: {restos}", verboso=v)
            time.sleep(0.5)
        script = script_del_paquete(a.dat)
        sys.path[:0] = [str(ROOT / "scripts")]
        from gui import build_cfw_hooks as H

        gancho = H.GANCHO_WATCH.encode()
        res["comprobaciones"]["script_del_paquete_lleva_el_gancho_una_vez"] = script.count(gancho) == 1
        bb, libs = busybox_y_libs(a.n7)
        mp4 = clip(CLIPS / "CLIP.crudo.mp4")
        sha = arma_raiz(script, bb, libs, mp4)

        apunta("raíz falsa:", verboso=v)
        apunta(f"  usr/bin/s_start_android.sh  sha256 {sha['script'][:16]}… ({len(script)} B, del .dat {a.dat.name})")
        apunta(f"  bin/busybox                 sha256 {sha['busybox'][:16]}… ({len(bb)} B, del rootfs nflasha7)")
        apunta(f"  LUT/desqueeze               sha256 {sha['desqueeze'][:16]}… ({DESQ.stat().st_size} B)")
        apunta(f"  libs                        {', '.join(sorted(libs))}")

        antes = {"ffprobe": ffprobe(mp4), "sar": sar(mp4), "md5": md5_fotogramas(mp4),
                 "bytes": mp4.stat().st_size, "sha256": hashlib.sha256(mp4.read_bytes()).hexdigest()}
        res["medidas"]["clip_antes"] = antes
        apunta("\nclip de origen (antes):\n" + antes["ffprobe"] + f"\nmd5 fotogramas {antes['md5']} · {antes['bytes']} B")

        apunta("\n$ unshare -r -m -- sh build/desqueeze/corre.sh   (binfmt qemu-arm + chroot build/desqueeze/raiz)")
        proceso = corre_unshare("/bin/busybox sh /usr/bin/s_start_android.sh", a.segundos)
        log = RAIZ / "tmp/desqueeze_watch.log"
        rc = RAIZ / "tmp/padre.rc"
        dcim = RAIZ / "android/mnt/sdcard/DCIM/100MSDCF"
        lut = RAIZ / "android/mnt/sdcard/LUT"

        res["comprobaciones"]["el_vigilante_arranca_solo_y_escribe_su_log"] = espera(
            lambda: log.exists() and "watch: inicio" in log.read_text(errors="replace"), 40)
        apunta("\n/tmp/desqueeze_watch.log:\n" + (log.read_text(errors="replace").strip() if log.exists() else "(no existe)"))
        if not res["comprobaciones"]["el_vigilante_arranca_solo_y_escribe_su_log"]:
            raise RuntimeError("el vigilante no arrancó: " + (log.read_text(errors="replace") if log.exists() else ""))
        import re
        m = re.search(r"pid (\d+)", log.read_text(errors="replace"))
        vigilante = int(m[1]) if m else None
        res["medidas"]["pid_vigilante"] = vigilante

        res["comprobaciones"]["el_script_padre_termina"] = espera(rc.exists, 40)
        apunta(f"\nscript padre: rc={rc.read_text().strip() if rc.exists() else '(sigue)'}")
        apunta("salida del padre (últimas líneas):\n  " +
               "\n  ".join((RAIZ / "tmp/padre.salida").read_text(errors="replace").strip().splitlines()[-6:]))
        res["comprobaciones"]["el_vigilante_sigue_vivo_tras_salir_el_padre"] = bool(vigilante) and vivo(vigilante)
        if vigilante:
            os.kill(vigilante, signal.SIGHUP)
            time.sleep(1.5)
            res["comprobaciones"]["sobrevive_a_un_SIGHUP"] = vivo(vigilante)
        apunta(f"vigilante pid {vigilante}: vivo tras el padre y tras SIGHUP = "
               f"{res['comprobaciones'].get('el_vigilante_sigue_vivo_tras_salir_el_padre')}/"
               f"{res['comprobaciones'].get('sobrevive_a_un_SIGHUP')}")

        uno = dcim / "CLIP.MP4"
        res["comprobaciones"]["el_clip_del_arranque_queda_en_27_32"] = espera(lambda: sar(uno) == "27:32", 40)
        despues = {"ffprobe": ffprobe(uno), "sar": sar(uno), "md5": md5_fotogramas(uno),
                   "bytes": uno.stat().st_size, "sha256": hashlib.sha256(uno.read_bytes()).hexdigest()}
        res["medidas"]["clip_despues"] = despues
        res["comprobaciones"]["los_fotogramas_son_los_mismos"] = despues["md5"] == antes["md5"]
        apunta("\nclip del arranque (después):\n" + despues["ffprobe"] +
               f"\nmd5 fotogramas {despues['md5']} · {despues['bytes']} B (+{despues['bytes'] - antes['bytes']} B)")

        # caso "recién escrito": un clip con fecha de ahora mismo no se toca mientras no lleve 10 s quieto.
        # Se mide al instante y se retira: si se dejara, la primera vuelta que llegue pasados los 10 s lo
        # procesaría (que es lo correcto) y ensuciaría las comprobaciones de "no repite".
        rec = dcim / "RECIEN.MP4"
        shutil.copyfile(mp4, rec)
        res["comprobaciones"]["el_clip_recien_escrito_no_se_toca"] = (
            hashlib.sha256(rec.read_bytes()).hexdigest() == antes["sha256"] and sar(rec) != "27:32")
        res["medidas"]["clip_recien"] = {"sar": sar(rec), "bytes": rec.stat().st_size,
                                         "sha256": hashlib.sha256(rec.read_bytes()).hexdigest(),
                                         "edad_s": round(time.time() - rec.stat().st_mtime, 1)}
        apunta(f"\nRECIEN.MP4 recién copiado ({res['medidas']['clip_recien']['edad_s']} s de fecha): intacto = "
               f"{res['comprobaciones']['el_clip_recien_escrito_no_se_toca']} "
               f"(SAR {res['medidas']['clip_recien']['sar'] or 'sin pasp'}); se retira para no ensuciar el resto")
        rec.unlink()

        # caso diferido: un clip copiado con la cámara ya arriba y fecha vieja (como al copiar del PC)
        shutil.copyfile(mp4, dcim / "CLIP2.MP4")
        os.utime(dcim / "CLIP2.MP4", (time.time() - 120, time.time() - 120))
        apunta("\ncopiado CLIP2.MP4 (fecha de hace 2 min) con la cámara arriba")
        res["comprobaciones"]["el_clip_diferido_se_procesa_solo"] = espera(lambda: sar(dcim / "CLIP2.MP4") == "27:32", 40)
        dos = {"ffprobe": ffprobe(dcim / "CLIP2.MP4"), "sar": sar(dcim / "CLIP2.MP4"),
               "md5": md5_fotogramas(dcim / "CLIP2.MP4"), "bytes": (dcim / "CLIP2.MP4").stat().st_size}
        res["medidas"]["clip_diferido"] = dos
        apunta("clip diferido (después):\n" + dos["ffprobe"] + f"\nmd5 fotogramas {dos['md5']} · {dos['bytes']} B")

        # no repite: tres vueltas más sin que crezca el lote ni cambie ningún clip
        log_lote = lut / "desqueeze.log"
        lineas0 = len(log_lote.read_text().splitlines()) if log_lote.exists() else 0
        foto0 = {q.name: hashlib.sha256(q.read_bytes()).hexdigest() for q in sorted(dcim.glob("*.MP4"))}
        time.sleep(6)
        lineas1 = len(log_lote.read_text().splitlines()) if log_lote.exists() else 0
        foto1 = {q.name: hashlib.sha256(q.read_bytes()).hexdigest() for q in sorted(dcim.glob("*.MP4"))}
        res["comprobaciones"]["no_repite_en_las_vueltas_siguientes"] = lineas0 == lineas1 and foto0 == foto1
        apunta(f"\ntres vueltas más: líneas del lote {lineas0} -> {lineas1}; clips iguales = {foto0 == foto1}")

        estado = RAIZ / "tmp/desqueeze_watch.estado"
        res["medidas"]["estado"] = estado.read_text(errors="replace") if estado.exists() else ""
        res["medidas"]["log_lote"] = log_lote.read_text(errors="replace") if log_lote.exists() else ""
        res["medidas"]["vueltas"] = {"lineas_lote": lineas1, "foto": foto1}
        res["comprobaciones"]["el_estado_apunta_cada_clip_una_vez"] = (
            res["medidas"]["estado"].count("CLIP.MP4") == 1 and
            res["medidas"]["estado"].count("CLIP2.MP4") == 1 and
            "RECIEN.MP4" not in res["medidas"]["estado"])
        res["comprobaciones"]["el_vigilante_sigue_vivo_al_final"] = bool(vigilante) and vivo(vigilante)
        apunta("\n/tmp/desqueeze_watch.estado:\n" + res["medidas"]["estado"].strip())
        apunta("\nLUT/desqueeze.log:\n" + res["medidas"]["log_lote"].strip())

        res["ok"] = all(res["comprobaciones"].values())
    finally:
        if vigilante:
            try:
                os.kill(vigilante, signal.SIGTERM)
            except ProcessLookupError:
                pass
        if proceso is not None:
            try:
                os.killpg(os.getpgid(proceso.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proceso.wait(10)
            except subprocess.TimeoutExpired:
                proceso.kill()
        a.salida.mkdir(parents=True, exist_ok=True)
        (a.salida / "gancho-chroot.txt").write_text("\n".join(TRAZA) + "\n")
        (a.salida / "gancho-chroot.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
        apunta("\nresultado: " + ("TODO OK" if res.get("ok") else "FALLA"))
        apunta("evidencia: " + str((a.salida / "gancho-chroot.txt").relative_to(ROOT)))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
