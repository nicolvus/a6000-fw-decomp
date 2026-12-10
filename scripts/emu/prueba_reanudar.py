#!/usr/bin/env python3
"""¿Basta un `stop`/`cont` tras cargar la migración para que la cámara vuelva a ejecutar?

Medido el 06-12 (D-23): con el estado de la máquina y el temporizador del núcleo en la corriente, el
reloj dispara pero las cuatro CPU siguen en `WFI` (`pc=0xffff000c`) y la pantalla queda negra. La
hipótesis es que el *kick* de las vCPU se pierde en el load: `stop` + `cont` llama a `vm_stop`/`vm_start`,
que vuelve a arrancar los hilos y reevalúa las interrupciones pendientes. Esta sonda lo mide y, si
funciona, deja `instantanea.py` con el camino bueno.

Uso: prueba_reanudar.py [--nand NAND] [--salida CARPETA]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import camara as C
import completa as K

SELLADA = K.nand_sellada()      # runs/esc184/escalera.nand (184, chip de la cámara)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nand", type=Path, default=SELLADA)
    ap.add_argument("--salida", type=Path,
                    default=Path.home() / ".cache/a6000-emu/emu-fidelidad/runs/reanudar")
    a = ap.parse_args()
    out = a.salida
    out.mkdir(parents=True, exist_ok=True)
    nand = out / "camara.nand"
    subprocess.run(["cp", "--reflink=auto", str(a.nand), str(nand)], check=True)
    sd = out / "sd.img"
    K.sd_crea(sd)
    mig = out / "estado.mig"
    fuera: dict = {}

    s = K.Sesion(nand, out / "vm1", sd=sd)
    try:
        t0 = time.time()
        C.listo(s, out)
        fuera["arranque_s"] = round(time.time() - t0, 1)
        png = s.captura(out / "1-listo.png")
        fuera["firma_listo"] = C.estado(s, png)["firma"]
        s.hmp(f'migrate "exec:cat > {mig}"')
        for _ in range(180):
            time.sleep(1)
            info = s.hmp("info migrate")
            if "completed" in info or "failed" in info:
                fuera["migrate"] = [ln.strip() for ln in info.splitlines() if ln.startswith("Status")]
                break
    finally:
        s.para()
    fuera["mig_bytes"] = mig.stat().st_size if mig.exists() else 0
    if not fuera.get("migrate") or "completed" not in " ".join(fuera["migrate"]):
        (out / "reanudar.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
        print(json.dumps(fuera, indent=1, ensure_ascii=False))
        return 1

    s2 = K.Sesion(nand, out / "vm2", sd=sd, extra=("-incoming", f"exec:cat {mig}"))
    try:
        time.sleep(2)
        png = s2.captura(out / "2-restaurado.png")
        fuera["firma_restaurado"] = C.estado(s2, png)["firma"]
        fuera["pc_antes"] = s2.pc()
        # la prueba: parar y volver a arrancar la máquina virtual (vm_stop/vm_start = kick de las vCPU)
        s2.hmp("stop")
        time.sleep(1)
        s2.hmp("cont")
        time.sleep(4)
        fuera["pc_despues"] = s2.pc()
        fuera["status"] = [ln.strip() for ln in s2.hmp("info status").splitlines() if "status" in ln]
        png = s2.captura(out / "3-tras-cont.png")
        fuera["firma_cont"] = C.estado(s2, png)["firma"]
        fuera["igual_tras_cont"] = fuera["firma_cont"] == fuera["firma_listo"]
        # si sigue parada, un empujón de teclado y otra captura
        s2.tecla("m")
        time.sleep(3)
        png = s2.captura(out / "4-tras-m.png")
        fuera["firma_m"] = C.estado(s2, png)["firma"]
        fuera["igual_tras_m"] = fuera["firma_m"] == fuera["firma_listo"]
        fuera["ulog"] = len(s2.ulog())
        fuera["foto_antes"] = K.sd_lista(sd)
        s2.tecla("spc", 1500)
        time.sleep(12)
        fuera["foto_despues"] = [f for f in K.sd_lista(sd) if f not in fuera["foto_antes"]]
    finally:
        s2.para()
    (out / "reanudar.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
    print(json.dumps(fuera, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
