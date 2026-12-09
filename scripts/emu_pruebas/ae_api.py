#!/usr/bin/env python3
"""ae_api.py — cliente mínimo de la API de una sesión del arnés (sin tocar `c.py`).

`c.py` lleva la ruta de la sesión escrita a mano (la reescribe `reinicia.sh`); este módulo
recibe el nombre de la sesión y habla con su `api.sock`, así dos guiones pueden usar
sesiones distintas sin pisarse el fichero.

Uso:
    python3 scripts/emu_pruebas/ae_api.py ae5 '{"cmd":"estado"}'
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PY = "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python"
EMU_SCRIPTS = "/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu"


def api(nombre: str, peticion: dict, tope: float = 300) -> dict:
    """Un tiro contra `build/emu434/<nombre>/api.sock`; devuelve el dict o `{"ok": False}`."""
    sock = RAIZ / "build" / "emu434" / nombre / "api.sock"
    codigo = (
        f"import sys,json;sys.path.insert(0,{EMU_SCRIPTS!r});import api;"
        "from pathlib import Path;"
        f"print(json.dumps(api.cliente(Path({str(sock)!r}),json.loads(sys.argv[1]),tope={tope})))"
    )
    r = subprocess.run([PY, "-c", codigo, json.dumps(peticion)],
                       capture_output=True, text=True, timeout=tope + 120, check=False)
    salida = [l for l in r.stdout.strip().splitlines() if l.strip()]
    if not salida:
        return {"ok": False, "error": (r.stdout + r.stderr)[-300:]}
    try:
        return json.loads(salida[-1])
    except json.JSONDecodeError:
        return {"ok": False, "error": salida[-1][:300]}


def mem(nombre: str, pa: int, n: int) -> bytes:
    r = api(nombre, {"cmd": "memoria", "pa": pa, "n": n})
    if not r.get("ok"):
        raise RuntimeError(f"memoria pa={pa:#x}: {r}")
    return bytes.fromhex(r["hex"])


def u16(datos: bytes, off: int = 0) -> int:
    return int.from_bytes(datos[off:off + 2], "little")


if __name__ == "__main__":
    print(json.dumps(api(sys.argv[1], json.loads(sys.argv[2])), ensure_ascii=False)[:4000])
