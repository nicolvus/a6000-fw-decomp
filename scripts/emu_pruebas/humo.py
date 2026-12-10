#!/usr/bin/env python3
"""humo.py — el humo de Min.SS de la 4.35 en un solo comando, con veredicto.

Corre `ae_serie_arranques.py --snapshot` (una base en frío por escena y el resto desde snapshot) sobre los seis puntos del
humo del 09-12-2026 (clara/tenue × Off/1-125/1-1000) y compara `pl_74` con `humo-referencia.json`. Salida: JSON con `ok`
por punto y exit 0 solo si todos coinciden. Lánzalo acotado: `sh scripts/agent/pesado.sh -m 4G python3 scripts/emu_pruebas/humo.py`.

  NAND=build/emu435/usb2/escalera.nand  A6000_COMPLETO=~/.cache/a6000-emu/maq-ae   (los de la referencia; son los valores por omisión)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
REF = json.loads((AQUI / "humo-referencia.json").read_text())


def main() -> int:
    puntos = [{"sesion": "humo", "nombre": f"humo-{n}", "escena": e, "minss": m, "levers": "on"}
              for n, (e, m) in {k: (v["escena"], v["minss"]) for k, v in REF["puntos"].items()}.items()]
    f = RAIZ / "build/emu434/humo-puntos.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(puntos, indent=1))
    env = {**os.environ,
           "NAND": os.environ.get("NAND", str(RAIZ / REF["nand"])),
           "A6000_COMPLETO": os.environ.get("A6000_COMPLETO", str(Path.home() / ".cache/a6000-emu/maq-ae"))}
    t0 = time.time()
    r = subprocess.run([sys.executable, str(AQUI / "ae_serie_arranques.py"), "--puntos", str(f), "--snapshot"],
                       env=env, capture_output=True, text=True, check=False)
    res = RAIZ / "build/emu434/humo/serie-arranques/resultados.json"
    filas = {x["punto"]: x for x in json.loads(res.read_text())} if res.is_file() else {}
    sal = {"segundos": round(time.time() - t0), "rc": r.returncode, "puntos": {}}
    for n, v in REF["puntos"].items():
        got = filas.get(f"humo-{n}", {}).get("pl_74")
        sal["puntos"][n] = {"esperado": v["pl_74"], "medido": got, "ok": got == v["pl_74"]}
    sal["ok"] = all(p["ok"] for p in sal["puntos"].values())
    print(json.dumps(sal, indent=1))
    return 0 if sal["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
