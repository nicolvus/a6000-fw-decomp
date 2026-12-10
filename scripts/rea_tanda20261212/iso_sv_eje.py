#!/usr/bin/env python3
"""El eje ISO de `av-cam`: del **código de índice** al `Sv` que publica la decisión de la AE.

Solo bytes: no pide nada a la cámara. Da, con fichero+offset+bytes, estas cinco piezas y
lo que **no** está en ningún binario:

1. la tabla `0x43BC48E0` (45 `u32`, índice = código ISO, `0x23` = 25 600);
2. quién la **indexa**: el escritor de EXIF `0x437B4048` (`ldr.w r6,[r3,r0,lsl #2]`), con la
   base calculada por el literal `0x437B4124` + `add r3,pc` en `0x437B4046`;
3. el **código ISO vivo**: global de 32 bits en `0x44000418` (arranca en `0x0B` = ISO 100),
   leído por `0x4382FD48`;
4. el **código → Sv** que usa la AE: `0x43B074E4`, `Sv = ((0x3B − código)·256)/3`
   (`rsb.w r0,r0,#0x3b` + `lsls r0,r0,#8` + `bl 0x4355FD68`, que es la división entera por 3);
5. dónde **entra** ese ISO en la decisión `0x437B061C` (`[0x43EA6AD4+0x31]`/`[+0x0C]`, rama
   «ISO fijo») y dónde **sale** el par: `[0x43EA5B4C+0x74]` = Tv, `[+0xEC]` = `0x1000 − Sv`
   (ganancia, 0 = ISO 100) y `[+0xDE]` = `Sv`; `[+0x76]` es una constante 0 del propio
   firmware (no es el `Sv`).

Uso:
    python3 scripts/rea_tanda20261212/iso_sv_eje.py [--json SALIDA]

El JSON que escribe es la evidencia que citan el informe y la matriz.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
BASE = 0x43541000

TABLA_ISO = 0x43BC48E0
EXIF_CMP = 0x437B403E          # movs r1,#0x2c
EXIF_BL = 0x437B4040           # bl 0x43aeb8e4 (recorta el índice a 0x2c)
EXIF_LDR = 0x437B4044          # ldr r3,[pc,#0xdc]  -> literal 0x437B4124
EXIF_ADD = 0x437B4046          # add r3,pc          -> base = pc(0x437B404A) + literal
EXIF_IDX = 0x437B4048          # ldr.w r6,[r3,r0,lsl #2]
LIT_EXIF = 0x437B4124
SV_CODIGO = 0x43B074E4         # código ISO -> Sv
SV_RSB = 0x43B074FC            # rsb.w r0,r0,#0x3b
SV_LSL = 0x43B07502            # lsls r0,r0,#8
SV_DIV = 0x43B07504            # bl 0x4355fd68 (división entera)
DIV3 = 0x4355FD68
GET_CODIGO = 0x4382FD48        # devuelve (u8) el código ISO vivo
GET_LIT = 0x4382FD54
SETTER_SV_X = 0x43B0750C       # (x + 0x1000) - Sv
SETTER_SV_Y = 0x43B07522       # Sv + (x - 0x1000)
DECISION = 0x437B061C          # (modo, presupuesto, arg3, arg4, out, s6, s7) -> out[4]
DEC_ISO_FLAG = 0x437B074A      # ldrb.w r3,[fp,#0x31]
DEC_ISO_SV = 0x437B0750        # ldrh.w r2,[fp,#0x0c]
DEC_SUELO = 0x437B0754         # ldrh.w r3,[sl,#0x38]
DEC_TECHO = 0x437B075E         # ldrh.w r3,[sl,#0x3a]
DEC_MINCAP = 0x437B0786        # ldrh.w r3,[sl,#0x5a]
DEC_CLAMP = 0x437B07C6         # cmp r2,r8 / it lo / movlo r8,r2  (ventana [0x801,0x1800])
DEC_OUT = 0x437B07E2           # strh r7,[r0] ... strh.w r8,[r0,#6]
AE_GETTER_ISO = 0x4383C7A8     # devuelve 0x1800 (techo de ganancia) y lo guarda en [X+0x568]
AE_GETTER_TV = 0x4383C7C4      # devuelve 0x801  (suelo de la ventana) en [X+0x56a]
PUBLICA = 0x4383FF9E           # strh.w r2,[r6,#0x76] (0) ... strh.w r0,[r6,#0xec]
PL_OBJ = 0x43EA5B4C            # objeto del par (getter 0x4383FB6C)
AE_PTR = 0x43EAE26C            # *(0x43EAE26C) = objeto de la AE (sl)
FP_GOT_SLOT = 0x353C           # slot GOT -> 0x43EA6AD4 (fp: banderas Tv/ISO fijo)
GOT = 0x4401EEE4


def _datos() -> bytes:
    return AVCAM.read_bytes()


def _off(va: int) -> int:
    return va - BASE


def u32(d: bytes, va: int) -> int:
    return struct.unpack_from("<I", d, _off(va))[0]


def sv_de_codigo(codigo: int) -> int:
    """`0x43B074E4`: 0xFF = el vivo, 0 = 1, tope 0x2C, y `Sv = ((0x3B − código)·256)/3`."""
    if codigo == 0xFF:
        raise ValueError("0xFF significa «el código vivo»: pásalo ya resuelto")
    codigo = max(1, min(0x2C, codigo))
    return ((0x3B - codigo) << 8) // 3


def iso_de_sv(sv: int) -> float:
    """`0x1000` = ISO 100 y 0x100 = 1 EV; el Sv **baja** al subir el ISO."""
    return 100.0 * 2.0 ** ((0x1000 - sv) / 256.0)


def analiza() -> dict:
    d = _datos()
    tabla = [u32(d, TABLA_ISO + 4 * i) for i in range(45)]
    lit_exif = u32(d, LIT_EXIF)
    base_exif = EXIF_ADD + 4 + lit_exif
    lit_get = u32(d, GET_LIT)
    var_codigo = GET_CODIGO + 6 + lit_get   # `add r0,pc` en 0x4382FD4A, PC = +4
    fp = u32(d, GOT + FP_GOT_SLOT)
    return {
        "binario": str(AVCAM),
        "base": "0x43541000",
        "tabla_iso": {
            "va": hex(TABLA_ISO), "fichero": hex(_off(TABLA_ISO)), "n": len(tabla),
            "valores": tabla,
            "0x0b": tabla[0x0B], "0x23": tabla[0x23],
            "bytes_0x23": d[_off(TABLA_ISO + 4 * 0x23):_off(TABLA_ISO + 4 * 0x23) + 4].hex(" "),
            "bytes_0x24": d[_off(TABLA_ISO + 4 * 0x24):_off(TABLA_ISO + 4 * 0x24) + 4].hex(" "),
        },
        "indexa": {
            "va_ldr": hex(EXIF_LDR), "bytes_ldr": d[_off(EXIF_LDR):_off(EXIF_LDR) + 2].hex(" "),
            "va_add": hex(EXIF_ADD), "bytes_add": d[_off(EXIF_ADD):_off(EXIF_ADD) + 2].hex(" "),
            "literal_va": hex(LIT_EXIF), "literal": hex(lit_exif),
            "literal_bytes": d[_off(LIT_EXIF):_off(LIT_EXIF) + 4].hex(" "),
            "pc_add": hex(EXIF_ADD + 4), "base_calculada": hex(base_exif),
            "va_indexado": hex(EXIF_IDX), "bytes_indexado": d[_off(EXIF_IDX):_off(EXIF_IDX) + 4].hex(" "),
            "tope_indice": {"va": hex(EXIF_CMP), "bytes": d[_off(EXIF_CMP):_off(EXIF_CMP) + 2].hex(" ")},
            "coincide": base_exif == TABLA_ISO,
            "papel": "escritor de EXIF: índice = código ISO recortado a 0x2C; valor = tabla[código]",
        },
        "codigo_a_sv": {
            "va": hex(SV_CODIGO),
            "bytes": d[_off(SV_CODIGO):_off(SV_CODIGO) + 40].hex(" "),
            "rsb": {"va": hex(SV_RSB), "bytes": d[_off(SV_RSB):_off(SV_RSB) + 4].hex(" ")},
            "lsl": {"va": hex(SV_LSL), "bytes": d[_off(SV_LSL):_off(SV_LSL) + 2].hex(" ")},
            "div3": {"va": hex(SV_DIV), "bytes": d[_off(SV_DIV):_off(SV_DIV) + 4].hex(" "),
                     "funcion": hex(DIV3)},
            "formula": "Sv = ((0x3B - codigo) * 256) / 3",
            "sv_0x0b": hex(sv_de_codigo(0x0B)), "sv_0x23": hex(sv_de_codigo(0x23)),
            "iso_de_sv_0x0b": round(iso_de_sv(sv_de_codigo(0x0B)), 1),
            "iso_de_sv_0x23": round(iso_de_sv(sv_de_codigo(0x23)), 1),
        },
        "codigo_vivo": {
            "getter": hex(GET_CODIGO),
            "bytes": d[_off(GET_CODIGO):_off(GET_CODIGO) + 8].hex(" "),
            "literal_va": hex(GET_LIT), "literal": hex(lit_get),
            "literal_bytes": d[_off(GET_LIT):_off(GET_LIT) + 4].hex(" "),
            "pc_add": hex(GET_CODIGO + 6),
            "va": hex(var_codigo),
            "valor_en_la_imagen": hex(u32(d, var_codigo)),
            "valor_en_la_imagen_bytes": d[_off(var_codigo):_off(var_codigo) + 4].hex(" "),
            "sentido": "u8 en el byte bajo; 0x0B = ISO 100",
        },
        "decision": {
            "va": hex(DECISION),
            "iso_fijo_bandera": {"va": hex(DEC_ISO_FLAG),
                                 "bytes": d[_off(DEC_ISO_FLAG):_off(DEC_ISO_FLAG) + 8].hex(" ")},
            "iso_fijo_sv": {"va": hex(DEC_ISO_SV), "bytes": d[_off(DEC_ISO_SV):_off(DEC_ISO_SV) + 2].hex(" ")},
            "objeto_fp": hex(fp),
            "suelo_techo": d[_off(DEC_SUELO):_off(DEC_SUELO) + 0x1C].hex(" "),
            "mincap": {"va": hex(DEC_MINCAP), "bytes": d[_off(DEC_MINCAP):_off(DEC_MINCAP) + 8].hex(" ")},
            "ventana": {"va": hex(DEC_CLAMP), "bytes": d[_off(DEC_CLAMP):_off(DEC_CLAMP) + 6].hex(" "),
                        "limites": [0x801, 0x1800]},
            "salida": {"va": hex(DEC_OUT), "bytes": d[_off(DEC_OUT):_off(DEC_OUT) + 10].hex(" "),
                       "orden": ["out[0]=Tv", "out[1]=0 (constante)", "out[2]=0x1000-Sv",
                                 "out[3]=Sv"]},
            "getter_iso": {"va": hex(AE_GETTER_ISO),
                           "bytes": d[_off(AE_GETTER_ISO):_off(AE_GETTER_ISO) + 18].hex(" "),
                           "devuelve": hex(0x1800)},
            "getter_tv": {"va": hex(AE_GETTER_TV),
                          "bytes": d[_off(AE_GETTER_TV):_off(AE_GETTER_TV) + 18].hex(" "),
                          "devuelve": hex(0x801)},
            "ae_ptr": hex(AE_PTR),
        },
        "publica": {
            "va": hex(PUBLICA),
            "bytes": d[_off(PUBLICA):_off(PUBLICA) + 0x28].hex(" "),
            "destino": hex(PL_OBJ),
            "campos": {"+0x74": "Tv", "+0x76": "0 (constante)", "+0xec": "0x1000 - Sv (ganancia)",
                       "+0xde": "Sv"},
        },
        "sv_por_codigo": {hex(c): {"sv": hex(sv_de_codigo(c)), "iso": round(iso_de_sv(sv_de_codigo(c)), 1)}
                          for c in (0x00, 0x0B, 0x17, 0x1D, 0x23, 0x24, 0x2C)},
        "no_en_bytes": [
            ("que el userland lleve el parámetro 0x951E (código ISO) hasta [0x43EA6AD4+0x31]/[+0x0c]: "
             "en `av-cam` no hay ninguna escritura de esos dos campos (barrido de almacenes)"),
            "el valor del código ISO con el que arranca la cámara de verdad (en la imagen es 0x0B)",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(RAIZ / "build/emu435/aeiso/re/iso_sv_eje.json"))
    a = ap.parse_args()
    r = analiza()
    destino = Path(a.json)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(r, indent=1, ensure_ascii=False))
    t = r["tabla_iso"]
    print(f"tabla {t['va']} (fichero {t['fichero']}): {t['n']} u32; "
          f"0x0B={t['0x0b']} 0x23={t['0x23']} ({t['bytes_0x23']})")
    print(f"indexa: {r['indexa']['va_indexado']} {r['indexa']['bytes_indexado']} con base "
          f"{r['indexa']['base_calculada']} (literal {r['indexa']['literal']}) "
          f"coincide={r['indexa']['coincide']}")
    print(f"código→Sv: {r['codigo_a_sv']['formula']} → 0x0B={r['codigo_a_sv']['sv_0x0b']} "
          f"0x23={r['codigo_a_sv']['sv_0x23']}")
    print(f"código vivo: {r['codigo_vivo']['va']} = {r['codigo_vivo']['valor_en_la_imagen']}")
    print(f"decisión: fp={r['decision']['objeto_fp']} ISO fijo en "
          f"{r['decision']['iso_fijo_bandera']['va']}/{r['decision']['iso_fijo_sv']['va']}; "
          f"salida {r['decision']['salida']['va']} → {r['decision']['salida']['orden']}")
    print(f"publica en {r['publica']['destino']}: {r['publica']['campos']}")
    print(f"JSON: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
