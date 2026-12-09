#!/usr/bin/env python3
"""despierta.py — mantiene despierta una sesión de la máquina completa.

Por qué hace falta: el invitado pide el apagado por su cuenta cuando pasa ~1 min sin
teclas (`sub-micro off decision: stay off (poff=auto, ...)`, medido el 09-12-2026 en
`build/emu434/ae3a/vm/qemu.log` y `ae4a/vm/qemu.log`).  Con gdb enganchado la máquina va
más lenta y el apagado llega antes de que se pueda disparar, así que la sonda de la AE
se queda sin la única llamada que le interesa (la decisión corre una vez por foto).

Qué hace: pulsa medio disparo (`s`) cada `--cada` segundos contra la API de la sesión.
No toca el disparador: `s` es medio disparo, no `spc`.

Uso:
    python3 scripts/emu_pruebas/despierta.py ae4a --cada 6 --segundos 900
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PY = "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python"
API = "/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu"


def api(sesion: str, peticion: dict) -> dict:
    sock = RAIZ / "build/emu434" / sesion / "api.sock"
    codigo = (f"import sys,json;sys.path.insert(0,{API!r});import api;"
              "from pathlib import Path;"
              f"print(json.dumps(api.cliente(Path({str(sock)!r}),json.loads(sys.argv[1]),tope=120)))")
    r = subprocess.run([PY, "-c", codigo, json.dumps(peticion)],
                       capture_output=True, text=True, timeout=180, check=False)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {"ok": False, "error": (r.stdout + r.stderr)[-200:]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sesion")
    ap.add_argument("--cada", type=float, default=6.0)
    ap.add_argument("--segundos", type=int, default=900)
    a = ap.parse_args()
    fin = time.time() + a.segundos
    pulsos = 0
    while time.time() < fin:
        r = api(a.sesion, {"cmd": "tecla", "k": "s", "ms": 120})
        pulsos += 1
        if not r.get("ok"):
            print(f"despierta: la sesión no responde: {r}", flush=True)
            return 1
        time.sleep(a.cada)
    print(f"despierta: {pulsos} pulsos", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
