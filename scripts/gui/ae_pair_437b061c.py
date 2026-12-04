#!/usr/bin/env python3
"""F5 — cálculo del par (SS, ISO) de `av-cam` 3.21 en `0x437b061c`, aislado en Unicorn.

Emula la función real (bytes del `av-cam.bin`, base `0x43541000`) con los dos objetos que
lee —el del par (`param_3`, sólo `+0x1a`/`+0x1c`) y el del EC (`param_4`, `+0x112`/`+0x328`)—
y el objeto de la AE (`*(0x43eae26c)`, campos `+0x38/+0x3a/+0x4c/+0x4e/+0x5a/+0x1c8…+0x1ca`)
más el estado de `0x43ea6ad4`. No ejecuta la AE ni el medidor: sólo esta función.

Uso: ae_pair_437b061c.py [--barrido]   ·   desde código: `par(A, B, presupuesto, cfg=…)`

Salida de la función (`param_5`, cuatro u16):
    out[0] = Tv/SS elegida      (Q8.8: 0x100 = 1 EV, 0x1000 = 1 s)
    out[1] = 0
    out[2] = lado ISO de la decisión (0x1000 = ISO 100; se convierte con `0x439027ec`)
    out[3] = 0x1000 − out[2]
"""
import argparse
import struct
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)

ROOT = Path(__file__).resolve().parents[2]
BASE = 0x43541000
BIN = ROOT / "analysis/rea-independent/input/av-cam.bin"
FUNC = 0x437B061C
GOT = 0x4401EEE4
AE_PTR = 0x43EAE26C  # *(AE_PTR) = objeto de la AE que lee la función (`iVar14`)
IV8 = 0x43EA6AD4  # objeto con los bytes de anulación `+0x30/+0x31` y sus valores `+0xa/+0xc`
OVERRIDE = (0x43F9B4B3, 0x43F9B41D, 0x43F9B38E, 0x43F9B3C1)  # dos pares (hi,lo) de anulación
SCRATCH, AE_OBJ, OUT, P3, P4 = 0x10000000, 0x10000300, 0x10008000, 0x10008100, 0x10008200
STACK, RET = 0x20008000, 0x2000FF00


def _uc(data: bytes) -> Uc:
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(0x43540000, 0xB00000)  # imagen completa (acaba en 0x44026da4)
    mu.mem_write(BASE, data)
    mu.mem_map(SCRATCH, 0x10000)
    mu.mem_map(0x20000000, 0x10000)
    return mu


def par(a: int, b: int, presupuesto: int, modo: int = 1, cfg: dict | None = None,
        data: bytes | None = None) -> tuple[int, int, int, int]:
    """Ejecuta `FUN_437b061c` y devuelve `(out0, out1, out2, out3)`.

    `a` = `[param_3+0x1a]` (Tv/SS), `b` = `[param_3+0x1c]` (lado ISO), `presupuesto` = `r1`.
    `cfg`: `p4_112`, `p4_328`, `ae` (dict desplazamiento→u16), `iv8` (desplazamiento→valor),
    `ov` (dirección→byte).
    """
    cfg = cfg or {}
    data = data if data is not None else BIN.read_bytes()
    mu = _uc(data)
    mu.mem_write(P3, b"\x00" * 0x1A + struct.pack("<HH", a, b) + b"\x00" * 0x40)
    mu.mem_write(P4, b"\x00" * 0x400)
    mu.mem_write(P4 + 0x112, struct.pack("<H", cfg.get("p4_112", 0)))
    mu.mem_write(P4 + 0x328, struct.pack("<I", cfg.get("p4_328", 0)))
    mu.mem_write(AE_OBJ, b"\x00" * 0x400)
    for off, val in cfg.get("ae", {}).items():
        mu.mem_write(AE_OBJ + off, struct.pack("<H", val))
    mu.mem_write(AE_PTR, struct.pack("<I", AE_OBJ))
    mu.mem_write(IV8, b"\x00" * 0x100)
    for off, val in cfg.get("iv8", {}).items():
        mu.mem_write(IV8 + off, bytes([val]) if off in (0x30, 0x31, 0x69, 0x89) else struct.pack("<H", val))
    for addr in OVERRIDE:
        mu.mem_write(addr, bytes([cfg.get("ov", {}).get(addr, 0)]))
    mu.mem_write(STACK, struct.pack("<III", OUT, 0x10008500, 0x10008510))
    mu.reg_write(UC_ARM_REG_SP, STACK)
    mu.reg_write(UC_ARM_REG_R0, modo)
    mu.reg_write(UC_ARM_REG_R1, presupuesto)
    mu.reg_write(UC_ARM_REG_R2, P3)
    mu.reg_write(UC_ARM_REG_R3, P4)
    mu.reg_write(UC_ARM_REG_LR, RET)
    mu.emu_start(FUNC | 1, RET, count=200_000)
    return struct.unpack("<4H", mu.mem_read(OUT, 8))


def barrido() -> None:
    for a in (0x1000, 0x1200, 0x1400, 0x1600, 0x1800):
        for b in (0x1000, 0x1400):
            for pres in (0x0C00, 0x1000, 0x1400):
                out = par(a, b, pres)
                print(f"A={a:#06x} B={b:#06x} pres={pres:#06x} -> "
                      + " ".join(f"{v:#06x}" for v in out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--barrido", action="store_true", help="tabla A×B×presupuesto")
    args = ap.parse_args()
    if args.barrido:
        barrido()
    else:
        print([hex(v) for v in par(0x1600, 0x1000, 0x1000)])
