#!/usr/bin/env python3
"""¿Se puede bajar de la rejilla 5×9×9 del ISP? — dos LUTs en serie, medido.

La LUT del ISP tiene 5 nodos de luma × 9 × 9 de croma y pasos de ±64 en s7: un solo paso de cuantización ya vale ~1,5 ΔE, así que el error del look
(0,6 ΔE) está pegado al techo del formato. Si la cadena de tono admite **dos** puntos de aplicación de LUT (hoy se usa `c68[8]`; quedan ranuras
libres y la curva de 512 pasa por ellas), componer dos 5×9×9 da más resolución efectiva. Esto mide cuánto se ganaría:

1. `una`: la LUT actual (ajuste en ΔE2000, cuantizada a s7).
2. `dos`: dos LUTs 5×9×9 en serie, ajustadas por descenso alternado sobre el residuo.
3. `dos_inf`: lo mismo sin cuantizar (techo de la idea).
4. `cube33`: referencia de lo que da un `.cube` por software (lo que ya se mide en G121).

uso: doble_lut.py [--n 3000] [--looks id,…] → tabla y `analysis/lut/g97/doble_lut.json`
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut")]
import cube_a6000 as C
import sosang_a6000 as S
from film_reajuste import pixeles

AD = ROOT / "analysis/lut/g97/adaptador.json"
DEFECTO = ["fuji_sim_astia", "fuji_sim_classic_neg", "fuji_sim_pro_neg", "fuji_sim_velvia", "kodak_portra_400",
           "kodak_ektar_100", "kodak_vision3_500t", "fujifilm_pro_400h"]


def d(a, b) -> float:
    return round(float(C.de2000(a, b).mean()), 3)


def aplica_norm(u: np.ndarray, delta: np.ndarray) -> np.ndarray:
    """LUT 5×9×9 con deltas normalizados (0…1) sobre códigos YCC `u` → códigos YCC."""
    idx, w = C.pesos(u)
    return u + np.einsum("mk,mkc->mc", w, delta[idx])


def aplica(u: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Una LUT 5×9×9 con deltas enteros s7 sobre códigos YCC `u` → códigos YCC."""
    return aplica_norm(u, np.asarray(q, float) * np.array([C.UY, C.UC, C.UC]))


def doble(f, x: np.ndarray) -> dict:
    """Compone dos LUTs en serie y mide: la actual (una), dos cuantizadas a s7 y el techo de las dos sin cuantizar."""
    ch = S._con_t(f, S.t_grises(f))                            # la actual: curva + una LUT
    y = f(x)
    u1 = C.rgb2ycc(ch.pre_lut(x))
    def paso(u, q):
        return np.clip(C.ycc2rgb(aplica(u, q)), 0, 1)
    s0 = paso(u1, np.zeros_like(ch.q))
    yu = C.rgb2ycc(y)                                           # el residual va en códigos YCC, el espacio donde suma la LUT
    q1 = C.a_unidades(C.ajusta_lut3d(u1, yu - C.rgb2ycc(s0)))[0]
    q2 = np.zeros_like(q1)
    for _ in range(3):                                          # alternar: q2 corrige lo que deja q1 y q1 se reajusta al residual final
        s1 = paso(u1, q1)
        u2 = C.rgb2ycc(s1)
        q2 = C.a_unidades(C.ajusta_lut3d(u2, yu - u2))[0]
        s2 = paso(u2, q2)
        q1 = C.a_unidades(C.ajusta_lut3d(u1, C.rgb2ycc(s2 + (yu - C.rgb2ycc(s2)) + (s1 - s2))))[0] if False else \
            C.a_unidades(C.ajusta_lut3d(u1, yu - C.rgb2ycc(s0) + (C.rgb2ycc(s1) - C.rgb2ycc(s2))))[0]
    out = {"una": d(ch(x), y), "dos": d(paso(C.rgb2ycc(paso(u1, q1)), q2), y)}
    # techo sin cuantizar: los mismos dos pasos con deltas en coma flotante
    d1 = C.ajusta_lut3d(u1, yu - C.rgb2ycc(s0))
    s1f = np.clip(C.ycc2rgb(aplica_norm(u1, d1)), 0, 1)
    d2 = C.ajusta_lut3d(C.rgb2ycc(s1f), yu - C.rgb2ycc(s1f))
    out["dos_inf"] = d(np.clip(C.ycc2rgb(aplica_norm(C.rgb2ycc(s1f), d2)), 0, 1), y)
    return out


def main() -> int:
    a = sys.argv[1:]
    n = int(a[a.index("--n") + 1]) if "--n" in a else 3000
    ids = a[a.index("--looks") + 1].split(",") if "--looks" in a else DEFECTO
    ad = json.loads(AD.read_text())
    cat = {l["id"]: l for l in S.catalogo()}
    x, nf = pixeles(n, 11)
    out = {}
    for lid in ids:
        out[lid] = doble(S.objetivo(cat[lid], ad), x)
        print(lid, json.dumps(out[lid], ensure_ascii=False), flush=True)
    print(f"\nmedia de {len(out)} films, {n} px reales de {nf} fotos:", flush=True)
    print({c: round(sum(v[c] for v in out.values() if v[c] is not None) / len(out), 3) for c in ("una", "dos", "dos_inf")}, flush=True)
    dest = ROOT / "analysis/lut/g97/doble_lut.json"
    if "--acumula" in a and dest.exists():
        out = {**json.loads(dest.read_text()), **out}
    dest.write_text(json.dumps(out, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
