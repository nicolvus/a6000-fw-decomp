#!/usr/bin/env python3
"""G57 / F2 — todo el emulador de Focus Bracket en un proceso: NAND con el paquete 4.28 sellada (si falta) y prueba de un pulso → N tomas.

Cada paso toma el `bloqueo()` del arnés por separado (nunca anidado: flock no es recursivo entre descriptores). Uso: $P scripts/g57/emulador_fb_todo.py
build/g57-f2 [--n 3] [--rehacer]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "build/emu425"), str(ROOT / "scripts/g57")]
import prepara_nand_fb as PRE
import prueba_emulador_fb as PRU

NAND = Path("escalera.nand")          # `completa.escalera` lo deja en la carpeta que se le pasa


def main(carpeta: Path, n: int, rehacer: bool = False) -> dict:
    carpeta = carpeta.resolve()       # QEMU abre el monitor con esta ruta: relativa falla (medido 03-12)
    nand = carpeta / NAND
    res: dict = {"carpeta": str(carpeta), "nand": str(nand)}
    if rehacer or not nand.exists():
        print("== NAND: escalera con el paquete 4.28", flush=True)
        res["prepara"] = PRE.main(carpeta)
        if not res["prepara"].get("sellada"):
            raise RuntimeError(f"la escalera no selló: {carpeta}/escalera.json")
    print("== NAND lista:", nand, flush=True)
    res["prueba"] = PRU.main(carpeta, nand, n)
    (carpeta / "todo.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    c = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/g57-f2"
    n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 3
    r = main(c, n, "--rehacer" in sys.argv)
    print(json.dumps(r["prueba"], indent=1, ensure_ascii=False))
    raise SystemExit(0 if r["prueba"].get("PASS") else 1)
