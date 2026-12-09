#!/usr/bin/env python3
"""ae_vivo.py — deja la máquina completa arrancada y despierta N segundos, sin gdb.

Para qué: la AE sólo se puede mirar con calma si la cámara sigue en la pantalla de disparo.
El ahorro de energía del modelo la duerme a los ~40 s sin teclas y no vuelve con `o`, así que
esto pulsa medio disparo cada 8 s. El proceso tiene que seguir vivo mientras dure la ventana:
al salir, la sesión (srv.py + QEMU) se va con él.

Uso: ae_vivo.py --nombre SESION --sensor RUTA --medida on|off --dial 5 --segundos 900
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PY = "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python"
C = RAIZ / "scripts/emu_pruebas/c.py"


def api(peticion: dict) -> dict:
    r = subprocess.run([PY, str(C), __import__("json").dumps(peticion)],
                       capture_output=True, text=True, timeout=180, check=False)
    return {"salida": r.stdout.strip()[-200:], "error": r.stderr.strip()[-200:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nombre", required=True)
    ap.add_argument("--sensor", required=True)
    ap.add_argument("--medida", choices=("on", "off"), default="on")
    ap.add_argument("--dial", type=int, default=5)
    ap.add_argument("--escala", type=int, default=16)
    ap.add_argument("--segundos", type=int, default=900)
    a = ap.parse_args()
    carpeta = RAIZ / "build/emu434" / a.nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    sensor = (RAIZ / a.sensor).resolve()
    extra = []
    if a.medida == "on":
        extra = ["-global", f"cxd90014-opd.medida=file:{carpeta}/vm/sensor.pgm",
                 "-global", f"cxd90014-opd.medida-escala={a.escala}",
                 "-trace", "enable=cxd_opd_medida"]
    # el motor con la palanca 202 es el del árbol de emu-fidelidad; maq-pruebas no la tiene
    entorno = dict(os.environ, SENSOR=str(sensor), EXTRA=" ".join(extra),
                   MODE_DIAL=f",mode-dial={a.dial}",
                   A6000_COMPLETO=os.environ.get(
                       "A6000_COMPLETO", str(Path.home() / ".cache/a6000-emu/maq-ae")))
    print("arrancando…", flush=True)
    r = subprocess.run(["sh", str(RAIZ / "scripts/emu_pruebas/reinicia.sh"), a.nombre],
                       capture_output=True, text=True, env=entorno, timeout=900, check=False)
    print(r.stdout.strip()[-300:], flush=True)
    final = time.time() + a.segundos
    while time.time() < final:
        time.sleep(8)
        api({"cmd": "tecla", "k": "s", "ms": 150})
    print("ventana terminada", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
