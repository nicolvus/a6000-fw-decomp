#!/usr/bin/env python3
"""G125 — OpenGate en vídeo, **seleccionable en el menú**: la vía medida C2 + A1, condicionada al byte del Backup.

Qué hace la cámara con el ajuste en **On** (los dos bytes son de `nathan-real/sony-a6000-open-gate`, probados **en la cámara**,
mismo `av-cam.bin` 3.21 = sha256 `b60c845c…`):

- **C2** — el byte de anulación de Sony en `0x43e95a03`, leído en `0x437937c2` (`ldrb.w r3,[r5,#0xb3]`; si ≠ 0 se escribe en la
  celda del modo de lectura): con el valor **3** el sensor pasa a leer en **modo 0x03** (`2000×800`, altura 3:2 completa del
  sensor con binning 5) mientras se graba.
- **A1** — la entrada 0 de la tabla del `tbb` de `0x4354ab06` (`0x4354ab0a`, `0x21` → `0x1b`): el aspecto **16:9** pasa a usar
  el **cuerpo del caso 3:2** (`0x4354ab40`), que es el recorte de 1727×800.
  Medido en la cámara: 16:9 daba 1996×1122 → 1686×1124 con A1 sola; C2 sola daba 1727×675; las dos, **1727×800** y un clip
  1920×1080 29,97p de 270/270 cuadros que decodifica, **comprimido en horizontal** (descomprimir a ~1620×1080 en post).

Nada de esto cambia el raster del codificador: la salida sigue siendo 1920×1080 (por eso no hay riesgo de perfil ni de
búfer). **No se entrega la vía «B»** (ventana de 1996×1324 en 24p: altura de camcore + fila DFE): el repo externo documenta
que **congela el live view** con sólo +8 líneas.

Los dos ganchos van a cuevas de `ZONA_G18` y leen el byte del ajuste con `Backup_read` (`cfw_ajustes.leer_asm`); si el ajuste
está en Off el comportamiento es **byte a byte el de fábrica** (el gancho de A1 despacha a los seis cuerpos originales, el de
C2 deja el byte tal cual). En la cámara eso no se puede comprobar sin ejecutarla; en el PC sí (Unicorn, `tests/test_opengate_menu.py`).

**Guarda por modo (G125, 04-12-2026).** El gancho de C2 lee antes la petición de modo que Sony acaba de copiar en
`DAT_43e994d0` (`0x4380f440`, byte 0 = modo; verificado en el emulador: en Live View de foto vale `0x01`) y sólo fuerza
`0x03` si es de la familia de vídeo 1996×1124 de 59,94/50 Hz (`0x05/0x10/0x18/0x1a`, la del 30p medido). En foto
(`0x01/0x03`), en 24p (`0x07/0x19`, periodo de 48 Hz) y en cualquier otro valor devuelve el byte de Sony: el ajuste en On
**no cambia nada** fuera de vídeo. La fila del menú y el ajuste viven en el firmware y en la NVRAM: no hay fichero en la
SD, ni PC, ni telnet; el stub de GDB del emulador es sólo la herramienta de desarrollo que hace de `/dev/mem`.

Uso: og_avcam_patch.py ENTRADA SALIDA
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui")]

import avcam_dinamico as D
import cfw_ajustes as cfw

BASE = D.BASE

# --- A1: la tabla del `tbb` del aspecto (16:9 → cuerpo del 3:2) ------------------------------------------------
HOOK_A1 = 0x4354AB06                 # `tbb [pc, r3]`, con la tabla de 6 bytes justo detrás
A1_ORIG = bytes.fromhex("dfe803f0")
A1_TABLA = 0x4354AB0A                # 21 29 1b 30 39 42 → 2·valor + 0x4354ab0a
A1_CUERPO = {0: 0x4354AB4C, 1: 0x4354AB5C, 2: 0x4354AB40, 3: 0x4354AB6A, 4: 0x4354AB7C, 5: 0x4354AB8E}
A1_3_2 = 2                           # caso que A1 hace usar al 16:9 (cuerpo 0x4354ab40: raster 2, código 3 en [sp+0xb8])

# --- C2: anulación del modo de sensor de Sony (0 → 3) ---------------------------------------------------------
HOOK_C2 = 0x437937C2                 # `ldrb.w r3,[r5,#0xb3]`; la celda es 0x43e95a03 = r5+0xb3
C2_ORIG = bytes.fromhex("95f8b330")
MODO_SENSOR_OG = 3                   # 0x03: 2000×800, 3:2 completo del sensor (binning 5)

# --- Guarda: sólo en los modos de vídeo de la familia medida ------------------------------------------------
# `0x4380f440` copia la petición de modo que calcula el selector de vídeo/Live View (`DAT_43eea2e4`, 0x44 B) a
# `DAT_43e994d0`; el byte 0 es el modo que se acaba de pedir y es justo lo que el `str r3,[r7]` de después escribe
# (docs/capture/imx210-video-readout.md, «Sesión 3», VERIFICADO). El modo de Sony se lee **antes** de anularlo, así que
# con el ajuste en On sólo se fuerza 0x03 si la cámara iba a grabar en un modo 1996×1124 de 59,94/50 Hz
# (0x05/0x10/0x18/0x1a, el de la familia medida: 30p = 0x1a); en foto (0x01/0x03), en 24p (0x07/0x19, periodo de 48 Hz)
# y en cualquier otro valor, el gancho devuelve el byte de Sony y no cambia nada.
PETICION = 0x43E994D0                # `DAT_43e994d0`: petición de modo (byte 0 = modo)
MODOS_VIDEO = (0x05, 0x10, 0x18, 0x1A)   # vídeo 1080 a 59,94/50 Hz (tabla de modos IMX210); 24p (0x07/0x19) NO entra

# --- Cuevas (ZONA_G18: Film ≤ +0x29c, ISO +0x400/+0x420, fb +0x2e0…+0x3c0, LUT desde +0x980) -------------------
CUEVA_A1 = D.ZONA_G18[0] + 0x700     # 0x43fb8580; ~0x70 B
CUEVA_C2 = D.ZONA_G18[0] + 0x7C0     # 0x43fb8640; ~0x40 B

# --- Ajuste del menú (fila de la carpeta «CFW»; el byte es el índice de la opción) ----------------------------
ID_BACKUP = cfw.ID_OPEN_GATE
AJUSTE = cfw.Ajuste("opengate", "OpenGate", ID_BACKUP, (("Off", 0), ("On", 1)))


def alto_camcore(data: bytes) -> int:
    """Alto activo de la fila del modo 0x19 en la tabla Camcore (vía «B» de G113; sólo para reproducir su informe)."""
    import struct
    return struct.unpack_from("<H", data, ALTO_PTR - BASE)[0]


def _asm(src: str, va: int) -> bytes:
    from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks
    return bytes(Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, va)[0])


def _salto(va: int) -> str:
    """Salto absoluto sin ambigüedad de codificación: `movw/movt` + `bx` (keystone y capstone no coinciden al codificar
    `b.w` a una dirección par; el `bx` a un registro con el bit 0 a 1 entra en Thumb sin discusión). El bit 0 se pone aquí:
    con la dirección par `bx` pasaba a ARM y colgaba la cámara (el emulador no llegaba al menú)."""
    va |= 1
    return f"movw ip, #{va & 0xFFFF:#x}\n        movt ip, #{va >> 16:#x}\n        bx ip"


def _a1_asm() -> str:
    """Despacho del `tbb` con el caso 16:9 condicionado. Los seis cuerpos fijan ellos mismos r0–r3 y lr, así que la cueva
    puede destruirlos (el original tampoco los conservaba: `tbb` no toca ningún registro)."""
    otros = "".join(f"        cmp r3, #{k}\n        beq c{k}\n" for k in (1, 2, 3, 4, 5))
    cuerpos = "".join(f"    c{k}:\n        {_salto(A1_CUERPO[k])}\n" for k in (1, 2, 3, 4, 5))
    return f"""
        cmp r3, #0
        bne otros
        {cfw.leer_asm(AJUSTE, "og")}
        cmp r0, #0
        beq fabrica
        {_salto(A1_CUERPO[A1_3_2])}
    fabrica:
        {_salto(A1_CUERPO[0])}
    otros:
{otros}        {_salto(A1_CUERPO[5])}
{cuerpos}"""


def _c2_asm() -> str:
    """Lee el byte de anulación como Sony y, con el ajuste en On **y la cámara en un modo de vídeo de la familia medida**,
    devuelve 3 en r3 (la celda del firmware sigue valiendo 0). En foto, 24p o cualquier otro modo devuelve el byte de Sony."""
    modos = "".join(f"        cmp r0, #{m:#x}\n        beq video\n" for m in MODOS_VIDEO)
    return f"""
        push {{r0, r1, r2, lr}}
        movw r0, #{PETICION & 0xFFFF:#x}
        movt r0, #{PETICION >> 16:#x}
        ldrb r0, [r0]
{modos}        b fabrica
    video:
        {cfw.leer_asm(AJUSTE, "ogc")}
        cbz r0, fabrica
        movs r3, #{MODO_SENSOR_OG}
        b fin
    fabrica:
        ldrb.w r3, [r5, #0xb3]
    fin:
        pop {{r0, r1, r2, lr}}
        bx lr"""


def sitios() -> list[tuple[int, bytes, bytes]]:
    """[(dirección, bytes de fábrica, bytes ya parcheados)] de los dos ganchos: lo que comprueba `verifica_cfw428`."""
    return [(HOOK_A1, A1_ORIG, _asm(f"b.w {CUEVA_A1:#x}", HOOK_A1)),
            (HOOK_C2, C2_ORIG, _asm(f"bl {CUEVA_C2:#x}", HOOK_C2))]


def cuevas() -> list[tuple[int, bytes]]:
    return [(CUEVA_A1, _asm(_a1_asm(), CUEVA_A1)), (CUEVA_C2, _asm(_c2_asm(), CUEVA_C2))]


def _pone(out: bytearray, va: int, nuevo: bytes, orig: bytes | tuple[bytes, ...]) -> None:
    """Escribe `nuevo` en `va` si allí está `orig` (o ya lo escrito: idempotente); si no, falla con la dirección."""
    cur = bytes(out[va - BASE:va - BASE + len(nuevo)])
    assert cur in ((orig,) if isinstance(orig, bytes) else orig) + (nuevo,), f"{va:#x}: {cur.hex()} no es el original"
    out[va - BASE:va - BASE + len(nuevo)] = nuevo


def apply_bytes(data: bytes) -> bytes:
    """OpenGate C2 + A1 condicionado al byte del Backup. Idempotente y valida los bytes originales."""
    out = bytearray(data)
    for va, cueva in cuevas():
        D.comprobar_zonas([(va, va + len(cueva))], (D.ZONA_G18,))
        _pone(out, va, cueva, b"\0" * len(cueva))      # las cuevas van sobre ceros de ZONA_G18 y son idempotentes
    for va, orig, nuevo in sitios():
        _pone(out, va, nuevo, orig)
    return bytes(out)


# ----------------------------------------------------------------------------------------------------------------
# G113 (vía 1440×960 + altura de camcore) — **no se entrega**: la altura de camcore es la vía «B» que congela el live
# view (FINDINGS.md §5). Se conserva para que el informe G113 siga siendo reproducible.
# ----------------------------------------------------------------------------------------------------------------
CAMCORE = 0x43BC16DC
MODO_OG = 11                         # índice del modo 0x19 (24p) en la lista 0x43fea070 (vía G113)
ALTO_VIEJO, ALTO_OG = 1124, 1333
ALTO_PTR = CAMCORE + 72 * MODO_OG + 0x3C
CHECKS = (0x4361255C,)
CMP_438 = "b3f5876f"
CUEVA = D.ZONA_G18[0] + 0x600
CUEVA_ASM = "movw r2, #0x3c0; subs r2, r3, r2; cmp r2, #0x78; it eq; moveq r2, #0; cmp r2, #0; bx lr"
CTOR_ALTO = 0x43A7BFBA
MOV_438 = "4ff48763"
MODOS_60P = (3, 10)
AB_VIEJO, AB_60P = (693, 1300), (676, 1333)
SITIO_PEDIDO = 0x43612364
BL_ORIG = "6af0c9f2"
CUEVA_PEDIDO = D.ZONA_G18[0] + 0x680
CUEVA_PEDIDO_ASM = """ldrh.w ip, [r4, #0x45a]
cmp.w ip, #0x780
bne skip
ldrh.w ip, [r4, #0x45c]
cmp.w ip, #0x438
bne skip
movw ip, #0x5a0
strh.w ip, [r4, #0x45a]
movw ip, #0x3c0
strh.w ip, [r4, #0x45c]
skip: b.w 0x43a7c8fa"""
PEDIDO_VIEJO, PEDIDO_OG = (1920, 1080), (1440, 960)


def apply_24p(data: bytes) -> bytes:
    """OG-A/B/C/E de G113: modo 0x19 (24p) a 3:2 (alto de camcore 1333) con salida 1440×960."""
    import struct
    out = bytearray(data)
    # OG-A
    alto = struct.unpack_from("<H", out, ALTO_PTR - BASE)[0]
    assert alto in (ALTO_VIEJO, ALTO_OG), f"{ALTO_PTR:#x}: {alto}"
    struct.pack_into("<H", out, ALTO_PTR - BASE, ALTO_OG)
    # OG-B
    cueva = _asm(CUEVA_ASM, CUEVA)
    for va in CHECKS:
        cur = bytes(out[va - BASE:va - BASE + 4])
        nueva = _asm(f"bl {CUEVA:#x}", va)
        assert cur in (bytes.fromhex(CMP_438), nueva), f"{va:#x}: {cur.hex()}"
        D.comprobar_zonas([(CUEVA, CUEVA + len(cueva))], (D.ZONA_G18,))
        if not any(out[CUEVA - BASE:CUEVA - BASE + len(cueva)]):
            out[CUEVA - BASE:CUEVA - BASE + len(cueva)] = cueva
        out[va - BASE:va - BASE + 4] = nueva
    # OG-E
    cueva_pedido = _asm(CUEVA_PEDIDO_ASM, CUEVA_PEDIDO)
    cur = bytes(out[SITIO_PEDIDO - BASE:SITIO_PEDIDO - BASE + 4])
    nuevo_pedido = _asm(f"bl {CUEVA_PEDIDO:#x}", SITIO_PEDIDO)
    assert cur in (bytes.fromhex(BL_ORIG), nuevo_pedido), f"{SITIO_PEDIDO:#x}: {cur.hex()}"
    D.comprobar_zonas([(CUEVA_PEDIDO, CUEVA_PEDIDO + len(cueva_pedido))], (D.ZONA_G18,))
    if not any(out[CUEVA_PEDIDO - BASE:CUEVA_PEDIDO - BASE + len(cueva_pedido)]):
        out[CUEVA_PEDIDO - BASE:CUEVA_PEDIDO - BASE + len(cueva_pedido)] = cueva_pedido
    out[SITIO_PEDIDO - BASE:SITIO_PEDIDO - BASE + 4] = nuevo_pedido
    # OG-C
    cur = bytes(out[CTOR_ALTO - BASE:CTOR_ALTO - BASE + 4])
    mov_3c0 = _asm("mov.w r3, #0x3c0", CTOR_ALTO)
    assert cur in (bytes.fromhex(MOV_438), mov_3c0), f"{CTOR_ALTO:#x}: {cur.hex()}"
    out[CTOR_ALTO - BASE:CTOR_ALTO - BASE + 4] = mov_3c0
    return bytes(out)


def apply_fijo(data: bytes) -> bytes:
    """G113 completo (`apply_24p` + OG-D a 60p: modos 0x10/0x1a con línea de 676 ciclos). **No se construye**: incluye la
    vía «B» (alto de camcore), que congela el live view (FINDINGS.md §5); se conserva para reproducir el informe G113."""
    import struct
    out = bytearray(apply_24p(data))
    viejos = {(693, 1300), (800, 1350), (720, 1500)}
    for i in MODOS_60P:
        struct.pack_into("<H", out, CAMCORE + 72 * i + 0x3C - BASE, ALTO_OG)
        for tabla in (0x43BC1AE8, 0x43BC1B84):
            off = tabla - BASE + 12 * i
            a, b, c = struct.unpack_from("<III", out, off)
            assert (a, b) in viejos | {AB_60P}, f"modo {i} tabla {tabla:#x}: {a}×{b}"
            struct.pack_into("<III", out, off, AB_60P[0], AB_60P[1], c)
    return bytes(out)


if __name__ == "__main__":
    Path(sys.argv[2]).write_bytes(apply_bytes(Path(sys.argv[1]).read_bytes()))
    print("ok", sys.argv[2], f"cuevas {CUEVA_A1:#x}/{CUEVA_C2:#x} id {ID_BACKUP:#x}")
