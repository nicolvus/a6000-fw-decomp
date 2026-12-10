#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""¿Hay un respondedor **genérico**, que no materialice `0x753F`?

El constructor de ack canónico (`libObj` `0x4D4168`) recibe el id como **argumento**
(`0x4D4180 mov r2, r8`) y `addparam.json` demuestra que hay `ObjMsg(cat,id)` construidos con
id leído de memoria (`ldrh r2, [r5, #2]`). Un respondedor de `(0x3100, 0x753F)` no tendría
entonces por qué contener la constante: podría **devolver** el id que recibió.

Este script cruza, por función (rangos de `.ARM.exidx` de `grafo.json`), dos hechos:
  * la función construye el ack: `AddParam` con `r1 = #0x9502` y un `Param<int,7>(0xf000)`;
  * la función construye un `ObjMsg` cuyo **id** (`r2`) NO es inmediato (= viene de registro).
Lista así los candidatos a respondedor genérico, que es la única forma de contestar sin
`0x753F` en el binario.

Uso: genericos.py [--json salida.json] [--csv salida.csv]
"""
from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INM = re.compile(r"#0x([0-9a-f]+)")


def valor_inmediato(linea: str):
    m = INM.search(linea)
    return int(m.group(1), 16) if m else None


def escribe_reg(linea: str, reg: str) -> bool:
    """¿la instrucción escribe `reg`? Formato de línea: "VA bytes mnemónico op1, op2…"."""
    partes = linea.split(None, 3)          # [va, bytes, mnemo, operados]
    if len(partes) < 4:
        return False
    ops = [o.strip() for o in partes[3].split(",")]
    return bool(ops) and ops[0] == reg


def fuente_reg(hist: list[str], reg: str) -> tuple[str, int | None]:
    """Última escritura a `reg` dentro del historial: ('inm', valor) | ('reg', None)."""
    for linea in reversed(hist):
        if escribe_reg(linea, reg):
            v = valor_inmediato(linea)
            return ("inm", v) if v is not None else ("reg", None)
    return ("desconocido", None)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--csv", type=Path)
    args = ap.parse_args()

    d = json.loads(Path(ROOT / "build/rea753f/addparam.json").read_text())
    g = json.loads(Path(ROOT / "build/rea753f/grafo.json").read_text())
    inicios = [int(x, 16) if isinstance(x, str) else int(x) for x in g["inicios"]]

    def funcion(va: int) -> int:
        i = bisect.bisect_right(inicios, va) - 1
        return inicios[max(0, i)]

    lib = next(b for b in d if b["binario"].endswith("lib/libObj.so"))
    por_func: dict[int, dict] = {}
    for s in lib["sitios"]:
        f = funcion(s["va"])
        e = por_func.setdefault(f, {"ack": [], "ctor": [], "attach": []})
        hist = s["hist"]
        if s["api"] == "AddParam":
            # la clave va en r1 en la llamada: mirar la última escritura a r1
            tipo, val = fuente_reg(hist, "r1")
            if tipo == "inm" and val == 0x9502:
                # ¿y el valor del parámetro es 0xf000?
                val_par = None
                for linea in reversed(hist):
                    v = valor_inmediato(linea)
                    if v == 0xF000 or v == 0xF001:
                        val_par = v
                        break
                e["ack"].append({"va": s["va"], "valor": val_par})
        elif s["api"] == "ObjMsgCtor":
            tipo_cat, val_cat = fuente_reg(hist, "r1")
            tipo_id, val_id = fuente_reg(hist, "r2")
            e["ctor"].append({"va": s["va"], "cat": (tipo_cat, val_cat), "id": (tipo_id, val_id)})
        elif s["api"] == "attachEventId":
            tipo, val = fuente_reg(hist, "r1")
            e["attach"].append({"va": s["va"], "id": (tipo, val)})

    filas = []
    for f, e in sorted(por_func.items()):
        ack = [a for a in e["ack"] if a["valor"] == 0xF000]
        if not ack:
            continue
        genericos = [c for c in e["ctor"] if c["cat"][0] == "inm" and c["cat"][1] == 0x3100
                     and c["id"][0] != "inm"]
        filas.append({"funcion": f, "acks_0xf000": len(ack),
                      "ctors_total": len(e["ctor"]), "ctors_genericos_3100": len(genericos),
                      "ejemplo": genericos[0] if genericos else None})
    con = [r for r in filas if r["ctors_genericos_3100"] > 0]
    print(f"funciones de libObj que construyen el ack (0x9502 + 0xf000): {len(filas)}")
    print(f"  de ellas, con un ObjMsg(0x3100, id-de-registro): {len(con)}")
    for r in con[:40]:
        print(f"  funcion 0x{r['funcion']:06x} acks={r['acks_0xf000']} "
              f"ctors={r['ctors_total']} generico@0x{r['ejemplo']['va']:06x} "
              f"cat={r['ejemplo']['cat']} id={r['ejemplo']['id']}")
    # inverso: constructores de 0x3100 con id de registro en TODO libObj
    [r for r in filas]
    gen_total = sum(1 for f, e in por_func.items()
                    for c in e["ctor"]
                    if c["cat"] == ("inm", 0x3100) and c["id"][0] != "inm")
    print(f"constructores ObjMsg(0x3100, id registro) en libObj: {gen_total}")
    if args.json:
        args.json.write_text(json.dumps({"funciones_ack": len(filas), "candidatos": con,
                                         "ctors_3100_genericos": gen_total}, indent=1))
    if args.csv:
        import csv as _csv
        with open(args.csv, "w", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow(["funcion_va", "acks_0xf000", "ctors_total", "ctors_genericos_3100", "ejemplo_va"])
            for r in filas:
                w.writerow([hex(r["funcion"]), r["acks_0xf000"], r["ctors_total"],
                            r["ctors_genericos_3100"], hex(r["ejemplo"]["va"]) if r["ejemplo"] else ""])
    return 0


if __name__ == "__main__":
    sys.exit(main())
