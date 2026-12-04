#!/usr/bin/env python3
"""SA-0 — deja el emulador al día sin tocar el binario de nadie: parches pendientes + compilación, bajo el bloqueo.

Repite el bucle de `scripts/emu/montar.sh` (mismas marcas `.aplicado-<parche>.<sha256[0:12]>`, `patch -p1
-N --fuzz=0`), pero sin exigir la copia de referencia `references/external/a6k-emulator` ni el actualizador
descomprimido, que no están en este worktree: sirve para árboles ya montados a los que se les añade un
parche nuevo (`scripts/emu/maquina/152-lente-trama-log.patch`).

Compilar escribe el binario compartido, así que **todo** se hace con `bloqueo()` tomado: nadie arranca un
QEMU a medio enlazar. Se llama antes de las pruebas que necesitan el parche.

Uso: prepara_emu.py [--seco] [--compilar]   (--compilar relanza `ninja` aunque no haya parches nuevos)
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import harness

MAQUINA = RAIZ / "scripts/emu/maquina"


def aplica(seco: bool = False) -> dict:
    """Aplica los parches de `orden.txt` que falten en el árbol y compila si alguno entró.

    Primero se pregunta al árbol si el parche ya está (dry-run inverso): así no se crean `.rej` al
    reintentar parches aplicados a mano, que es como quedó el árbol del emulador tras la primera
    montada (solo tenía la marca del 01).
    """
    E = harness.K.E
    lista = [ln.strip() for ln in (MAQUINA / "orden.txt").read_text().splitlines()
             if ln.strip() and not ln.strip().startswith("#")]
    aplicados, saltados, fallos = [], [], []
    for nombre in lista:
        p = MAQUINA / nombre
        if not p.is_file():
            fallos.append(f"{nombre}: no existe")
            continue
        marca = E / f".aplicado-{nombre}.{hashlib.sha256(p.read_bytes()).hexdigest()[:12]}"
        if marca.exists():
            saltados.append(nombre)
            continue
        with p.open("rb") as f:
            rev = subprocess.run(["patch", "-p1", "-R", "--dry-run", "-s", "--fuzz=0"], cwd=E,
                                 stdin=f, capture_output=True, text=True, check=False)
        if rev.returncode == 0:              # ya estaba aplicado: solo falta la marca
            if not seco:
                marca.touch()
            saltados.append(nombre)
            continue
        if seco:
            aplicados.append(nombre)
            continue
        with p.open("rb") as f:
            r = subprocess.run(["patch", "-p1", "-N", "-s", "--fuzz=0"], cwd=E,
                               stdin=f, capture_output=True, text=True, check=False)
        if r.returncode != 0:
            fallos.append(f"{nombre}: {(r.stdout + r.stderr).strip()[-200:]}")
            continue
        marca.touch()
        aplicados.append(nombre)
    res = {"aplicados": aplicados, "saltados": len(saltados), "fallos": fallos, "compilado": False}
    if fallos or seco:
        return res
    if aplicados:
        t = time.monotonic()
        r = subprocess.run(["ninja", "qemu-system-arm"], cwd=E / "qemu/build",
                           capture_output=True, text=True, check=False)
        res.update(compilado=True, compilacion_s=round(time.monotonic() - t, 1),
                   compilacion_ok=r.returncode == 0,
                   salida=(r.stdout + r.stderr).strip().splitlines()[-6:])
    return res


def main(argv: list[str]) -> int:
    with harness.bloqueo():
        res = aplica(seco="--seco" in argv)
        if "--compilar" in argv and not res["compilado"]:
            t = time.monotonic()
            r = subprocess.run(["ninja", "qemu-system-arm"], cwd=harness.K.E / "qemu/build",
                               capture_output=True, text=True, check=False)
            res.update(compilado=True, compilacion_s=round(time.monotonic() - t, 1),
                       compilacion_ok=r.returncode == 0,
                       salida=(r.stdout + r.stderr).strip().splitlines()[-6:])
    print(res)
    return 0 if not res["fallos"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
