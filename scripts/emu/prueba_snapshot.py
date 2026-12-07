#!/usr/bin/env python3
"""¿Se puede «congelar» la cámara encendida y volver a ella en segundos? (snapshot por migración)

QEMU no tiene `savevm` sobre este dispositivo (la NAND es un mmap de un fichero crudo), pero sí
migración a un fichero: `migrate "exec:cat > f"` guarda RAM y estado de los dispositivos, y
`-incoming "exec:cat f"` lo restaura. Este guion mide si el modelo lo admite y cuánto tarda en volver a
la pantalla de disparo.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu"), str(RAIZ / "build/emu425")]

import camara as C
import completa as K

SELLADA = K.nand_sellada()      # runs/esc184/escalera.nand (184, chip de la cámara)
SALIDA = Path.home() / ".cache/a6000-emu/emu-fidelidad/runs/snapshot"


def main() -> int:
    SALIDA.mkdir(parents=True, exist_ok=True)
    fuera: dict = {}
    nand = SALIDA / "camara.nand"
    subprocess.run(["cp", "--reflink=auto", str(SELLADA), str(nand)], check=True)
    sd = SALIDA / "sd.img"
    K.sd_crea(sd)
    mig = SALIDA / "estado.mig"

    s = K.Sesion(nand, SALIDA / "vm1", sd=sd)
    try:
        t0 = time.time()
        C.listo(s, SALIDA, 4)
        fuera["arranque_s"] = round(time.time() - t0, 1)
        png = s.captura(SALIDA / "1-listo.png")
        fuera["firma_listo"] = C.estado(s, png)["firma"]
        r = s.hmp(f'migrate "exec:cat > {mig}"')
        fuera["migrate_respuesta"] = [ln for ln in r.splitlines() if ln.strip()][:3]
        for _ in range(120):                       # hasta 2 min
            time.sleep(1)
            info = s.hmp("info migrate")
            if "completed" in info or "failed" in info:
                fuera["migrate"] = [ln.strip() for ln in info.splitlines()
                                    if ln.startswith(("Status", "total time", "downtime"))]
                break
    finally:
        s.para()
    fuera["mig_bytes"] = mig.stat().st_size if mig.exists() else 0
    if not fuera.get("migrate") or "completed" not in " ".join(fuera["migrate"]):
        (SALIDA / "snapshot.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
        print(json.dumps(fuera, indent=1, ensure_ascii=False))
        return 1

    # restaurar: mismo fichero de NAND (la migración no lo toca) y la RAM del fichero
    s2 = K.Sesion(nand, SALIDA / "vm2", sd=sd, extra=("-incoming", f"exec:cat {mig}"))
    try:
        t1 = time.time()
        png2 = s2.captura(SALIDA / "2-restaurado.png")
        fuera["restaurado_s"] = round(time.time() - t1, 1)
        fuera["firma_restaurado"] = C.estado(s2, png2)["firma"]
        fuera["igual"] = fuera["firma_listo"] == fuera["firma_restaurado"]
        fuera["ulog"] = len(s2.ulog())
        # ¿Es solo que el visor no se ha repintado? El `a6k-fbview` es una ventana al framebuffer del
        # invitado (RAM, migrada) y solo se redibuja cuando el invitado marca la superficie sucia: tras
        # restaurar no hay ningún evento, así que la primera captura puede ser negra aunque la cámara
        # esté perfectamente despierta. Abrir y cerrar la rejilla de Fn obliga a repintar.
        s2.tecla("f")
        time.sleep(3)
        s2.captura(SALIDA / "3-tras-f.png")
        s2.tecla("f")
        time.sleep(3)
        png3 = s2.captura(SALIDA / "4-repintado.png")
        fuera["firma_repintado"] = C.estado(s2, png3)["firma"]
        fuera["igual_tras_repintar"] = fuera["firma_listo"] == fuera["firma_repintado"]
        fuera["vivo_tras_repintar"] = len(s2.ulog())
    finally:
        s2.para()
    (SALIDA / "snapshot.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
    print(json.dumps(fuera, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
