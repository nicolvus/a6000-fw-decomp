#!/usr/bin/env python3
"""G22-LENTE (diagnóstico, sin QEMU): mide la espera de CAM_INFO2 y las respuestas de av-cam
en la LIRO VM (Unicorn) al camino del arnés EE_START + S1 + S2.

uso: <venv>/bin/python tools/g22l/lente_diag.py [--salida informe.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/gui/avcam"))

import liro_vm as L          # noqa: E402
import mensajes as M        # noqa: E402
import puente as P          # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE   # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0          # noqa: E402

ESPERA = 0x436E2CF8      # espera de CAM_INFO2 (evento 0x17, bit 0x1000)
SET_FLG = 0x436E2C3C     # set_flg(0x17, 0x1000) de av-cam
TRAS_ESPERA = 0x436E2D94  # justo tras la llamada de espera: r0 = 0 (E_OK) o -50 (E_TMOUT)
LENTE = False            # --lente: inyectar la recepción (como AVCAM_LENTE=1 del puente)
FLAG_TO, ERRL = 0x43F61870, 0x43F61872   # bandera de timeout / contador ErrCnt
CNT = 0x43F92847         # contador de espera (getter 0x436e2cec)


def secuencia(nombre: str) -> list[tuple[int, bytes, bytes]]:
    return [(int(m["q"], 16), bytes.fromhex(m["cab"]), bytes.fromhex(m["datos"]))
            for m in json.loads((ROOT / nombre).read_text())["mensajes"]]


def planifica(hasta: float, cupo: int = 20_000_000, vueltas: int = 60) -> None:
    for _ in range(vueltas):
        if LENTE:
            L.senal_flg(VM, 0x17, 0x1000)
        L.planifica(VM, cupo)
        if VM.t >= hasta - 1:
            break


VM = None


def entrega(q: int, cab: bytes, datos: bytes, ms: float = 400) -> None:
    VM.msz_prev = None
    VM.limite += ms
    p = VM.malloc(max(len(datos), 0x40) + 12 + 0x20) + 12
    VM.uc.mem_write(p - 12, cab)
    VM.uc.mem_write(p, datos)
    VM.msz[p] = len(datos)
    L.entrega(VM, q, p)


def respuestas() -> dict[str, list[int]]:
    """IDs que av-cam contesta por la cola 0x20002 (tipo 1 = respuesta), con sus seq."""
    r: dict[str, list[int]] = {}
    for _t, _tarea, _api, q, d, _cab in VM.salida_ext:
        if q != 0x20002 or bytes.fromhex(d)[:1] != b"\x01":
            continue
        x = M.decodifica(bytes.fromhex(d))
        r.setdefault(f"{x.id:#06x}", []).append(f"{x.seq}:{x.carga.hex()[:24]}")
    return {k: sorted(set(v)) for k, v in r.items()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", default="")
    ap.add_argument("--lente", action="store_true", help="inyectar CAM_INFO2 (set_flg 0x17/0x1000) en cada avance")
    ap.add_argument("--sin-objetivo", action="store_true", help="no instalar el objetivo emulado (objetivo.py): variante «sin objetivo»")
    a = ap.parse_args()
    global VM, LENTE
    LENTE = a.lente
    if a.sin_objetivo:   # variante del estado «sin objetivo»: la montura nunca recibe el handshake
        import objetivo
        objetivo.instala = lambda vm: None
    VM, t0 = P.arranca()
    VM.limite = t0
    cuentas = {"espera_entra": 0, "timeout_flag": 0, "errl": 0, "cnt_escrito": 0, "set_flg": 0,
               "espera_e_ok": 0, "espera_e_tmout": 0, "espera_otro": 0, "otro_visto": []}
    log = []

    def h_codigo(_uc, addr, _sz, _u):
        if addr == ESPERA:
            cuentas["espera_entra"] += 1
        elif addr == SET_FLG:
            cuentas["set_flg"] += 1
        elif addr == TRAS_ESPERA:
            r0 = _uc.reg_read(UC_ARM_REG_R0)
            r0 = r0 - (1 << 32) if r0 >= 0x80000000 else r0
            if r0 == 0:
                cuentas["espera_e_ok"] += 1
            elif r0 == -50:
                cuentas["espera_e_tmout"] += 1
            else:
                cuentas["espera_otro"] += 1
                if len(cuentas["otro_visto"]) < 8:
                    cuentas["otro_visto"].append(r0)

    def h_mem(_uc, _acc, addr, _sz, val, _u):
        if addr == FLAG_TO:
            cuentas["timeout_flag"] += 1
        elif addr == ERRL:
            cuentas["errl"] += 1
        elif addr == CNT:
            cuentas["cnt_escrito"] += 1

    VM.uc.hook_add(UC_HOOK_CODE, h_codigo, None, ESPERA, ESPERA)
    VM.uc.hook_add(UC_HOOK_CODE, h_codigo, None, SET_FLG, SET_FLG)
    VM.uc.hook_add(UC_HOOK_CODE, h_codigo, None, TRAS_ESPERA, TRAS_ESPERA)
    VM.uc.hook_add(UC_HOOK_MEM_WRITE, h_mem, None, FLAG_TO, CNT)

    n0 = len(VM.log)
    # 1) arranque en frío hasta el primer plazo
    planifica(t0)
    # 2) camino del arnés: EE_START (14 órdenes) + S1 (8) + S2 (0x4044)
    for nombre in ("tests/avcam_ee_start.json", "tests/avcam_s1_s2.json"):
        for q, cab, datos in secuencia(nombre):
            entrega(q, cab, datos)
            planifica(VM.limite)
    # 3) cola de tiempo (como el resto de la suite)
    VM.limite += 3000
    planifica(VM.limite, 50_000_000)

    log = [x for x in VM.log[n0:] if "CAM_INFO2" in x or "MOUNT_ERROR" in x or "SYNC TIMEOUT" in x]
    rel = 0x43EA03E8
    out = {
        "t_virtual_ms": round(VM.t, 1),
        "lente_inyectada": LENTE,
        "espera_cam_info2_entradas": cuentas["espera_entra"],
        "set_flg_de_av_cam": cuentas["set_flg"],
        "espera_resultado": {"E_OK": cuentas["espera_e_ok"], "E_TMOUT": cuentas["espera_e_tmout"], "otro": cuentas["espera_otro"]},
        "timeout_flag_escrituras": cuentas["timeout_flag"],
        "errcnt_escrituras": cuentas["errl"],
        "contador_espera_escrituras": cuentas["cnt_escrito"],
        "cnt_final": VM.rd(CNT, 1),
        "cam_info2_flag_final": VM.rd(FLAG_TO, 1),
        "errcnt_final": VM.rd(ERRL, 2),
        "log_montura": log[:40],
        "respuestas_avcam": respuestas(),
        "secuenciador_43ede338": VM.rd(0x43EDE338),
        "montura_43e81240": VM.rd(0x43E81240, 1),
        "relmgr_mascara": hex(VM.rd(rel + 4)),
        "relmgr_ranuras": [VM.rd(rel + o) for o in (0x48, 0x4C, 0x50)],
        "relmgr_d1": VM.rd(0x43E95950 + 0xD1, 1),
        "objetivo_tramas": len(getattr(VM, "objetivo", None).tramas) if getattr(VM, "objetivo", None) else 0,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if a.salida:
        Path(a.salida).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
