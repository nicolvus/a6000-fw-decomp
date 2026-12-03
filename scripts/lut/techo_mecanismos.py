#!/usr/bin/env python3
"""¿Qué mecanismo puede acercarse más al film original? — techo medido de cada vía.

Mismo objetivo (el film original, tal como lo ve `sosang_a6000.objetivo`) y mismas muestras (píxeles reales de la cámara), se busca el **mejor ajuste
posible** dentro de los grados de libertad de cada mecanismo y se mide el ΔE2000 resultante. Es una cota inferior del error de cada vía, no la calidad
de sus looks empaquetados:

- `lut5x9x9+curva`: lo que lleva el CFW (LUT 3D 5×9×9 en el ISP + curva 1D de 1024). El look ya construido se mide aparte (`cfw_real`, de
  `analysis/lut/g97/fidelidad.json`).
- `cube33`: un `.cube` de 33³ aplicado por software (la vía de JPEGCAM/LutEngine y de `lutjpg`): error de resolución del propio cubo.
- `matriz3x3+curva`: lo que puede hacer JPEGCAM por la vía nativa (matriz RGB «advMatrix» + curva de la gamma extendida).
- `wb+sat+curva`: lo que puede hacer RecipeLab (estilo + saturación + balance de blancos + contraste), sin color por tono.
- `curva`: solo contraste, como suelo de referencia.

uso: techo_mecanismos.py [--looks id,…] [--n 4000] [--acumula]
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
import film_reajuste as R
import sosang_a6000 as S

AD = ROOT / "analysis/lut/g97/adaptador.json"
FIDELIDAD = ROOT / "analysis/lut/g97/fidelidad.json"
NODOS = 4                      # nodos internos de la curva 1D libre (0 y 1 fijos)
DEFECTO = ["kodak_portra_400", "kodak_ektar_100", "kodak_gold_200", "kodak_vision3_500t", "fujifilm_pro_400h", "fujifilm_velvia_100"]


def curva(z: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Curva 1D monótona por interpolación de `NODOS` internos; `p` son sus incrementos (siempre ≥ 0)."""
    inc = np.abs(p) + 1e-6
    t = np.concatenate([[0.0], np.cumsum(inc) / np.sum(inc)])
    return np.interp(z, np.linspace(0, 1, len(t)), t)


def _nm(coste, p0, iters: int = 3000):
    return minimize(coste, p0, method="Nelder-Mead", options={"maxiter": iters, "xatol": 1e-4, "fatol": 1e-5})


def techo(f, x: np.ndarray, tipo: str) -> float:
    """ΔE2000 medio del mejor ajuste posible de `tipo` al objetivo `f`, sobre las muestras `x`.

    Alterna el ajuste lineal (matriz, exacto por mínimos cuadrados) con el de la curva 1D (Nelder-Mead), que es como se ajusta de verdad un look: sin
    esto el optimizador se queda en un óptimo malo y el techo sale peor de lo que el mecanismo permite.
    """
    y = f(x)
    curva_p = np.full(NODOS, 1.0 / NODOS)

    if tipo == "curva":
        coste = lambda p: float(C.de2000(curva(x, p), y).mean())
        return round(float(_nm(coste, curva_p).fun), 3)

    if tipo == "matriz3x3+curva":
        # la matriz va ANTES de la gamma (lineal), como en el ISP; la curva 1D después
        def aplica(m, p):
            return curva(C.de_lineal(np.clip(C.a_lineal(x) @ m.T, 0, 1)), p)

        m = np.linalg.lstsq(C.a_lineal(x), C.a_lineal(np.clip(y, 0, 1)), rcond=None)[0].T
        for _ in range(2):
            curva_p = _nm(lambda p, mm=m: float(C.de2000(aplica(mm, p), y).mean()), curva_p).x   # mm: ata la matriz de esta vuelta
            z = C.de_lineal(np.clip(C.a_lineal(x) @ m.T, 0, 1))
            m = np.linalg.lstsq(C.a_lineal(x), C.a_lineal(np.clip(curva(z, curva_p), 0, 1)), rcond=None)[0].T
        return round(float(C.de2000(aplica(m, curva_p), y).mean()), 3)

    # wb+sat+curva: solo ganancias de R y B, una saturación global y la curva
    def coste_wb(p):
        z = np.clip(x * np.array([1.0 + p[0], 1.0, 1.0 + p[1]]), 0, 1)
        m = z.mean(-1, keepdims=True)
        return float(C.de2000(curva(np.clip(m + (1.0 + p[2]) * (z - m), 0, 1), p[3:]), y).mean())

    return round(float(_nm(coste_wb, np.concatenate([[0.0, 0.0, 0.0], curva_p])).fun), 3)


def techo_cube(f, x: np.ndarray, n: int = 33) -> float:
    """Techo del `.cube` completo por software: se muestrea el objetivo en una rejilla n³ y se interpola. No es un look que exista: es el error de
    resolución del propio cubo."""
    tab = f(C.rejilla(n)).reshape(n, n, n, 3)
    return round(float(C.de2000(C.aplica_cube(tab, 0.0, 1.0, x), f(x)).mean()), 3)


def techo_lut(f, x: np.ndarray) -> float:
    """Techo de la vía del CFW: curva 1D del neutro + LUT 5×9×9 ajustada en ΔE2000 (mismo procedimiento que `sosang_a6000`)."""
    ch = S._con_t(f, S.t_grises(f))
    return round(float(C.de2000(ch(x), f(x)).mean()), 3)


def main() -> int:
    a = sys.argv[1:]
    n = int(a[a.index("--n") + 1]) if "--n" in a else 4000
    ids = a[a.index("--looks") + 1].split(",") if "--looks" in a else None
    ad = json.loads(AD.read_text())
    cat = {l["id"]: l for l in S.catalogo()}
    x, nf = R.pixeles(n, 11)
    real = json.loads(FIDELIDAD.read_text())["looks"] if FIDELIDAD.exists() else {}
    out = {}
    for lid in ids or [i for i in cat if i.startswith("fuji_sim")] + DEFECTO:
        if lid not in cat:
            print(f"?? {lid}", flush=True)
            continue
        f = S.objetivo(cat[lid], ad)
        fila = {"cfw_real": (real.get(lid) or {}).get("de_camara"), "lut5x9x9+curva": techo_lut(f, x), "cube33": techo_cube(f, x)}
        for tipo in ("matriz3x3+curva", "wb+sat+curva", "curva"):
            fila[tipo] = techo(f, x, tipo)
        out[lid] = fila
        print(lid, json.dumps(fila, ensure_ascii=False), flush=True)
    print(f"\n{len(out)} looks, {nf} fotos, {n} muestras", flush=True)
    dest = ROOT / "analysis/lut/g97/techo_mecanismos.json"
    if "--acumula" in a and dest.exists():                      # varias pasadas por looks sin perder las anteriores
        out = {**json.loads(dest.read_text()), **out}
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
