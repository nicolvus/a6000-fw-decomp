#!/usr/bin/env python3
"""G119 — reajuste 1:1 de los looks de Film contra la película original, con la foto real como juez.

Por look se prueban varios repartos de etapa (curva 1D + LUT 5×9×9) sobre un conjunto de ajuste y se mide el ΔE2000 de la cadena de la cámara
frente al render de la película sobre tres conjuntos disjuntos: píxeles **reales** de la cámara, colores **plausibles** (croma ±0,12) y colores
**uniformes** (incluye los extremos). Se acepta el candidato solo si baja la media en foto y no empeora las otras dos por encima de la tolerancia;
si no, se conserva la tabla de partida.
shortcut: los píxeles reales son JPEG de la cámara (no RAW): el error del adaptador entra en la medida; medirlo por separado necesita los ARW.
uso: film_reajuste.py [--npz RUTA] [--salida RUTA.npz|--dir DIR] [--json RUTA.json] [--solo id,id] [--procesos N] [--esfuerzo normal|alto]
"""
from __future__ import annotations

import glob
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut")]
import cube_a6000 as C
import lut_opt as O
import sosang_a6000 as S

NPZ = ROOT / "analysis/lut/g97/looks.npz"
ADAPTADOR = ROOT / "analysis/lut/g97/adaptador.json"
N_AJUSTE, N_JUECES = 6000, 8000
TOL = 0.02          # empeoramiento admitido en plausible/uniforme, relativo


def pixeles(n: int, semilla: int) -> tuple[np.ndarray, int]:
    """Píxeles reales de la cámara (JPEG del volcado, los ilegibles se saltan)."""
    from PIL import Image
    xs = []
    for f in sorted(glob.glob(str(ROOT / "analysis/camera-dumps/*/*.jpg"))):
        try:
            xs.append(np.asarray(Image.open(f).convert("RGB").reduce(8), float).reshape(-1, 3) / 255)
        except OSError:              # JPEG truncado del volcado: se salta
            continue
    x = np.concatenate(xs)
    return x[np.random.default_rng(semilla).permutation(len(x))[:n]], len(xs)


def plausibles(n: int, semilla: int) -> np.ndarray:
    """Colores que una foto real contiene: croma ±0,12 en YCbCr."""
    r = np.random.default_rng(semilla)
    y, c = r.uniform(0.03, 0.97, (n, 1)), (r.random((n, 2)) * 2 - 1) * 0.12
    return np.clip(C.ycc2rgb(np.concatenate([y, c], 1)), 0, 1)


def conjuntos() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, int]:
    """(ajuste, foto, plausible, uniforme, nº de fotos)."""
    x, nf = pixeles(N_AJUSTE, 11)
    return x, pixeles(N_JUECES, 99)[0], plausibles(6000, 21), np.random.default_rng(7).random((6000, 3)), nf


def _con_t(f, T, foto, iters: int = 6, pasadas: int = 3) -> C.Cadena:
    """Cadena con la curva `T` (None = sin curva) y la LUT ajustada por encima, con más esfuerzo si se pide."""
    ch = C.Cadena(T=T)
    xt, w = O.muestras(foto=foto)
    ch.q = O.ajusta_de(ch.pre_lut(xt), f(xt), w, O.MODELO_DEFECTO, iters=iters, pasadas=pasadas)
    ch.rec = int(np.sum((ch.q == -64) | (ch.q == 63)))
    return ch


def t_p50(f) -> np.ndarray | None:
    """Curva tonal del look por la mediana del eje neutro (más robusta que la media ante el croma recortado)."""
    v = np.linspace(0, 1, 257)
    t = np.maximum.accumulate(f(np.repeat(v[:, None], 3, 1)).mean(1))
    return C.curva_tabla(lambda lin: np.interp(C.de_lineal(lin), v, t))


def candidatos(f, foto: np.ndarray, esfuerzo: str) -> dict:
    """Repartos de etapa: sin curva, curva del eje neutro y curva por intervalos; con esfuerzo alto además curva p50 y más iteraciones."""
    if esfuerzo == "alto":
        return {"sin_T": _con_t(f, None, foto, 10, 5), "T_grises": _con_t(f, S.t_grises(f), foto, 10, 5),
                "T_p50": _con_t(f, t_p50(f), foto, 10, 5),
                "T_intervalos": C.descompone(f, usa_M=False, usa_T=True, usa_L=True, foto=foto)}
    return {"sin_T": _con_t(f, None, foto), "T_grises": _con_t(f, S.t_grises(f), foto),
            "T_intervalos": C.descompone(f, usa_M=False, usa_T=True, usa_L=True, foto=foto)}


def mide(f, q, T, x) -> float:
    return float(C.de2000(f(x), S.aplica_hw({"q": q, "T": T}, x)).mean())


def _trabajo(args) -> dict:
    lid, ad, x_aj, x_f, x_p, x_u, actual, esfuerzo = args
    lk = next(x for x in S.catalogo() if x["id"] == lid)
    f = S.objetivo(lk, ad)
    base = {"q": actual["q"], "T": actual["T"]}
    antes = {"foto": mide(f, base["q"], base["T"], x_f), "plaus": mide(f, base["q"], base["T"], x_p), "unif": mide(f, base["q"], base["T"], x_u)}
    p95 = float(np.percentile(C.de2000(f(x_f), S.aplica_hw(base, x_f)), 95))
    mejor = {"look": lid, "curva": actual["curva"], "tope": int(actual["tope"]), "antes": {k: round(v, 3) for k, v in antes.items()},
             "despues": {k: round(v, 3) for k, v in antes.items()}, "p95": round(p95, 3), "gana": False}
    for nombre, ch in candidatos(f, x_aj, esfuerzo).items():
        T = None if nombre == "sin_T" else S.tono_post.curva_post(ch)
        m = {"foto": mide(f, ch.q, T, x_f), "plaus": mide(f, ch.q, T, x_p), "unif": mide(f, ch.q, T, x_u)}
        p = float(np.percentile(C.de2000(f(x_f), S.aplica_hw({"q": ch.q, "T": T}, x_f)), 95))
        ok = (m["foto"] < mejor["despues"]["foto"] - TOL and m["plaus"] <= antes["plaus"] * (1 + TOL)
              and m["unif"] <= antes["unif"] * (1 + TOL) and m["foto"] < antes["foto"] - TOL)
        if ok:
            mejor |= {"curva": nombre, "despues": {k: round(v, 3) for k, v in m.items()}, "p95": round(p, 3), "gana": True,
                      "tope": int(ch.rec), "q": ch.q, "T": T}
    return mejor


def main(npz: Path, salida: Path | None, directorio: Path | None, json_out: Path, procesos: int = 6, solo: list[str] | None = None,
         esfuerzo: str = "normal") -> dict:
    ad = json.loads(ADAPTADOR.read_text())
    z = np.load(npz)
    pos = {str(i): k for k, i in enumerate(z["ids"])}
    ids = [i for i in pos if not solo or i in solo]
    x_aj, x_f, x_p, x_u, nf = conjuntos()
    print(f"fotos {nf} · {len(ids)} looks · esfuerzo {esfuerzo} · {procesos} procesos", flush=True)
    trabajos = []
    for lid in ids:
        k = pos[lid]
        con_t = str(z["curva"][k]) != "sin_T"
        trabajos.append((lid, ad, x_aj, x_f, x_p, x_u, {"q": z["q"][k], "T": z["T"][k] if con_t else None, "curva": str(z["curva"][k]),
                                                       "tope": int(np.sum((z["q"][k] == -64) | (z["q"][k] == 63)))}, esfuerzo))
    with ProcessPoolExecutor(procesos) as ex:
        res = {r["look"]: r for r in ex.map(_trabajo, trabajos)}
    if salida is not None:
        q, T, curva = z["q"].copy(), z["T"].copy(), z["curva"].copy()
        for lid, r in res.items():
            if r["gana"]:
                k = pos[lid]
                q[k] = r["q"]
                T[k] = np.arange(1024, dtype=np.uint16) if r["T"] is None else r["T"]
                curva[k] = r["curva"]
        np.savez_compressed(salida, ids=z["ids"], nombres=z["nombres"], q=q, T=T, curva=curva)
    if directorio is not None:                       # un npz por look: lo que devuelve cada subagente sin tocar el árbol
        directorio.mkdir(parents=True, exist_ok=True)
        for lid, r in res.items():
            if r["gana"]:
                k = pos[lid]
                np.savez_compressed(directorio / f"{lid}.npz", id=np.array([lid]), q=r["q"][None, ...],
                                    T=np.array([np.arange(1024, dtype=np.uint16) if r["T"] is None else r["T"]]),
                                    curva=np.array([r["curva"]]))
    ganan = {k: v for k, v in res.items() if v["gana"]}
    media: dict[str, list[float]] = {et: [round(float(np.mean([v["antes"][et] for v in res.values()])), 3),
                                            round(float(np.mean([v["despues"][et] for v in res.values()])), 3)] for et in ("foto", "plaus", "unif")}
    informe: dict[str, Any] = {"fotos": nf, "esfuerzo": esfuerzo, "looks": len(ids), "mejorados": len(ganan), "media": media,
               "detalle": {k: {kk: vv for kk, vv in v.items() if kk not in ("q", "T")} for k, v in res.items()}}
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(informe, indent=1, ensure_ascii=False))
    for lid, v in sorted(res.items(), key=lambda kv: kv[1]["despues"]["foto"]):
        print(f"{lid[:32]:32s} {v['curva']:12s} foto {v['antes']['foto']:5.2f} -> {v['despues']['foto']:5.2f}  plaus {v['antes']['plaus']:5.2f} -> {v['despues']['plaus']:5.2f}"
              f"  unif {v['antes']['unif']:5.2f} -> {v['despues']['unif']:5.2f}  p95 {v['p95']:5.2f}  tope {v['tope']:4d} {'MEJORA' if v['gana'] else ''}", flush=True)
    print("\nmedia " + " · ".join(f"{et} {v[0]} -> {v[1]}" for et, v in media.items()) + f" · mejorados {len(ganan)}/{len(ids)}", flush=True)
    return informe


def _op(a: list[str], k: str) -> str | None:
    return a[a.index(k) + 1] if k in a else None


if __name__ == "__main__":
    a = sys.argv[1:]
    npz, sal, dia, js = _op(a, "--npz"), _op(a, "--salida"), _op(a, "--dir"), _op(a, "--json")
    main(Path(npz) if npz else NPZ, Path(sal) if sal else None, Path(dia) if dia else None,
         Path(js) if js else ROOT / "analysis/lut/g97/reajuste.json",
         int(_op(a, "--procesos") or 6), (_op(a, "--solo") or "").split(",") if _op(a, "--solo") else None, _op(a, "--esfuerzo") or "normal")
