#!/usr/bin/env python3
"""F5 — buscador de referencias PC-relativas en `av-cam.bin` (estático, Capstone).

En `av-cam` las direcciones no se guardan absolutas: el código hace `ldr rX, [pc, #k]` (carga un
desplazamiento del *literal pool*) y después `add rX, pc`; la dirección final es
`pool_value + align4(dir de add + 4)`. Por eso ni `grep` del entero ni un barrido de cadenas
localizan quién usa una dirección: hay que decodificar y seguir el registro.

Uso:
    shutter_limit_scan.py ref <hex> [--tol N] [--archivo av-cam.bin] [--contexto N]
    shutter_limit_scan.py imm <hex> [--archivo av-cam.bin]     # movw/cmp con ese inmediato
    shutter_limit_scan.py funcion <hex> [--archivo av-cam.bin]  # desensambla desde una dirección

`ref` imprime cada `add rX, pc` cuya suma cae a ≤ `tol` (por defecto 0) del objetivo: son los
sitios que construyen esa dirección. `imm` lista los inmediatos de 16 bits (incluido `movw`).
Devuelve solo lectura; no escribe nada.
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

ROOT = Path(__file__).resolve().parents[2]
BASE = 0x43541000
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"


def _insns(datos: bytes):
    """Barrido lineal con re-sincronización: `capstone` se para en el primer byte que no decodifica
    (hay datos y tablas mezclados con el código), así que se salta de 2 en 2 y sigue."""
    off, n = 0, len(datos)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    while off < n - 4:
        alguno = False
        for ins in md.disasm(datos[off:off + 0x40000], BASE + off):
            alguno = True
            yield ins
            off = ins.address - BASE + ins.size
        if not alguno:
            off += 2


def _inmediato(ops: str) -> int | None:
    m = re.search(r"#(-?0x[0-9a-f]+|-?\d+)", ops)
    return int(m.group(1), 0) if m else None


_ESCRIBEN = re.compile(r"^(mov|movs|movw|movt|add|adds|addw|sub|subs|subw|ldr|ldrb|ldrh|ldrsb|ldrsh|and|ands|orr|orrs|eor|eors|bic|bics|mvn|mvns|lsl|lsls|lsr|lsrs|asr|asrs|adr|adr.w|sxtb|sxth|uxtb|uxth|mul|umull|smull|rev|rev16|rsb|rsbs|neg|negs|it|ite|itt|itle|cbz|cbnz|pop)$")
_CLOBBER_POR_LLAMADA = ("r0", "r1", "r2", "r3", "ip", "lr")


def referencias(datos: bytes, objetivo: int, tol: int = 0) -> list[tuple[int, int]]:
    """Sitios `add rX, pc` que construyen `objetivo` (± `tol`). Devuelve (dirección, valor).

    Seguimiento mínimo de registro: se recuerda qué registro lleva la carga de un *literal pool*
    (`ldr rX,[pc,#k]`) y se olvida en cuanto otra instrucción lo escribe o cuando una llamada
    (que solo conserva r4-r11) lo puede haber pisado. Sin esto se pierden los sitios reales:
    el compilador intercala llamadas entre el `ldr` y el `add rX, pc`."""
    pendiente: dict[str, int] = {}
    fuera: list[tuple[int, int]] = []
    for ins in _insns(datos):
        m, ops, a = ins.mnemonic, ins.op_str, ins.address
        if m in ("ldr", "ldr.w") and "[pc," in ops:
            reg = ops.split(",")[0].strip()
            inm = _inmediato(ops.split("[")[1])
            if inm is None:
                continue
            pool = ((a + 4) & ~3) + inm
            o = pool - BASE
            if 0 <= o <= len(datos) - 4:
                pendiente[reg] = struct.unpack("<I", datos[o:o + 4])[0]
            continue
        if m == "add" and ops.replace(" ", "").endswith(",pc"):
            reg = ops.split(",")[0].strip()
            if reg in pendiente:
                valor = (pendiente.pop(reg) + ((a + 4) & ~3)) & 0xFFFFFFFF
                if abs(valor - objetivo) <= tol:
                    fuera.append((a, valor))
            continue
        if m.startswith("bl"):
            for r in _CLOBBER_POR_LLAMADA:
                pendiente.pop(r, None)
            continue
        if m in ("b", "bx"):
            pendiente.clear()
            continue
        if _ESCRIBEN.match(m):
            reg = ops.split(",")[0].strip()
            pendiente.pop(reg, None)
    return fuera


_ACCEDEN = re.compile(r"^(ldr|ldrb|ldrh|ldrsb|ldrsh|ldrd|str|strb|strh|strd|ldm|stm)")


def campos(datos: bytes, base: int, desplazamientos: set[int], tol: int = 2) -> list[tuple[int, str, int, str]]:
    """Quién toca `base + desplazamiento`: recorre el código siguiendo el registro que lleva `base`.

    Devuelve (dirección, instrucción, desplazamiento, tipo) con `tipo` = `lee`/`escribe`. Se admite
    `± tol` en la base porque el `add rX, pc` del constructor alinea el literal y resuelve a `base-2`.
    """
    pendiente: dict[str, int] = {}
    fuera: list[tuple[int, str, int, str]] = []
    for ins in _insns(datos):
        m, ops, a = ins.mnemonic, ins.op_str, ins.address
        if m in ("ldr", "ldr.w") and "[pc," in ops:
            reg = ops.split(",")[0].strip()
            inm = _inmediato(ops.split("[")[1])
            if inm is not None:
                pool = ((a + 4) & ~3) + inm
                o = pool - BASE
                if 0 <= o <= len(datos) - 4:
                    pendiente[reg] = struct.unpack("<I", datos[o:o + 4])[0]
            continue
        if m == "add" and ops.replace(" ", "").endswith(",pc"):
            reg = ops.split(",")[0].strip()
            if reg in pendiente:
                valor = (pendiente.pop(reg) + ((a + 4) & ~3)) & 0xFFFFFFFF
                if abs(valor - base) <= tol:
                    pendiente[reg] = base            # ya es la base: se recuerda como tal
            continue
        if _ACCEDEN.match(m) and "[" in ops:
            dentro = ops.split("[", 1)[1].split("]")[0]
            partes = [p.strip() for p in dentro.split(",")]
            if len(partes) == 2 and partes[1].startswith("#") and not partes[1].startswith("#-"):
                reg = partes[0]
                inm = _inmediato("#" + partes[1][1:])
                if inm is not None and inm in desplazamientos and pendiente.get(reg) == base:
                    tipo = "lee" if m.startswith("ld") else "escribe"
                    fuera.append((a, f"{m} {ops}", inm, tipo))
            if m.startswith("ld"):                  # el destino deja de llevar la base
                pendiente.pop(ops.split(",")[0].strip(), None)
            continue
        if m.startswith("bl") or m in ("b", "bx"):
            for r in _CLOBBER_POR_LLAMADA if m.startswith("bl") else list(pendiente):
                pendiente.pop(r, None)
            continue
        if _ESCRIBEN.match(m):
            reg = ops.split(",")[0].strip()
            pendiente.pop(reg, None)
    return fuera


def inmediatos(datos: bytes, valor: int) -> list[tuple[int, str]]:
    fuera = []
    for ins in _insns(datos):
        t = f"{ins.mnemonic} {ins.op_str}"
        if any(_inmediato(p) == valor for p in ins.op_str.split(",")[1:]):
            fuera.append((ins.address, t))
    return fuera


def desensambla(datos: bytes, desde: int, largo: int = 0x120) -> list[str]:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    o = desde - BASE
    return [f"{i.address:#010x}: {i.mnemonic} {i.op_str}" for i in md.disasm(datos[o:o + largo], desde)]


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    modo, valor = argv[1], int(argv[2], 16)
    archivo = AVCAM
    if "--archivo" in argv:
        archivo = Path(argv[argv.index("--archivo") + 1])
    datos = archivo.read_bytes()
    if modo == "ref":
        tol = int(argv[argv.index("--tol") + 1], 0) if "--tol" in argv else 0
        for a, v in referencias(datos, valor, tol):
            print(f"{a:#010x} -> {v:#010x}")
        return 0
    if modo == "campos":
        base = int(argv[2], 16)
        desplazamientos = {int(x, 16) for x in argv[3:] if not x.startswith("--")}
        for a, t, d, tipo in campos(datos, base, desplazamientos):
            print(f"{a:#010x} {tipo:8s} +{d:#x}  {t}")
        return 0
    if modo == "imm":
        for a, t in inmediatos(datos, valor):
            print(f"{a:#010x}: {t}")
        return 0
    if modo == "funcion":
        largo = int(argv[argv.index("--largo") + 1], 0) if "--largo" in argv else 0x120
        print("\n".join(desensambla(datos, valor, largo)))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
