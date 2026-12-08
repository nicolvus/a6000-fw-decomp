#!/usr/bin/env python3
"""Inventario de los MMIO que el invitado lee sin modelo, por ventana (D-06, T-C).

    python3 scripts/emu/mmio_inventario.py CARPETA [CARPETA...] --salida analysis/emu-mmio-d06/inventario.json

Una CARPETA es la de una corrida del perfil «cámara en uso» lanzada con
`-M sony-a6000,…,estricto=trampa,trazas=CARPETA/traza.txt` y `-d unimp` (el instrumento es el parche
`195`, completado por el `202` para poder envenenar por bloques). De ahí salen las tres cosas que la
ficha necesita:

* **cuántos** accesos y **cuántas** direcciones distintas hay en cada ventana (`resumen.json` dice los
  desplazamientos de la traza en cada frontera: arranque / menú / foto);
* **qué valor** devuelve cada dirección (`-d unimp` del registro-basura, `rd4 0x… -> 0x…`), que es lo
  que separa *lee 0* de *eco* y de *modelado*;
* **quién** la lee (`pc=` de la traza), que es lo que la ficha pide para cada dirección.

Lo que no hace: decidir la clase. Eso va en `analysis/emu-mmio-d06/clase-c.json` (medido con el veneno
por bloques del parche `202`) y lo vigila `tests/emu/test_mmio_inventario.py`.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

RE_ACCESO = re.compile(r"^(\S+): (rd|wr)(\d) 0x([0-9a-f]+) (?:-> 0x([0-9a-f]+)|= 0x([0-9a-f]+))")
RE_TRAZA = re.compile(r"^t=\d+ ev=mmio_sin_mapear pa=0x([0-9a-f]+) pc=0x([0-9a-f]+)")


def lee_carpeta(carpeta: Path) -> dict:
    """Devuelve `{ventanas, direcciones}` de una corrida."""
    # las corridas de T-C dejan `resumen.json`; las de `d06-traza-*` dejaban `traza.json`
    # (`{"fases": {fase: {"traza_bytes": …}}}`). Se admiten las dos.
    if (carpeta / "resumen.json").exists():
        resumen = json.loads((carpeta / "resumen.json").read_text())
        fronteras = resumen.get("traza_bytes") or {}
    else:
        resumen = json.loads((carpeta / "traza.json").read_text())
        resumen["etiqueta"] = carpeta.name
        fronteras = {f: v["traza_bytes"] for f, v in resumen.get("fases", {}).items()
                     if "traza_bytes" in v}
    fases = [f for f in ("arranque", "menu", "ui", "foto") if f in fronteras]
    # una ventana sin desplazamiento propio (la «ui» de `d06-traza-2` acaba en el mismo byte que el
    # arranque: en esa corrida no hubo ni una pareja (pa,pc) nueva en el menú) no se puede separar
    separables = len({fronteras[f] for f in fases}) == len(fases) and all(fronteras[f] for f in fases)

    # ---- valores y cuentas por dirección (el -d unimp es de toda la corrida)
    dirs: dict[str, dict] = {}
    with (carpeta / "vm/qemu.log").open(errors="replace") as f:
        for ln in f:
            m = RE_ACCESO.match(ln)
            if not m:
                continue
            reg, op, sz, pa, rval, wval = m.groups()
            d = dirs.setdefault(pa, {"reg": reg, "rd": 0, "wr": 0, "sz": [], "valores": {}})
            if int(sz) not in d["sz"]:
                d["sz"].append(int(sz))
            if op == "rd":
                d["rd"] += 1
                d["valores"][rval] = d["valores"].get(rval, 0) + 1
            else:
                d["wr"] += 1

    # ---- lectores por ventana (la traza es append-only: se corta por desplazamiento)
    cortes = [(0, fronteras[f]) for f in fases]
    lectores: dict[str, dict[str, dict[str, int]]] = {f: {} for f in fases}
    with (carpeta / "traza.txt").open(errors="replace") as f:
        pos = 0
        for ln in f:
            i = 0
            while i + 1 < len(cortes) and pos >= cortes[i][1]:
                i += 1
            m = RE_TRAZA.match(ln)
            if m:
                pa, pc = m.group(1), m.group(2)
                por_pc = lectores[fases[i]].setdefault(pa, {})
                por_pc[pc] = por_pc.get(pc, 0) + 1
            pos += len(ln)

    for pa, d in dirs.items():
        d["lector_pc"] = _suma(lectores, pa)
        d["lectores"] = {f: lectores[f].get(pa, {}) for f in fases} if separables else {}
        d["sz"] = sorted(d["sz"])
    ventanas = ({f: {"traza_bytes": fronteras[f],
                     "direcciones": len(lectores[f]),
                     "pares_pa_pc": sum(len(v) for v in lectores[f].values())}
                 for f in fases} if separables else {"todas": {"traza_bytes": max(fronteras.values()),
                                                               "direcciones": len({pa for f in lectores for pa in lectores[f]}),
                                                               "pares_pa_pc": sum(len(v) for f in lectores for v in lectores[f].values())}})
    return {"carpeta": str(carpeta), "resumen": {k: resumen.get(k) for k in
                                                 ("etiqueta", "veneno", "pantalla_s", "foto_s",
                                                  "klog", "ulog", "vigilante", "oops_pc")},
            "ventanas": ventanas, "direcciones": dirs}


def _suma(lectores: dict[str, dict[str, dict[str, int]]], pa: str) -> dict[str, int]:
    """Lectores de PA sumando todas las ventanas: `{pc: veces}`."""
    out: dict[str, int] = {}
    for f in lectores:
        for pc, n in lectores[f].get(pa, {}).items():
            out[pc] = out.get(pc, 0) + n
    return out


def resume(corridas: list[dict]) -> dict:
    """Una sola tabla por dirección con la unión de las corridas (la primera manda para el valor)."""
    total: dict[str, dict] = {}
    for c in corridas:
        for pa, d in c["direcciones"].items():
            t = total.setdefault(pa, {"reg": d["reg"], "rd": 0, "wr": 0, "sz": set(),
                                      "valores": {}, "lectores": {}, "lector_pc": {}})
            t["rd"] += d["rd"]
            t["wr"] += d["wr"]
            t["sz"] |= set(d["sz"])
            for v, n in d["valores"].items():
                t["valores"][v] = t["valores"].get(v, 0) + n
            for f, pcs in (d["lectores"] or {}).items():
                por = t["lectores"].setdefault(f, {})
                for pc, n in pcs.items():
                    por[pc] = por.get(pc, 0) + n
            for pc, n in (d.get("lector_pc") or {}).items():
                t["lector_pc"][pc] = t["lector_pc"].get(pc, 0) + n
    for t in total.values():
        t["sz"] = sorted(t["sz"])
    leidas = {pa: t for pa, t in total.items() if t["rd"]}
    cero = sorted(pa for pa, t in leidas.items()
                  if set(t["valores"]) == {"0"} and t["wr"] == 0)
    eco = sorted(pa for pa, t in leidas.items() if set(t["valores"]) == {"0"} and t["wr"] > 0)
    con_valor = sorted(pa for pa, t in leidas.items() if set(t["valores"]) != {"0"})
    solo_escritura = sorted(pa for pa, t in total.items() if not t["rd"])
    return {"ventanas": corridas[0]["ventanas"],
            "corridas": [c["carpeta"] for c in corridas],
            "recuento": {"direcciones": len(total),
                         "leidas": len(leidas),
                         "lee_cero_sin_escribir": len(cero),
                         "lee_cero_tras_escribir": len(eco),
                         "lee_valor_no_cero": len(con_valor),
                         "solo_escritura": len(solo_escritura)},
            "lee_cero_sin_escribir": {pa: {"rd": total[pa]["rd"], "sz": total[pa]["sz"],
                                           "lector_pc": total[pa].get("lector_pc", {}),
                                           "lectores": total[pa]["lectores"]} for pa in cero},
            # sólo las que se leen: las 22 716 de sólo escritura no tienen valor que decidir y
            # engordarían el fichero 25 veces (su recuento está arriba).
            "direcciones": {pa: total[pa] for pa in total if total[pa]["rd"]}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpetas", type=Path, nargs="+")
    ap.add_argument("--salida", type=Path, required=True)
    x = ap.parse_args()
    corridas = [lee_carpeta(c) for c in x.carpetas]
    datos = resume(corridas)
    x.salida.parent.mkdir(parents=True, exist_ok=True)
    x.salida.write_text(json.dumps(datos, indent=1, ensure_ascii=False, sort_keys=True))
    r = datos["recuento"]
    print(f"{x.salida}: {r['direcciones']} direcciones, {r['leidas']} leídas, "
          f"{r['lee_cero_sin_escribir']} leídas como 0 sin escribirse, "
          f"{r['lee_cero_tras_escribir']} 0 tras escribir, {r['lee_valor_no_cero']} con valor, "
          f"{r['solo_escritura']} sólo escritura")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
