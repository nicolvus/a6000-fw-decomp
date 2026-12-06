#!/usr/bin/env python3
"""ΔE de cada look de Film y de cada Picture Profile contra su referencia, desde los JPEG de la cámara.

Para qué: cuando el emulador tenga un ISP que aplique algo, la prueba de una función será «el JPEG del
emulador se parece al de la cámara para esta toma». Esto deja la **referencia medida** de la cámara y el
**ruido** de la serie (la luz cambió mientras se disparaba), que es el listón que hay que batir.

Datos: `analysis/camera-dumps/20261206-serie-color/serie/` (4.27, 06-12-2026). Escena fija, M, f/4, ISO
6400, WB luz día, RR off, RAW+JPEG. Film por la fila única (`bk.elf w 1070219 NN`), PP a mano en el menú
(`pp.py` para el valor del selector). Referencias: `base` para los 41 looks y para el grano, `pp_off`
para los PP. `base_final` es la misma escena al final del barrido: su ΔE contra `base` es el **ruido de
luz**, no un look.

Uso: serie_color.py [SALIDA.json] [--carpeta CARPETA]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

DEFECTO = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps/"
               "20261206-serie-color/serie")
LADO = 400          # se compara a 400 px de lado: el ΔE medio no cambia y 86 JPEG de 24 MP no caben en RAM


def lab(ruta: Path) -> np.ndarray:
    """Lab (D65) de un JPEG reducido, como matriz (N, 3)."""
    im = Image.open(ruta).convert("RGB")
    im.thumbnail((LADO, LADO))
    a = np.asarray(im, dtype=np.float64) / 255.0
    # sRGB → XYZ (D65) → Lab
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = a.reshape(-1, 3) @ m.T
    blanco = np.array([0.95047, 1.0, 1.08883])
    t = xyz / blanco
    f = np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16 / 116)
    fuera = np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)
    return fuera


def delta(a: np.ndarray, b: np.ndarray) -> dict:
    """ΔE76 medio, mediana y p95 entre dos imágenes ya en Lab."""
    if a.shape != b.shape:
        raise ValueError("las dos tomas tienen que medir lo mismo")
    d = np.sqrt(((a - b) ** 2).sum(axis=1))
    return {"media": round(float(d.mean()), 2), "mediana": round(float(np.median(d)), 2),
            "p95": round(float(np.percentile(d, 95)), 2), "max": round(float(d.max()), 1)}


def por_etiqueta(carpeta: Path) -> dict[str, Path]:
    """etiqueta → JPEG (el nombre es `ETIQUETA_DSCnnnn.JPG`)."""
    fuera = {}
    for p in sorted(carpeta.glob("*.JPG")):
        # `ETIQUETA_DSCnnnn.JPG`: la etiqueta puede llevar guion bajo (`base_final`, `pp_off`)
        fuera[p.stem.rsplit("_", 1)[0]] = p
    return fuera


def mide(carpeta: Path, referencia: str | Path) -> dict:
    """ΔE de cada toma de `carpeta` contra `referencia` (etiqueta de esa carpeta o ruta a un JPEG)."""
    tomas = por_etiqueta(carpeta)
    if isinstance(referencia, Path):
        ref, nombre = lab(referencia), None
    elif referencia in tomas:
        ref, nombre = lab(tomas[referencia]), referencia
    else:
        return {}
    return {etiqueta: delta(lab(ruta), ref) for etiqueta, ruta in tomas.items() if etiqueta != nombre}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("salida", nargs="?", type=Path, default=Path("runs/serie-color/delta-e.json"))
    ap.add_argument("--carpeta", type=Path, default=DEFECTO)
    a = ap.parse_args()
    film = mide(a.carpeta / "film", "base")
    ruido = film.get("base_final")
    pp = mide(a.carpeta / "pp", "pp_off")
    # el grano se disparó en la misma escena que la serie de Film: su referencia es aquel `base`
    grano = mide(a.carpeta / "grano", por_etiqueta(a.carpeta / "film")["base"])
    informe = {
        "carpeta": str(a.carpeta), "lado": LADO,
        "ruido_de_luz": ruido,                     # `base_final` contra `base`: el listón
        "film": film, "pp": pp, "grano": grano,
        # un look «se nota» si su ΔE medio pasa del ruido de luz de la serie
        "film_que_se_nota": sorted((k for k, v in film.items() if v["media"] > (ruido or {}).get("media", 99)),
                                   key=lambda k: -film[k]["media"]),
        "grano_que_se_nota": sorted(k for k, v in grano.items() if v["media"] > (ruido or {}).get("media", 99)),
    }
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    a.salida.write_text(json.dumps(informe, indent=1, ensure_ascii=False))
    print(json.dumps({k: informe[k] for k in ("ruido_de_luz", "film_que_se_nota", "grano_que_se_nota")},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
