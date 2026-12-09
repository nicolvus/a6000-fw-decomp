#!/usr/bin/env python3
"""Instala la 4.35 por USB **sobre la NAND sellada de la 4.34**, conservando su `nflasha5` (WBI).

Por qué así y no `completa.py escalera --usb --dump NAND`: `--dump` espera un volcado **lógico**
(`dev_nflasha.bin`, el que entiende `provision.sh`), no el chip que produce una escalera. Y sellar
desde el volcado de fábrica vuelve a pasar por el asistente de primera vez: el estado «ya
configurada» vive en `nflasha5`, que el sellado reescribe (la `/setting` de la 4.34 y la de la 4.35
es la misma: 23 entradas, `Backup.bin` idéntico — `build/emu435/setting-{434,435}/setting.img`).

Camino, todo por el invitado:

1. copia de la NAND de la 4.34 (nunca la maestra);
2. `/setting/updater/mode` = `1\\n` con `completa.setting_escribe` (extrae `nflasha2` con el
   initramfs de provisión, lo edita con mtools y lo vuelve a programar en `/dev/nflasha2`);
3. arranque con el cable USB virtual (`usb-socket`) → Loader3 ve `updater/mode` y corre el
   actualizador, que espera al PC (Darwin);
4. `instala_usb_reintentos` con el `.dat` de la 4.35;
5. se espera `SSBI Create Completed!` (la escalera BIS que sella la WBI) y se guardan klog, ulog y
   pantalla.

Uso (con el motor preparado y `A6000_COMPLETO` puesto):

    python3 scripts/g57/instala_435_sobre_434.py [CARPETA] [--minutos 25]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
sys.path[:0] = [str(EMU)]

import completa as K

# `pmca` importa `axmlparserpy`, que no está en el `site-packages` del sistema: vive en el venv del
# repositorio de al lado. `completa._firmware` fija `PYTHONPATH="."`, así que se replica aquí con el
# venv añadido en vez de tocar el arnés.
VENV_SITEPACKAGES = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/lib/python3.14/site-packages")
BASE_434 = RAIZ / "build/emu434/usb/escalera.nand"
DAT_435 = RAIZ / "build/cfw435/final/package-4.35/firmware_packed.dat"


def instala_usb(s: K.Sesion, dat: Path, puerto: int, log: Path, minutos: float = 40) -> bool:
    """`pmca-console.py firmware` por el cable virtual, con las dependencias del venv a la vista."""
    env = K.os.environ | {"A6K_USB": f"127.0.0.1:{puerto}",
                          "PYTHONPATH": f".:{VENV_SITEPACKAGES}"}
    for k in ("down", "ret"):
        s.tecla(k)
        time.sleep(3)
    time.sleep(20)
    with log.open("wb") as f:
        p = K.subprocess.Popen([sys.executable, "-u", "pmca-console.py", "firmware", "-d", "socket", "-f",
                                str(dat.resolve())], cwd=K.PMCA, env=env, stdout=f, stderr=K.subprocess.STDOUT)
        fin = time.time() + minutos * 60
        while p.poll() is None and time.time() < fin:
            time.sleep(15)
            if "camera in updater mode" not in log.read_text(errors="replace") and s.vivo():
                s.tecla("ret")
        if p.poll() is None:
            p.kill()
        r = p.wait()
    texto = log.read_text(errors="replace")
    print("usb:", " | ".join(ln for ln in texto.splitlines() if ln.strip())[-400:], flush=True)
    return r == 0 and "100%" in texto


def instala_usb_reintentos(s: K.Sesion, dat: Path, puerto: int, carpeta: Path, intentos: int = 3) -> bool:
    """Igual que `completa.instala_usb_reintentos`, con el entorno de `pmca` corregido."""
    for i in range(1, intentos + 1):
        log = carpeta / f"usb-{i}.log"
        if instala_usb(s, dat, puerto, log):
            return True
        if "0x1063" not in log.read_text(errors="replace") or not s.vivo():
            return False
        print(f"usb: NG de Darwin en el intento {i}; ciclo de alimentación y reintento", flush=True)
        s.hmp("system_reset")
        time.sleep(90)
    return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta", nargs="?", type=Path, default=RAIZ / "build/emu435/usb2")
    ap.add_argument("--minutos", type=float, default=25.0)
    ap.add_argument("--base", type=Path, default=BASE_434)
    ap.add_argument("--dat", type=Path, default=DAT_435)
    a = ap.parse_args(argv)

    carpeta = a.carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    nand = carpeta / "escalera.nand"
    diario = (carpeta / "instala.jsonl").open("a")

    def anota(**kw) -> None:
        kw.setdefault("t", round(time.monotonic(), 1))
        diario.write(json.dumps(kw, ensure_ascii=False) + "\n")
        diario.flush()
        print(json.dumps(kw, ensure_ascii=False), flush=True)

    if not nand.exists():
        shutil.copyfile(a.base, nand)
        anota(fase="copia", base=str(a.base), nand=str(nand),
              sha256=__import__("hashlib").sha256(nand.read_bytes()).hexdigest())

    modo = carpeta / "setting-mode.json"
    if not modo.exists():
        tmp = carpeta / "nand-con-mode.nand"
        r = K.setting_escribe(nand, b"1\n", "updater/mode", salida=tmp)
        modo.write_text(json.dumps(r, indent=1))
        tmp.replace(nand)
        anota(fase="updater_mode", **r)
    else:
        anota(fase="updater_mode", ya_estaba=True, **json.loads(modo.read_text()))

    puerto = K.puerto_libre()
    s = K.Sesion(nand, carpeta / "vm", ("-M", f"sony-a6000,usb-socket=127.0.0.1:{puerto}"))
    res: dict = {"nand": str(nand), "dat": str(a.dat)}
    try:
        anota(fase="arranque", puerto=puerto)
        time.sleep(60)                       # reanudación hasta el actualizador (Darwin state 4)
        anota(fase="darwin", esperando_pc=K.esperando_pc(s.qemu_log()))
        ok = instala_usb_reintentos(s, a.dat, puerto, carpeta)
        anota(fase="usb", ok=ok)
        res["usb"] = ok
        sellado, fin = False, time.time() + a.minutos * 60
        while time.time() < fin and s.vivo():
            time.sleep(15)
            klog = s.klog()
            anota(fase="espera_sellado", klog=len(klog), ulog=len(s.ulog()),
                  ultima=klog[-1][:100] if klog else "")
            if any(K.SELLADO.decode() in ln for ln in klog):
                sellado = True
                break
        res["sellado"] = sellado
        time.sleep(20)
        res["pantalla"] = str(s.captura(carpeta / "pantalla.png"))
    finally:
        (carpeta / "klog.txt").write_text("\n".join(s.klog()))
        (carpeta / "ulog.txt").write_text("\n".join(s.ulog()))
        (carpeta / "qemu-copy.log").write_text(s.qemu_log())
        s.para()
        diario.close()
    pasos = [ln.split("info: ")[-1] for ln in (carpeta / "qemu-copy.log").read_text().splitlines()
             if "LD3" in ln or "OFF_BY_BIS" in ln]
    res["pasos"] = pasos
    res["esperando_pc"] = K.esperando_pc((carpeta / "qemu-copy.log").read_text())
    (carpeta / "instala.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if res.get("usb") and res.get("sellado") else 1


if __name__ == "__main__":
    raise SystemExit(main())
