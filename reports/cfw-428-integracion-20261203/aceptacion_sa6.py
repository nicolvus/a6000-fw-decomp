#!/usr/bin/env python3
"""SA-6 — corre la aceptación del 4.28 (`build/emu425/aceptacion428.py`) con los dos apaños que el worktree necesita.

1. **Volcado de la cámara**: `completa.escalera` toma por defecto
   `analysis/camera-dumps/nand-20261020/dev_nflasha.bin` **del worktree**, que no existe (el volcado vive en el
   árbol principal) y `aceptacion428.py` no expone `--dump`.
2. **Paquete de la escalera**: el `.dat` del CFW se construye **sin WBI**, así que no lleva `nflasha5`
   (los `0x40000` B con cabecera `invl` que arrancan la escalera BIS en el peldaño 0) ni el `DmmConfig.bin`
   corregido. Con el `.dat` tal cual la emulada reanuda la WBI del 4.27 y no sella en 30 min (medido: 9 min
   en `stage 2` con la pantalla en negro). La receta que sella es la de `scripts/g57/prepara_nand_fb.py`:
   el `firmware.tar` del 4.25 con **solo** `nflasha15`, `nflasha3` y `part_image.sum` del 4.28.

Los dos se inyectan sin tocar el guion de SA-0: la misma plaza (`harness.bloqueo()`), las mismas
comprobaciones y el mismo `aceptacion.json`.

Uso: A6000_AGENTE=SA-6 A6000_EMU_ESPERA=18000 aceptacion_sa6.py [--sin-sd] [--minutos 30] [--nand NAND]
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "build/emu425"), str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"),
                str(RAIZ / "scripts/g57")]

import aceptacion428 as A
import completa as K
import prepara_nand_fb as P

DUMP = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/"
            "analysis/camera-dumps/nand-20261020/dev_nflasha.bin")
DAT = RAIZ / "build/cfw428/package-4.28/firmware_packed.dat"
CARPETA = RAIZ / "build/emu/SA6"


def main(argv: list[str]) -> int:
    """`aceptacion428.main_cli` con el volcado y el paquete de la escalera puestos."""
    if not DUMP.is_file():
        raise SystemExit(f"aceptacion_sa6: falta el volcado de la cámara {DUMP}")
    escalera = K.escalera

    def escalera_con_dump(paquete, carpeta, **kw):
        """La escalera BIS va con el tar del 4.25 + las tres piezas del 4.28 y el volcado de verdad."""
        P.PAQUETE = DAT                                  # `paquete_escalera` lee este global
        tar = P.paquete_escalera(Path(carpeta))
        print(f"aceptacion_sa6: escalera con {tar} ({tar.stat().st_size} B)", flush=True)
        kw.setdefault("dump", DUMP)
        return escalera(tar, carpeta, **kw)

    K.escalera = escalera_con_dump
    return A.main_cli([str(DAT), str(CARPETA), *argv])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
