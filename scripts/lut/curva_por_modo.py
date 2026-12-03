#!/usr/bin/env python3
"""Curva por modo (G123): el look en vídeo va sobre otra gamma, así que necesita su propia curva.

La cadena aplica `T(gamma(x))`: la gamma de fábrica la elige el firmware por modo (`gamma[bd9·2+bd6]`, 7 modos × foto/vídeo) y después va nuestra curva de
1024 códigos. En foto y en vídeo la gamma **difiere** (medido: hasta 31 niveles de 1023 en el modo Estándar), así que la misma `T` da un color distinto
en vídeo. La curva compensada es la que deja el mismo resultado sobre la gamma de vídeo:

    T_v(y) = T( g_foto( g_video⁻¹ (y) ) )

Este script la calcula, mide el ΔE en vídeo antes y después (sobre píxeles reales) y deja el JSON.

uso: curva_por_modo.py [--looks id,…] [--modo 0]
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
DEFECTO = ["fuji_sim_astia", "fuji_sim_classic_chrome", "fuji_sim_classic_neg", "fuji_sim_pro_neg", "fuji_sim_velvia",
           "kodak_portra_400", "kodak_ektar_100", "kodak_vision3_500t"]


def compensa(g_foto: np.ndarray, g_video: np.ndarray, curva: np.ndarray) -> np.ndarray:
    """`T_v(y) = T(g_foto(g_video⁻¹(y)))` sobre la tabla de 1024 códigos; g_* son las curvas de 512 que da `tono_post.emula`."""
    inv = np.interp(np.arange(1024), g_video, np.arange(len(g_video)))
    return np.clip(np.round(np.interp(g_foto[np.clip(np.round(inv).astype(int), 0, len(g_foto) - 1)], np.arange(1024), curva / 1023.0) * 1023),
                   0, 1023).astype(np.uint16)


def main() -> int:
    a = sys.argv[1:]
    modo = int(a[a.index("--modo") + 1]) if "--modo" in a else 0
    ids = a[a.index("--looks") + 1].split(",") if "--looks" in a else DEFECTO
    img = T.BIN.read_bytes()
    idn = np.arange(1024, dtype=np.uint16)
    g_foto, g_video = T.emula(img, 2 * modo, idn), T.emula(img, 2 * modo + 1, idn)      # gamma efectiva de cada modo (curva de 512)
    ad = json.loads(AD.read_text())
    cat = {l["id"]: l for l in S.catalogo()}
    out = {"modo": modo, "diferencia_gamma": {"max": int(np.abs(g_foto - g_video).max()),
                                              "media": round(float(np.abs(g_foto - g_video).mean()), 1)}, "looks": {}}
    for lid in ids:
        curva = T.curva_post(S._con_t(S.objetivo(cat[lid], ad), S.t_grises(S.objetivo(cat[lid], ad))))
        con = T.emula(img, 2 * modo, curva)                                             # foto: lo que hay
        sin = T.emula(img, 2 * modo + 1, curva)                                         # vídeo con la curva de foto
        tv = compensa(g_foto, g_video, curva)
        comp = T.emula(img, 2 * modo + 1, tv)                                           # vídeo con su curva
        out["looks"][lid] = {"deriva_video": int(np.abs(con - sin).max()),
                             "video_compensado": int(np.abs(con - comp).max()),
                             "deriva_media": round(float(np.abs(con - sin).mean()), 1),
                             "compensado_media": round(float(np.abs(con - comp).mean()), 1)}
        print(lid, json.dumps(out["looks"][lid], ensure_ascii=False), flush=True)
    print(f"\ngamma modo {modo}: foto vs vídeo, dif máx {out['diferencia_gamma']['max']} y media {out['diferencia_gamma']['media']} de 1023", flush=True)
    med = lambda k: round(sum(v[k] for v in out["looks"].values()) / len(out["looks"]), 1)
    print("media: deriva en vídeo " + str(med("deriva_media")) + " niveles · compensada " + str(med("compensado_media")), flush=True)
    (ROOT / "analysis/lut/g97/curva_por_modo.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
