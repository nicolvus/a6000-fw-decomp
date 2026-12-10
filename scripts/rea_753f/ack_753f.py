#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""La cadena del ack del `(0x3100, 0x753f)` desde sus bytes: volcado de estado → despachador → emisor.

Responde con bytes la pregunta que quedó abierta el 12-12-2026 («¿quién dispara el bloque `0x6922A8`?»)
en `libObj` y comprueba cada paso, sin desensamblador externo salvo Capstone:

1. `0x69A204` recorre los ids `0x1200F001..0x1200F03E` de la `ParamList` (`ldr r5,[pc]` en `0x69A22E`
   → `0x1200F001`; tope `0x1200F03F` en `0x69A448`) buscando el **primero que no está**
   (`bl 0x42abdc`), lo loguea (`0x69A24C` → `0x67a24e`) y al final del volcado lo despacha:
   `0x69A3A4 mov r0,r5` + `0x69A3A6 ldr r1,[r7,#0x14]` + `0x69A3A8 bl 0x691a10`.
2. `0x691A10` calcula el índice del caso con `ldr r3,[pc]` (=`0xEDFF0FFF`, es decir **−0x1200F001**),
   `adds r3,r0,r3`, `cmp r3,#0x3d` y salta por `tbh` (`0x691A26`, tabla de 62 entradas en `0x691A2A`).
3. La entrada 22 de esa tabla lleva a `0x6922A8`, que es el `movw r0,#0x753f` + `ldr r1,[pc]`
   (`0x3100753F`) + `b 0x691acc`; `0x691ACC` es `mov r2,r4` + `bl 0x6908cc` y `0x6908CC` construye
   `ObjMsg(0x3100,0x753F)` + `Param<int,7>(0xf000)` + `AddParam(0x9502)` y envía por `0x690868`.

Consecuencia que se puede afirmar sin ejecutar nada: **el ack del `0x753f` no lo pide un mensaje
entrante; lo emite el volcado de estado cuando el primer id ausente es exactamente `0x1200F017`**.
Quién llama al volcado también está en los bytes: `0x69C3B0`@`0x69C4A6` en el caso `r0 == 0xC` de su
`switch` (y el thunk virtual `0x69C81A` `b.w 0x69a204`, hermano del `0x69C86A` que llama al filtro
`0x69A7F0`).

Uso:
    python3 scripts/rea_753f/ack_753f.py [--libobj RUTA] [--json SALIDA]
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

RAIZ = Path(__file__).resolve().parents[2]
LIBOBJ = RAIZ / "build/cfw435/stage/files/lib/libObj.so"

#: Los sitios de la cadena, con lo que tiene que haber en cada uno.
ESTADO = 0x69A204
BUCLE_ID = 0x69A22E          # `ldr r5,[pc,#0x214]` → 0x1200F001
LLAMADA = 0x69A3A8           # `bl 0x691a10`
DESPACHO = 0x691A10
TABLA = 0x691A2A
CASO_753F = 0x6922A8
COLA = 0x691ACC
CTOR = 0x6908CC
ENVIA = 0x690868
HANDLER = 0x69C3B0           # el `switch` que llama al volcado (caso `r0 == 0xC` en 0x69C4A6)
THUNK = 0x69C81A             # `b.w 0x69a204`: la otra entrada, virtual
ID_MIN, ID_MAX = 0x1200F001, 0x1200F03E


def _u32(b: bytes, a: int) -> int:
    return struct.unpack_from("<I", b, a)[0]


def _u16(b: bytes, a: int) -> int:
    return struct.unpack_from("<H", b, a)[0]


def _lit(b: bytes, ins_addr: int, imm: int) -> int:
    """Valor del `ldr rX,[pc,#imm]` que está en `ins_addr` (PC = instrucción + 4, alineado a 4)."""
    return _u32(b, ((ins_addr + 4) & ~3) + imm)


def cadena(libobj: Path = LIBOBJ) -> dict:
    b = Path(libobj).read_bytes()
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    fuera: dict = {"libobj": str(libobj), "bytes": len(b)}

    # 1) el recorrido de la ParamList dentro del volcado de estado
    id_min = _lit(b, BUCLE_ID, 0x214)
    fuera["id_min"] = hex(id_min)
    fuera["id_tope_mas_uno"] = hex(_lit(b, 0x69A252, 0x1F4))
    fuera["valor_id_min"] = b[0x69A444:0x69A448].hex()
    fuera["llamada"] = b[LLAMADA:LLAMADA + 4].hex()

    # 2) el despachador: el índice es (id − 0x1200F001)
    k = _lit(b, DESPACHO, 0x2B8)
    fuera["resta"] = hex(k)
    fuera["indice_de_id_min"] = (id_min + k) & 0xFFFFFFFF
    tabla = [_u16(b, TABLA + 2 * i) for i in range(62)]
    fuera["tabla"] = tabla
    destinos = {}
    for i, v in enumerate(tabla):
        destinos[hex(ID_MIN + i)] = hex(TABLA + 2 * v) if ID_MIN + i <= ID_MAX else None
    fuera["destino_por_id"] = destinos
    indice = tabla.index((CASO_753F - TABLA) // 2)
    fuera["indice_caso_753f"] = indice
    fuera["id_del_caso_753f"] = hex(ID_MIN + indice)

    # 3) el emisor: movw r0,#0x753f + pool 0x3100753F + b 0x691acc
    fuera["caso"] = b[CASO_753F:CASO_753F + 8].hex()
    fuera["pool_753f"] = hex(_lit(b, CASO_753F + 4, 0x348))     # `ldr r1,[pc,#0x348]` en 0x6922AC
    fuera["cola"] = b[COLA:COLA + 6].hex()
    fuera["ctor"] = b[CTOR:CTOR + 4].hex()
    fuera["envia"] = b[ENVIA:ENVIA + 4].hex()

    # 4) quién llama al volcado
    fuera["handler_caso_c"] = b[0x69C4A4:0x69C4AA].hex()
    fuera["thunk"] = b[THUNK:THUNK + 4].hex()

    # 5) los ids con emisor propio en el despachador: `movw r0,#0x75xx` en el destino de cada caso
    emisores = {}
    for i, v in enumerate(tabla):
        t = TABLA + 2 * v
        trozo = b[t:t + 8]
        for ins in md.disasm(trozo, t):
            if ins.mnemonic == "movw" and ins.op_str.replace(" ", "").startswith("r0,#0x75"):
                emisores[hex(ID_MIN + i)] = hex(int(ins.op_str.split("#")[1], 16))
                break
    fuera["emisor_por_id"] = emisores
    fuera["ok"] = (fuera["id_min"] == hex(ID_MIN) and fuera["id_tope_mas_uno"] == hex(ID_MAX + 1)
                   and fuera["indice_de_id_min"] == 0 and fuera["id_del_caso_753f"] == "0x1200f017"
                   and fuera["pool_753f"] == "0x3100753f"
                   and fuera["caso"] == "47f23f50d2490de4"          # movw r0,#0x753f; ldr r1,[pc]; b
                   and fuera["cola"] == "2246fef7fdfe"              # mov r2,r4; bl 0x6908cc
                   and fuera["handler_caso_c"] == "2046fdf7adfe")   # mov r0,r4; bl 0x69a204
    return fuera


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--libobj", type=Path, default=LIBOBJ)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    r = cadena(a.libobj)
    texto = json.dumps(r, indent=1, ensure_ascii=False)
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(texto)
    print(texto)
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
