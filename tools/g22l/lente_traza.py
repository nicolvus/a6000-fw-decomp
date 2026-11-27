#!/usr/bin/env python3
"""G22-LENTE: traza de la PRIMERA entrada en la espera de CAM_INFO2 (0x436e2cf8) en la LIRO VM:
instrucciones ejecutadas, saltos a la tabla de trampas (indice de API) y registros.
uso: <venv>/bin/python tools/g22l/lente_traza.py"""
from __future__ import annotations
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/gui/avcam"))
import liro_vm as L, puente as P          # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE   # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)  # noqa: E402

ESPERA, FIN = 0x436E2CF8, 0x436E2DFC
FLAG_TO = 0x43F61870

vm, t0 = P.arranca()
vm.limite = t0
traza: list[str] = []
estado = {"activo": False, "hecho": False}
traps: list = []


def h(_uc, addr, _sz, _u):
    if estado["hecho"]:
        return
    if addr == ESPERA:
        estado["activo"] = True
    if not estado["activo"]:
        return
    if addr < ESPERA or (FIN < addr < 0xFFF00000):
        return
    r = [vm.uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
    if addr >= 0xFFF00000:      # trampa de la API de liro.ko
        i = (addr - 0xFFF00000) // 4
        nom = L.api_names()[i] if i < 209 else "?"
        traps.append((f"t={vm.t:.1f}", i, nom, [hex(x) for x in r]))
        traza.append(f"TRAP #{i:<3d} {nom:<22s} r0={r[0]:#x} r1={r[1]:#x} r2={r[2]:#x} r3={r[3]:#x}")
    else:
        traza.append(f"pc={addr:#010x} r0={r[0]:#x} r1={r[1]:#x} r2={r[2]:#x} r3={r[3]:#x}")
    if addr == FIN or len(traza) > 400:
        estado["hecho"] = True


vm.uc.hook_add(UC_HOOK_CODE, h, None, ESPERA, FIN)
vm.uc.hook_add(UC_HOOK_CODE, h, None, 0xFFF00000, 0xFFF00000 + 4 * 210)
vm.limite = t0 + 20000
for _ in range(200):
    L.planifica(vm, 20_000_000)
    if estado["hecho"] or vm.t >= vm.limite - 1:
        break
print(json.dumps({"t": round(vm.t, 1), "montura": hex(vm.rd(0x43fea32c)), "powmode": vm.rd(0x44020048, 4), "traza": traza[:260], "traps": traps[:40]}, indent=1, ensure_ascii=False))
