#!/usr/bin/env python3
"""F5 — quién escribe un desplazamiento de un objeto **de montón** en `av-cam` (barrido con flujo).

Por qué existe: los barridos de las dos sesiones anteriores buscaban formas concretas (`imm 0x1448`,
`add #0x1440` + almacén en `+8`, `add #0x1400` + almacén en `+0x48`, …). Todos parten de que el
escritor descompone el desplazamiento de *una* manera. Aquí no se supone nada: se interpreta cada
función desde su `push {…, lr}` y se propaga, por registro, la suma de desplazamientos que cuelga de
cada **base desconocida** (un argumento o un puntero leído de memoria, o sea un objeto de montón). Se
informa de todo almacén cuyo desplazamiento total respecto de esa base caiga en la ventana pedida.
Con eso entran las descomposiciones que se escaparon: `(objeto+0x1000)+0x448`,
`(objeto+0x1200)+0x248`, un almacén de 32 bits que cubra el par desde `+0x1448`, `strh [base, reg]`
con el desplazamiento en un registro cargado de un literal, o el `memcpy` que recibe el destino ya
sumado como argumento.

Modelo de valores por registro (abstracto, por función, Thumb-2):

* `('c', v)` — constante conocida (`movs`, `movw`+`movt`, literal del *pool* `ldr [pc,#k]`);
* `('u', i, k)` — base desconocida nº `i` más `k` bytes (un argumento al entrar, o lo que devuelve
  una carga de memoria: `ldr rX,[rY,#imm]` → nueva base `('u', nuevo, 0)`);
* `None` — cualquier otra cosa.

**Lección medida**: un barrido lineal del fichero entero (con re-sincronización) pierde el objeto
cuando atraviesa el final de una función encajada en el hueco de otra —en `0x437aa45a` el `r5` del
objeto de ajustes salía `None` y el lector desaparecía—. Por eso el flujo se reinicia en cada
`push {…, lr}` y se corta en `pop {…, pc}`/`bx lr`.

Uso:
    shutter_limit_writer.py OFFSET [--ventana 0x10] [--archivo av-cam.bin] [--todo] [--llamadas] [--lee]
        OFFSET    desplazamiento buscado (p. ej. 0x1448, el par del Tv de la foto)
        --ventana ±N alrededor del desplazamiento (por defecto 0)
        --todo    informa también de las bases de pila (por defecto se descartan)
        --llamadas informa también de las llamadas con ese desplazamiento en un argumento (`r0`–`r3`),
                  que es como viaja el destino de un `memcpy`
        --lee     informa además de las **lecturas** de ese desplazamiento (consumidores del campo)
        --desde X --hasta Y  limita el barrido a ese tramo de direcciones (pruebas: segundos, no minutos)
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

_REGS = [f"r{i}" for i in range(13)] + ["sp", "lr", "pc"]
_ALIAS = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}     # como los imprime capstone


def _norm(reg: str) -> str:
    """Nombre canónico del registro (`sb`→`r9`, `sl`→`r10`, `fp`→`r11`, `ip`→`r12`)."""
    return _ALIAS.get(reg, reg)
_ALMACENES = ("str", "strh", "strb", "strd", "stm", "stmia", "stmdb", "stmea")
_CLOBBER_LLAMADA = ("r0", "r1", "r2", "r3", "ip", "lr")
VENTANA_FUNCION = 0x900          # bytes que se interpretan como máximo desde un `push`


def _imm(ops: str) -> int | None:
    m = re.search(r"#(-?0x[0-9a-f]+|-?\d+)", ops)
    return int(m.group(1), 0) if m else None


def _mem(ops: str) -> tuple[str, int | None, str | None] | None:
    """`[rB, #k]` / `[rB, rI]` → (base, inmediato, registro-índice)."""
    if "[" not in ops:
        return None
    dentro = ops.split("[", 1)[1].split("]")[0]
    partes = [p.strip() for p in dentro.split(",")]
    if not partes:
        return None
    base = _norm(partes[0].rstrip("!"))
    inmediato, indice = None, None
    for p in partes[1:]:
        if p.startswith("#"):
            inmediato = _imm("#" + p[1:])
        elif _norm(p) in _REGS:
            indice = _norm(p)
    return base, inmediato, indice


def _destino(ops: str) -> str | None:
    m = _norm(ops.split(",")[0].strip())
    return m if m in _REGS else None


def _suma(valor, k: int):
    """`valor + k` en el modelo abstracto."""
    if valor is None:
        return None
    if valor[0] == "c":
        return ("c", valor[1] + k)
    return ("u", valor[1], valor[2] + k)


def _arranques(datos: bytes, rango: tuple[int, int] | None = None) -> list[int]:
    """Inicios de función: `push {…, lr}` (con re-sincronización, como el resto del proyecto)."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    out: list[int] = []
    ini, fin = (rango[0] - BASE, rango[1] - BASE) if rango else (0, len(datos))
    datos = datos[ini:fin]
    if rango:
        out.append(rango[0])               # el trozo pedido se interpreta desde su primer byte
    base = BASE + ini                      # las direcciones son las del fichero, no las del trozo
    off, n = 0, len(datos)
    while off < n - 4:
        alguno = False
        for ins in md.disasm(datos[off:off + 0x40000], base + off):
            alguno = True
            if ins.mnemonic.startswith("push") and "lr" in ins.op_str:
                out.append(ins.address)
            off = ins.address - base + ins.size
        if not alguno:
            off += 2
    return out


def _paso(estado: dict, datos: bytes, ins, objetivo: int, ventana: int, lee: bool,
          llamadas: bool) -> tuple[int, str, str, int] | None:
    """Aplica una instrucción al modelo; devuelve el hallazgo si toca el desplazamiento buscado."""
    m = ins.mnemonic.removesuffix(".w")
    ops, a = ins.op_str, ins.address
    texto = f"{ins.mnemonic} {ops}"
    if ins.mnemonic.startswith("push") and "lr" in ops:
        for r in _REGS:
            estado[r] = None
        estado["r0"] = estado["r1"] = estado["r2"] = estado["r3"] = ("u", a, 0)
        estado["sp"] = ("u", -1, 0)
        return None
    if (m.startswith("pop") and "pc" in ops) or (m == "bx" and ops.strip() == "lr"):
        return None                                    # final de función: lo corta el llamante
    if (m in _ALMACENES or (lee and m.startswith("ld"))) and "[" in ops:
        mem = _mem(ops)
        if not mem:
            return None
        base, inmediato, indice = mem
        valor = estado.get(base)
        k = inmediato or 0
        if indice:
            idx = estado.get(indice)
            if idx and idx[0] == "c":
                k += idx[1]
            elif idx:
                valor = None                           # base + registro desconocido: no se afirma
        if m.startswith("ld") and base != "pc":
            destino = _destino(ops)
            if destino:
                estado[destino] = ("u", a, 0)
        if not valor or valor[0] != "u":
            return None
        total = valor[2] + k
        if valor[1] == -1:                             # base de pila: no es el objeto de montón
            return None
        if abs(total - objetivo) <= ventana:
            clase = "lee" if m.startswith("ld") else "escribe"
            return (a, texto, f"{clase} u{valor[1]:x}+{valor[2]:#x}", total)
        return None
    if m in ("ldr", "ldrh", "ldrb", "ldrsb", "ldrsh", "ldrd") and "[" in ops:
        mem = _mem(ops)
        destino = _destino(ops)
        if mem and mem[0] == "pc" and not mem[2]:
            pool = ((a + 4) & ~3) + (mem[1] or 0)      # literal del pool: es una constante
            o = pool - BASE
            if 0 <= o <= len(datos) - 4 and destino:
                estado[destino] = ("c", struct.unpack("<I", datos[o:o + 4])[0])
            return None
        if destino:
            estado[destino] = ("u", a, 0)              # lo cargado es un puntero nuevo
        return None
    if m.startswith("bl"):
        if llamadas:
            for r in ("r0", "r1", "r2", "r3"):
                v = estado.get(r)
                if v and v[0] == "u" and v[1] != -1 and abs(v[2] - objetivo) <= ventana:
                    return (a, texto, f"arg {r}=u{v[1]:x}+{v[2]:#x}", v[2])
        for r in _CLOBBER_LLAMADA:
            estado[r] = None
        return None
    if a and m in ("b", "bx"):
        return None
    destino = _destino(ops)
    if m in ("mov", "movw") and destino:
        origen = _norm(ops.split(",")[1].strip())
        if origen in _REGS:
            estado[destino] = estado.get(origen)
        else:
            v = _imm("," + ops.split(",")[1])
            estado[destino] = ("c", v) if v is not None else None
        return None
    if m == "movt" and destino:
        v = _imm(ops)
        previo = estado.get(destino)
        if v is not None and previo and previo[0] == "c":
            estado[destino] = ("c", (previo[1] & 0xFFFF) | (v << 16))
        else:
            estado[destino] = None
        return None
    if m in ("add", "adds", "sub", "subs", "addw", "subw") and destino:
        partes = [p.strip() for p in ops.split(",")]
        signo = -1 if m.startswith("sub") else 1
        if len(partes) >= 3 and _norm(partes[1]) in _REGS:
            v = estado.get(_norm(partes[1]))
            k = _imm("," + partes[2])
            if k is not None:
                estado[destino] = _suma(v, signo * k)
            elif _norm(partes[2]) in _REGS:
                k2 = estado.get(_norm(partes[2]))
                if k2 and k2[0] == "c":
                    estado[destino] = _suma(v, signo * k2[1])
                elif v and v[0] == "c" and k2:
                    estado[destino] = _suma(k2, signo * v[1])
        elif len(partes) == 2:
            estado[destino] = _suma(estado.get(destino), signo * (_imm(ops) or 0))
        return None
    if destino:
        estado[destino] = None
    return None


def escritores(datos: bytes, objetivo: int, ventana: int = 0, lee: bool = False,
               llamadas: bool = False, rango: tuple[int, int] | None = None,
               maximo: int = 400) -> list[tuple[int, str, str, int]]:
    """Almacenes (y, con `llamadas`, argumentos) cuyo desplazamiento desde un objeto de montón cae en
    `objetivo ± ventana`. Devuelve `(dirección, instrucción, clase y base, desplazamiento)`."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    fuera: list[tuple[int, str, str, int]] = []
    for arranque in _arranques(datos, rango):
        o = arranque - BASE
        estado: dict = dict.fromkeys(_REGS)
        semilla = ("r0", "r1", "r2", "r3")
        if rango and arranque == rango[0]:
            # el tramo empieza a mitad de función: los registros que no se hayan visto escribir son
            # bases desconocidas (es lo que son), si no el objeto se pierde antes de llegar al almacén
            semilla += ("r4", "r5", "r6", "r7", "r8", "r9", "r10", "r11", "r12")
        for r in semilla:
            estado[r] = ("u", arranque, 0)
        estado["sp"] = ("u", -1, 0)
        for ins in md.disasm(datos[o:o + VENTANA_FUNCION], arranque):
            hallado = _paso(estado, datos, ins, objetivo, ventana, lee, llamadas)
            if hallado and hallado[0] not in {f[0] for f in fuera}:
                fuera.append(hallado)                  # el mismo sitio sale varias veces: se deduplica
                if len(fuera) >= maximo:
                    return fuera
    return sorted(fuera)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    objetivo = int(argv[1], 0)
    archivo = Path(argv[argv.index("--archivo") + 1]) if "--archivo" in argv else AVCAM
    ventana = int(argv[argv.index("--ventana") + 1], 0) if "--ventana" in argv else 0
    datos = archivo.read_bytes()
    rango = None
    if "--desde" in argv:
        desde = int(argv[argv.index("--desde") + 1], 0)
        hasta = int(argv[argv.index("--hasta") + 1], 0) if "--hasta" in argv else desde + 0x1000
        rango = (desde, hasta)
    hallazgos = escritores(datos, objetivo, ventana, lee="--lee" in argv,
                           llamadas="--llamadas" in argv, rango=rango)
    for a, texto, base, total in hallazgos:
        print(f"{a:#010x}  {texto:34s}  {base}  total={total:#x}")
    clases = "almacenes" + (" + lecturas" if "--lee" in argv else "") + \
             (" + llamadas" if "--llamadas" in argv else "")
    print(f"-- {len(hallazgos)} {clases} con desplazamiento {objetivo:#x} ± {ventana:#x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
