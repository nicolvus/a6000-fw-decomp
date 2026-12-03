#!/usr/bin/env python3
"""¿Se puede bajar el error sin hardware nuevo? — co-optimizar la curva 1D y la LUT 5×9×9 (todo dentro de la cámara).

Hoy el reparto es secuencial: la curva `T` se fija como la respuesta del look en el eje neutro (`sosang_a6000.t_grises`) y **después** se ajusta la LUT al
residuo. Eso deja a la LUT parte del trabajo que la curva podría hacer mejor. Aquí se alterna: con la LUT fija se reoptimiza `T` (Nelder-Mead sobre
6 nodos internos, monótona) y con `T` fija se reajustan los 405 nodos, dos o tres vueltas. Todo lo que cambia son la tabla de 1 024 códigos y los 405
deltas s7 que ya se escriben en el firmware: no hace falta nada fuera de la cámara.

uso: coopt_curva_lut.py [--n 3000] [--looks id,…] [--vueltas 3]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut")]
import cube_a6000 as C
import sosang_a6000 as S
from film_reajuste import pixeles

AD = ROOT / "analysis/lut/g97/adaptador.json"
DEFECTO = ["fuji_sim_astia", "fuji_sim_classic_chrome", "fuji_sim_classic_neg", "fuji_sim_pro_neg", "fuji_sim_velvia",
           "kodak_portra_400", "kodak_ektar_100", "kodak_gold_200", "kodak_vision3_500t", "fujifilm_pro_400h"]
NODOS = 6


def d(a, b) -> float:
    return round(float(C.de2000(a, b).mean()), 3)


def tabla(p: np.ndarray) -> np.ndarray:
    """Curva maestra a partir de los incrementos de sus nodos internos (siempre creciente)."""
    inc = np.abs(p) + 1e-6
    t = np.concatenate([[0.0], np.cumsum(inc) / np.sum(inc)])
    xs = np.linspace(0, 1, len(t))
    return C.curva_tabla(lambda l: np.interp(np.asarray(l, float), xs, t))


def cooptimiza(f, x: np.ndarray, vueltas: int = 3) -> dict:
    """Curva y LUT alternadas sobre los mismos 405 nodos y la misma tabla de 1 024 códigos."""
    ch = S._con_t(f, S.t_grises(f))                       # punto de partida: el reparto de hoy
    y = f(x)
    yu = C.rgb2ycc(y)
    p = np.full(NODOS, 1.0 / NODOS)
    base = d(ch(x), y)
    for _ in range(vueltas):
        # 1) con la LUT fija, la mejor curva 1D (Nelder-Mead sobre 6 nodos)
        def coste_T(q):
            ch.T = tabla(q)
            return float(C.de2000(ch(x), y).mean())

        p = minimize(coste_T, p, method="Nelder-Mead", options={"maxiter": 1500, "xatol": 1e-3, "fatol": 1e-4}).x
        ch.T = tabla(p)
        # 2) con la curva fija, reajustar los 405 nodos (mínimos cuadrados en ΔE del residual en YCC)
        u = C.rgb2ycc(ch.pre_lut(x))
        ch.q = C.a_unidades(C.ajusta_lut3d(u, yu - u))[0]
    return {"antes": base, "coopt": d(ch(x), y)}


def main() -> int:
    a = sys.argv[1:]
    n = int(a[a.index("--n") + 1]) if "--n" in a else 3000
    v = int(a[a.index("--vueltas") + 1]) if "--vueltas" in a else 3
    ids = a[a.index("--looks") + 1].split(",") if "--looks" in a else DEFECTO
    ad = json.loads(AD.read_text())
    cat = {l["id"]: l for l in S.catalogo()}
    x, nf = pixeles(n, 11)
    out = {}
    for lid in ids:
        out[lid] = cooptimiza(S.objetivo(cat[lid], ad), x, v)
        print(lid, json.dumps(out[lid], ensure_ascii=False), flush=True)
    print(f"\nmedia de {len(out)} films, {n} px reales de {nf} fotos:", flush=True)
    print({c: round(sum(w[c] for w in out.values()) / len(out), 3) for c in ("antes", "coopt")}, flush=True)
    dest = ROOT / "analysis/lut/g97/coopt_curva_lut.json"
    if "--acumula" in a and dest.exists():
        out = {**json.loads(dest.read_text()), **out}
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
