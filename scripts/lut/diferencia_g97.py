#!/usr/bin/env python3
"""Separa los looks propios (G97) que se parecen demasiado, **sin cambiar de carácter**: cada uno se aleja de sus vecinos a lo largo de su propia diferencia.

Por qué se parecen: no es el hardware (la LUT 5×9×9 conserva las distancias: objetivo 0,6–1,2 ΔE frente a 0,5–1,3 en hardware). Ya son parecidos como objetivos, porque son películas
cercanas (Vision3 de Kodak, Eterna de Fujifilm…) pasadas por el mismo modelo.
Método (`pesos`): sobre una muestra de colores (al azar + píxeles reales de la A6000) se calculan las salidas Y_i de cada objetivo. Repetidamente, cada look con vecinos a menos de `MIN_DE`
se desplaza **lejos de la media de sus vecinos**: Y_i ← Y_i + α·(Y_i − media_vecinos). Todo es lineal, así que el resultado es una combinación afín de los objetivos originales,
f_i'(x) = Σ_j W_ij·f_j(x) con filas que suman 1, y se puede evaluar en cualquier color. Identidad: un look nunca se desplaza más de `TOPE` ΔE de su original (se congela al llegar) y solo se mueve
en la dirección que ya lo distinguía de los parecidos; los que no tienen vecinos cercanos no se tocan. Después se vuelve a ajustar T + LUT 5×9×9 a cada f_i'.
uso: diferencia_g97.py SALIDA [--fotos CARPETA_ARW] [--min-de 3.0] [--tope 4.0]  → SALIDA/looks.npz (mismo formato que G97, mismos ids), pesos.json, informe.json
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import cube_a6000 as C
import of6k_a6000 as O
import sosang_a6000 as S

MIN_DE, TOPE, ALFA, ITER = 3.0, 4.0, 0.35, 40


def de_pares(Y: np.ndarray) -> np.ndarray:
    n = len(Y)
    d = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            d[i, j] = d[j, i] = float(C.de2000(Y[i], Y[j]).mean())
    return d


def pesos(Y0: np.ndarray, min_de: float = MIN_DE, tope: float = TOPE, alfa: float = ALFA, it: int = ITER) -> np.ndarray:
    """Matriz W [n,n] (filas suman 1) tal que Y = clip(W·Y0) separa los looks cercanos. Y0: [n, M, 3] salidas de cada objetivo en M colores."""
    n = len(Y0)
    W = np.eye(n)
    libre = np.ones(n, bool)
    for _ in range(it):
        Y = np.clip(np.tensordot(W, Y0, 1), 0, 1)
        d = de_pares(Y)
        vec = (d < min_de) & ~np.eye(n, dtype=bool)
        if not vec.any():
            break
        nuevo = W.copy()
        for i in np.flatnonzero(vec.any(1) & libre):
            nuevo[i] = W[i] + alfa * (W[i] - W[vec[i]].mean(0))
            nuevo[i] /= nuevo[i].sum()                                         # sigue siendo una combinación afín
        Yn = np.clip(np.tensordot(nuevo, Y0, 1), 0, 1)
        for i in range(n):
            if libre[i] and not np.array_equal(nuevo[i], W[i]):
                if float(C.de2000(Yn[i], Y0[i]).mean()) > tope:
                    libre[i] = False                                           # llegó a su tope de identidad: se queda donde estaba
                    nuevo[i] = W[i]
        if np.array_equal(nuevo, W):
            break
        W = nuevo
    return W


def separa_bn(T_a: np.ndarray, T_b: np.ndarray, k: float = 2.0) -> tuple[np.ndarray, np.ndarray]:
    """Los B/N son solo curva T (1024 u16): cada una se aleja de la media de las dos, `k` veces su diferencia, y se deja monótona y en 0…1023."""
    m = (T_a.astype(float) + T_b.astype(float)) / 2
    f = lambda T: np.clip(np.maximum.accumulate(T.astype(float) + k * (T.astype(float) - m)), 0, 1023).astype(np.uint16)
    return f(T_a), f(T_b)


def _trabajo(a):
    ident, comb, foto = a                      # comb = [(id del look, peso)]; los objetivos se rehacen aquí (las funciones no viajan entre procesos)
    ad = json.loads((ROOT / "analysis/lut/g97/adaptador.json").read_text())
    cat = {lk["id"]: lk for lk in S.catalogo()}
    objs = [(w, S.objetivo(cat[i], ad)) for i, w in comb]
    return ident, O.ajusta_f(lambda x: np.clip(sum(w * f(x) for w, f in objs), 0, 1), foto)


def main(salida: Path, fotos: Path, min_de: float, tope: float) -> dict:
    import json as _j
    salida.mkdir(parents=True, exist_ok=True)
    ad = _j.loads((ROOT / "analysis/lut/g97/adaptador.json").read_text())
    cat = {lk["id"]: lk for lk in S.catalogo()}
    z = np.load(ROOT / "analysis/lut/g97/looks.npz")
    ids = [str(i) for i in z["ids"] if str(i) in cat]                      # los B/N son solo curva: no entran
    foto = S.pixeles(sorted(fotos.glob("*.ARW")))
    muestra = np.concatenate([np.random.default_rng(5).random((3000, 3)), foto[:3000]])
    objs = [S.objetivo(cat[i], ad) for i in ids]
    Y0 = np.stack([f(muestra) for f in objs])
    W = pesos(Y0, min_de, tope)
    cambian = [k for k in range(len(ids)) if not np.allclose(W[k], np.eye(len(ids))[k])]
    Y = np.clip(np.tensordot(W, Y0, 1), 0, 1)
    d0, d1 = de_pares(Y0), de_pares(Y)
    (salida / "pesos.json").write_text(_j.dumps({"ids": ids, "W": W.round(5).tolist()}))
    trabajos = [(ids[k], [(ids[j], float(W[k][j])) for j in np.flatnonzero(np.abs(W[k]) > 1e-6)], foto) for k in cambian]
    with ProcessPoolExecutor(2) as ex:
        res = dict(ex.map(_trabajo, trabajos))
    pos = {str(i): k for k, i in enumerate(z["ids"])}
    q, T, curva = z["q"].copy(), z["T"].copy(), z["curva"].copy()
    for ident, r in res.items():
        k = pos[ident]
        q[k], curva[k] = r["q"], r["curva"]
        T[k] = r["T"] if r["T"] is not None else np.arange(1024, dtype=np.uint16)
    np.savez_compressed(salida / "looks.npz", ids=z["ids"], nombres=z["nombres"], q=q, T=T, curva=curva)
    iu = np.triu_indices(len(ids), 1)
    inf = {"min_de": min_de, "tope": tope, "n_looks": len(ids), "n_modificados": len(cambian),
           "pares_bajo_1_5": {"antes": int((d0[iu] < 1.5).sum()), "despues": int((d1[iu] < 1.5).sum())},
           "pares_bajo_min_de": {"antes": int((d0[iu] < min_de).sum()), "despues": int((d1[iu] < min_de).sum())},
           "min_par": {"antes": round(float(d0[iu].min()), 2), "despues": round(float(d1[iu].min()), 2)},
           "deriva_de_identidad_de": {ids[k]: round(float(C.de2000(Y[k], Y0[k]).mean()), 2) for k in cambian},
           "ajuste_hw_de_medio": {i: round(r["de_medio"], 2) for i, r in res.items()}}
    (salida / "informe.json").write_text(_j.dumps(inf, indent=1, ensure_ascii=False))
    return inf


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    op = lambda k, d: a[a.index(k) + 1] if k in a else d
    print(json.dumps(main(Path(a[0]), Path(op("--fotos", "")), float(op("--min-de", MIN_DE)), float(op("--tope", TOPE))), indent=1, ensure_ascii=False))
