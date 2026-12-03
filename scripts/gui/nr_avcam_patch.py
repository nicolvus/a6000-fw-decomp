#!/usr/bin/env python3
"""Parche de `av-cam` (BIONZ) del modo «NR OFF (total)»: el nivel de NR del núcleo queda en 0 y sus parámetros salen a cero.

Qué hace el núcleo sin parche (VERIFICADO en bytes de `av-cam.bin` 3.21; vaddr = 0x43541000 + offset):
  * `FUN_438a1e04` es el único sitio que calcula el nivel de NR y llama a las funciones de NR
    (REA: `procedure_references` de `FUN_4389f900` solo tiene esa llamada). El nivel NO viene del menú:
    se deriva del ISO con dos umbrales u16 del objeto global (`[r4+0xc56]`, `[r4+0xc58]`) —
    `0x438a1ef0`–`0x438a1f0e`: ISO ≤ umbral bajo → r3 = 0; entre umbrales → 1; por encima → 2.
  * Con el nivel en `[ctx+0x84]`: `FUN_4389f900` copia 10 B de parámetros de NR (1 → `+0xb88`, 2 → `+0xb90`)
    y cualquier otro valor (0 incluido) deja 10 ceros con la traza `NR::CalcOnOff: ApiIdx`;
    `FUN_438a0058` (`CalcSk`) repite el patrón; `FUN_4389f834` copia 10 B de offset/clamp.

El parche sustituye el `str r3,[sp,#0x134]` de `0x438a1f0e` (donde convergen las tres ramas) por un salto a una
cueva que escribe 0 y sigue con `add r0,sp,#0x138`, así que **el nivel de NR es 0 para cualquier ISO**: las tres
funciones toman su rama de ceros en JPEG y en RAW. No consulta el menú (`High ISO NR`) porque el menú no
alimenta este cálculo (la NVRAM `0x1070107` sigue reflejando el ajuste elegido; ver docs/gui/g117-modo-nr-off.md).
Cueva en el hueco G18 (`avcam_dinamico.ZONA_G18`), a cero en la base 3.21.

Uso: nr_avcam_patch.py ENTRADA SALIDA · `apply_bytes` es idempotente y valida los bytes originales.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui")]
import avcam_dinamico as D

BASE = D.BASE
NIVEL_OFF = 0                                        # valor que el firmware trata como «sin NR» (rama de ceros)
CUEVA = D.ZONA_G18[0] + 0x100                        # 0x43FB7F80
PUNTO = 0x438A1F0E                                   # str r3,[sp,#0x134] + add r0,sp,#0x138 (las tres ramas convergen aquí)
PUNTO_BYTES = bytes.fromhex("4d934ea8")
SIGUE = 0x438A1F12


def _asm(src: str, va: int) -> bytes:
    from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks
    return bytes(Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, va)[0])


def _cueva() -> bytes:
    """Nivel de NR = 0, la instrucción desplazada y vuelta al flujo de fábrica."""
    return _asm(f"""
        movs r3, #{NIVEL_OFF}
        str r3, [sp, #0x134]
        add r0, sp, #0x138
        b.w {SIGUE:#x}
    """, CUEVA)


def apply_bytes(data: bytes):
    out: bytearray = bytearray(data)
    changed: list[int] = []

    def pon(va: int, viejo: bytes, nuevo: bytes, etiqueta: str):
        off = va - BASE
        hay = bytes(out[off:off + len(viejo)])
        if hay == nuevo:
            return
        if hay != viejo:
            raise ValueError(f"bytes inesperados en {etiqueta} ({va:#x}): {hay.hex()}")
        out[off:off + len(nuevo)] = nuevo
        changed.extend(va + i for i, (a, b) in enumerate(zip(viejo, nuevo)) if a != b)

    pon(PUNTO, PUNTO_BYTES, _asm(f"b.w {CUEVA:#x}", PUNTO), "cálculo del nivel de NR")
    blob, off = _cueva(), CUEVA - BASE
    if bytes(out[off:off + len(blob)]) != blob:
        out[off:off + len(blob)] = blob
        changed.extend(CUEVA + i for i in range(len(blob)))
    return bytes(out), sorted(set(changed))


def restore_bytes(data: bytes) -> bytes:
    out = bytearray(data)
    out[PUNTO - BASE:PUNTO - BASE + len(PUNTO_BYTES)] = PUNTO_BYTES
    return bytes(out)


def allowed_addresses() -> set[int]:
    fuera = {PUNTO + i for i in range(len(PUNTO_BYTES))}
    return fuera | {CUEVA + i for i in range(len(_cueva()))}


if __name__ == "__main__":
    Path(sys.argv[2]).write_bytes(apply_bytes(Path(sys.argv[1]).read_bytes())[0])
