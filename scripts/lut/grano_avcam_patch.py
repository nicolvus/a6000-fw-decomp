#!/usr/bin/env python3
"""FILM-16 — el grano de Film **dentro de `av-cam`**: motor por píxel sobre el plano Y (misma textura que `textura.c`) y su sitio en `ZONA_G18`.

Qué es y qué no es
------------------
Esto es el **motor**, no el enganche. Aplica la textura de `scripts/lut/userland/textura.c` (grano de la emulsión: hash de coordenadas
por píxel, envolvente `l·(255−l)`, amplitud `GRANO_MAX` 26 LSB con intensidad 100) **en el sitio**, sobre los bytes de Y de un búfer
YC 4:2:2 de 8 bits: sumar la misma Δ al canal Y es ruido sobre la luma sin tocar el croma, que es exactamente lo que hace el gemelo de
la SD sumando la misma Δ a R, G y B. **0 B de memoria para la imagen** (solo 1 KB de tablas de trabajo, `malloc`) y sin ficheros: la
intensidad sale del id de Backup de la propia fila «Grano» (`film_userland.ID_GRANO`, 0x107021A), no de `/tmp/film_grano` (que
`av-cam` no puede leer: es imagen de kernel sin sistema de ficheros).

Dónde se engancharía y por qué **no** está enganchado (medido el 04-12-2026, ver `reports/grano-f3-avcam-20261204.md`)
-------------------------------------------------------------------------------------------------------------------
El plan de F3 proponía dos sitios y los dos están cerrados por bytes:

1. **`film_patch.SITIOS_T`** (`0x438548B0`, `0x43854C46`, `0x43854FF6`, `0x43B098CC`) — **no son un bucle por píxel**: los cuatro son
   `bl 0x43852f7c` dentro de la construcción de la curva de tono de un fotograma (el código de alrededor escribe los indicadores
   `[tono+0xbd1/0xbd3/0xbd5/0xbe1]`, llama a `FUN_438536e0`/`FUN_438534fc` y arma la tabla). La imagen no pasa por ahí: la LUT 3D
   (`0x4381d2a0…0x4381d386`) y la rejilla de 96 nodos (`FUN_43853200`) se **entregan al hardware**; en la ruta de captura `av-cam`
   no recorre los píxeles (barrido de los 11,4 MB: los únicos bucles byte a byte son `memmove`/`memset`, p. ej. `0x43a23380`).
2. **`0x438C6F68`** (`Stage_EncodeJpeg_MainYC`, g65 §2) — el YC **no llega por puntero**, y ya está resuelto qué hay detrás
   (`scripts/lut/yc_handle_rea.py`, 05-12-2026): el mensaje de 0x54 B que se manda al motor JPEG lleva el *handle* en `+0` y en
   `+4` el búfer de **salida** (`ctx+0x4ecc`, memoria de la CPU); **ningún** otro campo es una dirección. `FUN_43561604` son 10
   instrucciones que **no tocan el handle**: `blx` a la casilla `+0x308` de la **tabla de servicios importados** del módulo
   (cabecera `0x43541000`, magic `LIRO` → `[+0x14]` = `0x435410B4` → `+0x308` = `0x435413BC`), y esa casilla vale **cero en el
   fichero**: la rellena el cargador. De los 70 thunks con ese patrón, los 70 slots están a cero en los 11,4 MB. Es la deuda
   LUT-B desde G71 y **no es un límite de tiempo ni de memoria**.

Por eso `apply_bytes` instala el motor (y su celda) pero **no pone ningún gancho**: un gancho sin resolución verificada del YC
escribiría en RAM desconocida. El día que se resuelva el descriptor, el enganche es una llamada a `grano_foto` con
`r0 = puntero al plano Y, r1 = ancho, r2 = alto, r3 = paso de línea`, `[sp] = paso entre muestras Y (2 en 4:2:2 entrelazado, 1 en
planar)`, `[sp+4] = semilla`; el motor lee la intensidad del Backup y con «Off» sale sin escribir un byte.

Coste (medido en Unicorn, `emula`): ver `COSTE` del informe. La división `% (2a+1)` del gemelo C se sustituye por un recíproco
exacto por amplitud (verificado exhaustivamente en `tests/lut/test_grano_avcam.py`), que es lo que mantiene el bucle por píxel en
unas pocas decenas de instrucciones.

`python3 grano_avcam_patch.py` = autocomprobación con Unicorn (equivalencia con `textura.py`, coste y no-op con grano 0).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut")]
import cfw_ajustes as cfw  # noqa: I001  primero: `cfw_ajustes` importa `min_ss_patch`, que importa `avcam_dinamico` (orden frágil, SA-4 sin commitear)
import avcam_dinamico as D
import film_userland as FU
import textura as T

BASE = D.BASE
SIZE = 11_427_236
ID_GRANO = FU.ID_GRANO                       # 0x107021A: la fila «Grano» (0/20/50/100 ⇒ índices 0…3)
GRANO_VAL = tuple(v for _, v in FU.GRANO)    # (0, 20, 50, 100), la misma tabla del menú
GRANO_MAX = T.GRANO_MAX                      # 26 LSB con intensidad 100 (textura.c)
DEN = 1_625_600                              # denominador de `amp` en textura.c
LADO = 512                                   # periodo del grano (textura.c)
#: `amp = grano·26·l·(255−l)/1625600` con una multiplicación de 64 bits y desplazamiento 34 (exacto en los 508 valores de N posibles).
MAGICO_AMP, SHIFT_AMP = 0x2949, 34
#: `n % (2a+1) = (n·M(a)) >> 23` con `M(a) = 2^23//(2a+1) + 1`: exacto para todo n < 256 y a ≤ 26 (verificado exhaustivamente en el test).
SHIFT_MOD = 23
#: La cola de ZONA_G18 (0x43FB86A4…0x43FB8EE0) está libre con Film + NR + PP + ISO + fb + og; dentro de ella, `ZONA_L18` (0x43FB8800) es la
#: zona que G116 reserva para el ajuste **LUT**, que no puede convivir con Film (`lut_patch.apply_bytes` lo rechaza). El grano solo tiene sentido
#: con Film, así que usa el mismo tramo: `apply_bytes` exige que su ventana esté a cero y falla si LUT la ocupara.
TABLA_GRANO = D.ZONA_L18[0]                  # 0x43FB8800: 4 B con la intensidad de cada índice de la fila (0/20/50/100)
CUEVA = TABLA_GRANO + 4                      # 0x43FB8804: el código
CELDA = D.ZONA_L18[1] - 0x20                 # 0x43FB8EC0: puntero (u32) a las tablas de trabajo del `malloc`
TABLAS = 0x400                               # amp[256] + trow[512] + magia[27·4] = 876 B
SEMILLA = 1                                  # la de `textura.aplica` por defecto: mismo patrón que la vía SD


def _c(r: str, v: int) -> str:
    return f"movw {r}, #{v & 0xFFFF:#x}\n    movt {r}, #{v >> 16:#x}\n"


def magia_modulo() -> list[int]:
    """`M(a) = ceil(2^23/(2a+1))` para a = 0…26: la misma tabla que construye la cueva (referencia de los tests)."""
    return [(1 << SHIFT_MOD) // (2 * a + 1) + 1 for a in range(GRANO_MAX + 1)]


def codigo() -> tuple[bytes, dict[str, int]]:
    """Código de la cueva y su entrada `grano_foto` (por foto: lee la fila «Grano» y aplica el motor sobre el plano Y)."""
    src = f"""
grano_foto:
    push {{r4-r11, lr}}
    sub sp, #8
    mov r4, r0
    mov r7, r1
    mov r8, r2
    mov r9, r3
    ldr r10, [sp, #44]                         /* paso entre muestras Y */
    ldr r0, [sp, #48]                          /* semilla */
    str r0, [sp]
    movs r0, #0xff
    strb r0, [sp, #4]                          /* indice invalido = grano 0 */
    {_c('r0', ID_GRANO)}
    add r1, sp, #4
    bl #{cfw.BACKUP_READ:#x}
    ldrb r0, [sp, #4]
    cmp r0, #{len(GRANO_VAL) - 1}
    bhi.w gf_fin
    {_c('r1', TABLA_GRANO)}
    ldrb r11, [r1, r0]                         /* intensidad 0/20/50/100 */
    cmp r11, #0
    beq.w gf_fin
    {_c('r0', CELDA)}
    ldr r5, [r0]
    cbnz r5, gf_hay
    movw r0, #{TABLAS:#x}
    {_c('r1', D.MALLOC | 1)}
    blx r1
    cmp r0, #0
    beq.w gf_fin
    mov r5, r0
    {_c('r1', CELDA)}
    str r0, [r1]
gf_hay:
    add r6, r5, #256                           /* trow: 512 B con el hash de la fila */
    movs r2, #0
amp_bucle:
    movs r0, #255
    subs r0, r0, r2
    mul r0, r2, r0                             /* l*(255-l) */
    mul r0, r11, r0                            /* grano*l*(255-l) */
    movs r1, #26
    mul r0, r1, r0                             /* N = grano*26*l*(255-l) */
    {_c('r1', MAGICO_AMP)}
    umull r0, r1, r0, r1                       /* N*M */
    lsr r0, r1, #{SHIFT_AMP - 32}              /* amp = N/1625600 */
    strb r0, [r5, r2]
    adds r2, #1
    cmp r2, #256
    blt amp_bucle
    movs r12, #0                               /* a */
mag_bucle:
    lsls r0, r12, #1
    adds r0, #1                                /* m = 2a+1 */
    movs r1, #0                                /* cociente */
    movs r3, #0                                /* resto */
    movs r2, #23                               /* 2^23 = bit del dividendo */
mag_bit:
    lsls r3, r3, #1
    cmp r2, #23
    it eq
    orreq r3, r3, #1
    cmp r3, r0
    blt mag_sin
    subs r3, r3, r0
    movs r11, #1
    lsls r11, r11, r2
    orrs r1, r1, r11
mag_sin:
    subs r2, #1
    bpl mag_bit
    adds r1, #1                                /* ceil(2^23/m): floor + 1 (exacto tambien con m = 1) */
    add r11, r5, #768
    str r1, [r11, r12, lsl #2]
    adds r12, #1
    cmp r12, #27
    blt mag_bucle
    movs r11, #0                               /* y = 0 */
gf_fila:
    ldr r0, [sp]                               /* semilla */
    {_c('r1', 0xC2B2AE35)}
    mul r0, r0, r1
    {_c('r1', 0x85EBCA6B)}
    mul r2, r11, r1
    eor r3, r2, r0                             /* c2 = y*B ^ semilla*A */
    movs r2, #0
hash_bucle:
    {_c('r1', 0x9E3779B1)}
    mul r0, r2, r1
    eor r0, r0, r3
    lsrs r1, r0, #16
    eor r0, r0, r1
    {_c('r1', 0x7FEB352D)}
    mul r0, r0, r1
    lsrs r1, r0, #15
    eor r0, r0, r1
    {_c('r1', 0x846CA68B)}
    mul r0, r0, r1
    lsrs r1, r0, #16
    eor r0, r0, r1
    strb r0, [r6, r2]                          /* n = hash & 0xFF */
    adds r2, #1
    cmp r2, #{LADO}
    blt hash_bucle
    movs r2, #0
px_bucle:
    ldrb r0, [r4]                              /* l */
    ldrb r3, [r5, r0]                          /* amp[l] */
    cbz r3, px_salta
    ubfx r1, r2, #0, #9
    ldrb r12, [r6, r1]                         /* n */
    add r1, r5, #768
    ldr r1, [r1, r3, lsl #2]                   /* M(a) */
    mul r1, r1, r12
    lsrs r1, r1, #23                           /* q = n/(2a+1) */
    lsls r3, r3, #1
    adds r3, #1                                /* m = 2a+1 */
    mul r1, r1, r3
    subs r1, r12, r1                           /* n - q*m */
    subs r3, r3, #1
    lsrs r3, r3, #1                            /* a = (m-1)/2 */
    subs r1, r1, r3                            /* r = n mod m - a */
    adds r0, r0, r1
    usat r0, #8, r0
    strb r0, [r4]
px_salta:
    add r4, r4, r10
    adds r2, #1
    cmp r2, r7
    blt px_bucle
    mul r12, r7, r10                           /* w*paso: ya lo avanzo el bucle de pixeles */
    subs r4, r4, r12
    add r4, r4, r9                             /* + paso de linea */
    adds r11, #1
    cmp r11, r8
    blt gf_fila
gf_fin:
    add sp, #8
    pop {{r4-r11, pc}}
"""
    ent = _simbolos(src)
    c = cfw.ensamblar(src, CUEVA)
    assert CUEVA + len(c) <= CELDA, hex(CUEVA + len(c))
    return c, {k: CUEVA + v for k, v in ent.items()}


def _simbolos(src: str) -> dict[str, int]:
    """Desplazamiento de las etiquetas de entrada dentro del código (se ensambla hasta cada etiqueta)."""
    out = {}
    for et in ("grano_foto",):
        pre = src[:src.index(f"\n{et}:") + 1]
        out[et] = len(cfw.ensamblar(pre + f"{et}:\n    nop\n", CUEVA)) - 2
    return out


def tabla_bytes() -> bytes:
    """Los 4 B de la tabla índice → intensidad (0/20/50/100)."""
    return bytes(GRANO_VAL)


def apply_bytes(data: bytes) -> bytes:
    """Instala el motor (tabla + cueva + celda) en `ZONA_G18`. **Sin ganchos**: no hay resolución verificada del plano Y."""
    if len(data) != SIZE:
        raise ValueError("tamaño inesperado")
    c, _ent = codigo()
    esc = [(TABLA_GRANO, tabla_bytes()), (CUEVA, c), (CELDA, bytes(4))]
    D.comprobar_zonas([(a, a + len(b)) for a, b in esc], (D.ZONA_G18,))
    if all(data[a - BASE:a - BASE + len(b)] == b for a, b in esc):
        return data                                  # ya estaba puesto (idempotente)
    out = bytearray(data)
    for a, b in esc:
        if any(data[a - BASE:a - BASE + len(b)]):
            raise ValueError(f"la zona {a:#x} no está a cero")
        out[a - BASE:a - BASE + len(b)] = b
    assert all(out[a - BASE:a + len(b) - BASE] == b for a, b in esc)
    return bytes(out)


def direcciones() -> dict[str, int]:
    """Entradas y datos del parche, para el verificador y los tests."""
    c, ent = codigo()
    return dict(ent, tabla=TABLA_GRANO, celda=CELDA, fin=CUEVA + len(c), tablas=TABLAS)


# ---------- emulación (Unicorn) ----------

BK_SIM = 0x32000000


def emula(img: bytes, w: int, h: int, stride: int, paso: int = 2, indice: int = 3, semilla: int = SEMILLA,
          y: bytes | None = None) -> tuple[bytes, int]:
    """Ejecuta el motor real sobre un plano Y sintético (o el que se pase) y devuelve (plano Y resultante, instrucciones).

    `indice` es el valor de la fila «Grano» en el Backup (0…3); fuera de tabla → grano 0 (no se toca un byte).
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

    plano = bytearray(y if y is not None else bytes(bytearray((i * 7 + (i // w) * 13) % 256 for i in range(stride * h))))
    assert len(plano) >= stride * h
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(BASE & ~0xFFF, ((len(img) + (BASE & 0xFFF)) + 0x200000) & ~0xFFF)
    mu.mem_write(BASE, img)
    pila, ybuf, bk, heap, cnt, fin = 0x10000000, 0x20000000, BK_SIM, 0x31000000, 0x30100000, 0x30000000
    for a, s in ((pila - 0x10000, 0x20000), (ybuf, 0x800000), (fin, 0x1000), (heap, 0x10000), (cnt, 0x1000), (bk, 0x8000)):
        mu.mem_map(a, s)
    mu.mem_write(ybuf, bytes(plano))
    mu.mem_write(bk + 0x7000, bytes([indice]))
    # Backup_read(id, buf) simulado: el id del grano devuelve el índice; cualquier otro, 0
    stub = cfw.ensamblar(f"""
    {_c('r2', ID_GRANO)}
    cmp r0, r2
    bne.w otro
    {_c('r2', bk + 0x7000)}
    ldrb r2, [r2]
    strb r2, [r1]
    bx lr
otro:
    movs r2, #0
    strb r2, [r1]
    bx lr
""", cfw.BACKUP_READ)
    mu.mem_write(cfw.BACKUP_READ, stub)
    mu.mem_write(D.MALLOC, D.malloc_simulado(cnt))
    mu.mem_write(cnt + 4, struct.pack("<I", heap))
    ent = direcciones()
    mu.reg_write(UC_ARM_REG_SP, pila)
    for r, v in ((UC_ARM_REG_R0, ybuf), (UC_ARM_REG_R1, w), (UC_ARM_REG_R2, h), (UC_ARM_REG_R3, stride)):
        mu.reg_write(r, v)
    mu.mem_write(pila, struct.pack("<2I", paso, semilla))
    ini = ent["grano_foto"]
    mu.reg_write(UC_ARM_REG_LR, fin | 1)
    n = [0]

    def cuenta(_mu, _a, _s, _u):
        n[0] += 1
        return True
    mu.hook_add(4, cuenta, begin=ini | 1, end=fin)                     # UC_HOOK_CODE = 4
    mu.emu_start(ini | 1, fin, count=200_000_000)
    return bytes(mu.mem_read(ybuf, len(plano))), n[0]


def referencia(plano: bytes, w: int, grano: int) -> bytes:
    """El gemelo de la SD en su modelo `plano`, que es el que implementa este motor: `textura.aplica` sobre la misma imagen
    en gris (R = G = B = Y), que suma la misma Δ a los tres canales. FILM-16 entrega el modelo `pelicula` por la SD; este
    motor se queda como referencia (sin enganche: el plano Y no cruza a `av-cam`, ver `reports/grano-f3-yc-handle-20261205.md`)."""
    import numpy as np
    a = np.frombuffer(plano, dtype=np.uint8).reshape(-1, w)
    return T.aplica(np.repeat(a[:, :, None], 3, axis=2), grano=grano, modelo="plano")[:, :, 0].tobytes()


def coste(instrucciones: int, w: int, h: int, hz: float = 1e9) -> dict:
    """Coste medido (Unicorn) llevado a la foto entera: instrucciones por píxel y segundos con `hz` instrucciones/s."""
    px = w * h
    return {"px": px, "instrucciones": instrucciones, "por_pixel": instrucciones / px,
            "s_24mp": instrucciones / px * 24e6 / hz}


if __name__ == "__main__":
    from pathlib import Path as _P
    img = _P(ROOT / "analysis/rea-independent/input/av-cam.bin").read_bytes()
    p = apply_bytes(img)
    c, _ent = codigo()
    print("código", len(c), "B", {k: hex(v) for k, v in direcciones().items()},
          "diff", sum(a != b for a, b in zip(img, p)), "B")
    w, h = 6000, 4
    plano = bytes(bytearray((i * 7 + (i // w) * 13) % 256 for i in range(w * h)))
    for idx, g in enumerate(GRANO_VAL):
        out, n = emula(p, w, h, w, paso=1, indice=idx, y=plano)
        igual = out == referencia(plano, w, g)
        print(f"grano {g:3d}: {n:8d} instrucciones ({n / (w * h):5.1f}/píxel, "
              f"{coste(n, w, h)['s_24mp']:.2f} s por foto de 24 MP a 1 GHz), igual a textura.py: {igual}")
