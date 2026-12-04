#!/usr/bin/env python3
"""El vigilante del grano **tal como viaja en el firmware**: el `/usr/bin/s_start_android.sh` del paquete
arranca `LUT/grano_watch.sh` y la copia con grano aparece sola en `LUT_OUT`, con el busybox real de la cámara.

Reutiliza el arnés del de-squeeze (`scripts/video/prueba_gancho_arranque.py`): `unshare -r -m` + una instancia
privada de `binfmt_misc` con `qemu-arm` + `chroot`, así que aquí corren de verdad el busybox de la cámara
(91 applets, **sin** `head` ni `tr`) y el `lutjpg` ARM estático.

Qué se monta en la raíz falsa
-----------------------------
* `/usr/bin/s_start_android.sh`: del **paquete** (`.dat` → `nflasha15` → TPZL → ext2 → `debugfs`), con las dos
  líneas de los vigilantes.
* `/bin/busybox` + `/lib`: del rootfs de la cámara (`nflasha7` del 3.21, que el 4.28 no toca).
* `/android/mnt/sdcard/LUT/{lutjpg,LUT1.cube,lutdcim.sh,grano_watch.sh,desqueeze_watch.sh}` y una foto de
  verdad (600×400, gradiente suave con x264 no: **JPEG** con `PIL`) en `DCIM/100MSDCF/FOTO.JPG`.
* `/tmp/film_grano` con `7` (la fila «Grano» del menú) y `/tmp` escribible.
* Dobles inocuos: `/bin/mount` (exit 32), `ramdisk.img`, `usbg_adb.ko`, `/dev/{null,zero}`.

Qué se comprueba, sin órdenes externas
--------------------------------------
1. el log del vigilante (`/tmp/grano_watch.log` con `grano: inicio …`) y que sobrevive al padre y a un `SIGHUP`;
2. la copia `LUT_OUT/LUT1/g7/100MSDCF_FOTO.JPG` aparece **sola** y con grano medido (σ del paso alto);
3. el original no cambia (sha256) y una foto recién escrita **no** se toca;
4. dos vueltas más: ni copias nuevas ni estado que crece.

Uso
---
    python3 scripts/lut/prueba_grano_arranque.py [--dat DAT] [--salida CARPETA] [--verboso]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "scripts/lut"),
                str(ROOT / "scripts/video")]

import prueba_gancho_arranque as P  # el arnés del de-squeeze: chroot, busybox, esperas

RAIZ = ROOT / "build/grano-watch/raiz"
FOTO = ROOT / "build/grano-watch/FOTO.JPG"
DESQ = ROOT / "build/desqueeze/desqueeze"
SALIDA = ROOT / "reports/evidence/film-grano-auto-20261204"
NP = ["sh", "ash", "date", "grep", "sleep", "cp", "chmod", "mkdir", "rmdir", "rm", "mv", "ln", "cat", "ls",
      "touch", "dd", "gzip", "gunzip", "cpio", "tar", "insmod", "taskset", "chroot", "kill", "killall",
      "pidof", "sync", "true", "false", "echo", "pwd", "readlink", "sed", "sort", "tail", "uniq", "wc",
      "xargs", "expr", "basename", "dirname", "md5sum", "sha1sum", "usleep", "test", "cmp", "cut", "uname",
      "mktemp", "umount", "sync", "stty", "dmesg"]

TRAZA: list[str] = []


class _Fin(Exception):
    """Corta la prueba cuando el modo (`--sin-grano`) ya ha comprobado lo suyo."""


def apunta(texto: str = "", *, verboso: bool = True) -> None:
    if verboso:
        print(texto, flush=True)
    TRAZA.append(texto)


def foto(ruta: Path) -> Path:
    """JPEG 600×400 de verdad: gradiente vertical suave (paso alto ≈ 0) y un poco de detalle."""
    if ruta.exists():
        return ruta
    ruta.parent.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    img = Image.new("RGB", (600, 400))
    px = img.load()
    for y in range(400):
        for x in range(600):
            base = 20 + int(200 * y / 399)                  # gradiente: sin grano propio
            detalle = 8 if (x // 40 + y // 40) % 7 == 0 else 0
            px[x, y] = (base + detalle, base + detalle // 2, base - detalle // 3)
    img.save(ruta, quality=92)
    return ruta


def sigma_alto(ruta: Path) -> float:
    """Desviación típica del paso alto de la luminancia: mide el grano (el gradiente no aporta)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(ruta).convert("L"), dtype=np.float64)
    centro = a[1:-1, 1:-1]
    borroso = (a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]) / 4.0   # media de los 4 vecinos
    return float(np.std(centro - borroso))


def sigma_diferencia(a: Path, b: Path) -> float:
    """σ de (luminancia de la copia − luminancia del original): con la LUT identidad, eso es el grano."""
    import numpy as np
    from PIL import Image
    x = np.asarray(Image.open(a).convert("L"), dtype=np.float64)
    y = np.asarray(Image.open(b).convert("L"), dtype=np.float64)
    if x.shape != y.shape:
        return float("nan")
    return float(np.std(y - x))


def referencia(salida: Path, foto: Path, grano: str | None = None) -> dict:
    """La misma foto pasada por el **mismo binario** en el host (`qemu-arm`, estático): con `-t 7,0,0,0` o sin
    textura. Sirve de control: la copia de la cámara tiene que ser **byte a byte** la de grano 7."""
    args = ["qemu-arm", str(ROOT / "build/lutjpg/lutjpg"), "-r", "-n", "1", "-q", "98"]
    if grano:
        args += ["-t", grano]
    args += [str(RAIZ / "android/mnt/sdcard/LUT/LUT1.cube"), str(foto), str(salida)]
    subprocess.run(args, check=True, capture_output=True)
    return {"bytes": salida.stat().st_size, "sha256": hashlib.sha256(salida.read_bytes()).hexdigest(),
            "sigma": round(sigma_diferencia(foto, salida), 3)}


def arma_raiz(script: bytes, bb: bytes, libs: dict[str, bytes], jpg: Path, grano: str | None = "7\n") -> dict:
    if RAIZ.exists():
        shutil.rmtree(RAIZ)
    for d in ("bin", "lib", "lib64", "dev", "proc", "etc", "mnt", "sbin", "tmp", "usr/bin", "usr/lib",
              "usr/kmod", "usr/sbin", "android/mnt/sdcard/LUT", "android/mnt/sdcard/DCIM/100MSDCF",
              "android/data", "android/system"):
        (RAIZ / d).mkdir(parents=True, exist_ok=True)
    (RAIZ / "bin/busybox").write_bytes(bb)
    (RAIZ / "bin/busybox").chmod(0o755)
    for app in NP:
        (RAIZ / "bin" / app).unlink(missing_ok=True)
        (RAIZ / "bin" / app).symlink_to("busybox")
    (RAIZ / "bin/mount").unlink(missing_ok=True)
    (RAIZ / "bin/mount").write_text(
        "#!/bin/sh\necho \"mount: doble de la prueba (sin dispositivos en la raíz falsa)\" >&2\nexit 32\n")
    (RAIZ / "bin/mount").chmod(0o755)
    for nombre, datos in libs.items():
        (RAIZ / "lib" / nombre).write_bytes(datos)
        (RAIZ / "lib" / nombre).chmod(0o755)
    for enlace, destino in P.ENLACES_LIB.items():
        if destino in libs:
            (RAIZ / "lib" / enlace).unlink(missing_ok=True)
            (RAIZ / "lib" / enlace).symlink_to(destino)
    (RAIZ / "usr/bin/s_start_android.sh").write_bytes(script)
    (RAIZ / "usr/bin/s_start_android.sh").chmod(0o755)
    (RAIZ / "usr/bin/ramdisk.img").write_bytes(subprocess.run(["gzip", "-c"], input=b"", capture_output=True,
                                                             check=True).stdout)
    (RAIZ / "usr/kmod/usbg_adb.ko").write_bytes(b"\0" * 16)
    for d in ("dev/null", "dev/zero", "lib64/ld-linux-x86-64.so.2", "usr/bin/qemu-arm"):
        (RAIZ / d).write_bytes(b"")
        (RAIZ / d).chmod(0o755)

    lut = RAIZ / "android/mnt/sdcard/LUT"
    for origen, nombre in ((ROOT / "build/lutjpg/lutjpg", "lutjpg"),
                           (ROOT / "scripts/lut/userland/lutdcim.sh", "lutdcim.sh"),
                           (ROOT / "scripts/lut/userland/grano_watch.sh", "grano_watch.sh"),
                           (ROOT / "scripts/video/userland/desqueeze_watch.sh", "desqueeze_watch.sh")):
        shutil.copyfile(origen, lut / nombre)
        (lut / nombre).chmod(0o755)
    import cube_a6000 as C
    C.escribe_cube(lut / "LUT1.cube", lambda x: x, 17, "identidad")     # LUT identidad: solo añade el grano
    shutil.copyfile(jpg, RAIZ / "android/mnt/sdcard/DCIM/100MSDCF/FOTO.JPG")
    os.utime(RAIZ / "android/mnt/sdcard/DCIM/100MSDCF/FOTO.JPG", (time.time() - 120, time.time() - 120))
    if grano is not None:                    # sin fichero = intensidad 0 = sin grano (no debe hacer nada)
        (RAIZ / "tmp/film_grano").write_text(grano)
    return {"script": hashlib.sha256(script).hexdigest(), "busybox": hashlib.sha256(bb).hexdigest(),
            "lutjpg": hashlib.sha256((ROOT / "build/lutjpg/lutjpg").read_bytes()).hexdigest(),
            "foto": hashlib.sha256(jpg.read_bytes()).hexdigest()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dat", type=Path, default=P.DAT)
    ap.add_argument("--n7", type=Path, default=P.N7)
    ap.add_argument("--salida", type=Path, default=SALIDA)
    ap.add_argument("--segundos", type=int, default=300)
    ap.add_argument("--sin-grano", action="store_true", help="sin /tmp/film_grano: el vigilante no debe hacer nada")
    ap.add_argument("--verboso", action="store_true")
    a = ap.parse_args(argv)
    v = a.verboso
    res: dict = {"ok": False, "comprobaciones": {}, "medidas": {}}
    proceso = None
    vigilante = None
    try:
        restos = P.limpia_restos()
        if restos:
            apunta(f"procesos de una corrida anterior terminados por PID: {restos}", verboso=v)
        script = P.script_del_paquete(a.dat)
        sys.path[:0] = [str(ROOT / "scripts/gui")]
        from gui import build_cfw_hooks as H
        res["comprobaciones"]["el_script_del_paquete_lleva_los_dos_ganchos"] = (
            script.count(H.GANCHO_WATCH.encode()) == 1 and script.count(H.GANCHO_GRANO.encode()) == 1)
        bb, libs = P.busybox_y_libs(a.n7)
        jpg = foto(FOTO)
        sha = arma_raiz(script, bb, libs, jpg, None if a.sin_grano else "7\n")
        apunta("raíz falsa:", verboso=v)
        apunta(f"  usr/bin/s_start_android.sh  sha256 {sha['script'][:16]}… ({len(script)} B, del .dat {a.dat.name})")
        apunta(f"  bin/busybox                 sha256 {sha['busybox'][:16]}… ({len(bb)} B, del rootfs nflasha7)")
        apunta(f"  LUT/lutjpg                  sha256 {sha['lutjpg'][:16]}…")
        apunta(f"  DCIM/100MSDCF/FOTO.JPG      600×400, sha256 {sha['foto'][:16]}…")
        antes = {"sigma": round(sigma_alto(jpg), 3), "sha256": sha["foto"], "bytes": jpg.stat().st_size}
        res["medidas"]["foto_antes"] = antes
        apunta(f"\nfoto de origen: σ(paso alto) {antes['sigma']} · {antes['bytes']} B")

        apunta("\n$ unshare -r -m -- sh build/grano-watch/corre-raiz.sh   (binfmt qemu-arm + chroot build/grano-watch/raiz)")
        # GRANO_CADA=2 hace las vueltas cortas para la prueba (en la cámara es 20 s); el resto va por defecto
        proceso = P.corre_unshare("/bin/busybox env GRANO_CADA=2 /bin/busybox sh /usr/bin/s_start_android.sh",
                                  a.segundos, RAIZ)
        log = RAIZ / "tmp/grano_watch.log"
        rc = RAIZ / "tmp/padre.rc"
        dcim = RAIZ / "android/mnt/sdcard/DCIM/100MSDCF"
        # `lutdcim.sh` nombra la copia <carpeta>_<foto>.JPG y la deja en LUT_OUT/<lut>/g<grano>/
        copia = RAIZ / "android/mnt/sdcard/LUT_OUT/LUT1/g7/100MSDCF_FOTO.JPG"

        res["comprobaciones"]["el_vigilante_arranca_solo_y_escribe_su_log"] = P.espera(
            lambda: log.exists() and "grano: inicio" in log.read_text(errors="replace"), 40)
        apunta("\n/tmp/grano_watch.log:\n" + (log.read_text(errors="replace").strip() if log.exists() else "(no existe)"))
        if not res["comprobaciones"]["el_vigilante_arranca_solo_y_escribe_su_log"]:
            raise RuntimeError("el vigilante del grano no arrancó: " +
                               (log.read_text(errors="replace") if log.exists() else "(sin log)"))
        m = re.search(r"pid (\d+)", log.read_text(errors="replace"))
        vigilante = int(m[1]) if m else None
        res["medidas"]["pid_vigilante"] = vigilante
        res["comprobaciones"]["el_script_padre_termina"] = P.espera(rc.exists, 40)
        apunta(f"\nscript padre: rc={rc.read_text().strip() if rc.exists() else '(sigue)'}")
        res["comprobaciones"]["el_vigilante_sigue_vivo_tras_salir_el_padre"] = bool(vigilante) and P.vivo(vigilante)
        if vigilante:
            os.kill(vigilante, signal.SIGHUP)
            time.sleep(1.5)
            res["comprobaciones"]["sobrevive_a_un_SIGHUP"] = P.vivo(vigilante)
        apunta(f"vigilante pid {vigilante}: vivo tras el padre y tras SIGHUP = "
               f"{res['comprobaciones'].get('el_vigilante_sigue_vivo_tras_salir_el_padre')}/"
               f"{res['comprobaciones'].get('sobrevive_a_un_SIGHUP')}")

        if a.sin_grano:
            time.sleep(10)                                   # cinco vueltas: no debe aparecer nada
            res["comprobaciones"]["sin_film_grano_no_hace_nada"] = (
                not copia.exists() and not (RAIZ / "android/mnt/sdcard/LUT_OUT").exists()
                and not (RAIZ / "tmp/grano_watch.estado").exists())
            apunta(f"\nsin /tmp/film_grano: copia={copia.exists()} · LUT_OUT="
                   f"{(RAIZ / 'android/mnt/sdcard/LUT_OUT').exists()} · estado="
                   f"{(RAIZ / 'tmp/grano_watch.estado').exists()}")
            res["ok"] = all(res["comprobaciones"].values())
            raise _Fin
        res["comprobaciones"]["la_copia_con_grano_aparece_sola"] = P.espera(copia.exists, 120)
        if res["comprobaciones"]["la_copia_con_grano_aparece_sola"]:
            despues = {"sigma": round(sigma_alto(copia), 3), "bytes": copia.stat().st_size,
                       "grano_sigma": round(sigma_diferencia(dcim / "FOTO.JPG", copia), 3),
                       "sha256": hashlib.sha256(copia.read_bytes()).hexdigest()}
            res["medidas"]["copia_despues"] = despues
            # control: el mismo binario en el host, con y sin `-t` (la LUT es identidad: solo cambia el grano)
            ref_con = referencia(RAIZ.parent / "ref-g7.JPG", jpg, "7,0,0,0")
            ref_sin = referencia(RAIZ.parent / "ref-sin-grano.JPG", jpg, None)
            res["medidas"]["referencia_g7"] = ref_con
            res["medidas"]["referencia_sin_grano"] = ref_sin
            res["comprobaciones"]["la_copia_es_byte_a_byte_la_de_grano_7"] = despues["sha256"] == ref_con["sha256"]
            res["comprobaciones"]["la_copia_lleva_grano"] = (
                despues["grano_sigma"] >= 0.5 and despues["sha256"] != ref_sin["sha256"]
                and ref_sin["sigma"] < 0.05)
            apunta(f"\ncopia LUT_OUT/LUT1/g7/100MSDCF_FOTO.JPG: σ(paso alto) {antes['sigma']} -> "
                   f"{despues['sigma']} · grano σ(copia−original) {despues['grano_sigma']} · {despues['bytes']} B")
            apunta(f"control con el mismo binario en el host: grano 7 → {ref_con['bytes']} B "
                   f"sha {ref_con['sha256'][:16]}… (σ {ref_con['sigma']}); sin grano → {ref_sin['bytes']} B "
                   f"sha {ref_sin['sha256'][:16]}… (σ {ref_sin['sigma']})")
            apunta(f"la copia de la cámara es la de grano 7 byte a byte: "
                   f"{res['comprobaciones']['la_copia_es_byte_a_byte_la_de_grano_7']}")
        else:
            salida = (RAIZ / "tmp/padre.salida").read_text(errors="replace")
            apunta("\nNO apareció la copia con grano; salida del padre:\n  " + salida.strip()[-800:])
        res["comprobaciones"]["el_original_no_se_toca"] = (
            hashlib.sha256((dcim / "FOTO.JPG").read_bytes()).hexdigest() == antes["sha256"])
        estado = RAIZ / "tmp/grano_watch.estado"
        res["medidas"]["estado"] = estado.read_text(errors="replace") if estado.exists() else ""
        res["comprobaciones"]["el_estado_apunta_la_foto_una_vez"] = res["medidas"]["estado"].count("FOTO.JPG") == 1

        # no repite: una vuelta más sin que aparezcan copias nuevas ni crezca el estado
        carpeta = RAIZ / "android/mnt/sdcard/LUT_OUT/LUT1/g7"
        foto0 = sorted(q.name for q in carpeta.glob("*.JPG"))
        lineas0 = len((estado.read_text(errors="replace") if estado.exists() else "").splitlines())
        time.sleep(3)
        foto1 = sorted(q.name for q in carpeta.glob("*.JPG"))
        lineas1 = len((estado.read_text(errors="replace") if estado.exists() else "").splitlines())
        res["comprobaciones"]["no_repite_en_las_vueltas_siguientes"] = foto0 == foto1 and lineas0 == lineas1
        res["medidas"]["carpeta_g7"] = foto1
        apunta(f"una vuelta más: {foto0} -> {foto1}; estado {lineas0} -> {lineas1} líneas")

        # foto recién escrita (la cámara acaba de guardar): no se toca dentro de la ventana de 10 s
        shutil.copyfile(jpg, dcim / "FOTO2.JPG")
        apunta("\ncopiada FOTO2.JPG con la fecha de ahora (recién escrita)")
        time.sleep(4)                                        # dos vueltas con GRANO_CADA=2
        nueva = carpeta / "100MSDCF_FOTO2.JPG"
        res["comprobaciones"]["la_foto_recien_escrita_no_se_toca"] = (
            not nueva.exists() and hashlib.sha256((dcim / "FOTO2.JPG").read_bytes()).hexdigest() == antes["sha256"])
        res["medidas"]["foto2"] = {"copia": nueva.exists(),
                                   "edad_s": round(time.time() - (dcim / "FOTO2.JPG").stat().st_mtime, 1),
                                   "estado": (estado.read_text(errors="replace") if estado.exists() else "").strip()}
        apunta(f"foto recién escrita: copia={nueva.exists()} · intacta="
               f"{res['comprobaciones']['la_foto_recien_escrita_no_se_toca']} · edad "
               f"{res['medidas']['foto2']['edad_s']} s")

        res["comprobaciones"]["el_vigilante_sigue_vivo_al_final"] = bool(vigilante) and P.vivo(vigilante)
        res["ok"] = all(res["comprobaciones"].values())
    except _Fin:
        pass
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
        (a.salida / "grano-chroot.txt").write_text("\n".join(TRAZA) + "\n")
        (a.salida / "grano-chroot.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
        apunta("\nresultado: " + ("TODO OK" if res.get("ok") else "FALLA"))
        apunta("evidencia: " + str((a.salida / "grano-chroot.txt").resolve().relative_to(ROOT)))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
