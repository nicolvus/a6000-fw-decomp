#!/usr/bin/env python3
"""`GetMinSS` de fábrica (av-cam 3.21): el Tv mínimo por focal, ejecutado con los bytes reales en Unicorn.

Origen del hallazgo: `vasilylun/SonyA6000-MinSS-mod` (sin licencia; aquí no se copia nada de su código) lo engancha en
`0x438df240`. Esto contrasta lo que dice con **nuestros** bytes y deja medidas reproducibles (`docs/capture/e26-r95-…`):

  - `0x438df240` `GetMinSS(ae_ctx)`: lee la focal `u16 [ctx+0x51c]` (mínimo `0x1e`), llama a la tabla y fija el resultado en
    `0x1600` (1/60) o `0x1755` según el modo efectivo (`0x43b21a2e`, que lee `[ctx+0x66c]` y `[ctx+0x2b4]`).
  - `0x43830180` FL→Tv: si el byte `[obj+0x87]` != 0 devuelve el u16 `[obj+0x88]` **sin mirar la tabla**; si no, busca el primer
    umbral de FL ≥ focal en la tabla de pares (umbral, Tv) y devuelve su Tv.

Uso:  python3 scripts/gui/getminss.py     # imprime la tabla y una muestra de focales
"""
from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / "analysis/rea-independent/input/av-cam.bin"
BASE = 0x43541000
GETMINSS, FL_TV = 0x438DF240, 0x43830180
CLAMP = 0x43AEB79E                     # clamp del índice a [0, 0x1a] (se emula aquí)
STUB_FL = 0x43AEB79E


def tabla(datos: bytes) -> list[tuple[int, int]]:
    """Los pares (umbral de focal, Tv) que recorre `FL_TV`: base = literal de `0x438301d8` + `pc` de `0x4383019a`."""
    lit = struct.unpack_from("<I", datos, 0x438301D8 - BASE)[0]
    ini = (lit + 0x4383019E) & 0xFFFFFFFF
    out = []
    for i in range(0x1B):
        umbral, tv = struct.unpack_from("<HH", datos, ini - BASE + 4 * i)
        out.append((umbral, tv))
    return out


def _uc(datos: bytes):
    from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(0x43540000, 0xB00000)
    mu.mem_write(BASE, datos)
    mu.mem_map(0x20000000, 0x10000)
    return mu


def tv_stock(fl: int, datos: bytes | None = None, anula: int | None = None) -> int:
    """Ejecuta la función `0x43830180` de fábrica con `fl` y devuelve su Tv (`anula` = valor para `[obj+0x88]`, activando `[obj+0x87]`)."""
    from unicorn import UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_SP,
    )

    datos = BIN.read_bytes() if datos is None else datos
    mu = _uc(datos)
    if anula is not None:
        # localizar el objeto ejecutando hasta el `ldrb.w r3,[r2,#0x87]` (0x4383018a) y escribir en r2+0x87/0x88
        estado = {}

        def gancho(mu_, dir_, tam, _):
            if dir_ == 0x4383018A and "r2" not in estado:
                from unicorn.arm_const import UC_ARM_REG_R2 as R2
                estado["r2"] = mu_.reg_read(R2)
                mu_.mem_write(estado["r2"] + 0x87, b"\x01")
                mu_.mem_write(estado["r2"] + 0x88, struct.pack("<H", anula))
        mu.hook_add(UC_HOOK_CODE, gancho, begin=0x43830180, end=0x43830200)

    def clamp(mu_, dir_, tam, _):
        if dir_ == CLAMP:                                   # r0 = tope, r1 = suelo, r2 = &índice (s16)
            r0, r1, r2 = (mu_.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            v = struct.unpack("<h", mu_.mem_read(r2, 2))[0]
            v = max(min(v, r0), r1)
            mu_.mem_write(r2, struct.pack("<h", v))
            mu_.reg_write(UC_ARM_REG_PC, mu_.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, clamp, begin=CLAMP, end=CLAMP + 2)
    sp, ret = 0x20008000, 0x2000FF00
    mu.reg_write(UC_ARM_REG_SP, sp)
    mu.reg_write(UC_ARM_REG_R0, fl)
    mu.reg_write(UC_ARM_REG_LR, ret | 1)
    mu.emu_start(FL_TV | 1, ret, count=2000)
    return mu.reg_read(UC_ARM_REG_R0) & 0xFFFF


def main() -> int:
    d = BIN.read_bytes()
    print("tabla (umbral FL, Tv):", [(u, f"{t:#06x}") for u, t in tabla(d)][:6], "…", len(tabla(d)), "tramos")
    for fl in (0, 24, 35, 50, 85, 135, 200, 300, 600):
        print(f"  FL {fl:4d} mm -> Tv {tv_stock(fl, d):#06x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


def get_min_ss(fl: int, modo: int = 1, datos: bytes | None = None, parche: dict[int, bytes] | None = None,
               extra=None) -> int:
    """Ejecuta `GetMinSS` ENTERA de fábrica (`0x438df240`) con un `ae_ctx` sintético: `fl` en `[ctx+0x51c]` y `modo` como modo efectivo
    (`0=P, 1=A, 2=S, 3=M`; `[ctx+0x66c]=0` hace que `0x43b21a2e` devuelva `[ctx+0x2b4]`). `parche` = {va: bytes} a escribir antes de correr;
    `extra(mu)` deja preparar memoria (p. ej. la cueva y su Backup). Devuelve el Tv (u16)."""
    from unicorn import UC_HOOK_CODE
    from unicorn.arm_const import (
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_SP,
    )

    datos = BIN.read_bytes() if datos is None else datos
    mu = _uc(datos)
    for va, b in (parche or {}).items():
        mu.mem_write(va, b)
    mu.mem_map(0x10000000, 0x10000)
    ctx = 0x10001000
    mu.mem_write(ctx + 0x51C, struct.pack("<H", fl))
    mu.mem_write(ctx + 0x2B4, struct.pack("<I", modo))
    if extra:
        extra(mu)

    def clamp(mu_, dir_, tam, _):
        if dir_ == CLAMP:
            r0, r1, r2 = (mu_.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            v = struct.unpack("<h", mu_.mem_read(r2, 2))[0]
            mu_.mem_write(r2, struct.pack("<h", max(min(v, r0), r1)))
            mu_.reg_write(UC_ARM_REG_PC, mu_.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, clamp, begin=CLAMP, end=CLAMP + 2)
    sp, ret = 0x20008000, 0x2000FF00
    mu.reg_write(UC_ARM_REG_SP, sp)
    mu.reg_write(UC_ARM_REG_R0, ctx)
    mu.reg_write(UC_ARM_REG_LR, ret | 1)
    mu.emu_start(GETMINSS | 1, ret, count=20000)
    return mu.reg_read(UC_ARM_REG_R0) & 0xFFFF
