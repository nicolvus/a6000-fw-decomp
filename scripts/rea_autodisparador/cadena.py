#!/usr/bin/env python3
"""La cadena del autodisparador de la A6000, eslabón a eslabón, desde sus bytes.

Cada fila declara VA (= offset de fichero en `.text`), los bytes esperados y lo que
debe decodificar; el script comprueba las tres cosas y escribe un JSON. Nada se da
por bueno «por analogía»: si un byte no está donde se dice, la fila falla.

Uso:  python3 scripts/rea_autodisparador/cadena.py [--json SALIDA]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Bin  # noqa: E402

#: (VA, bytes esperados, mnemónico|destino esperado, qué es)
ESLABONES = [
    # --- (c) la condición que decide: el modo de Backup ---
    (0x688778, "0e010701", None, "Backup 0x0107010e (= 0x107010e) = modo del autodisparador"),
    (0x68877C, "ff080701", None, "Backup 0x010708ff (= 0x10708ff) = INTERVAL"),
    (0x688780, "00090701", None, "Backup 0x01070900 (= 0x1070900) = REPEAT"),
    (0x689A0A, "40f24911", "movw r1, #0x149", "ParamList 0x149 = SELF_TIMER_MODE"),
    (0x689A2C, "4ff4a571", "mov.w r1, #0x14a", "ParamList 0x14a = INTERVAL"),
    (0x689A52, "40f20d21", "movw r1, #0x20d", "ParamList 0x20d = REPEAT"),
    (0x689A7A, "40f26a21", "movw r1, #0x26a", "ParamList 0x26a = WITH_DRIVE_MODE"),
    # --- (a) 1: la puerta del pedido de captura ---
    (0x67DBF4, "d749", "ldr r1, [pc, #0x35c]", "0x67DBF0: cadena de traza «TIMER_REQ_CMD»"),
    (0x67DD32, "d4f89c31", "ldr.w r3, [r4, #0x19c]", "lee el MODO (copia de Backup)"),
    (0x67DD36, "022b", "cmp r3, #2", "modo 2 = sin autodisparador"),
    (0x67DD38, "56d1", "bne #0x67dde8", "modo != 2 -> rama del autodisparador"),
    (0x67DE2A, "0121", "movs r1, #1", "estado = 1 (armado)"),
    (0x67DE2C, "c4f8b411", "str.w r1, [r4, #0x1b4]", "escribe el estado del autodisparador"),
    (0x67DE32, "c4f8ac21", "str.w r2, [r4, #0x1ac]", "guarda el código de acción"),
    (0x67DE90, "fff7f2fd", "bl #0x67da78", "envía la petición al ObjCamera"),
    # --- (a) 2: la petición (0x3100, 0x753e) ---
    (0x67DA9A, "4ff44451", "mov.w r1, #0x3100", "categoría del mensaje"),
    (0x67DA9E, "47f23e52", "movw r2, #0x753e", "MSGID_SELF_TIMER_REQ_CMD"),
    (0x67DAB4, "63f6fee5", "blx #0xe16b4", "Param<u32>(secuencia)"),
    (0x67DAC2, "60f60ae5", "blx #0xde4d8", "SetCommonRelayParam(1, ...)"),
    (0x67DAEC, "49f27251", "movw r1, #0x9572", "parámetro 0x9572"),
    (0x67DB0A, "5ef61ce3", "blx #0xdc144", "IssueCommandAsync (PLT MWF::ObjIf)"),
    # --- (a) 3: el armado (TIMER START) ---
    (0x66DE74, "49f20251", "movw r1, #0x9502", "0x66DE44: lee el resultado 0x9502"),
    (0x66DE7C, "dcf534f8", "bl #0x449ee8", "GetParam(0x9502) + tipo"),
    (0x66DE94, "b2f5704f", "cmp.w r2, #0xf000", "resultado OK"),
    (0x66DE98, "3ad0", "beq #0x66df10", "solo si OK"),
    (0x66DF10, "d4f8b421", "ldr.w r2, [r4, #0x1b4]", "estado del autodisparador"),
    (0x66DF14, "012a", "cmp r2, #1", "solo si armado (1)"),
    (0x66DF16, "1dd1", "bne #0x66df54", "si no, no arranca la cuenta"),
    (0x66DF24, "c4f8b831", "str.w r3, [r4, #0x1b8]", "transcurrido = 0"),
    (0x66DF44, "d4f86812", "ldr.w r1, [r4, #0x268]", "TimerEvent del objeto"),
    (0x66DF48, "5c22", "movs r2, #0x5c", "id del evento del temporizador"),
    (0x66DF4A, "d4f8a031", "ldr.w r3, [r4, #0x1a0]", "periodo = INTERVAL"),
    (0x66DF4E, "f7f717f0", "bl #0x264f80", "programa el temporizador (clon de 0x131f28)"),
    # --- (d) el temporizador: TimerEvent + TimerManager (espacio de usuario) ---
    (0x131F3C, "4ff09050", "mov.w r0, #0x12000000", "categoría del Event 0x1200"),
    (0x131F40, "eef712f9", "bl #0x120168", "empaqueta (base, id de objeto, 0x5c)"),
    (0x131F54, "a9f78aeb", "blx #0xdb66c", "Event::Event(id, 2, 0)"),
    (0x131F5C, "aaf734ed", "blx #0xdc9c8", "TimerEvent::set(Event*)"),
    (0x131F68, "adf796b9", "b.w #0xdf298", "TimerEvent::schedule(ms)"),
    (0x7F01C6, "ecf434e2", "blx #0xdc630", "timeGetNow(&ts)"),
    (0x7F01D0, "edf474e4", "blx #0xddabc", "timeAddMS(&ts, ms)"),
    (0x7F01DE, "ecf4cee1", "blx #0xdc57c", "TimerManager::remove(rec)"),
    (0x7F01EC, "f2f494e4", "blx #0xe2b18", "TimerManager::add(plazo, cb, this)"),
    (0x10343E0, "cd007f00", None, "ranura .got (ancla .got + 0x7810): callback = 0x7f00cd (Thumb)"),
    (0x7F00E2, "2168", "ldr r1, [r4]", "r4 = TimerEvent*; [r4] = Event"),
    (0x7F00E8, "eef44ee0", "blx #0xde188", "Event::Event(Event const&) (copia)"),
    (0x7F0102, "04f0adfc", "bl #0x7f4a60", "encola el evento para el AppSystem"),
    # --- (a) 4: el tick ---
    (0x67E234, "f0b5", "push {r4, r5, r6, r7, lr}", "pvt_ActionSelfTimer"),
    (0x67E254, "d4f8a031", "ldr.w r3, [r4, #0x1a0]", "INTERVAL"),
    (0x67E25A, "d318", "adds r3, r2, r3", "transcurrido += intervalo"),
    (0x67E25C, "c4f8b831", "str.w r3, [r4, #0x1b8]", "guarda el transcurrido"),
    (0x67E2B4, "d4f8bc21", "ldr.w r2, [r4, #0x1bc]", "total"),
    (0x67E2BE, "0ed9", "bls #0x67e2de", "¿transcurrido >= total? -> dispara"),
    (0x67E2D8, "b3f626f6", "bl #0x131f28", "si no, rearma el temporizador"),
    (0x67E2EA, "d4f8ac11", "ldr.w r1, [r4, #0x1ac]", "código de acción"),
    (0x67E2F2, "2046", "mov r0, r4", "this"),
    (0x67E2F4, "0239", "subs r1, #2", "acción 3 -> 1"),
    (0x67E2F6, "fdf7dbf8", "bl #0x67b4b0", "DISPARO (rama acción == 3)"),
    (0x67E320, "fdf7c6f8", "bl #0x67b4b0", "DISPARO (rama general)"),
    # --- (a) 5: el disparo ---
    (0x67B4D0, "4ff44451", "mov.w r1, #0x3100", "categoría 0x3100"),
    (0x67B4D4, "47f20a52", "movw r2, #0x750a", "MSGID de la orden de captura"),
    (0x67B4E8, "40f21e31", "movw r1, #0x31e", "parámetro 0x31e (rama r1 == 0)"),
    (0x67B50A, "40f2fa31", "movw r1, #0x3fa", "parámetro 0x3fa (rama r1 == 2)"),
    (0x67B52A, "40f21d31", "movw r1, #0x31d", "parámetro 0x31d (resto)"),
    (0x67B5B6, "b6f6ddf6", "bl #0x132374", "IssueCommandAsync de la orden"),
    # --- (b) despacho y entrada virtual ---
    (0x69C60E, "9629", "cmp r1, #0x96", "151 casos"),
    (0x69C610, "00f24383", "bhi.w #0x69cc9a", "fuera de rango"),
    (0x69C614, "dfe811f0", "tbh [pc, r1, lsl #1]", "tabla de despacho"),
    (0x69C662, "2b01", None, "entrada 0x25 (acción del autodisparador) = 0x012b"),
    (0x69C86E, "bde8b040", "pop.w {r4, r5, r7, lr}", "cuerpo del caso 0x25"),
    (0x69C872, "fdf7dbbf", "b.w #0x69a82c", "salta a la entrada del autodisparador"),
    (0x69A834, "e3f7febc", "b.w #0x67e234", "thunk 0x69A82C -> pvt_ActionSelfTimer"),
    # --- (c) modo -> total de la cuenta ---
    (0x67E168, "012a", "cmp r2, #1", "modo == 1"),
    (0x67E174, "42f21073", "movw r3, #0x2710", "modo 0 -> 10 000 ms"),
    (0x67E17A, "4ff4fa63", "mov.w r3, #0x7d0", "modo 1 -> 2 000 ms"),
    (0x67E180, "40f6b833", "movw r3, #0xbb8", "modo 4 -> 3 000 ms"),
    (0x67E18E, "c4f8bc31", "str.w r3, [r4, #0x1bc]", "guarda el total"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(Path(__file__).resolve().parents[2] /
                                        "reports/evidence/autodisparador-20261213/cadena.json"))
    a = ap.parse_args()
    b = Bin()
    filas, fallos = [], 0
    for va, esperado, decod, nota in ESLABONES:
        real = b.rd(va, len(esperado) // 2).hex()
        ok_bytes = real == esperado
        ok_dec, decod_real = True, ""
        if decod is not None:
            if decod.startswith("#"):
                dest = int(decod[1:], 16)
                instrucciones = b.thumb(va, 4)
                ok_dec = bool(instrucciones) and any(
                    o.imm == dest for o in instrucciones[0].operands)
                decod_real = (f"{instrucciones[0].mnemonic} {instrucciones[0].op_str}"
                              if instrucciones else "?")
            else:
                instrucciones = b.thumb(va, 4)
                decod_real = (f"{instrucciones[0].mnemonic} {instrucciones[0].op_str}"
                              if instrucciones else "?")
                ok_dec = decod_real.replace(" ", "") == decod.replace(" ", "")
        ok = ok_bytes and ok_dec
        fallos += 0 if ok else 1
        filas.append({"va": hex(va), "fichero": hex(b.off(va)), "bytes": real,
                      "esperado": esperado, "decod": decod_real, "nota": nota, "ok": ok})
        print(f"{'OK ' if ok else 'NO '} {va:08x} (f {b.off(va):#08x}) {real:<10} {decod_real:<26} {nota}")
    Path(a.json).write_text(json.dumps(filas, indent=0, ensure_ascii=False))
    print(f"\n{len(filas) - fallos}/{len(filas)} eslabones verificados; json en {a.json}")
    return 0 if fallos == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
