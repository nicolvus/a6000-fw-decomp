#!/usr/bin/env python3
"""Sonda del `devinfo` NAND: ¿el actualizador entra en modo actualización con estas 13 palabras?

La escalera por USB solo sella si el invitado pide el modo actualización (`Darwin: state 4` en el log de
QEMU). Medido el 06-12 (`runs/ctrl-{viejo,cam,cam2}`): con las 13 palabras del emulador (`antiguo`) la
escalera instala y sella; con las de la cámara (`camara`, las del parche `111`) el invitado **nunca** pide
el modo, Darwin no encuentra la cámara y la escalera muere. Bisecado con esta sonda: las palabras **4 y 5**
(`n_pblks/die` y el presupuesto de bloques malos) rompen cada una por su cuenta; la 7, la 8 y la 12 no.

Cada variante cuesta ~2 min (no instala: en cuanto hay modo actualización, se para):

    .venv/bin/python scripts/emu/sonda_devinfo.py                 # las 7 variantes
    .venv/bin/python scripts/emu/sonda_devinfo.py camara          # solo las de la cámara
    .venv/bin/python scripts/emu/sonda_devinfo.py antiguo palabra4

Deja `runs/sonda-devinfo/biseccion.json` y una carpeta por variante con `qemu.log`, `klog.txt` y `usb.log`.
La NAND base se provisiona una vez (`runs/sonda-devinfo/base.nand`) y cada variante trabaja sobre un
reflink: no se copian 513 MiB por prueba.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import completa as K
import devinfo

CACHE = Path(os.environ.get("A6000_SONDA_DIR")
             or Path.home() / ".cache/a6000-emu/emu-fidelidad/runs/sonda-devinfo")
DAT = Path(os.environ.get("A6000_PAQUETE")
           or "/run/media/nicolas/c1998180-703a-4e8b-82d1-c30bb1738b1c1/a6000-archivo/"
              "build/cfw428-listo2/package-4.28/firmware_packed.dat")
TOPE = float(os.environ.get("A6K_SONDA_TOPE") or 120)


def sonda(nombre: str, palabras: tuple[int, ...], puerto: int) -> dict:
    """Arranca el actualizador con esas palabras y dice si llega a `Darwin: state 4` (y cuándo)."""
    carpeta = CACHE / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    os.environ["A6K_DEVINFO"] = devinfo.texto(palabras)
    base = CACHE / "base.nand"
    if not base.exists():
        K.nand(None, base, dump=K.busca_dump(), modo_actualizador=True)
    n = carpeta / "sonda.nand"
    subprocess.run(["cp", "--reflink=auto", str(base), str(n)], check=True)
    empezar = time.time()
    s = K.Sesion(n, carpeta / "vm", extra=("-M", f"sony-a6000,usb-socket=127.0.0.1:{puerto}"))
    # el cable solo existe con un cliente al otro lado: el actualizador de Sony, que se corta al tope
    darwin = subprocess.Popen([sys.executable, "-u", "pmca-console.py", "firmware", "-d", "socket", "-f", str(DAT)],
                              cwd=K.PMCA, env=os.environ | {"A6K_USB": f"127.0.0.1:{puerto}", "PYTHONPATH": "."},
                              stdout=(carpeta / "usb.log").open("wb"), stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL)
    primero = None
    try:
        while time.time() - empezar < TOPE:
            time.sleep(2)
            if "Darwin: state 4" in s.qemu_log():
                primero = round(time.time() - empezar, 1)
                break
    finally:
        darwin.kill()
        darwin.wait()
        log = s.qemu_log()
        (carpeta / "qemu.log").write_text(log)
        (carpeta / "klog.txt").write_text("\n".join(s.klog()))
        s.para()
    r = {"nombre": nombre, "devinfo": devinfo.texto(palabras), "segundos": round(time.time() - empezar, 1),
         "update_mode_s": primero,
         "stage2": [ln.split("sony-a6000: ")[-1] for ln in log.splitlines() if "stage 2" in ln]}
    print(json.dumps(r, ensure_ascii=False), flush=True)
    return r


def casos(peticion: list[str]) -> list[tuple[str, tuple[int, ...]]]:
    viejo, cam = list(devinfo.ANTIGUO), list(devinfo.CAMARA)
    difieren = [i for i in range(13) if viejo[i] != cam[i]]
    if not peticion:
        fuera = [("base-viejo", devinfo.ANTIGUO)]
        for i in difieren:
            p = list(viejo)
            p[i] = cam[i]
            fuera.append((f"palabra{i}", tuple(p)))
        return [*fuera, ("camara", devinfo.CAMARA)]
    fuera = []
    for nombre in peticion:
        if nombre in ("antiguo", "viejo"):
            fuera.append(("base-viejo", devinfo.ANTIGUO))
        elif nombre in ("camara", "real"):
            fuera.append(("camara", devinfo.CAMARA))
        elif nombre.startswith("palabra"):
            i = int(nombre[len("palabra"):])
            p = list(viejo)
            p[i] = cam[i]
            fuera.append((f"palabra{i}", tuple(p)))
        else:
            raise SystemExit(f"variante desconocida: {nombre} (antiguo, camara, palabraN)")
    return fuera


def main() -> int:
    filas = [sonda(nombre, p, 7681 + k) for k, (nombre, p) in enumerate(casos(sys.argv[1:]))]
    (CACHE / "biseccion.json").write_text(json.dumps(filas, indent=1, ensure_ascii=False))
    print("\n| variante | palabras 4..8 | modo actualización | stage 2 |")
    print("|---|---|---|---|")
    for f in filas:
        print(f"| {f['nombre']} | {','.join(f['devinfo'].split(',')[4:9])} | "
              f"{('sí, ' + str(f['update_mode_s']) + ' s') if f['update_mode_s'] else 'NO'} | "
              f"{(f['stage2'][-1] if f['stage2'] else '—')[:52]} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
