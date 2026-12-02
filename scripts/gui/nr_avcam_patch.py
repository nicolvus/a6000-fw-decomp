#!/usr/bin/env python3
"""Parche de `av-cam` (BIONZ) del modo «NR OFF (total)»: los bloques de parámetros de NR salen a cero.

Qué hace el núcleo sin parche (VERIFICADO en bytes, `av-cam.bin` 3.21; vaddr = 0x43541000 + offset):
  * `FUN_4389f900(out, ctx)` copia 10 B de parámetros de NR por nivel, elegidos con `[ctx+0x84]`:
    1 → `+0xb88`, 2 → `+0xb90`, 0 → `+0xb80`; cualquier otro valor (rama `else`, con la traza
    `NR::CalcOnOff: ApiIdx`) deja 10 ceros.
  * `FUN_4389f834(out, ctx)` copia otros 10 B (offset/clamp del sensor) según los bits del ApiIdx
    `[ctx+0x48]`, **sin mirar `[+0x84]`**: siguen aplicándose con el NR «desactivado».
  * `FUN_438a0058(out, ctx)` (`CalcSk`) repite el patrón de niveles y su rama `else` solo pone a cero
    los campos que dependen del nivel.

El parche lleva las tres funciones al camino de ceros cuando `[ctx+0x84] == 0` —el valor que el menú escribe
para «OFF (total)» (MEDIDO en el arnés: NVRAM `0x1070107` = 0)— y deja intacto el código de fábrica para 0/1/2 (la cueva reproduce
el prólogo y salta al cuerpo original). Cueva en el hueco G18 (`avcam_dinamico.ZONA_G18`), a cero en la base 3.21.

Uso: nr_avcam_patch.py ENTRADA SALIDA · `apply_bytes` es idempotente y valida los bytes originales.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui")]
import avcam_dinamico as D

BASE = D.BASE
NIVEL_OFF = 0                                        # «Off»/«OFF (total)»: MEDIDO, el menú escribe 0 en la NVRAM 0x1070107
CUEVA = D.ZONA_G18[0] + 0x100                        # 0x43FB7F80
# (dirección de entrada, bytes originales, etiqueta): 4 B de prólogo que se sustituyen por un `b.w`
ENTRADAS = (
    (0x4389F834, bytes.fromhex("37b50446"), "FUN_4389f834 (offset/clamp del sensor)"),
    (0x4389F900, bytes.fromhex("2de9f341"), "FUN_4389f900 (bloques por nivel)"),
    (0x438A0058, bytes.fromhex("2de9f041"), "FUN_438a0058 (CalcSk)"),
)
RESTAURA = {                                          # prólogo original que la cueva reproduce antes de saltar
    0x4389F834: ("push {r0, r1, r2, r4, r5, lr}\nmov r4, r0\n", 0x4389F838),
    0x4389F900: ("push.w {r0, r1, r4, r5, r6, r7, r8, lr}\n", 0x4389F904),
    0x438A0058: ("push.w {r4, r5, r6, r7, r8, lr}\n", 0x438A005C),
}
CEROS = {0x4389F834: 10, 0x4389F900: 10, 0x438A0058: 0x24}
CUEVAS = {0x4389F834: CUEVA, 0x4389F900: CUEVA + 0x30, 0x438A0058: CUEVA + 0x60}


def _asm(src: str, va: int) -> bytes:
    from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks
    return bytes(Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, va)[0])


def _cueva(entrada: int) -> bytes:
    """Cero en `out` con `[ctx+0x84] >= 3`; si no, prólogo original + salto al cuerpo de fábrica."""
    va, n = CUEVAS[entrada], CEROS[entrada]
    prologo, cuerpo = RESTAURA[entrada]
    stores = "".join(f"strb r3, [r0, #{o}]\n" for o in range(n)) if n <= 0x10 else \
        "".join(f"str.w r3, [r0, #{o}]\n" for o in range(0, n, 4))
    return _asm(f"""
        ldr.w r3, [r1, #0x84]
        cmp r3, #{NIVEL_OFF}
        beq ceros
    {prologo}
        b.w {cuerpo:#x}
    ceros:
        movs r3, #0
    {stores}
        bx lr
    """, va)


def apply_bytes(data: bytes):
    out, changed = bytearray(data), []

    def pon(va: int, viejo: bytes, nuevo: bytes, etiqueta: str):
        off = va - BASE
        hay = bytes(out[off:off + len(viejo)])
        if hay == nuevo:
            return
        if hay != viejo:
            raise ValueError(f"bytes inesperados en {etiqueta} ({va:#x}): {hay.hex()}")
        out[off:off + len(nuevo)] = nuevo
        changed.extend(va + i for i, (a, b) in enumerate(zip(viejo, nuevo)) if a != b)

    for va, viejo, etiqueta in ENTRADAS:
        pon(va, viejo, _asm(f"b.w {CUEVAS[va]:#x}", va), etiqueta)
    for va, _, etiqueta in ENTRADAS:
        blob = _cueva(va)
        off = CUEVAS[va] - BASE
        cur = bytes(out[off:off + len(blob)])
        if cur != blob:
            out[off:off + len(blob)] = blob
            changed.extend(CUEVAS[va] + i for i in range(len(blob)))
    return bytes(out), sorted(set(changed))


def restore_bytes(data: bytes) -> bytes:
    out = bytearray(data)
    for va, viejo, _ in ENTRADAS:
        out[va - BASE:va - BASE + 4] = viejo
    return bytes(out)


def allowed_addresses() -> set[int]:
    fuera = {va + i for va, viejo, _ in ENTRADAS for i in range(4)}
    for va, _, _ in ENTRADAS:
        fuera |= {CUEVAS[va] + i for i in range(len(_cueva(va)))}
    return fuera


if __name__ == "__main__":
    Path(sys.argv[2]).write_bytes(apply_bytes(Path(sys.argv[1]).read_bytes())[0])
