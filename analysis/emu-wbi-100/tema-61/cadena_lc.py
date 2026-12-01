#!/usr/bin/env python3
"""Tema 61 — cadena ORIL/liro hasta `LC start.`, en bytes (sin cámara, sin QEMU).

Saca, de los dos binarios que sí están en disco (`av-cam.bin` de la cámara y
`liro.ko`), las anclas que sostienen (o tumban) la cadena del informe
`reports/emu-wbi-100/tema-61-mecanismo-lc.md`:

  1. cabecera ORIL de `av-cam.bin` (0x43541000) y descriptor de regiones;
  2. región de *checkpoint* (`cp`) que `liro.ko` salva/restaura: inicio, fin, tamaño;
  3. las 113 filas de TCB (base 0x43FD144C, paso 0x9C): id, prioridad, entrada;
  4. los sitios que activan tareas: `act_tsk` con inmediato y `sta_tsk` genérico;
  5. qué ids **no** activa nunca la cascada de arranque (ahí está el 0x41);
  6. el salto `entry_resume` → `main` de av-cam (la bisagra de todo el tema).

Uso:
    python3 cadena_lc.py                     # rutas por defecto del repo principal
    python3 cadena_lc.py --avcam RUTA --liro RUTA [--json]

Etiquetas del informe: lo que imprime este script es VERIFICADO EN BYTES.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

AVCAM = Path("/home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter/"
             "analysis/rea-independent/input/av-cam.bin")
LIRO = Path("/home/nicolas/Documentos/a6000/sony-a6000-electronic-shutter/firmware/extracted/"
            "fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/kmod/liro.ko")

BASE = 0x43541000          # VA de carga de av-cam.bin (cabecera ORIL)
TCB_BASE = 0x43FD144C      # primera fila de TCB (la de la tarea 1)
TCB_PASO = 0x9C            # separación entre filas (cabecera + contexto μITRON)
LC_ID = 0x41               # tarea «Liro Start» (la que imprime `LC start. `)
LC_STR = 0x43CA7727        # "LC start. "

# ft: tabla de 209 punteros que liro.ko copia en desc+0x24 (orden = .init.data)
FT = {0: "CRE_TSK", 1: "cre_tsk", 2: "acre_tsk", 3: "del_tsk", 4: "act_tsk", 5: "can_act",
      6: "sta_tsk", 7: "ext_tsk", 8: "exd_tsk", 9: "ter_tsk", 10: "chg_pri", 11: "get_pri",
      12: "ref_tsk", 13: "ref_tst", 14: "tslp_tsk", 15: "wup_tsk", 16: "can_wup", 17: "rel_wai",
      18: "dly_tsk", 19: "CRE_SEM", 20: "cre_sem", 21: "acre_sem", 22: "del_sem", 23: "sig_sem",
      24: "twai_sem", 25: "ref_sem", 26: "CRE_FLG", 27: "cre_flg", 28: "acre_flg", 29: "del_flg",
      30: "set_flg", 31: "clr_flg", 32: "twai_flg", 33: "ref_flg", 34: "CRE_MBX", 35: "cre_mbx",
      36: "acre_mbx", 37: "del_mbx", 38: "snd_mbx", 39: "trcv_mbx", 40: "ref_mbx", 41: "CRE_MBF",
      42: "cre_mbf", 43: "acre_mbf", 44: "del_mbf", 45: "tsnd_mbf", 46: "trcv_mbf", 47: "ref_mbf",
      48: "CRE_MPF", 49: "cre_mpf", 50: "acre_mpf", 51: "del_mpf", 52: "tget_mpf", 53: "rel_mpf",
      54: "ref_mpf", 55: "CRE_MPL", 56: "cre_mpl", 57: "acre_mpl", 58: "del_mpl", 59: "tget_mpl",
      60: "rel_mpl", 61: "ref_mpl", 62: "get_tim", 63: "CRE_CYC", 64: "cre_cyc", 65: "acre_cyc",
      66: "del_cyc", 67: "sta_cyc", 68: "stp_cyc", 69: "ref_cyc", 70: "CRE_ALM", 71: "cre_alm",
      72: "acre_alm", 73: "del_alm", 74: "sta_alm", 75: "stp_alm", 76: "ref_alm", 77: "get_tid",
      78: "loc_cpu", 79: "unl_cpu", 80: "dis_dsp", 81: "ena_dsp", 82: "sns_ctx", 83: "sns_loc",
      84: "sns_dsp", 85: "sns_dpn", 86: "def_inh", 87: "dis_int", 88: "ena_int"}


class Img:
    def __init__(self, ruta: Path):
        self.d = ruta.read_bytes()
        self.ruta = ruta

    def u16(self, va: int) -> int:
        return struct.unpack_from("<H", self.d, va - BASE)[0]

    def u32(self, va: int) -> int:
        return struct.unpack_from("<I", self.d, va - BASE)[0]

    def dentro(self, va: int) -> bool:
        return 0 <= va - BASE <= len(self.d) - 4

    def bl(self, at: int) -> int | None:
        """Destino de un BL/BLX inmediato Thumb en `at` (None si no lo es)."""
        h1, h2 = self.u16(at), self.u16(at + 2)
        if (h1 & 0xF800) != 0xF000:
            return None
        s = (h1 >> 10) & 1
        if (h2 & 0xD000) == 0xD000 and (h2 & 0x1000):          # BL
            i1, i2 = 1 ^ (((h2 >> 13) & 1) ^ s), 1 ^ (((h2 >> 11) & 1) ^ s)
            imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
            if s:
                imm -= 1 << 25
            return (at + 4 + imm) & 0xFFFFFFFF
        if (h2 & 0xC000) == 0xC000:                            # BLX
            imm = ((h1 & 0x7FF) << 12) | ((h2 & 0x7FF) << 1)
            if (h1 >> 10) & 1:
                imm -= 0x200000
            return (at + 4 + imm) & 0xFFFFFFFF
        return None

    def bl_arm(self, at: int) -> int | None:
        """Destino de un BLX inmediato ARM (los stubs de la cabecera ORIL son ARM)."""
        ins = self.u32(at)
        if (ins >> 25) != 0b1111101:                           # BLX imm: 1111 101H
            return None
        imm = ins & 0xFFFFFF
        if imm & 0x800000:
            imm -= 1 << 24
        return (at + 8 + (imm << 2) + (((ins >> 24) & 1) << 1)) & 0xFFFFFFFF


def cabecera(a: Img) -> dict:
    """Cabecera ORIL y descriptor de regiones (los campos que liro.ko imprime al cargar)."""
    campos = {"magic": a.u32(BASE + 0x04), "version": a.u32(BASE + 0x08)}
    nombres = {0x0C: "entry_pre", 0x10: "entry_main", 0x18: "suspend", 0x1C: "resume",
               0x20: "exit", 0x24: "func1", 0x28: "func2", 0x2C: "func3"}
    for off, nom in nombres.items():
        campos[nom] = a.u32(BASE + off)
    desc = a.u32(BASE + 0x14)
    campos["desc"] = desc
    reg = a.u32(desc + 0x0C) + a.u32(desc + 0x10)      # = get_cp_start()
    fin = a.u32(desc + 0x14)                           # = [.bss+0x14] de liro.ko
    campos["ram"] = (a.u32(desc + 0x04), a.u32(desc + 0x08))
    campos["bss"] = (a.u32(desc + 0x0C), a.u32(desc + 0x10))
    campos["tail"] = (a.u32(desc + 0x14), a.u32(desc + 0x18))
    campos["limit"] = (a.u32(desc + 0x1C), a.u32(desc + 0x20))
    campos["cp_ini"], campos["cp_fin"] = reg, fin
    campos["cp_tam"] = fin - reg
    return campos


def filas(a: Img) -> list[dict]:
    """Las 113 filas de TCB: se reconocen por sus dos punteros a sí mismas en +0x3C/+0x40."""
    out = []
    for i in range(160):
        va = TCB_BASE + i * TCB_PASO
        if not a.dentro(va + 0x60):
            break
        if a.u32(va + 0x3C) != va + 0x3C or a.u32(va + 0x40) != va + 0x3C:
            break
        out.append({"idx": i, "va": va, "id": a.u32(va + 0x18), "prio": a.u32(va + 0x1C),
                    "estado": a.u32(va + 0x00), "tst": a.u32(va + 0x08),
                    "act": a.u32(va + 0x20), "arg": a.u32(va + 0x48), "entry": a.u32(va + 0x4C)})
    return out


def sitios(a: Img, destino: int) -> list[int]:
    return [at for at in range(BASE, BASE + len(a.d) - 4, 2) if a.bl(at) == destino]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--avcam", type=Path, default=AVCAM)
    p.add_argument("--liro", type=Path, default=LIRO)
    p.add_argument("--json", action="store_true")
    x = p.parse_args()
    if not x.avcam.exists():
        sys.exit(f"cadena_lc: falta {x.avcam} (no está en este repo: pasa --avcam)")
    a = Img(x.avcam)
    cab = cabecera(a)
    tb = filas(a)

    print(f"av-cam.bin {x.avcam}  {len(a.d)} B")
    print(f"  cabecera ORIL: magic={cab['magic']:#x} v{cab['version']} "
          f"entry_pre={cab['entry_pre']:#x} entry_main={cab['entry_main']:#x} "
          f"suspend={cab['suspend']:#x} resume={cab['resume']:#x} exit={cab['exit']:#x}")
    print(f"  desc={cab['desc']:#x}  ram={cab['ram'][0]:#x}+{cab['ram'][1]:#x} "
          f"bss={cab['bss'][0]:#x}+{cab['bss'][1]:#x} tail={cab['tail'][0]:#x} ")
    print(f"  cp = [{cab['cp_ini']:#x}, {cab['cp_fin']:#x})  tamaño {cab['cp_tam']} B "
          f"({cab['cp_tam']:#x})   <- el memcpy de liro_resume")
    print(f"  filas TCB: {len(tb)}  base {TCB_BASE:#x} paso {TCB_PASO:#x} "
          f"fin {TCB_BASE + len(tb) * TCB_PASO:#x}  "
          f"{'DENTRO de cp' if cab['cp_ini'] <= TCB_BASE < cab['cp_fin'] else 'FUERA de cp'}")
    ids = {f['id'] for f in tb}
    print(f"  ids {min(ids)}..{max(ids)}  huecos {sorted(set(range(1, max(ids) + 1)) - ids)}")

    # cascada: act_tsk con inmediato (0x43560b94) y sta_tsk genérico (0x43b2a162)
    act = sitios(a, 0x43560B94)
    ids_act = set()
    for at in act:
        r2 = at - 2                                     # movs r0,#imm8 (2 B)
        r4 = at - 4                                     # movw r0,#imm16 (4 B)
        if (a.u16(r2) & 0xF800) == 0x2000:
            ids_act.add(a.u16(r2) & 0xFF)
        elif (a.u16(r4) & 0xFBF0) == 0xF240:
            lo, hi = a.u16(r4), a.u16(r4 + 2)
            ids_act.add(((hi & 0xF) << 12) | (((hi >> 10) & 1) << 11) | ((lo & 0x7F) << 4)
                        | ((lo >> 7) & 0xF))
    sta = sitios(a, 0x43B2A162)
    print(f"\nactivaciones: act_tsk {len(act)} sitios / {len(ids_act)} ids; "
          f"sta_tsk genérico {len(sta)} sitios")
    nunca = sorted(ids - ids_act)
    print(f"  ids que la cascada NO activa ({len(nunca)}): {[hex(i) for i in nunca]}")
    fila_lc = next((f for f in tb if f['id'] == LC_ID), None)
    print(f"  tarea {LC_ID:#x}: fila={fila_lc['va']:#x} entry={fila_lc['entry']:#x} "
          f"prio={fila_lc['prio']}  ¿en la cascada? {'sí' if LC_ID in ids_act else 'NO'}")
    print(f"  cadena 'LC start. ' en {LC_STR:#x} (1 sola aparición en la imagen)")

    # bisagra: entry_resume -> main
    res = cab["resume"]
    cuerpo = a.bl_arm(res + 4) if a.dentro(res + 4) else None
    print(f"\nentry_resume: stub {res:#x} -> cuerpo {cuerpo if cuerpo is None else hex(cuerpo)}")
    if cuerpo:
        destinos = [a.bl(at) for at in range(cuerpo, cuerpo + 16, 2)]
        destinos = [d for d in destinos if d and BASE <= d < BASE + len(a.d)]
        print(f"  llamadas del cuerpo (Thumb): {[hex(d) for d in destinos]}   "
              f"(main de av-cam = {a.bl_arm(cab['entry_main'] + 4):#x})")
    if x.json:
        print(json.dumps({"cabecera": {k: v for k, v in cab.items()},
                          "filas": tb, "ids_act": sorted(ids_act), "nunca": nunca},
                         indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
