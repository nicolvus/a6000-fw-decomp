#!/usr/bin/env python3
"""FILM-5 — películas B/N como **curva 1D** detrás de la gamma (la LUT no sirve: con croma 0 no hay ΔC que mover).

Tres looks: `bn_acros` (medido del LUT oficial de Fujifilm `FLog2C_to_ACROS_VLog.cube`), y `bn_trix400` / `bn_hp5` (modelo paramétrico:
S con negro levantado y hombro comprimido, resumen de descripciones publicadas — no densitometría, igual que G96). La curva se entrega en
la misma tabla de 1 024 u16 que usa `film_patch` (`c68[8]`, tras la gamma) y la LUT del look va a **ceros** (identidad): todo el look es tono.
El monocromo lo aporta el ajuste nativo (estilo B/N de Sony, o el PP B&W con la matriz pancromática de MONO-1): la receta de estos ids deja
el estilo **sin tocar** (código 0), así que el B/N elegido se conserva.

uso: bn.py [--npz RUTA]  → añade los tres looks a `looks.npz` (idempotente) y mide el ΔE de la curva entregada frente al objetivo.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut")]
import cube_a6000 as C

NPZ = ROOT / "analysis/lut/g97/looks.npz"
ACROS = ROOT / "luts/vlog-alchemy/Fujifilm/FLog2C_to_ACROS_VLog.cube"
ADAPTADOR = ROOT / "analysis/lut/g97/adaptador.json"
Y709 = np.array([0.2126, 0.7152, 0.0722])
N = 1024


def _s(g, negro: float, blanco: float, k: float, pivote: float) -> np.ndarray:
    """Curva S logística normalizada a (negro…blanco): resumen de la curva característica de un negativo B/N."""
    s = lambda x: 1 / (1 + np.exp(-k * (x - pivote)))
    return negro + (blanco - negro) * (s(g) - s(0.0)) / (s(1.0) - s(0.0))


# Parámetros: Tri-X 400 = negativo contrastado de grano grueso; HP5 Plus = contraste medio con sombras abiertas.
MODELOS = {"bn_trix400": (0.020, 0.920, 8.0, 0.44), "bn_hp5": (0.035, 0.890, 5.5, 0.47)}


def acros() -> np.ndarray | None:
    """Objetivo del Acros medido del LUT oficial: gris de entrada → luminancia de salida (el LUT es monocromo exacto)."""
    if not ACROS.exists() or not ADAPTADOR.exists():
        return None
    import sosang_a6000 as S
    ad = json.loads(ADAPTADOR.read_text())
    tab, lo, hi = C.lee_cube(ACROS)
    g = np.linspace(0, 1, 257)
    x = np.repeat(g[:, None], 3, 1)
    y = np.clip(C.aplica_cube(tab, lo, hi, np.clip(S.vlog(S.escena(ad, x) @ S.XYZ_VGAMUT.T), 0, 1)), 0, 1)
    return np.stack([g, y @ Y709], 1)


def objetivo(lid: str):
    """f(g) = luminancia de salida para una entrada de gris g (0…1)."""
    if lid == "bn_acros":
        a = acros()
        if a is None:
            raise FileNotFoundError(ACROS)
        return lambda g: np.interp(g, a[:, 0], np.maximum.accumulate(a[:, 1]))
    negro, blanco, k, pivote = MODELOS[lid]
    return lambda g: _s(np.asarray(g, float), negro, blanco, k, pivote)


def curva(lid: str) -> np.ndarray:
    """1024 u16 como la tabla del hardware: T[i] = objetivo(i/1023)·1023."""
    return np.clip(np.round(objetivo(lid)(np.arange(N) / (N - 1)) * (N - 1)), 0, N - 1).astype(np.uint16)


def amplia(npz: Path, ids: list[str]) -> dict:
    """Añade (o reemplaza) los looks B/N en el npz: tabla a ceros (identidad) y curva propia."""
    z = np.load(npz)
    nombres = {"bn_trix400": "Tri-X 400", "bn_hp5": "HP5 Plus", "bn_acros": "Acros"}
    orden = [str(i) for i in z["ids"]]
    q, T, cur, ids_out = [list(z["q"])], [list(z["T"])], [list(z["curva"])], orden
    for lid in ids:
        i = orden.index(lid)                                    # idempotente: por id, no por nombre de curva
        nueva_t, nuevo_q = curva(lid), np.zeros((405, 3), np.int8)
        if i >= 0:
            q[0][i], T[0][i], cur[0][i] = nuevo_q, nueva_t, "T_grises"
        else:
            q[0].append(nuevo_q)
            T[0].append(nueva_t)
            cur[0].append("T_grises")
            ids_out.append(lid)
    nombre = [str(n) for n in z["nombres"]] + [nombres[i] for i in ids_out[len(z["ids"]):]]
    np.savez_compressed(npz, ids=np.array(ids_out), nombres=np.array(nombre), q=np.stack(q[0]), T=np.stack(T[0]), curva=np.array(cur[0]))
    return {"looks": len(ids_out), "bn": ids}


def mide(ids: list[str]) -> dict:
    """ΔE2000 de la curva **entregada** (aplicada como la cadena: interp sobre 1023) frente al objetivo, en 256 grises."""
    from lut_opt import lab
    out = {}
    for lid in ids:
        f, t = objetivo(lid), curva(lid)
        g = np.linspace(0, 1, 256)
        cam = np.interp(g * (N - 1), np.arange(N), t / (N - 1))
        rgb_o = np.repeat(f(g)[:, None], 3, 1)
        rgb_c = np.repeat(cam[:, None], 3, 1)
        e = C.de2000(rgb_o, rgb_c)
        L = lab(rgb_o)[:, 0]
        out[lid] = {"dE_medio": round(float(e.mean()), 4), "dE_max": round(float(e.max()), 4),
                    "L_negro": round(float(L[0]), 1), "L_medio": round(float(L[128]), 1), "L_blanco": round(float(L[-1]), 1),
                    "monotona": bool(np.all(np.diff(t.astype(int)) >= 0))}
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    npz = Path(a[a.index("--npz") + 1]) if "--npz" in a else NPZ
    ids = ["bn_trix400", "bn_hp5", "bn_acros"]
    print(json.dumps(amplia(npz, ids), indent=1, ensure_ascii=False), flush=True)
    print(json.dumps(mide(ids), indent=1, ensure_ascii=False))
