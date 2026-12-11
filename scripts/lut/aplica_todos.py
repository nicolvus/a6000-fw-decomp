#!/usr/bin/env python3
"""Aplica todos los looks de Film (propios G97 + OpenFilm6K) a una foto, con la cadena del hardware de la A6000 (curva T tras la gamma + LUT 5×9×9).

Entrada = el JPEG que la cámara ya revela (Estándar, el que el CFW toma como base, G110/G119): un JPEG de la cámara tal cual, o la vista previa que lleva el ARW (es el render de la
propia BIONZ X, 1616×1080). Salida = `SALIDA/<foto>/NN_<familia>_<look>.jpg` (NN = número del look en la lista única «Film» de la cámara) y una hoja de contacto por familia.
Fidelidad: T y LUT son los datos que lleva el CFW; la interpolación es el modelo trilineal de `cube_a6000.aplica_lut3d` (validado contra la cámara en G90/G110, no bit a bit).
Los B/N (39–41) se pintan en monocromo (luminancia BT.601) y luego su curva, porque en la cámara el monocromo lo aporta el estilo B/N nativo y el look es solo tono (`bn.py`).
No incluye grano, nitidez de la receta ni la viñeta/grano/`grade` de OpenFilm6K.
uso: A6000_FILM_OF=catalogo.json aplica_todos.py LOOKS.npz SALIDA FOTO [FOTO…] [--ancho 2400]
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import film_userland as FU
import sosang_a6000 as S


def cargar(ruta: Path, ancho: int) -> Image.Image:
    if ruta.suffix.lower() == ".arw":
        import rawpy
        with rawpy.imread(str(ruta)) as r:
            im = Image.open(io.BytesIO(r.extract_thumb().data)).convert("RGB")
    else:
        im = Image.open(ruta).convert("RGB")
    if im.width > ancho:
        im = im.resize((ancho, round(im.height * ancho / im.width)), Image.LANCZOS)
    return im


def render(look: dict, x: np.ndarray, trozo: int = 1_000_000) -> np.ndarray:
    out = np.empty_like(x)
    for i in range(0, len(x), trozo):
        out[i:i + trozo] = S.aplica_hw(look, x[i:i + trozo])
    return out


def familias() -> list[tuple[str, str]]:
    """[(familia, nombre en el menú)] en el orden de los números de look."""
    fam = [(et, n) for et, looks in FU.FILAS for _, n in looks]
    return fam + [("OpenFilm", n) for _, n in FU.LOOKS_OF]


def limpia(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9+]+", "_", s).strip("_")


def main(npz: Path, salida: Path, fotos: list[Path], ancho: int) -> None:
    z = np.load(npz)
    pos = {str(i): k for k, i in enumerate(z["ids"])}
    ids, fam = FU.orden(), familias()
    assert len(ids) == len(fam)
    for foto in fotos:
        im = cargar(foto, ancho)
        x = np.asarray(im, np.float64).reshape(-1, 3) / 255
        d = salida / foto.stem
        d.mkdir(parents=True, exist_ok=True)
        im.save(d / "00_original.jpg", quality=92)
        hojas: dict[str, list[tuple[str, Image.Image]]] = {}
        for n, (ident, (fa, nombre)) in enumerate(zip(ids, fam), 1):
            k = pos[ident]
            look = {"T": None if str(z["curva"][k]) == "sin_T" else z["T"][k].astype(float), "q": z["q"][k]}
            xi = np.repeat((x @ np.array([0.299, 0.587, 0.114]))[:, None], 3, 1) if ident.startswith("bn_") else x   # B/N = solo curva (bn.py): el monocromo lo pone el estilo B/N nativo de la cámara
            y = np.clip(render(look, xi) * 255 + 0.5, 0, 255).astype(np.uint8).reshape(im.height, im.width, 3)
            r = Image.fromarray(y)
            r.save(d / f"{n:02d}_{limpia(fa)}_{limpia(nombre)}.jpg", quality=92)
            hojas.setdefault(fa, []).append((f"{n} {nombre}", r))
            print(foto.name, n, nombre, flush=True)
        for fa, lista in hojas.items():
            lado, cols = 480, 4
            lista = [("0 Original", im)] + lista
            filas = (len(lista) + cols - 1) // cols
            h = round(im.height * lado / im.width)
            hoja = Image.new("RGB", (cols * lado, filas * (h + 22)), "black")
            dr = ImageDraw.Draw(hoja)
            for j, (et, t) in enumerate(lista):
                cx, cy = (j % cols) * lado, (j // cols) * (h + 22)
                hoja.paste(t.resize((lado, h), Image.LANCZOS), (cx, cy + 22))
                dr.text((cx + 6, cy + 5), et, fill="white")
            hoja.save(d / f"hoja_{limpia(fa)}.jpg", quality=88)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3:
        sys.exit(__doc__)
    ancho = int(a[a.index("--ancho") + 1]) if "--ancho" in a else 2400
    pos = [x for i, x in enumerate(a) if x != "--ancho" and (i == 0 or a[i - 1] != "--ancho")]
    main(Path(pos[0]), Path(pos[1]), [Path(p) for p in pos[2:]], ancho)
