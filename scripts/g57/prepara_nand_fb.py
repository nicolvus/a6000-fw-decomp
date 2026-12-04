#!/usr/bin/env python3
"""G57 / F2 — NAND emulada con el paquete 4.28 de Focus Bracket *sellado por la escalera BIS*, como en la cámara.

Escribe las particiones del paquete sobre el volcado (como el actualizador), deja correr la escalera hasta `SSBI Create Completed!` y deja la
NAND lista para `build/emu425/harness.Camara(nand=…)`. Sin esto la reanudación usaría la WBI del 4.25 (la /usr vieja en RAM) y el parche no
entraría en juego. Uso: $P scripts/g57/prepara_nand_fb.py [build/g57-f2]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "build/emu425")]
from completa import escalera
from harness import bloqueo

PAQUETE = ROOT / "build/cfw428-SA2/pkg-4.28/package-4.28/firmware_packed.dat"


def main(carpeta: Path) -> dict:
    with bloqueo():
        res = escalera(PAQUETE, carpeta, minutos=20)
    (carpeta / "prepara.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/g57-f2"), indent=1, ensure_ascii=False))
