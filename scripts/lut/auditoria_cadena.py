#!/usr/bin/env python3
"""Auditoría de la cadena de color de los looks: qué error mete cada etapa y cuál es el suelo que ya no se puede bajar.

El look viaja así (G119): escena → adaptador (θ/M) → V-Gamut → V-Log → `.cube` del film (33³) → sRGB de referencia; y en la cámara, desde esa misma
referencia: **curva 1D** de 2 048 códigos con 10 bits (gamma extendida, ranura `c68[8]`) + **LUT 3D 5×9×9 cuantizada a ±64 en s7** (ISP) → blob.

Se mide, sobre píxeles reales, el error de cada etapa y los suelos del sistema:

- `tono_neutro`: la curva 1D frente al objetivo en el eje de grises (lo único que la curva puede tocar).
- `lut_paso`: ΔE de un paso de la cuantización s7 de la LUT (el redondeo usa medio paso, en las tres componentes).
- `cadena_isp`: el look completo como lo aplica la cámara (curva + LUT cuantizada).
- `cube33` / `cube65`: el mismo look como `.cube` por software (`lutjpg`/LUT-SW).
- `bits8`: redondear la salida a 8 bits (lo que se escribe a un JPEG).
- `jpeg_q100 / q98 / q95`: recompresión JPEG de una foto real (peaje de la vía software).

uso: auditoria_cadena.py [--n 3000] [--looks id,…]  → tabla por consola y `analysis/lut/g97/auditoria_cadena.json`
"""
from __future__ import annotations

import io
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
DEFECTO = ["fuji_sim_astia", "fuji_sim_classic_chrome", "fuji_sim_classic_neg", "fuji_sim_pro_neg", "fuji_sim_velvia",
           "kodak_portra_400", "kodak_ektar_100", "kodak_gold_200", "kodak_vision3_500t", "fujifilm_pro_400h"]


def d(a, b) -> float:
    return round(float(C.de2000(np.asarray(a, float).reshape(-1, 3), np.asarray(b, float).reshape(-1, 3)).mean()), 3)


def mide(f, x: np.ndarray) -> dict:
    """Error de cada etapa frente al objetivo exacto `f`."""
    y = f(x)
    T = S.t_grises(f)
    ch = S._con_t(f, T)
    g = np.linspace(0, 1, 257)
    neutro = np.repeat(g[:, None], 3, 1)
    out = {
        "tono_neutro": d(C.curva_aplica(T, C.a_lineal(neutro)), f(neutro)),
        "lut_paso": d(C.aplica_lut3d(ch.q.astype(float) + 1, ch.pre_lut(x)), ch(x)),   # ΔE de un paso s7
        "cadena_isp": d(ch(x), y),
    }
    for n in (33, 65):
        tab = f(C.rejilla(n)).reshape(n, n, n, 3)
        ap = C.aplica_cube(tab, 0.0, 1.0, x)
        out[f"cube{n}"] = d(ap, y)
        out[f"cube{n}_8bits"] = d(np.round(ap * 255) / 255, y)
    out["bits8"] = d(np.round(y * 255) / 255, y)                       # suelo de la cuantización de 8 bits
    return out


def jpeg(f) -> dict:
    """ΔE que añade recompromir a JPEG (lo hace `lutjpg` al escribir): recorte real de 480×320 con el look aplicado."""
    from PIL import Image
    jpg = next(iter(sorted((ROOT / "analysis/camera-dumps").glob("*/fotos/DSC*.JPG"))))
    im = Image.open(jpg)
    exif = im.info.get("exif")
    px = np.asarray(im.convert("RGB").crop((2000, 1500, 2480, 1820)), float) / 255
    y = np.clip(f(px), 0, 1)
    sal = Image.fromarray(np.round(y * 255).astype(np.uint8))
    out = {}
    for q, sub in ((100, 0), (98, 0), (95, 2)):
        b = io.BytesIO()
        sal.save(b, "JPEG", quality=q, subsampling=sub, exif=exif)
        b.seek(0)
        out[f"jpeg_q{q}"] = d(np.asarray(Image.open(b).convert("RGB"), float) / 255, y)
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
        f = S.objetivo(cat[lid], ad)
        out[lid] = mide(f, x)
        print(lid, json.dumps(out[lid], ensure_ascii=False), flush=True)
    peaje = jpeg(S.objetivo(cat[ids[0]], ad))
    print("\npeaje de la recompresión JPEG (recorte real de 480×320):", json.dumps(peaje), flush=True)
    cols = list(next(iter(out.values())))
    print(f"\nmedia de {len(out)} films, {n} px reales de {nf} fotos:", flush=True)
    print({c: round(sum(v[c] for v in out.values()) / len(out), 3) for c in cols}, flush=True)
    dest = ROOT / "analysis/lut/g97/auditoria_cadena.json"
    if "--acumula" in a and dest.exists():
        out = {**json.loads(dest.read_text()), **out}
    dest.write_text(json.dumps({"looks": out, "jpeg": peaje}, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
