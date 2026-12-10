#!/usr/bin/env python3
"""PROTOTIPO (apagado por omisión, NO entra en ninguna build): Min.SS por focal sobre `GetMinSS` de fábrica.

Idea (E26-R95): `GetMinSS` (`0x438df240`) ya devuelve el Tv mínimo por focal, `clamp(tabla(FL), 1/60, 1/500)` en P/A/S/M
(medido ejecutando los bytes reales: `scripts/gui/getminss.py`).  Un presets «relativo a la focal» sale de desplazar ese resultado
±1/±2 pasos, como hace `vasilylun/SonyA6000-MinSS-mod` (`SLW-`, `SLOW`, `STD`, `FAST`, `FST+`), sin tocar la decisión.

Solo actúa en **A** (modo efectivo 1, como el repo de referencia); en P/S/M/iAuto devuelve el Tv de fábrica.

Gancho: el `ldrh.w r0,[sp,#6]` final de `GetMinSS` (`0x438df2b0`, 4 B) pasa a `bl CUEVA`.  La cueva lee el **mismo byte de Backup**
que `min_ss_patch` (`0x1070205`, índice de la fila «Vel. mín. A»): los índices `0..6` (Off y las 6 velocidades fijas) dejan el Tv de
fábrica **sin cambio**; `7..11` son los presets `SLW- … FST+` = −2…+2 pasos, acotados a `[0x0b00, 0x1c00]` (30 s … 1/4000).

Estado: probado solo con Unicorn y la función REAL; **sin fila de menú** y sin medir el efecto en la AE (eso necesita cámara o la
cadena de la AE, que el emulador no calcula).  Ver `docs/capture/e26-r95-…` §6.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui")]
import min_ss_patch as M

BASE = M.BASE
HOOK, ORIG = 0x438DF2B0, bytes.fromhex("bdf80600")        # ldrh.w r0,[sp,#6]  (Tv de GetMinSS justo antes de volver)
CUEVA2 = 0x43FB87E0                                       # ZONA_G18, detrás de la cueva de `min_ss_patch` (CUEVA + 0x120)
FIJAS = len(M.OPCIONES)                                   # índices 0..6 = fijas / Off; 7..11 = presets
PRESETS = ("SLW-", "SLOW", "STD", "FAST", "FST+")         # −2 … +2 pasos respecto al Tv por focal de fábrica
TV_MIN, TV_MAX = 0x0B00, 0x1C00
EFFECTIVE_MODE = 0x43B21A2E                                # get_effective_mode(ctx): 0=P, 1=A, 2=S, 3=M, 4..=iAuto/SCN


def cueva() -> bytes:
    src = f"""
        ldrh.w r4, [sp, #6]
        push {{lr}}
        mov r0, r6
        bl {EFFECTIVE_MODE:#x}
        cmp r0, #1
        bne cueva_sin
        sub sp, #8
        movs r0, #0
        strb r0, [sp]
        {M._mw("r0", M.ID_BACKUP)}
        mov r1, sp
        bl {M.BACKUP_READ:#x}
        ldrb r1, [sp]
        add sp, #8
        subs r1, r1, #{FIJAS}
        cmp r1, #{len(PRESETS)}
        bhs cueva_fin
        subs r1, r1, #2
        lsls r1, r1, #8
        adds r4, r4, r1
        movw r2, #{TV_MIN:#x}
        cmp r4, r2
        it lt
        movlt r4, r2
        movw r2, #{TV_MAX:#x}
        cmp r4, r2
        it gt
        movgt r4, r2
    cueva_fin:
        mov r0, r4
        pop {{pc}}
    cueva_sin:
        mov r0, r4
        pop {{pc}}
    """
    return M._asm(src, CUEVA2)


def apply_bytes(data: bytes) -> bytes:
    out = bytearray(data)
    c = cueva()
    cur = bytes(out[HOOK - BASE:HOOK - BASE + 4])
    assert cur == ORIG, f"{HOOK:#x}: {cur.hex()} (¿otra versión del av-cam?)"
    assert not any(out[CUEVA2 - BASE:CUEVA2 - BASE + len(c)]), "la cueva no está a cero"
    import avcam_dinamico as D
    D.comprobar_zonas([(CUEVA2, CUEVA2 + len(c))], (D.ZONA_G18,))
    out[CUEVA2 - BASE:CUEVA2 - BASE + len(c)] = c
    out[HOOK - BASE:HOOK - BASE + 4] = M.bl(CUEVA2, HOOK)
    return bytes(out)


def get_min_ss(fl: int, opcion: int, modo: int = 1, con_parche: bool = True) -> int:
    """`GetMinSS` real con/sin esta cueva, con el Backup simulado en `opcion` (índice de la fila)."""
    import getminss as G
    datos = G.BIN.read_bytes()
    parche = {}
    if con_parche:
        parcheado = apply_bytes(datos)
        parche = {HOOK: parcheado[HOOK - BASE:HOOK - BASE + 4], CUEVA2: cueva()}
        stub = bytearray(datos[M.BACKUP_READ - BASE:M.BACKUP_READ - BASE + 0x10])
        s = M._stub_backup(opcion)
        stub[:len(s)] = s
        parche[M.BACKUP_READ] = bytes(stub)
    return G.get_min_ss(fl, modo, datos, parche)


if __name__ == "__main__":
    print("fl  : " + "  ".join(f"{p:>5s}" for p in ("fábrica", *PRESETS)))
    for fl in (24, 50, 100, 200, 600):
        base = get_min_ss(fl, 0, con_parche=False)
        print(f"{fl:3d} : {base:#06x}  " + "  ".join(f"{get_min_ss(fl, FIJAS + i):#06x}" for i in range(len(PRESETS))))
    print(f"cueva: {len(cueva())} B en {CUEVA2:#x}; no está en ninguna build")
