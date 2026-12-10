#!/usr/bin/env python3
"""frias.py NAND DESTINO [--arranques 3] [--tope 150] — tres fríos y el interruptor, sin reinstalar.

Qué contesta (punto 6 del humo): desde una **copia** de la NAND sellada, ¿los arranques en frío van
directos a `WBI1` (la escalera no se repite) y la tecla ON/OFF apaga?  Es la mitad del E1 que no
necesita el cable: la instalación no se repite, se parte del resultado ya sellado.

Por arranque se anota: las líneas de Loader3 (`power-on`, `LD3`, `OFF_BY_BIS`), si la corrida
**re-selló** (`SSBI Create Completed!` en el anillo del invitado), la pantalla, la pulsación de `o` y
lo que el modelo escribe al apagarse.  `sellada: false` es lo correcto en una NAND ya sellada: no se
vuelve a sellar.

Uso:
  sh scripts/agent/pesado.sh -m 4G /home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python \\
      scripts/emu_pruebas/frias.py build/emu435/usb2/escalera.nand build/emu435/humo-final/frias
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = ["/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu"]
import completa as K


def _espera(pred, tope: float, cada: float = 0.5) -> bool:
    fin = time.time() + tope
    while time.time() < fin:
        if pred():
            return True
        time.sleep(cada)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("nand", type=Path)
    ap.add_argument("destino", type=Path)
    ap.add_argument("--arranques", type=int, default=3)
    ap.add_argument("--tope", type=float, default=150.0, help="segundos de cada arranque hasta la pantalla")
    ap.add_argument("--frio", action="store_true", default=True, help="(siempre) reloj perdido, como tras sacar la batería")
    a = ap.parse_args()
    # ABOSOLUTA: QEMU abre el monitor con esta ruta y su cwd es el del motor (`-monitor unix:<ruta>`
    # relativa falla con «No such file or directory», el mismo tropiezo que documentó `corte435b`).
    a.destino = a.destino.resolve()
    a.nand = a.nand.resolve()
    a.destino.mkdir(parents=True, exist_ok=True)
    nand = a.destino / "camara.nand"
    if not nand.exists():
        shutil.copyfile(a.nand, nand)          # la maestra se copia, nunca se arranca
    res = {"nand": str(nand), "origen": str(a.nand),
           "sha256_origen": hashlib.sha256(a.nand.read_bytes()).hexdigest(), "arranques": []}
    diario = (a.destino / "frias.json")
    for i in range(1, a.arranques + 1):
        t0 = time.time()
        s = K.Sesion(nand, a.destino / f"vm{i}")
        fila = {"n": i}
        try:
            # espera por condición (el cargador escribe la línea cuando ha elegido imagen), no por reloj fijo
            _espera(lambda s=s: "LD3:" in s.qemu_log(), tope=a.tope)
            time.sleep(20)                      # que el invitado pinte la pantalla de disparo
            log = s.qemu_log().splitlines()
            fila["segundos"] = round(time.time() - t0, 1)
            fila["ld3"] = [ln.split("info: ")[-1] for ln in log
                           if any(m in ln for m in ("power-on", "LD3", "OFF_BY_BIS"))][-6:]
            fila["re_sella"] = any(K.SELLADO.decode() in ln for ln in s.klog())
            fila["escalera"] = [m for m in ("prof MODE#12", "WBI0 MODE#11") if any(m in ln for ln in log)]
            fila["pantalla"] = str(s.captura(a.destino / f"arranque-{i}.png"))
            fila["apaga"] = s.apaga()
            time.sleep(10)
            fila["tras_apagar"] = [ln.split("info: ")[-1] for ln in s.qemu_log().splitlines()[len(log):]
                                   if "off" in ln.lower() or "power" in ln.lower()][-4:]
        finally:
            s.para()
            res["arranques"].append(fila)
            diario.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps(res, indent=1, ensure_ascii=False)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
