#!/usr/bin/env python3
"""OF — comparación de los looks propios (G97) con sus equivalentes de OpenFilm6K, tal como los pinta el hardware de la A6000 (T + LUT 5×9×9).

Dos medidas, las dos **sin cámara**:
1. Fidelidad al objetivo (ΔE2000 de la cadena hardware frente a su LUT de partida) por conjunto: dice cuál de las dos familias se deja representar mejor
   por 5×9×9 + T (no dice cuál «gusta más»).
2. Pares equivalentes (misma película): ΔE2000 entre los dos renders en las mismas fotos reales y hoja de contacto `par_<id>.jpg` (original | propio | OF) para
   juzgar a ojo. Los emparejamientos son por nombre de película, no verificados contra la emulsión real (`PARES`).
uso: of6k_compara.py DIR_OF DIR_G97 FOTO.ARW [FOTO.ARW…] SALIDA
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import cube_a6000 as C
import sosang_a6000 as S

# (id propio, id OF): misma película por nombre; el resto de OF (CS-800T, PX…, RC-400…) no tiene equivalente propio claro.
PARES = (("kodak_vision3_250d", "of_cv_250"), ("kodak_vision3_500t", "of_cv_500"), ("kodak_gold_200", "of_gd_200"),
         ("kodak_ultramax_400", "of_um_400"), ("kodak_portra_400", "of_pt_400"), ("fujifilm_c200", "of_cc_200"))


def render(npz, ident: str, x: np.ndarray) -> np.ndarray:
    k = [str(i) for i in npz["ids"]].index(ident)
    return S.aplica_hw({"T": None if str(npz["curva"][k]) == "sin_T" else npz["T"][k].astype(float), "q": npz["q"][k]}, x)


def fotos(arws: list[Path], paso: int = 6) -> list[np.ndarray]:
    import rawpy
    from PIL import Image
    out = []
    for a in arws:
        with rawpy.imread(str(a)) as r:
            out.append(np.asarray(Image.open(io.BytesIO(r.extract_thumb().data)).convert("RGB"), float)[::paso, ::paso] / 255)
    return out


def main(d_of: Path, d_g97: Path, arws: list[Path], salida: Path) -> dict:
    from PIL import Image
    salida.mkdir(parents=True, exist_ok=True)
    of, g = np.load(d_of / "looks.npz"), np.load(d_g97 / "looks.npz")
    imgs = fotos(arws)
    inf_of = json.loads((d_of / "informe.json").read_text())["looks"]
    inf_g = json.loads((d_g97 / "informe.json").read_text())["looks"]
    fid = {n: {"n": len(i), "de_medio": round(float(np.mean([v["de_medio"] for v in i.values()])), 3),
               "de_p95_medio": round(float(np.mean([v["de_p95"] for v in i.values()])), 3),
               "de_fotos_medio": round(float(np.mean([v["de_fotos"] for v in i.values()])), 3),
               "peor": max(i, key=lambda k: i[k]["de_medio"])} for n, i in (("propios_G97", inf_g), ("OpenFilm6K", inf_of))}
    pares = {}
    for pid, oid in PARES:
        if oid not in [str(i) for i in of["ids"]] or pid not in [str(i) for i in g["ids"]]:
            continue
        de, tiras = [], []
        for im in imgs:
            x = im.reshape(-1, 3)
            a, b = render(g, pid, x), render(of, oid, x)
            de.append(float(C.de2000(a, b).mean()))
            tiras.append(np.concatenate([im, a.reshape(im.shape), b.reshape(im.shape)], 1))
        Image.fromarray((np.clip(np.concatenate(tiras, 0), 0, 1) * 255 + .5).astype(np.uint8)).save(salida / f"par_{pid}__{oid}.jpg", quality=88)
        pares[f"{pid} / {oid}"] = {"de_entre_looks": round(float(np.mean(de)), 2), "max_foto": round(max(de), 2)}
    res = {"fidelidad_al_objetivo": fid, "pares": pares, "fotos": [a.name for a in arws]}
    (salida / "comparacion.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 4:
        sys.exit(__doc__)
    print(json.dumps(main(Path(a[0]), Path(a[1]), [Path(x) for x in a[2:-1]], Path(a[-1])), indent=1, ensure_ascii=False))
