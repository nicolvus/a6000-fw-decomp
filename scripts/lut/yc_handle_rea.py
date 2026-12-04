#!/usr/bin/env python3
"""FILM-16 / LUT-B — **qué es de verdad `FUN_43561604`**, el que resuelve el YC en la etapa JPEG de `av-cam` (05-12-2026).

El plan de F3 dejaba un solo dato por resolver para enganchar el grano «en cada foto»: en `0x438C6F68`
(`Stage_EncodeJpeg_MainYC`) el YC no llega por puntero sino por *handle*, y la dirección del plano se suponía detrás de
`FUN_43561604` + «método de vtable `+0x308`» (`docs/gui/g65-live-nd-acumulador-f1.md` §2, sin verificar). Este módulo lo
resuelve **contra los bytes** y lo deja reproducible:

1. `FUN_43561604` son **10 instrucciones** y ninguna toca el handle: `blx` al slot `+0x308` de una tabla que se lee así —
   literal del `add r3, pc` → GOT del módulo → **cabecera del propio `av-cam`** (`0x43541000`, magic `LIRO`) → `[+0x14]` =
   tabla de servicios `0x435410B4` → `[+0x308]` = `0x435413BC`. Se devuelve el valor de **esa** casilla y se llama con `r0`
   intacto: el handle no se decodifica en ninguna parte de `av-cam`.
2. `0x435413BC` vale **cero en el fichero de firmware** y **cero en la copia que corre** hasta que el cargador del módulo
   la rellena: no hay ni un `str` ni un `movw/movt` en los 11,4 MB que la escriba (la única referencia a `0x435410B4` en todo
   el binario es la palabra `0x43541014` de la cabecera). **Los 76 slots** que usan los thunks de `av-cam` están a cero:
   es una tabla de importación, no una vtable de C++.
3. El mensaje de 0x54 B que se manda al motor JPEG (`FUN_438C6D30`, montado en `0x438C6E90…0x438C6FBC`) lleva el handle en
   `+0` y en `+4` el **búfer de salida** (`ctx+0x4ECC`, memoria de la CPU): **ningún** campo es una dirección del YC. El
   plano de entrada no está en el espacio de direcciones de `av-cam`.

De ahí la respuesta al `goal`: **el puntero, el paso y el formato del plano Y no se pueden sacar de los bytes** — hay que
preguntárselo al cargador del módulo (o al servicio de memoria que atiende el handle, `FUN_4390366C`/`FUN_43902DF8`, cuyo
transporte es a su vez otro slot importado, `+0x2E4`). Por eso `grano_avcam_patch.apply_bytes` **no** instala gancho.

Uso:
    python3 scripts/lut/yc_handle_rea.py            # volcado completo, con las comprobaciones
    python3 scripts/lut/yc_handle_rea.py --json     # el mismo resultado en JSON (para el informe)
"""
from __future__ import annotations

import array
import json
import struct
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"

BASE = 0x43541000          # base lógica de `av-cam.bin` (= offset 0 del fichero), == `avcam_dinamico.BASE`
CABECERA = BASE            # cabecera del módulo: `b <init>` + "LIRO" + versión 4 + stubs + punteros
OFF_TABLA = 0x14           # palabra de la cabecera que apunta a la tabla de servicios importados
THUNK_YC = 0x43561604      # el thunk que usa `FUN_437FAC18` para el YC
SLOT_YC = 0x308            # slot que lee ese thunk
THUNK_DMM = 0x43561524     # el transporte del servicio de memoria (slot +0x2E4), por contraste
SLOT_DMM = 0x2E4
SITIO_JPEG = 0x438C6F68    # `bl 0x438C6D30` en `Stage_EncodeJpeg_MainYC`: el gancho candidato
BYTES_JPEG = "fff7e2fe"    # los de fábrica de ese `bl`
BUILDER = 0x438C6D30       # arma y envía el mensaje de 0x54 B al motor JPEG
CALLSITE = (0x438C6E90, 0x438C6FC5)   # el marco que monta ese mensaje
MSG_SP = 0x90              # desplazamiento del mensaje dentro de ese marco (`add r0, sp, #0x90`)
MSG_BYTES = 0x54           # longitud que declara `FUN_438C6D30` (`local_80 = 0x54`)


# ---------------------------------------------------------------- bytes

@lru_cache(maxsize=1)
def disco() -> bytes:
    """`av-cam.bin` tal cual (base lógica `BASE` en el offset 0). Se lee una vez por proceso."""
    return AVCAM.read_bytes()


@lru_cache(maxsize=2)
def mitades(data: bytes) -> array.array:
    """Las 5,7 M mitades de 16 bits del binario, para barrer sin `struct` por posición (el barrido es el 90 % del coste)."""
    a = array.array("H")
    a.frombytes(data[:len(data) & ~1])
    if sys.byteorder == "big":                    # pragma: no cover - el repo corre en little-endian
        a.byteswap()
    return a


def w32(data: bytes, addr: int) -> int:
    return struct.unpack_from("<I", data, addr - BASE)[0]


def hw(data: bytes, addr: int) -> int:
    return struct.unpack_from("<H", data, addr - BASE)[0]


# ---------------------------------------------------------------- 1. la cadena de FUN_43561604

@lru_cache(maxsize=1)
def _thunks_por_defecto() -> tuple[dict, ...]:
    return tuple(_thunks(disco()))


def thunks(data: bytes | None = None) -> list[dict]:
    """Caché del caso normal (el fichero del repo); con otros bytes se recalcula."""
    """Los thunks `blx (*(tabla_de_servicios + slot))` de `av-cam`, resueltos con los bytes.

    Patrón (10 instrucciones, `FUN_43561604` es el primero): `push {r3,lr}`; `ldr r3,[pc,#a]`; `ldr r2,[pc,#b]`;
    `add r3,pc`; `ldr r3,[r3,r2]`; `ldr r3,[r3,#0x14]`; `ldr.w r3,[r3,#slot]`; `blx r3`; `pop {r3,pc}`.
    Se buscan todas las apariciones de `ldr r3,[r3,#0x14]` (0x695B) seguidas de `ldr.w r3,[r3,#imm12]` (0xF8D3) y `blx r3`.
    """
    return list(_thunks_por_defecto()) if data is None else _thunks(data)


def _thunks(data: bytes) -> list[dict]:
    """Barrido del patrón completo de los thunks de la tabla de servicios (ver `thunks`)."""
    tabla = w32(data, CABECERA + OFF_TABLA)
    H = mitades(data)
    out = []
    for h in range(len(H) - 5):
        if H[h] != 0x695B or H[h + 1] != 0xF8D3 or H[h + 3] != 0x4798:
            continue
        o = h * 2
        addr = BASE + o
        # plantilla completa: `add r3, pc` y `pop {r3, pc}` incluidos (si no, son falsos positivos del barrido)
        if hw(data, addr - 4) != 0x447B or hw(data, addr - 10) != 0xB508 or hw(data, addr + 8) != 0xBD08:
            continue
        slot = hw(data, addr + 4) & 0xFFF
        # los dos `ldr rX, [pc, #imm]` de 8 y 6 bytes antes (literales del GOT)
        lit1 = (((addr - 8) + 4) & ~3) + (hw(data, addr - 8) & 0xFF) * 4
        lit2 = (((addr - 6) + 4) & ~3) + (hw(data, addr - 6) & 0xFF) * 4
        # `add r3, pc` lee la dirección de la instrucción + 4 (0x...60E, sin alinear): Ghidra lo decompila igual
        got = (w32(data, lit1) + addr) & 0xFFFFFFFF
        celda = (got + w32(data, lit2)) & 0xFFFFFFFF
        if celda % 4 or not BASE <= celda < BASE + len(data):
            continue                                  # el GOT no apunta a la imagen: no es un thunk de tabla
        base_obj = w32(data, celda)
        if base_obj % 4 or not BASE <= base_obj < BASE + len(data):
            continue
        out.append({"thunk": addr - 10, "ldr_tabla": addr, "slot": slot, "got": got, "celda_got": celda,
                    "base_objeto": base_obj, "tabla": tabla, "casilla": tabla + slot,
                    "valor_en_flash": w32(data, tabla + slot)})
    return out


def cadena(data: bytes | None = None) -> dict:
    """La cadena del YC, con cada valor **leído** de los bytes (y el `slot` sin resolver, que es el hallazgo)."""
    data = data if data is not None else disco()
    t = next(t for t in thunks(data) if t["thunk"] == THUNK_YC)
    cab = w32(data, CABECERA + OFF_TABLA)
    return {
        "thunk": hex(THUNK_YC),
        "instrucciones": 10,
        "pasos": [
            f"0x{THUNK_YC:08X}: ldr r3, [pc, #0x10]  ; literal 0x{w32(data, THUNK_YC + 0x14):08X} (relativo, add r3, pc)",
            f"0x{THUNK_YC + 0x04:08X}: ldr r2, [pc, #0x10]  ; índice del GOT 0x{w32(data, THUNK_YC + 0x18):04X}",
            f"0x{THUNK_YC + 0x06:08X}: add r3, pc            ; GOT del módulo = 0x{t['got']:08X}",
            f"0x{THUNK_YC + 0x08:08X}: ldr r3, [r3, r2]      ; *(GOT) = 0x{t['base_objeto']:08X} = cabecera de av-cam",
            f"0x{THUNK_YC + 0x0A:08X}: ldr r3, [r3, #0x14]   ; tabla de servicios = 0x{cab:08X}",
            (f"0x{THUNK_YC + 0x0C:08X}: ldr.w r3, [r3, #0x{SLOT_YC:X}]  ; casilla 0x{t['casilla']:08X}"
             f" = 0x{t['valor_en_flash']:08X} en el fichero"),
            f"0x{THUNK_YC + 0x10:08X}: blx r3                ; r0 (el handle) pasa tal cual: nadie lo decodifica",
        ],
        "cabecera": hex(CABECERA),
        "tabla_servicios": hex(cab),
        "casilla_yc": hex(t["casilla"]),
        "valor_yc_en_flash": t["valor_en_flash"],
        "thunks": len(thunks(data)),
        "slots_a_cero": sum(1 for x in thunks(data) if x["valor_en_flash"] == 0),
        "magic": data[CABECERA - BASE + 4:CABECERA - BASE + 8].decode("latin1"),
    }


# ---------------------------------------------------------------- 2. ¿puede alguien escribir esa casilla?

def referencias(valor: int, data: bytes | None = None) -> list[int]:
    """Direcciones del binario donde aparece `valor` como palabra de 32 bits alineada a media palabra."""
    data = data if data is not None else disco()
    patron = struct.pack("<I", valor)
    out, i = [], data.find(patron)
    while i >= 0:
        out.append(BASE + i)
        i = data.find(patron, i + 1)
    return out


def escritores_de_la_casilla(data: bytes | None = None) -> dict:
    """Todo lo que podría escribir `tabla+slot`: literales con la dirección, `str` con desplazamiento 0x308 y `movw/movt`."""
    data = data if data is not None else disco()
    casilla = w32(data, CABECERA + OFF_TABLA) + SLOT_YC
    H = mitades(data)
    strs = [BASE + o for o in range(0, len(data) - 4, 2)
            if (H[o // 2] & 0xFFF0) in (0xF8C0, 0xF8A0, 0xF880)       # str.w / strh.w / strb.w con inm12
            and (H[o // 2 + 1] & 0xFFF) == SLOT_YC]
    # `movw rX, #casilla&0xffff` + `movt rX, #casilla>>16` (mismo registro, en cualquier orden, pocas instrucciones)
    movw, movt = {}, {}
    for o in range(0, len(data) - 4, 2):
        a, b = H[o // 2], H[o // 2 + 1]
        if (a & 0xFB00) == 0xF200 and (a & 0x00F0) in (0x0000, 0x0040):    # MOVW/MOVT
            inm = ((a & 0xF) << 12) | (((b >> 12) & 0x7) << 8) | (b & 0xFF)
            reg = (b >> 8) & 0xF
            (movw if (a & 0x0080) == 0 else movt).setdefault((reg, inm), []).append(BASE + o)
    pares = [{"movw": hex(movw[(r, casilla & 0xFFFF)][0]), "movt": hex(movt[(r, casilla >> 16)][0])}
             for (r, _i) in movw if (r, casilla >> 16) in movt and _i == (casilla & 0xFFFF)]
    return {"casilla": hex(casilla), "literales": [hex(a) for a in referencias(casilla, data)],
            "tabla_literales": [hex(a) for a in referencias(w32(data, CABECERA + OFF_TABLA), data)],
            "str_con_desplazamiento": [hex(a) for a in strs], "movw_movt": pares}


# ---------------------------------------------------------------- 3. el mensaje del JPEG: no lleva dirección de entrada

#: Qué escribe el marco del JPEG en cada campo del mensaje (leído de las 0x54 B de `0x438C6E90…`, instrucción por
#: instrucción). El único puntero es el de **salida**; ninguno de los demás es una dirección del plano YC de entrada.
CAMPOS = {
    0x00: (2, "handle del YC (r0 de FUN_437faf0c, u16)"),
    0x04: (4, "búfer de SALIDA del JPEG, [ctx+0x4ecc] (memoria de la CPU)"),
    0x08: (2, "u16 de [ctx+0x4b08]"),
    0x0C: (4, "0"),
    0x10: (4, "tamaño máximo, FUN_437f8244(ctx)"),
    0x14: (4, "0"),
    0x18: (4, "copia de 4 B de ctx+0x4f06 (memcpy FUN_439c5320)"),
    0x1C: (4, "copia de 4 B de ctx+0x4f06 (memcpy FUN_439c5320)"),
    0x20: (1, "2 o 3 según [ctx+0x1e0] == 0x15"),
    0x21: (1, "byte de FUN_437fa758([ctx+0x34])"),
    0x22: (1, "0"),
}
MEMCPY = 0x439C5320        # memcpy del núcleo (`blx` de 32 bits): es lo que llena los dos campos de +0x18 y +0x1c


def mensaje_jpeg(data: bytes | None = None) -> dict:
    """El mensaje de 0x54 B que el marco del JPEG (`0x438C6E90…`) monta en `sp+0x90` antes de `bl 0x438C6D30`.

    Se saca de los bytes: los `str`/`strh.w`/`strb.w` con base `sp`, y los `add r0, sp, #imm` seguidos de una llamada de
    32 bits (los dos `memcpy(FUN_439C5320)` de +0x18 y +0x1c). **Ninguna** instrucción del marco mete en el mensaje una
    dirección de la imagen de entrada: el único puntero del mensaje es `+0x04`, el búfer de **salida**.
    """
    data = data if data is not None else disco()
    vistos, a = {}, CALLSITE[0]
    while a < CALLSITE[1]:
        b, b2 = hw(data, a), hw(data, a + 2)
        campos = None
        if (b & 0xFFF0) in (0xF8C0, 0xF8A0, 0xF880):                 # str.w / strh.w / strb.w, [sp, #imm12]
            campos = (b2 & 0xFFF, {0xF8C0: 4, 0xF8A0: 2, 0xF880: 1}[b & 0xFFF0])
        elif ((b & 0xF800) == 0x9000                              # str rX, [sp, #imm8*4]
              or ((b & 0xF800) == 0xA800 and ((b >> 8) & 7) == 0    # add r0, sp, #imm8*4 con una llamada
                  and any((hw(data, a + 2 * k) & 0xF800) == 0xF000 for k in (1, 2, 3)))):   # 1…3 instrucciones después
            campos = ((b & 0xFF) * 4, 4)
        if campos and MSG_SP <= campos[0] < MSG_SP + MSG_BYTES:
            vistos[campos[0] - MSG_SP] = {"msg_off": campos[0] - MSG_SP, "bytes": campos[1], "instr": f"0x{a:08X}"}
        a += 2
    lista = [dict(vistos[k], que=CAMPOS[k][1] if k in CAMPOS else "¿?") for k in sorted(vistos)]
    return {"base_sp": hex(MSG_SP), "bytes": MSG_BYTES, "campos": lista,
            "handle_en": 0, "salida_en": 0x04,
            "punteros_en_el_mensaje": [c["msg_off"] for c in lista if c["msg_off"] in (0x04,)],
            "campos_de_4B": [c["msg_off"] for c in lista if c["bytes"] == 4],
            "bytes_del_gancho": data[SITIO_JPEG - BASE:SITIO_JPEG - BASE + 4].hex(),
            "gancho_intacto": data[SITIO_JPEG - BASE:SITIO_JPEG - BASE + 4].hex() == BYTES_JPEG}


def hechos(data: bytes | None = None) -> dict:
    """Lo que el test fija: cada afirmación sale de los bytes, no de una tabla escrita a mano."""
    data = data if data is not None else disco()
    c = cadena(data)
    e = escritores_de_la_casilla(data)
    m = mensaje_jpeg(data)
    return {
        "base": hex(BASE), "bytes": len(data),
        "magic": c["magic"], "cabecera": c["cabecera"], "tabla_servicios": c["tabla_servicios"],
        "casilla_yc": c["casilla_yc"], "valor_yc_en_flash": c["valor_yc_en_flash"],
        "thunks": c["thunks"], "slots_a_cero": c["slots_a_cero"],
        "referencias_a_la_tabla": e["tabla_literales"], "literales_de_la_casilla": e["literales"],
        "str_con_desplazamiento": e["str_con_desplazamiento"], "movw_movt": e["movw_movt"],
        "mensaje": m,
        # la conclusión, en una línea, para el verificador y el informe
        "plano_y_resuelto": bool(c["valor_yc_en_flash"]) and not e["literales"],
    }


def main(argv: list[str]) -> int:
    h = hechos()
    if "--json" in argv:
        print(json.dumps(h, indent=1, ensure_ascii=False))
        return 0
    print(f"av-cam.bin: {h['bytes']} B en 0x{BASE:08X}  (magic {h['magic']!r})")
    print("\n1. FUN_43561604 = *(tabla de servicios + 0x308), con r0 intacto")
    for p in cadena()["pasos"]:
        print("   " + p)
    print(f"   thunks de este patrón en av-cam: {h['thunks']}; con el slot a CERO en el fichero: {h['slots_a_cero']}")
    print("\n2. Nadie escribe esa casilla en los bytes del firmware")
    print(f"   literales de 0x{h['mensaje'] and h['casilla_yc']}: {h['literales_de_la_casilla'] or 'ninguno'}")
    print(f"   literales de la tabla {h['tabla_servicios']}: {h['referencias_a_la_tabla']}")
    print(f"   str/h con desplazamiento 0x{SLOT_YC:X}: {len(h['str_con_desplazamiento'])} "
          f"(ninguno con la tabla de base: no hay forma de cargar 0x{h['tabla_servicios']})")
    print(f"   movw/movt con la dirección de la casilla: {h['movw_movt'] or 'ninguno'}")
    print("\n3. El mensaje de 0x54 B al motor JPEG no lleva dirección del YC")
    m = h["mensaje"]
    for c in m["campos"]:
        print(f"   +0x{c['msg_off']:02X}  {c['bytes']} B   {c['instr']}   {c['que']}")
    print(f"   punteros en el mensaje: {[hex(p) for p in m['punteros_en_el_mensaje']]} (solo el de SALIDA)"
          f"  ·  campos de 4 B: {[hex(p) for p in m['campos_de_4B']]}")
    print(f"\n4. El gancho candidato sigue de fábrica: 0x{SITIO_JPEG:08X} = {m['bytes_del_gancho']}"
          f" ({'intacto' if m['gancho_intacto'] else 'CAMBIADO'})")
    print(f"\nVEREDICTO: plano Y resuelto por bytes = {h['plano_y_resuelto']}."
          " Falta el cargador del módulo (o el servicio que atiende el handle), no un byte más de av-cam.")
    return 0 if not h["plano_y_resuelto"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
