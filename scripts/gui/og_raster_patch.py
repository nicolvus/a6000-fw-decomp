#!/usr/bin/env python3
"""G127 — de-squeeze por **raster 3:2 nativo (1440×960)**: los bytes del codificador, condicionados al ajuste OpenGate.

Qué resuelve: con la vía C2 + A1 (`og_avcam_patch`) el sensor lee **1727×800** (3:2 anamórfico) y el codificador lo
estira a 1920×1080: el clip sale **comprimido en horizontal ~18,5 %**. La única salida limpia que queda es pedir el
raster **1440×960** (3:2 de verdad, píxel cuadrado: 1727/800 → 1440/960 es 0,833 en horizontal y 1,2 en vertical, la
misma relación 1,44 del anamórfico). Este módulo pone los bytes que hacen que la cadena *pida* ese raster.

Los tres sitios (todos con `bl` a cueva; el resto del binario queda intacto):

| # | Sitio | De fábrica | Con el parche |
|---|---|---|---|
| R1 | `0x43612364` (`bl 0x43a7c8fa`, el «pedido» de formato) | pasa el bloque `obj+0x404` tal cual | si el bloque pide 1920×1080 **y** el ajuste está en On, lo reescribe a 1440×960 antes de llamar |
| R2 | `0x4361255c` (`cmp.w r3,#0x438` del selector `FUN_436124b8`) | alto ≠ 1080 ⇒ error (perfil 0) | deja pasar también 960 y devuelve el perfil **1** (la rama «no full HD» del validador) |
| R3 | `0x43a7bfba` (`mov.w r3,#0x438`, ctor del perfil 1) | descriptor de 1440×**1080** | 1440×**960** cuando la petición es de 960 (AVCHD 1440×1080 sigue igual) |

**Por qué estos tres y no más (medido en `tests/test_opengate_raster.py`):**

- el validador `FUN_4391c540` ya acepta 1440×960→1440×960: la rama «no 1920» exige salida == entrada y aquí ambas son
  1440×960; no hay que tocarlo;
- la config del codificador `0x4391cf80` acepta 1440 de lienzo porque 1440 es múltiplo de **16** y el flag `[+0x84]`
  vale 0 en el camino del perfil 1 (el mismo que usa AVCHD 1440×1080, que de fábrica ya graba con alineación de 16);
  no hay que forzar nada;
- lo que queda por comprobar es el **muxer/MP4 y el encoder en marcha**, y eso no se puede medir sin cámara: por eso
  este módulo **no lo construye ninguna build** (`build_cfw_film.py` no lo llama) y el informe
  `reports/opengate-raster-3-2-20261205.md` cierra la vía con la evidencia.

Cuevas en `ZONA_G18` (`0x43FB7E80–0x43FB8EE0`), en el tramo `0x43FB8480–0x43FB8580`: está a cero en el binario de
fábrica y no tiene referencias (`avcam_dinamico.ZONA_G18`). Es el mismo tramo que usaba `og_avcam_patch.apply_fijo`
(la vía «B» de G113, que **no se construye**); `comprueba_sin_solape_con_g113()` falla si alguien intentara aplicar
los dos a la vez.

Uso: `og_raster_patch.py ENTRADA SALIDA` (escribe el `av-cam` con los tres ganchos y las tres cuevas).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui")]

import avcam_dinamico as D
import cfw_ajustes as cfw
import og_avcam_patch as OG

BASE = D.BASE

# --- R1: el «pedido» de formato (1920×1080 → 1440×960) ---------------------------------------------------------
HOOK_PEDIDO = 0x43612364                 # `bl 0x43a7c8fa`, con el bloque de formato en r4+0x404 (ancho/alto en +0x45a/+0x45c)
PEDIDO_ORIG = bytes.fromhex("6af0c9f2")
PEDIDO_LLAMADA = 0x43A7C8FA              # a donde iba el `bl` original
PEDIDO_VUELTA = 0x43612368               # instrucción siguiente al gancho
ANCHO_PEDIDO, ALTO_PEDIDO = 0x45A, 0x45C  # desplazamientos del bloque de formato (ancho, alto)
ANCHO_VIDEO, ALTO_VIDEO = 0x780, 0x438    # lo que pide el camino de vídeo de fábrica (1920×1080)
ANCHO_OG, ALTO_OG = 0x5A0, 0x3C0          # el raster 3:2 (1440×960)

# --- R2: el selector de perfil `FUN_436124b8` (deja pasar el alto 960 y devuelve el perfil 1) --------------------
HOOK_PERFIL = 0x4361255C                 # `cmp.w r3,#0x438` del caso «ancho 1440»; detrás va el `bne` al error
PERFIL_ORIG = bytes.fromhex("b3f5876f")
ALTO_PERFIL = 0x438                      # 1080, el de AVCHD 1440×1080

# --- R3: el ctor del perfil 1 (alto del descriptor 1080 → 960 si la petición es de 960) --------------------------
HOOK_CTOR = 0x43A7BFBA                   # `mov.w r3,#0x438` en el ctor 0x43a7bf56 (r5 = petición; alto en +0x58)
CTOR_ORIG = bytes.fromhex("4ff48763")
CTOR_ALTO_PETICION = 0x58

# --- cuevas (tramo libre de ZONA_G18; sin solape con Film/NR/OG A1/C2/minss/LUT) --------------------------------
# Huecos medidos a cero en el `av-cam` de fábrica y fuera de lo que reclaman Film (…0x43fb8150), Focus Bracket
# (0x43fb8160…0x43fb8240), ISO (0x43fb8280, sin construir), NR (0x43fb8380…0x43fb8480), OpenGate (0x43fb8580 y
# 0x43fb8640), Min.SS (0x43fb86c0…0x43fb8780) y la LUT (0x43fb8800…0x43fb8ee0).
CUEVA_PEDIDO = 0x43FB8780                # 0x80 B (justo hasta 0x43fb8800, donde empieza la LUT)
CUEVA_PERFIL = 0x43FB8240                # 0x20 B
CUEVA_CTOR = 0x43FB8260                  # 0x20 B
HUECOS = ((CUEVA_PEDIDO, 0x80), (CUEVA_PERFIL, 0x20), (CUEVA_CTOR, 0x20))

AJUSTE = OG.AJUSTE                       # el byte de Backup de la fila «OpenGate» (0x107021B): Off/On


def _asm(src: str, va: int) -> bytes:
    from keystone import KS_ARCH_ARM, KS_MODE_THUMB, Ks
    codigo, _ = Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, va)
    return bytes(codigo)


def _pedido_asm() -> str:
    """R1: si el bloque de formato pide 1920×1080 y el ajuste está en On, lo deja en 1440×960 y hace la llamada de
    fábrica. Guarda r0–r4 y lr alrededor de todo: la lectura del Backup destruye r0–r3 y lr, y el `bl` de fábrica
    necesita r0–r3 como los dejó el llamante (que además pasa un argumento en `[sp]`, así que la pila se devuelve a su
    sitio antes de saltar)."""
    return f"""
        push {{r0, r1, r2, r3, r4, lr}}
        ldrh.w r0, [r4, #{ANCHO_PEDIDO:#x}]
        movw r1, #{ANCHO_VIDEO:#x}
        cmp r0, r1
        bne fin
        ldrh.w r0, [r4, #{ALTO_PEDIDO:#x}]
        movw r1, #{ALTO_VIDEO:#x}
        cmp r0, r1
        bne fin
        {cfw.leer_asm(AJUSTE, "ras")}
        cmp r0, #0
        beq fin
        movw r0, #{ANCHO_OG:#x}
        strh.w r0, [r4, #{ANCHO_PEDIDO:#x}]
        movw r0, #{ALTO_OG:#x}
        strh.w r0, [r4, #{ALTO_PEDIDO:#x}]
    fin:
        pop {{r0, r1, r2, r3, r4, lr}}
        bl {PEDIDO_LLAMADA:#x}
        b.w {PEDIDO_VUELTA:#x}"""


def _perfil_asm() -> str:
    """R2: devuelve las banderas que espera el `bne` de fábrica: Z=1 para 1080 (AVCHD) y para 960, Z=0 para el resto.
    No lee el ajuste: con Off el pedido nunca vale 1440×960 (lo garantiza R1), así que la rama 960 no se alcanza y el
    comportamiento es el de fábrica."""
    return f"""
        movw r2, #{ALTO_PERFIL:#x}
        cmp r3, r2
        beq ok
        movw r2, #{ALTO_OG:#x}
        cmp r3, r2
        bne no
    ok:
        cmp r2, r2
        bx lr
    no:
        movs r2, #1
        cmp r2, #0
        bx lr"""


def _ctor_asm() -> str:
    """R3: alto del descriptor del perfil 1. 1080 de fábrica; 960 sólo si la petición (r5) es de 960, que es lo que
    deja R1 cuando el ajuste está en On."""
    return f"""
        movw r3, #{ALTO_PERFIL:#x}
        ldrh.w r2, [r5, #{CTOR_ALTO_PETICION:#x}]
        movw r1, #{ALTO_OG:#x}
        cmp r2, r1
        bne fin
        movw r3, #{ALTO_OG:#x}
    fin:
        bx lr"""


def sitios() -> list[tuple[int, bytes, bytes]]:
    """[(dirección, bytes de fábrica, bytes ya parcheados)] de los tres ganchos."""
    return [(HOOK_PEDIDO, PEDIDO_ORIG, _asm(f"bl {CUEVA_PEDIDO:#x}", HOOK_PEDIDO)),
            (HOOK_PERFIL, PERFIL_ORIG, _asm(f"bl {CUEVA_PERFIL:#x}", HOOK_PERFIL)),
            (HOOK_CTOR, CTOR_ORIG, _asm(f"bl {CUEVA_CTOR:#x}", HOOK_CTOR))]


def cuevas() -> list[tuple[int, bytes]]:
    return [(CUEVA_PEDIDO, _asm(_pedido_asm(), CUEVA_PEDIDO)),
            (CUEVA_PERFIL, _asm(_perfil_asm(), CUEVA_PERFIL)),
            (CUEVA_CTOR, _asm(_ctor_asm(), CUEVA_CTOR))]


def tamano_cuevas() -> dict[str, dict]:
    """Tamaño ensamblado de cada cueva y su hueco: si alguna no cabe, el módulo no se puede usar."""
    nombres = ("pedido", "perfil", "ctor")
    return {n: {"va": f"{va:#x}", "bytes": len(datos), "hueco": hueco, "cabe": len(datos) <= hueco}
            for (va, hueco), (_, datos), n in zip(HUECOS, cuevas(), nombres)}


def solapes_con_g113() -> list[str]:
    """Tramos de cueva que comparten dirección con las de `og_avcam_patch.apply_fijo` (vía «B» de G113, no construida)."""
    otros = [(OG.CUEVA, 0x30), (OG.CUEVA_PEDIDO, 0x40)]
    malos = []
    for va, datos in cuevas():
        for otro, largo in otros:
            if va < otro + largo and otro < va + len(datos):
                malos.append(f"{va:#x} choca con {otro:#x}+{largo:#x}")
    return malos


def comprueba_sin_solape_con_g113() -> None:
    malos = solapes_con_g113()
    assert not malos, f"cuevas en el tramo de G113: {malos}"


def _pone(out: bytearray, va: int, nuevo: bytes, orig: bytes) -> None:
    """Escribe `nuevo` en `va` si allí está `orig` o ya lo escrito (idempotente); si no, falla con la dirección."""
    cur = bytes(out[va - BASE:va - BASE + len(nuevo)])
    assert cur in (orig, nuevo), f"{va:#x}: {cur.hex()} no es el original ({orig.hex()})"
    out[va - BASE:va - BASE + len(nuevo)] = nuevo


def apply_bytes(data: bytes) -> bytes:
    """Escribe las tres cuevas y los tres ganchos. Idempotente y valida los bytes de fábrica. **No lo llama ninguna
    build**: el raster nuevo no se puede probar sin cámara (informe §5)."""
    out = bytearray(data)
    for (va, hueco), (va2, datos) in zip(HUECOS, cuevas()):
        assert va == va2 and len(datos) <= hueco, f"cueva {va:#x}: {len(datos)} B no caben en {hueco:#x}"
        D.comprobar_zonas([(va, va + len(datos))], (D.ZONA_G18,))
        _pone(out, va, datos, b"\0" * len(datos))
    for va, orig, nuevo in sitios():
        _pone(out, va, nuevo, orig)
    comprueba_sin_solape_con_g113()
    return bytes(out)


def aplicado(data: bytes) -> bool:
    """¿Lleva ya los tres ganchos y las tres cuevas? (verificación por bytes)"""
    return (all(bytes(data[va - BASE:va - BASE + len(n)]) == n for va, _o, n in sitios())
            and all(bytes(data[va - BASE:va - BASE + len(c)]) == c for va, c in cuevas()))


def fabrica(data: bytes) -> bool:
    """¿Está de fábrica en los tres sitios y las cuevas a cero?"""
    return (all(bytes(data[va - BASE:va - BASE + len(o)]) == o for va, o, _n in sitios())
            and all(not any(data[va - BASE:va - BASE + len(c)]) for va, c in cuevas()))


if __name__ == "__main__":
    print(tamano_cuevas())
    Path(sys.argv[2]).write_bytes(apply_bytes(Path(sys.argv[1]).read_bytes()))
    print("ok", sys.argv[2], " | ".join(f"{va:#x}" for va, _o, _n in sitios()))
