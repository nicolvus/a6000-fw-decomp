#!/usr/bin/env python3
"""Compara la serie del eje ISO (12 puntos) con lo que predicen los bytes de `av-cam`.

Lee `build/emu434/<sesion>/serie-arranques/{puntos.json,resultados.json}` y escribe, al lado,
`analisis.json` y `analisis.md`.

El modelo de lo esperado sale de la decisión `0x437B061C` (bytes en
`build/emu435/aeiso/re/desensamblado.txt`):

    luz (Tv de la escena a ISO 100)  = el par del punto A + ISO AUTO + Min.SS Off
    suelo L (Tv mínimo)              = 0x0B08 (30 s, palanca 206) / 0x16F7 (1/125) / 0x19F7 (1/1000)
    rama 3 (luz >= L)                → Tv = luz,              Sv = 0x1000     (ISO 100)
    rama 4 (luz <  L)                → Tv = L,                Sv = luz + 0x1000 − L
    rama «ISO fijo» ([fp+0x31])      → Sv = Sv(código)        (y Tv del presupuesto)
    ventana de ISO del firmware      → 0x801 <= Sv <= 0x1800   (ISO 25 465 … 0,39)
    ganancia publicada               = 0x1000 − Sv             (en +0xEC; 0 = ISO 100)
    ISO del par                      = 100 · 2^(ganancia/256)

La `luz` de cada escena se **mide** (punto `*-auto-off`), no se supone: es la entrada del
modelo (`Tv = 0x1000 + 256·log2(k·L)` con `k = 113`, `reports/ae-m3-medida-escena-20261209.md` §4).

Uso:
    python3 scripts/emu_pruebas/ae_iso_analisis.py --sesion aeiso
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = RAIZ / "build/emu434"

SUELO = {"00": 0x0B08, "03": 0x16F7, "06": 0x19F7}     # palanca 206 / fila «Vel. mín. A»
TECHO = 0x1BF7                                         # 1/4000 (palanca 206)
SV_MIN = 0x1800                                        # 0x4383C7A8: techo de ganancia
SV_MAX = 0x801                                         # 0x4383C7C4: suelo de la ventana
ISO_TOPE = 100.0 * 2.0 ** ((0x1000 - SV_MAX) / 256.0)  # 25 465 (0x7FF de ganancia)


def iso_de_ganancia(g: int) -> float:
    return 100.0 * 2.0 ** (g / 256.0)


def sv_de_codigo(codigo: int) -> int:
    codigo = max(1, min(0x2C, codigo))
    return ((0x3B - codigo) << 8) // 3


def tv_a_segundos(tv: int) -> float:
    return 2.0 ** ((0x1000 - tv) / 256.0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sesion", default="aeiso")
    ap.add_argument("--luz-de", default=None,
                    help="sesión de la que se toma la luz de la escena si esta serie no trae el punto AUTO+Off")
    ap.add_argument("--cueva", default="4.34", choices=("4.34", "4.35"),
                    help="cueva de Min.SS de la NAND con la que se midió (cambia quién manda al tocar el techo de ISO)")
    a = ap.parse_args()
    carpeta = EMU / a.sesion / "serie-arranques"
    puntos = {p["nombre"]: p for p in json.loads((carpeta / "puntos.json").read_text())}
    filas = json.loads((carpeta / "resultados.json").read_text())

    # la luz de cada escena: el punto A + AUTO + Min.SS Off (rama 3, Sv = 0x1000)
    luz: dict[str, int] = {}
    for f in filas:
        p = puntos[f["punto"]]
        if p.get("iso") is None and p.get("minss") == "00" and f.get("pl_74"):
            escena = Path(p["escena"]).stem
            luz[escena] = f["pl_74"]

    if a.luz_de:
        otro = EMU / a.luz_de / "serie-arranques" / "analisis.json"
        if otro.is_file():
            for k, v in json.loads(otro.read_text()).get("luz", {}).items():
                luz.setdefault(k, int(v, 16))
    salida = {"sesion": a.sesion, "cueva": a.cueva, "iso_tope_ventana": round(ISO_TOPE, 1),
              "luz": {k: hex(v) for k, v in luz.items()}, "puntos": []}
    lineas = ["| Punto | escena | ISO | Min.SS | Tv medido | Tv esperado | ganancia (Sv) | ISO del par | ISO esperado | Ev100 | veredicto |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for f in filas:
        p = puntos[f["punto"]]
        escena = Path(p["escena"]).stem
        l = luz.get(escena)
        L = SUELO[p.get("minss", "00")]
        iso_fijo = p.get("iso")
        fila = {"punto": f["punto"], "escena": escena, "iso_pedido": iso_fijo,
                "minss": p.get("minss"), "pl_74": f.get("pl_74"), "pl_ec": f.get("pl_ec"),
                "pl_de": f.get("pl_de"), "pl_76": f.get("pl_76"),
                "iso": f.get("iso"), "ev100": f.get("ev100"),
                "iso_codigo": f.get("iso_codigo"), "fp_31": f.get("fp_31"),
                "fp_0c": f.get("fp_0c"), "error": f.get("error")}
        if not f.get("pl_74") or l is None:
            fila["veredicto"] = "NO_VERIFICADO (no publicó par)"
            salida["puntos"].append(fila)
            lineas.append(f"| `{f['punto']}` | {escena} | — | {p.get('minss')} | — | — | — | — | — | — | NO_VERIFICADO |")
            continue
        soltado = False
        if iso_fijo is None:
            ganancia_iso = max(0, L - l)          # rama 4: la que compensa el suelo
            pide_techo = ganancia_iso > 0x1000 - SV_MAX
        else:
            ganancia_iso = 0x1000 - sv_de_codigo(iso_fijo)
            pide_techo = sv_de_codigo(iso_fijo) <= SV_MAX
        if pide_techo and a.cueva == "4.34":
            # La cueva de la 4.34 compara el Sv con el suelo de la ventana (`0x4383C7C4` = 0x801)
            # y, al tocar el techo de ISO, **abandona L** (el fallo E2: `scripts/gui/min_ss_patch.py`
            # líneas 14-15 y `docs/PENDIENTES.md` F5-SHUTTER-A 6.ª sesión).  La 4.35 ya no lo hace.
            soltado = True
            if iso_fijo is None:
                ganancia_iso = 0          # sin suelo la luz manda: el par vuelve a ISO 100
        tv_esperado = l + ganancia_iso
        tv_esperado = max(tv_esperado, 0 if soltado else L)
        tv_esperado = min(max(tv_esperado, SUELO["00"]), TECHO)
        iso_esperado = min(iso_de_ganancia(ganancia_iso), ISO_TOPE)
        medida_ganancia = f["pl_ec"]
        desvio_tv = (f["pl_74"] or 0) - tv_esperado
        desvio_iso = (f["iso"] or 0) / iso_esperado
        ok = abs(desvio_tv) <= 2 and 0.995 <= desvio_iso <= 1.005
        fila.update({"luz": hex(l), "suelo": hex(L), "ganancia_esperada": ganancia_iso,
                     "suelo_soltado": soltado,
                     "tv_esperado": hex(tv_esperado), "iso_esperado": round(iso_esperado, 1),
                     "desvio_tv": desvio_tv, "cociente_iso": round(desvio_iso, 4)})
        # el techo de ISO de la ventana del firmware recorta el ISO fijo 25 600 → 25 465
        recorte = ""
        if iso_fijo is not None and iso_esperado < 25600:
            recorte = " (ventana 0x801 recorta 25 600 → 25 530)"
        if soltado and iso_fijo is None and L > l:
            recorte = " (cueva 4.34: al tocar el techo de ISO se suelta el suelo; E2)"
        fila["veredicto"] = ("COINCIDE" if ok else "DIFIERE") + recorte
        salida["puntos"].append(fila)
        lineas.append(
            f"| `{f['punto']}` | {escena} | {'AUTO' if iso_fijo is None else '25 600'} | "
            f"{p.get('minss')} | {hex(f['pl_74'])} ({tv_a_segundos(f['pl_74']):.4g} s) | "
            f"{hex(tv_esperado)} ({tv_a_segundos(tv_esperado):.4g} s) | "
            f"{hex(medida_ganancia)} → Sv {hex(f['pl_de'])} | {f['iso']:.0f} | {iso_esperado:.0f} | "
            f"{f['ev100']:.3f} | {'COINCIDE' if ok else 'DIFIERE'}{recorte} |")
    (carpeta / "analisis.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    (carpeta / "analisis.md").write_text("\n".join(lineas) + "\n")
    print("\n".join(lineas))
    print(f"\nluz por escena: {salida['luz']}  · techo de ISO de la ventana: {ISO_TOPE:.1f}")
    print(f"JSON: {carpeta / 'analisis.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
