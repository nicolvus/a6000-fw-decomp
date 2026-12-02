#!/usr/bin/env python3
"""G119 — comprobación estática de que el look que aplica la cámara es la película: entrega (tabla 21 bits → ISP) y cadena (curva → LUT 5×9×9).

No ajusta nada: mide. Por look, (1) la tabla que sale del blob es la ajustada (`q` de `looks.npz`) y (2) el ΔE2000 de la cadena de la cámara
(curva 1D sobre el código de gamma + LUT 5×9×9 trilineal, `sosang_a6000.aplica_hw`) frente al render de la película sobre la escena del adaptador
(`objetivo`), sobre píxeles reales de la cámara y sobre colores sintéticos. `sin_T` del npz = sin curva (identidad guardada).
shortcut: la escena sale del adaptador (JPEG → escena), no del RAW: un error del adaptador entra en `de_camara`; medirlo necesita los ARW.
uso: film_fidelidad.py [--npz RUTA] [--jpeg FOTO …] [--json SALIDA]  → tabla y, si hay `luts/sosang`, el ΔE de la cadena.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts/gui")]
import avcam_dinamico as D  # type: ignore[import-not-found]  # scripts/gui no está en el path de mypy
import cube_a6000 as C
import lut_opt as O

NPZ = ROOT / "analysis/lut/g97/looks.npz"
ADAPTADOR = ROOT / "analysis/lut/g97/adaptador.json"
TOPE_DE, TOPE_P95 = 2.0, 6.0          # «se ve distinto»; el de la entrega es 0


def entrega(q: np.ndarray, img: bytes, perm: list[int]) -> np.ndarray:
    """La tabla que la cámara desempaqueta del blob «FILM» a partir de la ajustada (ida y vuelta por el empaquetador del ISP)."""
    return O.tabla_de_blob(D.empaqueta_21(C.empaqueta_hw(q, img), perm))


def pixeles(jpegs: list[Path], n: int = 8000) -> np.ndarray:
    """Píxeles reales de la cámara (JPEG del volcado: el render de la propia A6000)."""
    from PIL import Image
    x = np.concatenate([np.asarray(Image.open(f).convert("RGB").reduce(8), float).reshape(-1, 3) / 255 for f in jpegs])
    return x[np.random.default_rng(3).permutation(len(x))[:n]]


def cadenas(npz: Path, x: np.ndarray) -> dict[str, dict[str, Any]]:
    """{id: {entrega, de_camara, de_p95, tope}} de la tabla ajustada y, si están las películas, el ΔE de la cadena de la cámara frente a ellas."""
    S: Any = None
    looks: dict[str, dict[str, Any]] = {}
    if (ROOT / "luts/sosang/lista.tsv").exists() and ADAPTADOR.exists():
        import sosang_a6000 as S_alias
        S = S_alias
        ad = json.loads(ADAPTADOR.read_text())
        looks = {lk["id"]: lk for lk in S.catalogo()}
    z = np.load(npz)
    img = C.BIN.read_bytes()
    perm = list(struct.unpack_from("<405H", img, D.PERM - D.BASE))
    out: dict[str, dict[str, Any]] = {}
    for k, lid in enumerate(z["ids"]):
        q, T, con_t = z["q"][k], z["T"][k], str(z["curva"][k]) != "sin_T"
        ent = entrega(q, img, perm)
        r: dict[str, Any] = {"entrega": int(np.abs(ent.astype(int) - q).max()), "tope": int(np.sum((q == -64) | (q == 63))), "de_camara": None, "de_p95": None}
        if S is not None and str(lid) in looks:
            f = S.objetivo(looks[str(lid)], ad)
            e = C.de2000(f(x), S.aplica_hw({"q": ent, "T": T if con_t else None}, x))
            r |= {"de_camara": round(float(e.mean()), 2), "de_p95": round(float(np.percentile(e, 95)), 2)}
        out[str(lid)] = r
    return out


def main(npz: Path, jpegs: list[Path]) -> dict:
    x = pixeles(jpegs) if jpegs else np.random.default_rng(7).random((8000, 3))
    r = cadenas(npz, x)
    fallos = sorted(i for i, v in r.items() if v["entrega"] or (v["de_camara"] is not None and (v["de_camara"] > TOPE_DE or v["de_p95"] > TOPE_P95)))
    print(f"{'look':34s} entrega  ΔE camara   p95  nodos al tope")
    for i, v in r.items():
        de = "-" if v["de_camara"] is None else f"{v['de_camara']:9.2f}"
        p95 = "-" if v["de_p95"] is None else f"{v['de_p95']:5.2f}"
        print(f"{i[:34]:34s} {v['entrega']:7d} {de} {p95} {v['tope']:14d}")
    print(f"\nlooks: {len(r)} · entrega rota: {sum(1 for v in r.values() if v['entrega'])} · fuera de umbral (ΔE > {TOPE_DE} o p95 > {TOPE_P95}): {len(fallos)}")
    if fallos:
        print("fuera de umbral:", ", ".join(fallos))
    return {"pixeles": len(x), "looks": r, "fuera_de_umbral": fallos}


if __name__ == "__main__":
    a = sys.argv[1:]
    op = lambda k: a[a.index(k) + 1] if k in a else None
    npz = op("--npz")
    jp = [Path(p) for k, p in enumerate(a) if k and a[k - 1] == "--jpeg"] or sorted((ROOT / "analysis/camera-dumps").glob("*/*.jpg"))[:8]
    inf = main(Path(npz) if npz else NPZ, jp)
    salida = op("--json")
    if salida:
        Path(salida).write_text(json.dumps(inf, indent=1))
