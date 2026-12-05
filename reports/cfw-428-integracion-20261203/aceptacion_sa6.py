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
PP_ID = 0x107031C      # selector de Picture Profile: 00 = PP1, 01 = PP2 (docs/gui/g109 §…)


def mide_pp() -> None:
    """Añade la lectura del selector PP (`0x107031c`) al paso de PP de `aceptacion428`.

    El guion de SA-0 comprueba PP con el OCR y que no haya reinicio; la entrega pide además el **valor del
    Backup**: PP1 → PP2 → PP1 tiene que verse en `0x107031c` (00 → 01 → 00). Se envuelve `_escoge` para
    leerlo justo después de cada elección y `pp` para dejar los dos veredictos.
    """
    escoge = A.Aceptacion._escoge

    def _escoge(self, texto):
        r = escoge(self, texto)
        if texto in ("PP1", "PP2"):
            valor = (self.c.backup(PP_ID, lector=self.c.lector_backup()) or b"").hex()
            self.res.setdefault("pp_backup", []).append([texto, valor])
        return r

    pp = A.Aceptacion.pp

    def _pp(self):
        inicial = (self.c.backup(PP_ID, lector=self.c.lector_backup()) or b"").hex()
        pp(self)
        leidos = {t: v for t, v in self.res.get("pp_backup", [])}
        self.res["pp_backup_inicial"] = inicial
        self.comprueba("pp_selector_es_backup", bool(leidos.get("PP1")) or bool(leidos.get("PP2")),
                       f"0x{PP_ID:X}: inicial {inicial}, tras PP2 {leidos.get('PP2')}, tras PP1 {leidos.get('PP1')}")
        self.comprueba("pp_selector_cambia", bool(leidos.get("PP2")) and leidos.get("PP2") != inicial,
                       f"0x{PP_ID:X}: {inicial} -> {leidos.get('PP2')} al elegir PP2")
        self.comprueba("pp_selector_vuelve_a_pp1",
                       leidos.get("PP1") == "00" and leidos.get("PP2") not in (None, "00"),
                       f"0x{PP_ID:X}: vuelve a {leidos.get('PP1')} (PP1 = 00)")

    A.Aceptacion._escoge = _escoge
    A.Aceptacion.pp = _pp


def main(argv: list[str]) -> int:
    """`aceptacion428.main_cli` con el volcado, el paquete de la escalera y la medida del selector PP."""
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
    mide_pp()
    return A.main_cli([str(DAT), str(CARPETA), *argv])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
