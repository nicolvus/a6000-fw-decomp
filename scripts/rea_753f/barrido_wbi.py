#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Barrido de `nflasha5` (WBI1 = instantánea de RAM de la cámara) y de sus 1164 secciones.

Motivo: `nflasha5` (42 293 120 B) es el único miembro del paquete que **no** barrió
`barrido.py`, y no es basura: es la instantánea de RAM que Loader3 reanuda, 1164 secciones
descomprimidas = 172 998 656 B de memoria de la cámara con sus direcciones físicas en el
nombre (`firmware/extracted/wbi321/0xADDR.dat`). Ahí puede vivir código que **no esté en
ninguna partición** (p. ej. el que contesta `(0x3100, 0x753F)`).

Diferencias con `barrido.py` (a propósito, para que sea verificación independiente):
  * no usa Capstone para *encontrar*: decodifica los campos de bits del ARM ARM a mano
    (MOVW T3, MOVT T3, y toda la clase «data processing (modified immediate)»), así que
    ninguna forma depende de que un patrón de bytes esté bien escrito;
  * recorre las **dos** alineaciones posibles de una instrucción de 32 bits (paso de
    media palabra), no sólo los offsets múltiplos de 4;
  * Capstone se usa sólo para *confirmar* el puñado de aciertos y sacar el contexto.

Uso:
    barrido_wbi.py                      # informe por stdout + JSON
    barrido_wbi.py --json salida.json
    barrido_wbi.py --autotest           # comprueba la decodificación contra Capstone
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

ROOT = Path(__file__).resolve().parents[2]
NFLASHA5 = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5"
WBI = ROOT / "firmware/extracted/wbi321"
MD = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
MD.detail = False

OBJETIVOS = {0x753F: "id_753f", 0x3100: "cat_3100", 0x9502: "res_9502", 0xF000: "ok_f000"}


# ---------------------------------------------------------------- ARM ARM, a mano
def thumb_expand_imm(imm12: int) -> int:
    """ThumbExpandImm() del ARM ARM. Devuelve el valor de 32 bits."""
    if (imm12 >> 10) == 0:
        imm8 = imm12 & 0xFF
        sel = (imm12 >> 8) & 0x3
        if sel == 0:
            return imm8
        if sel == 1:
            return (imm8 << 16) | imm8
        if sel == 2:
            return (imm8 << 24) | (imm8 << 8)
        return (imm8 << 24) | (imm8 << 16) | (imm8 << 8) | imm8
    unrot = 0x80 | (imm12 & 0x7F)
    rot = (imm12 >> 7) & 0x1F
    return ((unrot >> rot) | (unrot << (32 - rot))) & 0xFFFFFFFF if rot else unrot


def decodifica32(hw1: int, hw2: int):
    """Si (hw1,hw2) es una instrucción que materializa una constante, devuelve (clase, imm).

    Cubre: MOVW T3, MOVT T3 y la clase completa «data processing (modified immediate)»
    (MOV.W/MOVS/ADD.W/CMP.W/AND.W/…) cuyo imm12 se expande con ThumbExpandImm.
    """
    if (hw1 >> 11) != 0x1E:  # los de 32 bits empiezan por 11110
        return None
    # MOVW T3: hw1 = 11110 i 10 0100 imm4 | hw2 = 0 imm3 Rd imm8   ; imm16 = imm4:i:imm3:imm8
    if (hw1 & 0xFBF0) == 0xF240:
        imm16 = ((hw1 & 0xF) << 12) | (((hw1 >> 10) & 1) << 11) | (((hw2 >> 12) & 0x7) << 8) | (hw2 & 0xFF)
        return ("movw", imm16)
    # MOVT T3: hw1 = 11110 i 10 1100 imm4 | hw2 = 0 imm3 Rd imm8
    if (hw1 & 0xFBF0) == 0xF2C0:
        imm16 = ((hw1 & 0xF) << 12) | (((hw1 >> 10) & 1) << 11) | (((hw2 >> 12) & 0x7) << 8) | (hw2 & 0xFF)
        return ("movt", imm16)
    # data processing (modified immediate): hw1 = 11110 i 0 op4 S Rn | hw2 = 0 imm3 Rd imm8
    #   (bit9 = 0; Rn = 1111 da el alias MOV.W, Rd = 1111 da el CMP.W de sólo banderas)
    if (hw1 & 0xFA00) == 0xF000:
        imm12 = (((hw1 >> 10) & 1) << 11) | (((hw2 >> 12) & 0x7) << 8) | (hw2 & 0xFF)
        return ("inm12", thumb_expand_imm(imm12))
    return None


def clase_inm12(hw1: int, hw2: int) -> str:
    """Nombre corto de la operación de la clase DP-imm (para el informe)."""
    op = (hw1 >> 5) & 0xF
    nombres = {0: "and", 1: "bic", 2: "orr", 3: "orn", 4: "eor", 8: "add", 10: "adc",
               11: "sbc", 13: "sub", 14: "rsb"}
    if op in nombres:
        return nombres[op] + ".w"
    if op == 13:
        return "sub.w"
    if op in (8,) and ((hw2 >> 8) & 0xF) == 0xF:
        return "cmp.w"
    return f"dp-imm(0b{op:04b})"


# ---------------------------------------------------------------- barrido de un blob
def barrido_blob(datos: bytes, base: int | None, etiqueta: str, max_detalle: int = 400):
    """Recorre el blob a paso de media palabra y devuelve los aciertos de cada constante."""
    b = np.frombuffer(datos, dtype=np.uint8)
    n = len(b) - 3
    if n <= 0:
        return []
    # mitad 1 en todas las posiciones pares
    hw = b[:-1].astype(np.uint16) | (b[1:].astype(np.uint16) << 8)
    idx = np.arange(0, n, 2)
    hits = []
    h1 = hw[idx]
    # candidatos: sólo los que empiezan por 11110 (32 bits)
    cand = idx[(h1 >> 11) == 0x1E]
    for off in cand.tolist():
        hw1 = int(hw[off])
        hw2 = int(hw[off + 2])
        d = decodifica32(hw1, hw2)
        if d is None:
            continue
        clase, imm = d
        if imm in OBJETIVOS:
            hits.append({
                "etiqueta": etiqueta,
                "off": off,
                "va": (base + off) if base is not None else None,
                "clase": clase,
                "inm": hex(imm),
                "constante": OBJETIVOS[imm],
                "bytes": datos[off:off + 4].hex(" "),
                "op": clase_inm12(hw1, hw2) if clase == "inm12" else clase,
                "rd": (hw2 & 0xF) if clase != "inm12" else ((hw2 >> 8) & 0xF),
            })
    return hits


def contexto(datos: bytes, off: int, base: int | None, n=6):
    """Desensambla n instrucciones antes y después de off (sólo para citar en el informe)."""
    ini = max(0, off - 4 * n)
    va = (base + ini) if base is not None else ini
    salida = []
    for i in MD.disasm(datos[ini:off + 4 * n + 8], va):
        marca = ">>" if (i.address - (base if base is not None else 0)) == off else "  "
        salida.append(f"{marca} {i.address:08x}  {i.bytes.hex():12s} {i.mnemonic} {i.op_str}")
    return salida


def literales(datos: bytes, patron: bytes):
    return [m.start() for m in re.finditer(re.escape(patron), datos)]


# ---------------------------------------------------------------- autotest
def autotest() -> int:
    fallos = 0
    # 1) ninguna imm12 produce 0x753F (la afirmación del informe)
    vistos = {thumb_expand_imm(i) for i in range(0x1000)}
    if 0x753F in vistos:
        print("FALLO: 0x753F sí es inmediata modificable")
        fallos += 1
    else:
        print(f"ok: de las 4096 imm12 ninguna expande a 0x753F (valores distintos: {len(vistos)})")
    if 0x3100 not in vistos:
        print("FALLO: 0x3100 debería ser inmediata modificable")
        fallos += 1
    else:
        print("ok: 0x3100 sí es inmediata modificable")

    # 2) la decodificación a mano coincide con Capstone: misma clase y mismo valor inmediato
    casos = [
        bytes.fromhex("47f23f53"),  # movw r3,#0x753f
        bytes.fromhex("47f23f50"),  # movw r0,#0x753f
        bytes.fromhex("c7f23f53"),  # movt r3,#0x753f
        bytes.fromhex("49f20251"),  # movw r1,#0x9502
        bytes.fromhex("4ff47041"),  # mov.w r1,#0xf000
        bytes.fromhex("4ff44451"),  # mov.w r1,#0x3100
        bytes.fromhex("b2f5704f"),  # cmp.w r0,#0xf000
    ]
    for crudo in casos:
        hw1 = int.from_bytes(crudo[0:2], "little")
        hw2 = int.from_bytes(crudo[2:4], "little")
        d = decodifica32(hw1, hw2)
        ins = next(MD.disasm(crudo, 0x1000), None)
        txt = f"{ins.mnemonic} {ins.op_str}" if ins else "(no desensambla)"
        if "#" not in txt:
            print(f"FALLO {crudo.hex(' ')}: capstone no da inmediata ({txt})")
            fallos += 1
            continue
        val = int(txt.split("#")[-1], 0)
        ok = d is not None and d[1] == val
        print(f"{'ok  ' if ok else 'FALLO'} {crudo.hex(' ')} -> {d} capstone={txt}")
        if not ok:
            fallos += 1
    return fallos


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--autotest", action="store_true")
    ap.add_argument("--max-detalle", type=int, default=400)
    args = ap.parse_args()

    if args.autotest:
        return 1 if autotest() else 0

    res = {"nflasha5": {}, "secciones": {}, "hits": [], "literales": {}, "contextos": []}

    # ---- 1) nflasha5 en crudo (contenedor WBI1 + lo que quede comprimido)
    raw = NFLASHA5.read_bytes()
    res["nflasha5"] = {"ruta": str(NFLASHA5.relative_to(ROOT)), "bytes": len(raw),
                       "magia": raw[:4].decode("latin-1")}
    h = barrido_blob(raw, None, "nflasha5", args.max_detalle)
    res["hits"].extend(h)
    res["nflasha5"]["hits"] = len(h)
    lit = literales(raw, b"\x3f\x75")
    res["literales"]["nflasha5"] = {"3f75": len(lit), "offs": lit[:40]}

    # ---- 2) las 1164 secciones descomprimidas, cada una en su dirección
    ficheros = sorted(WBI.iterdir(), key=lambda p: int(p.stem, 16))
    total = 0
    por_seccion = {}
    for p in ficheros:
        dir_va = int(p.stem, 16)
        d = p.read_bytes()
        total += len(d)
        hs = barrido_blob(d, dir_va, p.name)
        if hs:
            por_seccion[p.name] = {"va": hex(dir_va), "bytes": len(d), "hits": len(hs)}
            res["hits"].extend(hs)
        l = literales(d, b"\x3f\x75")
        if l:
            res["literales"].setdefault(p.name, {})
            res["literales"][p.name] = {"va": hex(dir_va), "3f75": len(l),
                                        "offs": [hex(dir_va + x) for x in l[:20]]}
    res["secciones"] = {"n": len(ficheros), "bytes": total, "con_hits": por_seccion}

    # ---- 3) contexto de los aciertos de 0x753F (lo que de verdad importa)
    for hit in res["hits"]:
        if hit["inm"] != hex(0x753F):
            continue
        if hit["etiqueta"] == "nflasha5":
            ctx = contexto(raw, hit["off"], None, 8)
        else:
            d = (WBI / hit["etiqueta"]).read_bytes()
            ctx = contexto(d, hit["off"], int(hit["etiqueta"].split(".")[0], 16), 8)
        res["contextos"].append({"etiqueta": hit["etiqueta"], "va": hit["va"], "ctx": ctx})

    # ---- 4) ventanas 0x9502 + 0xf000 (el ack) sobre las secciones
    pares = []
    for hit in res["hits"]:
        if hit["inm"] in (hex(0x9502), hex(0xF000)):
            pares.append({"etiqueta": hit["etiqueta"], "va": hit["va"], "inm": hit["inm"]})
    res["ventanas_9502"] = pares[:args.max_detalle]

    print(f"nflasha5: {len(raw):,} B, magia={res['nflasha5']['magia']}")
    print(f"secciones: {res['secciones']['n']}, {res['secciones']['bytes']:,} B")
    print(f"aciertos totales 4 constantes: {len(res['hits'])}")
    for c, nombre in OBJETIVOS.items():
        k = sum(1 for h in res["hits"] if h["inm"] == hex(c))
        print(f"  0x{c:04x} ({nombre}): {k}")
    print("secciones con aciertos:", json.dumps(res["secciones"]["con_hits"], indent=1)[:2000])
    for ctx in res["contextos"][:10]:
        print(f"\n--- {ctx['etiqueta']} VA={ctx['va']}")
        print("\n".join(ctx["ctx"]))

    if args.json:
        args.json.write_text(json.dumps(res, indent=1))
        print(f"\nescrito {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())


# ---------------------------------------------------------------- versión vectorizada
def busca_constante(datos: bytes, objetivo: int, trozo: int = 1 << 25) -> list[int]:
    """Offsets (pares) donde una instrucción de 32 bits materializa `objetivo`.

    Vectorizado con numpy y por trozos de 32 MiB (sin `np.arange`, que en un fichero de 266 MB
    pedía 1 GB sólo para los índices): mismas fórmulas de bits que `decodifica32`.
    """
    total = len(datos)
    if total < 8:
        return []
    fuera: list[int] = []
    ini = 0
    while ini < total - 4:
        # se solapan 4 B para no perder la instrucción que cruza el corte
        fin = min(ini + trozo, total)
        b = np.frombuffer(datos, dtype=np.uint8, count=fin - ini, offset=ini)
        lo, hi = b[0::2], b[1::2]
        n = min(len(lo), len(hi))          # trozo impar: recortar a la par
        lo, hi = lo[:n], hi[:n]
        if n < 2:
            break
        hw = lo.astype(np.uint16)
        hw |= hi.astype(np.uint16) << 8
        hw1, hw2 = hw[:-1].astype(np.uint32), hw[1:].astype(np.uint32)
        mascara = np.zeros(len(hw1), dtype=bool)
        for patron in (0xF240, 0xF2C0):            # MOVW / MOVT
            m = (hw1 & 0xFBF0) == patron
            if m.any():
                i1, i2 = hw1[m], hw2[m]
                imm = (((i1 & 0xF) << 12) | (((i1 >> 10) & 1) << 11)
                       | (((i2 >> 12) & 0x7) << 8) | (i2 & 0xFF))
                idx = np.flatnonzero(m)[imm == objetivo]
                if len(idx):
                    mascara[idx] = True
        m = (hw1 & 0xFA00) == 0xF000                # data processing (modified immediate)
        if m.any():
            i1, i2 = hw1[m], hw2[m]
            imm12 = (((i1 >> 10) & 1) << 11) | (((i2 >> 12) & 0x7) << 8) | (i2 & 0xFF)
            unicos, inv = np.unique(imm12, return_inverse=True)
            tabla = np.array([thumb_expand_imm(int(x)) for x in unicos], dtype=np.uint32)
            idx = np.flatnonzero(m)[tabla[inv] == objetivo]
            if len(idx):
                mascara[idx] = True
        if mascara.any():
            fuera.extend((ini + 2 * np.flatnonzero(mascara)).tolist())
        ini = fin - 4 if fin < total else total
    return sorted(set(fuera))          # el solape de 4 B puede repetir un acierto
