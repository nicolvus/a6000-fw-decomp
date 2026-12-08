#!/usr/bin/env python3
"""F5 — «Min.SS» dentro del firmware: límite inferior de velocidad en modo A con ISO AUTO (av-cam 3.21+).

Qué hace, en una frase: con la fila «Vel. mín. A» activa y un límite **L**, en **A** la AE no baja de **L**
mientras el ISO no esté en el **máximo de su rango**; cuando el ISO toca el máximo, el suelo vuelve al de
fábrica y la velocidad queda libre. Todo vive en `av-cam`: el límite sale del Backup de la cámara (id
`0x1070205`, fila del menú CFW) y el «máximo del rango» es el techo de ISO que la propia decisión usa, leído
en ejecución — **no hace falta nada fuera de la cámara**.

Los dos ganchos (ambos de 4 B, sobre instrucciones propias del fichero):

| sitio | instrucción de fábrica | qué hace la cueva |
|---|---|---|
| `0x437b0754` | `ldrh.w r3,[sl,#0x38]` — suelo de Tv (el «Min.SS» de fábrica) | deja en `r3` el suelo efectivo: **L** o el de fábrica |
| `0x437b07de` | `rsb.w r3,r8,#0x1000` — cierra el eje ISO (`r3 = 0x1000 − Sv`) | anota si el ISO quedó en el techo (`r8` == el suelo de la ventana, en `[sp,#0x10]`) |

Por qué así: el estado de la AE **no tiene máximo de ISO** (sólo mínimo, `+0x58`/`+0x5a`; ver
`reports/shutter-f5-iso-auto-max-20261204.md`). El único máximo que hay en la decisión es el techo del eje
ISO, que devuelve `0x4383c7c4` (`movw r0,#0x801`) y que el cálculo usa como suelo de `r8 = 0x1000 − Sv`:
`Sv ≤ 0x7ff` ⇒ **ISO ≤ 25 500** (el tope de ISO AUTO de la A6000, 25 600). El gancho lo compara con ese
mismo valor leído de `[sp,#0x10]`, así que mide contra el techo real del firmware, sin constantes.

El límite se relee del Backup en cada llamada (`REFRESCO = 1`), como hace el gancho de NR: medido en QEMU con la 4.30,
la decisión corre una vez por foto, así que con la caché de 30 llamadas un cambio del menú tardaba ~30 fotos en valer.

Cueva: `ZONA_G18 + 0x2d0 = 0x43fb8150` (304 B; Film acaba en `+0x2d0`, ISO en `+0x400`, NR en `+0x500`,
OpenGate en `0x43fb8580`/`0x43fb8640`) — comprobado a cero y sin solape.

Uso:
    min_ss_patch.py ENTRADA SALIDA     # aplica y valida (av-cam.bin 3.21 o el del tar)
    desde código: `apply_bytes(data)`, `emular(...)`, `OPCIONES`, `ID_BACKUP`, `CUEVA`
"""
from __future__ import annotations

import struct
import sys
from math import log2
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui")]

BASE = 0x43541000                       # av-cam: VA = BASE + desplazamiento en el fichero
ZONA_G18 = (0x43FB7E80, 0x43FB8EE0)     # la única zona de cuevas del av-cam (EQUIPO-CFW428)
CUEVA = 0x43FB86C0                      # hueco de ZONA_G18 detrás de todo lo demás, medido con film,pp,iso,nr,fb,og:
                                        # OG acaba en 0x43fb86a4 (declarado) y ZONA_G18 en 0x43fb8ee0 ⇒ 0x83c B libres.
                                        # (El +0x2d0 del /goal está ocupado por fb: 0x43fb8160…0x43fb8260.)
CUEVA_SAT = CUEVA + 0x80                # segunda cueva (el resto: tabla y datos)
TABLA, LIM, SAT, CNT = CUEVA + 0xF0, CUEVA + 0x100, CUEVA + 0x104, CUEVA + 0x108
HOOK_SUELO, ORIG_SUELO = 0x437B0754, bytes.fromhex("baf83830")   # ldrh.w r3,[sl,#0x38]
HOOK_SAT, ORIG_SAT = 0x437B07DE, bytes.fromhex("c8f58053")       # rsb.w r3,r8,#0x1000
FUNC, FUNC_FIN = 0x437B061C, 0x437B07F2                          # decisión del par (SS, ISO)
BACKUP_READ = 0x435613B0                # av-cam 3.21: Backup_read(r0 = id, r1 = búfer de 1 B)
ID_BACKUP = 0x1070205                   # G56 §2 sobre el volcado: 1 B = 0, sin literal, fuera de PP
REFRESCO = 1                            # relee el Backup en cada llamada: en QEMU la decisión corre una vez por foto (4.30), no a 30 Hz
SLOT_VENTANA = 0x10                     # `[sp,#0x10]` del cálculo: suelo de la ventana del eje ISO


def tv(n: int) -> int:
    """Código de Tv de `av-cam` para una velocidad 1/n: `0x1000 + 256·log2(n)` (`0x100` = 1 EV)."""
    return round(0x1000 + 256 * log2(n))


# (texto de la fila, valor que entiende el parche) — el byte del Backup guarda el ÍNDICE de la opción.
OPCIONES = (("Off", 0), ("1/30", tv(30)), ("1/60", tv(60)), ("1/125", tv(125)),
            ("1/250", tv(250)), ("1/500", tv(500)), ("1/1000", tv(1000)))
ETIQUETA = "Vel. mín. A"


def _asm(src: str, va: int) -> bytes:
    from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks

    return bytes(Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, va)[0])


def _mw(reg: str, valor: int) -> str:
    return f"movw {reg}, #{valor & 0xFFFF:#x}\n        movt {reg}, #{(valor >> 16) & 0xFFFF:#x}"


def _asm_suelo() -> bytes:
    n = len(OPCIONES)
    src = f"""
        push {{r0, r1, r2, lr}}
        ldrh.w r3, [sl, #0x38]                  /* suelo de fabrica */
        {_mw("r0", CNT)}
        ldr r1, [r0]
        subs r1, r1, #1
        str r1, [r0]
        bne minss_calc                          /* aun no toca releer el Backup */
        movs r1, #{REFRESCO}
        str r1, [r0]
        sub sp, #8
        movs r0, #0
        strb r0, [sp]
        {_mw("r0", ID_BACKUP)}                  /* id de Backup de Vel. min. A */
        mov r1, sp
        bl {BACKUP_READ:#x}
        ldrb r0, [sp]
        add sp, #8
        cmp r0, #{n}
        blo minss_indice
        movs r0, #0                             /* byte fuera de tabla -> Off */
    minss_indice:
        {_mw("r1", TABLA)}
        ldrh.w r0, [r1, r0, lsl #1]
        {_mw("r1", LIM)}
        str r0, [r1]                            /* L cacheado */
    minss_calc:
        {_mw("r0", LIM)}
        ldr r0, [r0]
        cbz r0, minss_fin                       /* Off: suelo de fabrica */
        {_mw("r1", SAT)}
        ldr r1, [r1]
        cbnz r1, minss_fin                      /* el ISO esta en el techo: velocidad libre */
        mov r3, r0                              /* suelo = L */
    minss_fin:
        pop {{r0, r1, r2, pc}}
    """
    return _asm(src, CUEVA)


def _asm_sat() -> bytes:
    src = f"""
        push {{r0, r1, r2, lr}}
        rsb.w r3, r8, #0x1000                   /* la instruccion que sustituye */
        ldr r2, [sp, #{SLOT_VENTANA + 16:#x}]   /* suelo de la ventana = techo de ISO */
        {_mw("r0", SAT)}
        movs r1, #0
        cmp r8, r2
        it eq
        moveq r1, #1                            /* r8 == suelo -> Sv en el maximo del rango */
        str r1, [r0]
        pop {{r0, r1, r2, pc}}
    """
    return _asm(src, CUEVA_SAT)


def cueva() -> bytes:
    """El bloque completo de la cueva (código + tabla + datos) tal como queda en `CUEVA`."""
    suelo, sat = _asm_suelo(), _asm_sat()
    assert len(suelo) <= CUEVA_SAT - CUEVA, f"la cueva del suelo ({len(suelo)} B) no cabe"
    assert len(sat) <= TABLA - CUEVA_SAT, f"la cueva de saturación ({len(sat)} B) no cabe"
    out = bytearray(b"\0" * 0x120)
    out[:len(suelo)] = suelo
    out[CUEVA_SAT - CUEVA:CUEVA_SAT - CUEVA + len(sat)] = sat
    struct.pack_into(f"<{len(OPCIONES)}H", out, TABLA - CUEVA, *[v for _, v in OPCIONES])
    struct.pack_into("<3I", out, LIM - CUEVA, 0, 0, 1)      # L = 0 (Off), sat = 0, contador = 1
    return bytes(out)


def bl(destino: int, sitio: int) -> bytes:
    return _asm(f"bl {destino:#x}", sitio)


def apply_bytes(data: bytes) -> bytes:
    """Aplica el parche al `av-cam` (idempotente; valida los bytes de origen y que la cueva esté a cero)."""
    out = bytearray(data)
    c = cueva()
    cur = bytes(out[HOOK_SUELO - BASE:HOOK_SUELO - BASE + 4])
    if cur == bl(CUEVA, HOOK_SUELO):
        assert bytes(out[HOOK_SAT - BASE:HOOK_SAT - BASE + 4]) == bl(CUEVA_SAT, HOOK_SAT)
        assert bytes(out[CUEVA - BASE:CUEVA - BASE + len(c)]) == c
        return bytes(out)
    assert cur == ORIG_SUELO, f"{HOOK_SUELO:#x}: {cur.hex()} (¿otra versión del av-cam?)"
    assert bytes(out[HOOK_SAT - BASE:HOOK_SAT - BASE + 4]) == ORIG_SAT, f"{HOOK_SAT:#x}: bytes inesperados"
    import avcam_dinamico as D  # perezoso: `avcam_dinamico` importa `cfw_ajustes`, que importa este módulo

    tramo = (CUEVA, CUEVA + len(c))
    D.comprobar_zonas([tramo], (D.ZONA_G18,))
    assert not any(out[CUEVA - BASE:tramo[1] - BASE]), "la cueva de ZONA_G18 no está a cero"
    out[tramo[0] - BASE:tramo[1] - BASE] = c
    out[HOOK_SUELO - BASE:HOOK_SUELO - BASE + 4] = bl(CUEVA, HOOK_SUELO)
    out[HOOK_SAT - BASE:HOOK_SAT - BASE + 4] = bl(CUEVA_SAT, HOOK_SAT)
    return bytes(out)


def _stub_backup(opcion: int) -> bytes:
    """`Backup_read` simulado para Unicorn: deja el índice de la opción en el búfer y devuelve 0."""
    return _asm(f"movs r0, #{opcion}; strb r0, [r1]; movs r0, #0; bx lr", BACKUP_READ)


def emular(modo: int = 1, a: int = 0x1400, b: int = 0x1000, presupuesto: int = 0x1000,
           opcion: int = 0, ae: dict | None = None, con_parche: bool = True,
           saturado: int = 0, datos: bytes | None = None,
           devolver_memoria: bool = False, contador: int = 1):
    """Ejecuta la decisión real (bytes del av-cam, con o sin parche) y devuelve `(out0, out1, out2, out3)`.

    `opcion` = índice de «Vel. mín. A» (0 = Off); `saturado` siembra la marca de saturación (el cuadro
    anterior); `ae` = `{"ae": {desplazamiento: u16}, "p4_112": …, "p4_328": …}` para sembrar el estado;
    `contador` siembra el contador de relectura (1 = relee el Backup en esta llamada).
    """
    from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
    from unicorn.arm_const import (
        UC_ARM_REG_LR,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_R3,
        UC_ARM_REG_SP,
    )

    datos = (ROOT / "analysis/rea-independent/input/av-cam.bin").read_bytes() if datos is None else datos
    parcheado = bytes(datos[HOOK_SUELO - BASE:HOOK_SUELO - BASE + 4]) == bl(CUEVA, HOOK_SUELO)
    if con_parche and not parcheado:
        datos = apply_bytes(datos)
    parcheado = parcheado or con_parche
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(0x43540000, 0xB00000)
    mu.mem_write(BASE, datos)
    if parcheado:
        mu.mem_write(SAT, struct.pack("<I", saturado))
        mu.mem_write(CNT, struct.pack("<I", contador))
        out = bytearray(datos[BACKUP_READ - BASE:BACKUP_READ - BASE + 0x10])
        stub = _stub_backup(opcion)
        out[:len(stub)] = stub
        mu.mem_write(BACKUP_READ, bytes(out))
    mu.mem_map(0x10000000, 0x20000)
    mu.mem_map(0x20000000, 0x10000)
    P3, P4, OUT, AE_OBJ = 0x10008100, 0x10008200, 0x10008000, 0x10000300
    STACK, RET = 0x20008000, 0x2000FF00
    ae = ae or {}
    mu.mem_write(P3, b"\0" * 0x1A + struct.pack("<HH", a, b) + b"\0" * 0x40)
    mu.mem_write(P4, b"\0" * 0x400)
    mu.mem_write(P4 + 0x112, struct.pack("<H", ae.get("p4_112", 0)))
    mu.mem_write(P4 + 0x328, struct.pack("<I", ae.get("p4_328", 0)))
    mu.mem_write(AE_OBJ, b"\0" * 0x400)
    for off, val in ae.get("ae", {}).items():
        mu.mem_write(AE_OBJ + off, struct.pack("<H", val))
    mu.mem_write(0x43EAE26C, struct.pack("<I", AE_OBJ))
    mu.mem_write(STACK, struct.pack("<III", OUT, 0x10008500, 0x10008510))
    mu.reg_write(UC_ARM_REG_SP, STACK)
    mu.reg_write(UC_ARM_REG_R0, modo)
    mu.reg_write(UC_ARM_REG_R1, presupuesto)
    mu.reg_write(UC_ARM_REG_R2, P3)
    mu.reg_write(UC_ARM_REG_R3, P4)
    mu.reg_write(UC_ARM_REG_LR, RET)
    mu.emu_start(FUNC | 1, RET, count=400_000)
    salida = struct.unpack("<4H", mu.mem_read(OUT, 8))
    if devolver_memoria:
        mem = {"lim": mu.mem_read(LIM, 4), "sat": mu.mem_read(SAT, 4), "cnt": mu.mem_read(CNT, 4)}
        return salida, {k: struct.unpack("<I", v)[0] for k, v in mem.items()}
    return salida


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        raise SystemExit(__doc__)
    src, dst = Path(argv[0]), Path(argv[1])
    Path(dst).write_bytes(apply_bytes(src.read_bytes()))
    print("ok", dst, "cueva", hex(CUEVA), "id", hex(ID_BACKUP), "opciones", OPCIONES)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
