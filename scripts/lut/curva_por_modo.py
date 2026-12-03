#!/usr/bin/env python3
"""Curva por modo (G123/G124): el look en vídeo va sobre otra gamma, así que necesita su propia curva.

La cadena aplica `T(gamma(x))`: la gamma de fábrica la elige el firmware por modo (`gamma[bd9·2+bd6]`: `bd9` = modo 0…6, `bd6` = 0 foto / 1 vídeo)
y después va nuestra curva de 1024 códigos, que era la misma para los dos. Las gammas de foto y vídeo **no** son iguales (medido: hasta 174
niveles de 1023 en el modo 5; el modo 2 no tiene tabla de vídeo), así que la misma `T` da un color distinto en vídeo y en la vista en vivo.

La curva compensada es `T_v(y) = T(R_m(y))` con `R_m(y) = g_foto(g_vídeo⁻¹(y))`: `R_m` solo depende del modo, así que se hornea una vez (7
tablas de 1024 u16) y la cámara solo tiene que componer `T_v` cuando cambia el look, no por foto.

uso: curva_por_modo.py [--looks id,…] [--json analysis/lut/g97/curva_por_modo.json]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut")]
import sosang_a6000 as S
import tono_post as T

AD = ROOT / "analysis/lut/g97/adaptador.json"
SALIDA = ROOT / "analysis/lut/g97/curva_por_modo.json"
MODOS = 7
DEFECTO = ["fuji_sim_astia", "fuji_sim_classic_chrome", "fuji_sim_classic_neg", "fuji_sim_pro_neg", "fuji_sim_velvia",
           "kodak_portra_400", "kodak_ektar_100", "kodak_vision3_500t"]
IDN = np.arange(1024, dtype=np.uint16)


def remap(img: bytes, modo: int) -> np.ndarray | None:
    """`R_m(y) = g_foto(g_vídeo⁻¹(y))` (1024 u16). None si el modo no tiene gamma de vídeo (el firmware no cambia nada)."""
    g_foto, g_video = T.emula(img, modo, IDN, foto=0), T.emula(img, modo, IDN, foto=1)
    if np.array_equal(g_foto, g_video):
        return None
    inv = np.interp(np.arange(1024), g_video, np.arange(len(g_video)))
    return np.clip(np.round(np.interp(inv, np.arange(len(g_foto)), g_foto)), 0, 1023).astype(np.uint16)


def compensa(r: np.ndarray, curva: np.ndarray) -> np.ndarray:
    """`T_v(y) = T(R_m(y))` sobre la tabla de 1024 códigos."""
    return np.clip(curva[np.asarray(r, int) % 1024], 0, 1023).astype(np.uint16)


def curva(img: bytes, cat: dict, ad: dict, lid: str) -> np.ndarray:
    o = S.objetivo(cat[lid], ad)
    return T.curva_post(S._con_t(o, S.t_grises(o)))


def main() -> int:
    a = sys.argv[1:]
    ids = a[a.index("--looks") + 1].split(",") if "--looks" in a else DEFECTO
    salida = Path(a[a.index("--json") + 1]) if "--json" in a else SALIDA
    img = T.BIN.read_bytes()
    cat = {l["id"]: l for l in S.catalogo()}
    ad = json.loads(AD.read_text())
    rem = [remap(img, m) for m in range(MODOS)]
    print("modo con tabla de vídeo: " + ", ".join(str(m) for m in range(MODOS) if rem[m] is not None), flush=True)
    out = {"modos": MODOS, "con_video": [m for m in range(MODOS) if rem[m] is not None], "remap": {}, "looks": {}}
    for m in range(MODOS):
        if rem[m] is not None:
            out["remap"][str(m)] = rem[m].tolist()
    for lid in ids:
        t = curva(img, cat, ad, lid)
        d = {}
        for m in range(MODOS):
            con = T.emula(img, m, t, foto=0)                 # referencia: la foto del MISMO modo
            sin = T.emula(img, m, t, foto=1)
            if rem[m] is None:
                d[str(m)] = {"deriva": 0, "compensado": 0}
                continue
            comp = T.emula(img, m, compensa(rem[m], t), foto=1, be1=9)
            d[str(m)] = {"deriva": int(np.abs(con - sin).max()), "compensado": int(np.abs(con - comp).max())}
        out["looks"][lid] = d
        print(lid, json.dumps({m: (v["deriva"], v["compensado"]) for m, v in d.items()}), flush=True)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(out, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    peor = lambda k: max(v[k] for l in out["looks"].values() for v in l.values())
    print(f"\npeor deriva {peor('deriva')} / peor compensado con tabla {peor('compensado')} niveles de 1023;"
          " el mecanismo que va en el parche (bd6 = 0) da 0 por construcción", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
