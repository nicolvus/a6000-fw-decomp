#!/usr/bin/env python3
"""E26-R94-EXC-SILENT: qué excluye Silent Shooting en el `ExcMgr` de libObj.so 3.21, por emulación de la evaluadora.

`libObj+0xa783cc` (hasta `0xac62e2`, ≈320 KB) y `libObj+0x9c0d40` (segunda copia, misma regla de Silent en `0x9c17f6`)
son árboles de comparaciones puros: (self r0, src r1, src_val r2, dst r3, dst_val [sp], out [sp+4]) → r0; cuando una regla casa escribe `out[0]=1, out[1]=valor forzado`. Ids = 0x9500 + índice de
la tabla PARAMID (`0xfe4144`); valores = índice de la tabla VALUEID (`0xfe565c`). Se emula con Unicorn (la única llamada,
`0x9de388`, se sustituye por `bx lr`) y se barre en los dos sentidos: Silent como origen y Silent como destino.

Capa de gris (`inhibiciones`): `libObj+0xaf0f24` da el FactorId de un VALUEID (tabla `0xe32c30`, ≤ 0x138a): Silent ON = 0xa83.
`DefInh::sm_refTbl` (libSysDef `0x1bb6c`) es una matriz de bits FeatureId × FactorId: 0x50f filas de 420 B, bit `f` = byte f>>3.

Uso: exc_silent.py [SALIDA.json]
"""
import json
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libObj.so"
EVALUADORAS, STUB = ((0xA783CC, 0xAC62E4), (0x9C0D40, 0x9E0000)), 0x9DE388   # (entrada, fin del rango propio)
PARAM_T, N_PARAM, VALUE_T, N_VALUE = 0xFE4144, 1350, 0xFE565C, 1288
RX_END, RW_DELTA = 0xFCA5A4, 0x8000           # 1.er LOAD: VA = offset; 2.º LOAD: VA = offset + 0x8000
SILENT, OFF, ON = 0x9983, 0x450, 0x451
SYSDEF = LIB.with_name("libSysDef.so")
FACTOR_FN, FACTOR_T, N_FACTOR_T = 0xAF0F24, 0xE32C30, 0x138B           # libObj: VALUEID → FactorId
REF_T, REF_FILA, N_FEAT = 0x1BB6C - 0x8000, 420, 0x50F  # libSysDef: offset de fichero de DefInh::sm_refTbl
RET, STACK, OUT = 0x2000_0000, 0x3000_0000, 0x3001_0000


def tabla(d: bytes, va: int, n: int) -> list[str]:
    def s(w: int) -> str:
        return d[w:d.index(b"\0", w)].decode("latin-1")
    return [s(struct.unpack_from("<I", d, va - RW_DELTA + 4 * i)[0]) for i in range(n)]


class Evaluadora:
    def __init__(self, d: bytes, f0: int, f1: int) -> None:
        self.f0 = f0
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(0, (RX_END + 0xFFF) & ~0xFFF)
        uc.mem_write(0, d[:RX_END])
        uc.mem_write(STUB, b"\x70\x47")                       # bx lr
        for base in (RET, STACK, OUT):
            uc.mem_map(base, 0x10000)
        self.fuera: set[int] = set()
        uc.hook_add(UC_HOOK_CODE, self._fuera, begin=0, end=f0 - 1)
        uc.hook_add(UC_HOOK_CODE, self._fuera, begin=f1, end=RX_END)

    def _fuera(self, uc: Uc, pc: int, size: int, _: object) -> None:
        if pc != STUB:
            self.fuera.add(pc)
            uc.emu_stop()

    def __call__(self, src: int, sval: int, dst: int, dval: int) -> tuple[int, int, int]:
        uc = self.uc
        uc.mem_write(OUT, b"\xff" * 8)
        sp = STACK + 0x8000
        uc.mem_write(sp, struct.pack("<2I", dval & 0xFFFFFFFF, OUT))
        for r, v in ((UC_ARM_REG_R0, 0x1000), (UC_ARM_REG_R1, src), (UC_ARM_REG_R2, sval), (UC_ARM_REG_R3, dst),
                     (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, RET | 1)):
            uc.reg_write(r, v)
        uc.emu_start(self.f0 | 1, RET, count=200000)
        o0, o1 = struct.unpack("<2I", uc.mem_read(OUT, 8))
        return uc.reg_read(UC_ARM_REG_R0), o0, o1


def barrido() -> dict:
    d = LIB.read_bytes()
    P, V = tabla(d, PARAM_T, N_PARAM), tabla(d, VALUE_T, N_VALUE)
    assert P[SILENT - 0x9500] == "PARAMID_SILENT_SHUTTER_MODE" and V[OFF] == "VALUEID_SILENT_SHUTTER_OFF" and V[ON] == "VALUEID_SILENT_SHUTTER_ON"
    pn = lambda i: P[i - 0x9500] if 0 <= i - 0x9500 < N_PARAM else hex(i)
    vn = lambda i: V[i] if 0 <= i < N_VALUE else hex(i)
    out = {}
    for f0, f1 in EVALUADORAS:
        ev = Evaluadora(d, f0, f1)
        origen, destino = [], []
        for sval in (OFF, ON):                                 # Silent fija algo en otro ajuste
            for dst in range(0x9500, 0x9500 + N_PARAM):
                _, o0, o1 = ev(SILENT, sval, dst, -1)
                if o0 != 0xFFFFFFFF:
                    origen.append({"silent": vn(sval), "destino": pn(dst), "forzado": vn(o1)})
        for src in range(0x9500, 0x9500 + N_PARAM):            # otro ajuste fija Silent
            for sval in range(N_VALUE):
                _, o0, o1 = ev(src, sval, SILENT, ON)
                if o0 != 0xFFFFFFFF:
                    destino.append({"origen": pn(src), "valor": vn(sval), "silent_forzado": vn(o1)})
        out[f"libObj+{f0:#x}"] = {"silent_origen": origen, "silent_destino": destino,
                                  "salidas_de_la_funcion": sorted(hex(x) for x in ev.fuera)}
    return out


def inhibiciones() -> dict:
    """FactorId de Silent OFF/ON y FeatureIds que cada uno inhibe en la tabla de serie."""
    d, sd = LIB.read_bytes(), SYSDEF.read_bytes()
    assert len(sd) >= REF_T + N_FEAT * REF_FILA
    fac = lambda v: struct.unpack_from("<I", d, FACTOR_T + 4 * v)[0]
    def feats(f: int) -> list[str]:
        return [hex(ft) for ft in range(N_FEAT) if sd[REF_T + ft * REF_FILA + (f >> 3)] >> (f & 7) & 1]
    return {v: {"factor": hex(fac(n)), "features": feats(fac(n))} for v, n in (("SILENT_OFF", OFF), ("SILENT_ON", ON))}


if __name__ == "__main__":
    r = barrido()
    r["inhibiciones"] = inhibiciones()
    txt = json.dumps(r, indent=1, ensure_ascii=False)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(txt + "\n", encoding="utf-8")
    print("inhibiciones:", r["inhibiciones"])
    for f, x in r.items():
        if f == "inhibiciones":
            continue
        print(f"{f}: Silent origen {len(x['silent_origen'])}, destino {len(x['silent_destino'])}, salidas {x['salidas_de_la_funcion']}")
        for e in x["silent_origen"] + x["silent_destino"][:60]:
            print("  ", e)
