#!/usr/bin/env python3
"""Aplica a una foto los looks de `bonyback1/sony-pmca-ricoh-mod` (Apache-2.0; clon en `references/external/sony-pmca-ricoh-mod`, commit f3b6645).

Dos familias, las dos sobre el JPEG Estándar de la cámara (dominio de pantalla, como `aplica_todos.py`):
  R01–R07  los 7 `.cube` del repo aplicados **tal cual** (el look ideal que el mod quiere reproducir).
  R08–R12  los 5 presets del mod como los programa en la cámara: curva gamma de 1024 puntos por canal y después matriz 3×3 Q10 (cada fila suma 1024), el modelo que usa su
           `decompose_cube.py` (gamma = luminancia de la diagonal neutra del cubo; matriz por mínimos cuadrados). Positive, Negative y McCurry salen de decomponer sus cubos
           (`GR3-P-V3`, `GR3-N-V3`, `Leica_SteveMcCurry`); los dos B/N usan las matrices y curvas filmicas fijas de `tools/generate_ricoh_hook.py`.
Límites: el desplazamiento de balance de blancos pre-ISP del mod (LB/CC; solo `retro-photo` lleva +2 de LB) y el orden real de sus etapas dentro del ISP de Sony no se modelan;
`R08–R12` es lo que el propio mod mide en su banco, no una medida en cámara.
uso: aplica_ricoh_mod.py SALIDA FOTO [FOTO…] [--ancho 2400]    → SALIDA/<foto>/R01_…jpg, hoja_Ricoh_mod.jpg
"""
from __future__ import annotations

import io
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
CLON = ROOT / "references/external/sony-pmca-ricoh-mod"
sys.path[:0] = [str(Path(__file__).parent), str(CLON)]
import cube_a6000 as C
from tools.color_bench.decompose_cube import decompose_cube

CUBOS = (("GR3-P-V3 Plady.cube", "GR3 Positive (Plady)"), ("GR3-N-V3 Plady.cube", "GR3 Negative (Plady)"), ("GR3-HiBW Plady.cube", "GR3 HiBW (Plady)"),
         ("kodak_kodachrome_25.cube", "Kodachrome 25"), ("kodak_kodachrome_64.cube", "Kodachrome 64"), ("kodak_kodachrome_64_generic.cube", "Kodachrome 64 generic"),
         ("Leica_SteveMcCurry.cube", "Leica Steve McCurry"))


def curva_filmica(slope: float, toe: int = 0, techo: int = 1023, centro: float = 0.5, ev: float = 0.0) -> np.ndarray:
    """Copia de `make_filmic_curve` de `tools/generate_ricoh_hook.py` (Apache-2.0, bonyback1)."""
    f = math.pow(2.0, ev)
    out = []
    for i in range(1024):
        t = min(1.0, max(0.0, i / 1023 * f))
        v = math.pow(t / centro, slope) * centro if t < centro else 1.0 - math.pow((1.0 - t) / (1.0 - centro), slope) * (1.0 - centro)
        out.append(max(0, min(1023, round(toe + v * (techo - toe)))))
    return np.array(out)


MAT_HCBW = np.array([[0x114, 0x279, 0x73]] * 3)
MAT_DAIDO = np.array([[0x271, 0x182, 0xD]] * 3)


def presets() -> list[tuple[str, np.ndarray, np.ndarray]]:
    """[(nombre, gamma_1024, matriz_q10)] en el orden R08…R12."""
    d = {k: decompose_cube(str(CLON / f)) for k, f in (("pos", "GR3-P-V3 Plady.cube"), ("neg", "GR3-N-V3 Plady.cube"), ("xpro", "Leica_SteveMcCurry.cube"))}
    return [("Ricoh Positive Film", np.array(d["pos"]["gamma_1024"]), np.array(d["pos"]["matrix_q10"])),
            ("Ricoh Negative Film", np.array(d["neg"]["gamma_1024"]), np.array(d["neg"]["matrix_q10"])),
            ("High Contrast B&W", curva_filmica(1.85), MAT_HCBW),
            ("Moriyama Daido", curva_filmica(2.38, ev=-0.33), MAT_DAIDO),
            ("Steve McCurry Kodachrome", np.array(d["xpro"]["gamma_1024"]), np.array(d["xpro"]["matrix_q10"]))]


def aplica_mod(g: np.ndarray, m: np.ndarray, x: np.ndarray) -> np.ndarray:
    gx = np.interp(np.clip(x, 0, 1) * 1023, np.arange(1024), g / 1023.0)
    return np.clip(gx @ (m / 1024.0).T, 0, 1)


def cargar(ruta: Path, ancho: int) -> Image.Image:
    if ruta.suffix.lower() == ".arw":
        import rawpy
        with rawpy.imread(str(ruta)) as r:
            im = Image.open(io.BytesIO(r.extract_thumb().data)).convert("RGB")
    else:
        im = Image.open(ruta).convert("RGB")
    return im.resize((ancho, round(im.height * ancho / im.width)), Image.LANCZOS) if im.width > ancho else im


def limpia(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9+]+", "_", s).strip("_")


def main(salida: Path, fotos: list[Path], ancho: int) -> None:
    looks = []
    for f, nombre in CUBOS:
        tab, lo, hi = C.lee_cube(CLON / f)
        looks.append((f"cubo {nombre}", lambda x, t=(tab, lo, hi): np.clip(C.aplica_cube(*t, np.clip(x, 0, 1)), 0, 1)))
    for nombre, g, m in presets():
        looks.append((f"mod {nombre}", lambda x, g=g, m=m: aplica_mod(g, m, x)))
    for foto in fotos:
        im = cargar(foto, ancho)
        x = np.asarray(im, np.float64).reshape(-1, 3) / 255
        d = salida / foto.stem
        d.mkdir(parents=True, exist_ok=True)
        hoja_i = [("0 Original", im)]
        for n, (nombre, f) in enumerate(looks, 1):
            y = np.concatenate([f(x[i:i + 1_000_000]) for i in range(0, len(x), 1_000_000)])
            r = Image.fromarray(np.clip(y * 255 + 0.5, 0, 255).astype(np.uint8).reshape(im.height, im.width, 3))
            r.save(d / f"R{n:02d}_{limpia(nombre)}.jpg", quality=92)
            hoja_i.append((f"R{n:02d} {nombre}", r))
            print(foto.name, n, nombre, flush=True)
        lado, cols = 480, 4
        h = round(im.height * lado / im.width)
        hoja = Image.new("RGB", (cols * lado, ((len(hoja_i) + cols - 1) // cols) * (h + 22)), "black")
        dr = ImageDraw.Draw(hoja)
        for j, (et, t) in enumerate(hoja_i):
            cx, cy = (j % cols) * lado, (j // cols) * (h + 22)
            hoja.paste(t.resize((lado, h), Image.LANCZOS), (cx, cy + 22))
            dr.text((cx + 6, cy + 5), et, fill="white")
        hoja.save(d / "hoja_Ricoh_mod.jpg", quality=88)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    ancho = int(a[a.index("--ancho") + 1]) if "--ancho" in a else 2400
    pos = [x for i, x in enumerate(a) if x != "--ancho" and (i == 0 or a[i - 1] != "--ancho")]
    main(Path(pos[0]), [Path(p) for p in pos[1:]], ancho)
