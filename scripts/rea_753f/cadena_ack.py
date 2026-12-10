#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Imprime la cadena del respondedor de `(0x3100, 0x753F)` con bytes y la vuelca a evidencia.

Cadena: `0x6922A8` (movw r0,#0x753f; ldr r1,=0x3100753F; b 0x691ACC) → `0x691ACC` (mov r2,r4; bl) →
`0x6908CC` (ObjMsg(0x3100,id) + Param<int,7>(0xf000) + AddParam(0x9502,…) + envío 0x690868),
con el llamador único de `0x691A10` (`0x69A204`@`0x69A3A8`) y las tres copias del A6000.

Sólo lectura. Uso: cadena_ack.py [--salida reports/evidence/rea-753f-20261212/respondedor-6922a8.txt]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
COPIA = ("firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
         "/lib/libObj.so")
VERSIONES = {
    "3.21": COPIA,
    "4.34": "build/rea753f/v434/nflasha15_unpacked/lib/libObj.so",
    "4.35": "build/rea753f/v435/nflasha15_unpacked/lib/libObj.so",
    "pp": "build/cfw435/stage/pp/lib/libObj.so",
}
MD = Cs(CS_ARCH_ARM, CS_MODE_THUMB)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", type=Path,
                    default=ROOT / "reports/evidence/rea-753f-20261212/respondedor-6922a8.txt")
    args = ap.parse_args()

    lineas: list[str] = []

    def di(msg: str = "") -> None:
        lineas.append(msg)

    for nombre, rel in VERSIONES.items():
        ruta = ROOT / rel
        di(f"== {nombre}: {rel}")
        if not ruta.exists():
            di("   (no está en disco)")
            continue
        datos = ruta.read_bytes()
        i = datos.find(bytes.fromhex("47f23f50d249"))
        while i >= 0:
            di(f"   bloque de ack en fichero off 0x{i:x}: {datos[i:i + 10].hex(' ')}")
            i = datos.find(bytes.fromhex("47f23f50d249"), i + 1)

    lib = ROOT / COPIA
    datos = lib.read_bytes()
    f = ELFFile(open(lib, "rb"))  # noqa: SIM115

    def va2off(v: int):
        for s in f.iter_sections():
            if s["sh_addr"] and s["sh_addr"] <= v < s["sh_addr"] + s["sh_size"]:
                return s["sh_offset"] + (v - s["sh_addr"])
        return None

    def trozo(ini: int, fin: int, que: str) -> None:
        di(f"\n-- {que}: 0x{ini:06x}..0x{fin:06x}")
        o = va2off(ini)
        for ins in MD.disasm(datos[o:o + (fin - ini)], ini):
            di(f" {ins.address:06x}  {ins.bytes.hex():12s} {ins.mnemonic} {ins.op_str}")

    trozo(0x6922A4, 0x6922B4, "bloque que emite el ack de 0x753F")
    trozo(0x691AC6, 0x691AD4, "cola común de ack")
    trozo(0x6908CC, 0x690958, "constructor de ack 0x6908CC (clon de 0x4D4168)")
    trozo(0x69A3A0, 0x69A3B0, "único llamador de 0x691A10 (0x69A204)")

    grafo = json.loads(Path(ROOT / "build/rea753f/grafo.json").read_text())
    for objetivo in (0x691A10, 0x6908CC):
        cuentas = [(int(c, 16), d) for c, l in grafo["llamadas"].items()
                   for d in l if d["a"] == objetivo]
        di(f"\nllamadores de 0x{objetivo:06x}: {len(cuentas)} "
           f"{[hex(c) + '@' + hex(d['de']) for c, d in cuentas]}")

    texto = "\n".join(lineas) + "\n"
    args.salida.write_text(texto)
    print(texto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
