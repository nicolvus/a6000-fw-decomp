#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Barrido (b) del respondedor de `(0x3100, 0x753F)`: **el patrón de `AddParam` con esos dos parámetros**.

En vez de mirar ventanas de bytes alrededor de cada `movw #0x9502` (lo que mete ruido: hay 471 sitios de `0x9502`
y 371 construcciones de `0xf000` en `libObj`, casi todas de otros mensajes), se resuelve en **cada** binario el
stub de `.plt` de los dos símbolos que forman la firma:

    MWF::ObjMsg::AddParam(unsigned, MWF::Param const&)                  ← la clave (0x9502)
    MWF::ParamStd_Template<int, (MWF::Param::Type)7>::ParamStd_Template(int)   ← el valor (0xf000)

y se busca la secuencia «cargar 0xf000 → construir el parámetro → `AddParam(0x9502,…)`» llamada por sus stubs.
Se añaden, por el mismo método, `EventFilter::attachEventId(int)` (suscripción por id) y el constructor
`MWF::ObjMsg::ObjMsg(unsigned,unsigned)` (categoría + id) para ver quién construye mensajes de la categoría 0x3100.

Solo lectura. Uso: addparam.py [--json build/rea753f/addparam.json]
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
SIMS = {
    "AddParam": "_ZN3MWF6ObjMsg8AddParamEjRKNS_5ParamE",
    "ParamInt7": "_ZN3MWF17ParamStd_TemplateIiLNS_5Param4TypeE7EEC1Ei",
    "ParamUint8": "_ZN3MWF17ParamStd_TemplateIjLNS_5Param4TypeE8EEC1Ej",
    "ObjMsgCtor": "_ZN3MWF6ObjMsgC1Ejj",
    "attachEventId": "_ZN11EventFilter13attachEventIdEi",
    "SetCommonRelayParam": "_ZN3MWF6ObjMsg19SetCommonRelayParamEjRKNS_5ParamE",
}


def ror_imm(imm12: int) -> int:
    imm8, rot = imm12 & 0xFF, ((imm12 >> 8) & 0xF) * 2
    return ((imm8 >> rot) | (imm8 << (32 - rot))) & 0xFFFFFFFF if rot else imm8


def stubs(f) -> dict:
    """nombre de símbolo → direcciones de sus stubs `.plt`."""
    dyn = list(f.get_section_by_name(".dynsym").iter_symbols())
    objetivo = {v: k for k, v in SIMS.items()}
    slot2nom = {}
    for r in f.get_section_by_name(".rel.plt").iter_relocations():
        nom = dyn[r["r_info_sym"]].name
        if nom in objetivo:
            slot2nom[r["r_offset"]] = objetivo[nom]
    plt = f.get_section_by_name(".plt")
    addr, size, d = plt["sh_addr"], plt["sh_size"], plt.data()
    out = {}
    for o in range(0, size - 11, 4):
        w0, w1, w2 = struct.unpack("<III", d[o:o + 12])
        if (w0 & 0xFFFFF000) == 0xE28FC000 and (w1 & 0xFFFFF000) == 0xE28CC000 and (w2 & 0xFFFFF000) == 0xE5BCF000:
            slot = addr + o + 8 + ror_imm(w0 & 0xFFF) + ror_imm(w1 & 0xFFF) + (w2 & 0xFFF)
            if slot in slot2nom:
                out[addr + o] = slot2nom[slot]
    return out


def inicios_funciones(f, data: bytes) -> list:
    """Inicios de función por `.ARM.exidx` (prel31); sin `.symtab` es la única cota fiable del módulo."""
    ex = f.get_section_by_name(".ARM.exidx")
    if ex is None:
        return []
    a, size, o = ex["sh_addr"], ex["sh_size"], ex["sh_offset"]
    out = set()
    for k in range(0, size, 8):
        w = struct.unpack_from("<I", data, o + k)[0]
        if w == 1:
            continue
        v = w & 0x7FFFFFFF
        if v & 0x40000000:
            v -= 0x80000000
        dest = (a + k + v) & 0xFFFFFFFF
        if 0 < dest < len(data):
            out.add(dest)
    return sorted(out)


def barre(p: Path, rel: str = "") -> dict | None:
    data = p.read_bytes()
    if data[:4] != b"\x7fELF":
        return None
    f = ELFFile(p.open("rb"))
    if f.get_section_by_name(".plt") is None or f.get_section_by_name(".rel.plt") is None:
        return None
    m = stubs(f)
    if not m:
        return None
    text = f.get_section_by_name(".text")
    if text is None:
        return None
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    tini, tfin = text["sh_addr"], text["sh_addr"] + text["sh_size"]
    starts = [x for x in inicios_funciones(f, data) if tini <= x < tfin] or [tini]
    # llamadas a los stubs: se guarda el contexto de las últimas instrucciones (historial por función)
    hist = []
    sitios = []
    cuerpo = []
    for i, x in enumerate(starts):
        fin = starts[i + 1] if i + 1 < len(starts) else tfin
        cuerpo.append((x, data[text["sh_offset"] + (x - tini):text["sh_offset"] + (fin - tini)]))
    for ini, cuerpo_f in cuerpo:
      hist.clear()
      for ins in md.disasm(cuerpo_f, ini):
        if ins.mnemonic in ("bl", "blx") and ins.op_str.startswith("#0x"):
            dst = int(ins.op_str[1:], 16)
            if dst in m:
                sitios.append({"va": ins.address, "bytes": ins.bytes.hex(), "api": m[dst],
                               "hist": list(hist[-6:])})
                hist.append(f"{ins.address:08x} {ins.bytes.hex():<8s} {ins.mnemonic} {ins.op_str}")
                if len(hist) > 12:
                    hist.pop(0)
                continue
        hist.append(f"{ins.address:08x} {ins.bytes.hex():<8s} {ins.mnemonic} {ins.op_str}")
        if len(hist) > 12:
            hist.pop(0)
    # secuencias AddParam(0x9502, Param<int,7>(0xf000))
    pares = []
    for i, s in enumerate(sitios):
        if s["api"] != "AddParam":
            continue
        # ¿hay un Param<int,7> en las 6 instrucciones anteriores y 0xf000 cargado?
        previos = [t for t in sitios[max(0, i - 4):i] if t["api"] == "ParamInt7"]
        texto = " ".join(s["hist"])
        if previos and ("#0xf000" in texto or "#0xf001" in texto):
            pares.append({"addparam_va": s["va"], "param_va": previos[-1]["va"],
                          "clave": "0x9502" if "#0x9502" in texto else ("(ver contexto)", ),
                          "hist": s["hist"]})
    return {"binario": rel, "sha256": __import__("hashlib").sha256(data).hexdigest(),
            "stubs": {hex(k): v for k, v in sorted(m.items())}, "sitios": sitios, "addparam_9502_f000": pares}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--barrido", default=str(ROOT / "build/rea753f/barrido.json"))
    ap.add_argument("--json", default=str(ROOT / "build/rea753f/addparam.json"))
    a = ap.parse_args()
    barrido = json.loads(Path(a.barrido).read_text())
    vistos, salida = set(), []
    for b in barrido["binarios"]:
        if not b["elf"] or b["sha256"] in vistos:
            continue
        ruta = ROOT / b["rutas"][0]
        try:
            r = barre(ruta, b["rutas"][0])
        except Exception:  # noqa: BLE001, S112  (binario ilegible: se omite)
            continue
        if r:
            vistos.add(b["sha256"])
            salida.append(r)
    Path(a.json).write_text(json.dumps(salida, indent=1))
    total = sum(len(s["addparam_9502_f000"]) for s in salida)
    print(json.dumps({"binarios_con_plt": len(salida),
                      "con_sitios_addparam_9502_f000": sum(1 for s in salida if s["addparam_9502_f000"]),
                      "sitios": total,
                      "apis": sorted({k for s in salida for k in s["stubs"].values()})}, indent=1))


main()
