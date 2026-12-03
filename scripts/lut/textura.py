#!/usr/bin/env python3
"""FILM-3 — textura de película (grano, halation, bloom, viñeta) sobre el JPEG ya procesado.

Referencia en numpy del mismo algoritmo que `userland/textura.c` (el que corre en la cámara dentro de `lutjpg`, tras aplicar el
`.cube`). Todo va en **enteros** para que las dos implementaciones den el mismo byte: la equivalencia la comprueba
`tests/test_g120_textura.py` compilando el C a nativo.

- **grano**: ruido por píxel derivado de un hash de sus coordenadas (monocromo: se suma igual a R, G y B, así no aparece croma) con
  amplitud proporcional a `l·(255−l)`: nada en negro ni en blanco, máximo en medios tonos, que es como se ve una emulsión.
- **halation**: sólo luces por encima del umbral; se difumina la máscara y se suma con tinte cálido (rojo > verde > azul), el rebote
  del antihalation en el soporte.
- **bloom**: igual que la halation pero neutro y con radio menor (dispersión en la óptica/el sensor).
- **viñeta**: caída radial cuadrática desde el centro hasta las esquinas.

Orden: halation → bloom → viñeta → grano (el grano es lo último que fija el revelado).

uso: textura.py FOTO.jpg [--grano N] [--halation N] [--bloom N] [--vineta N] [--preset dia|neg|bn] [--salida RUTA]
     textura.py --mide        (coste por megapíxel sobre un búfer sintético, en este equipo)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

GRANO_MAX = 26          # amplitud en LSB con grano = 100
UMBRAL_HALATION = 200
UMBRAL_BLOOM = 225
TINTE_HALATION = (255, 170, 110)
U32 = np.uint32

# Presets por familia de película (grano, halation, bloom, viñeta); mismo orden que `aplica`.
PRESETS = {
    "dia": (6, 8, 6, 10),           # diapositiva: limpia, algo de halation en las luces
    "neg": (14, 4, 4, 16),          # negativo color: grano medio
    "bn": (30, 0, 0, 12),           # B/N: grano grueso y sin halation en color
}


def _box(src: np.ndarray, r: int) -> np.ndarray:
    """Box blur separable con ventana recortada en los bordes, en enteros (idéntico al C)."""
    if r <= 0:
        return src.copy()
    h, w = src.shape
    s = src.astype(np.int64)
    a = np.zeros((h, w + 1), np.int64)
    np.cumsum(s, axis=1, out=a[:, 1:])
    x = np.arange(w)
    lo, hi = np.maximum(x - r, 0), np.minimum(x + r, w - 1) + 1
    t = (a[:, hi] - a[:, lo]) // (hi - lo)
    b = np.zeros((h + 1, w), np.int64)
    np.cumsum(t, axis=0, out=b[1:])
    y = np.arange(h)
    lo, hi = np.maximum(y - r, 0), np.minimum(y + r, h - 1) + 1
    return ((b[hi] - b[lo]) // (hi - lo)[:, None]).astype(np.uint8)   # el C escribe uint8 al final de cada pasada


def _hash(x: np.ndarray, y: np.ndarray, semilla: int) -> np.ndarray:
    """Hash de coordenadas (lowbias32): ruido por píxel reproducible y paralelo, el mismo que el C."""
    z = x.astype(U32) * U32(0x9E3779B1) ^ y.astype(U32) * U32(0x85EBCA6B) ^ U32((semilla * 0xC2B2AE35) & 0xFFFFFFFF)
    z ^= z >> U32(16)
    z *= U32(0x7FEB352D)
    z ^= z >> U32(15)
    z *= U32(0x846CA68B)
    z ^= z >> U32(16)
    return z


def aplica(px: np.ndarray, grano: int = 0, halation: int = 0, bloom: int = 0, vineta: int = 0, semilla: int = 1) -> np.ndarray:
    """Aplica la textura a una imagen uint8 (h, w, 3) o (h, w) y devuelve otra del mismo tipo y forma."""
    mono = px.ndim == 2
    img = px.astype(np.int64)[:, :, None] if mono else px.astype(np.int64)
    h, w = img.shape[:2]
    # Copia en monocromo: si fuese una vista, el halo del canal 0 movería la propia luma de partida.
    lum = img[:, :, 0].copy() if img.shape[2] == 1 else (img[:, :, 0] * 77 + img[:, :, 1] * 150 + img[:, :, 2] * 29) >> 8
    for fuerza, umbral, radio, tinte in ((halation, UMBRAL_HALATION, max(2, w // 150), TINTE_HALATION),
                                        (bloom, UMBRAL_BLOOM, max(1, w // 400), (255, 255, 255))):
        if not fuerza:
            continue
        m = np.where(lum > umbral, np.minimum((lum - umbral) * 255 // (255 - umbral), 255), 0)
        halo = _box(_box(m.astype(np.uint8), radio), radio).astype(np.int64)
        for c in range(img.shape[2]):
            img[:, :, c] = np.clip(img[:, :, c] + halo * fuerza * tinte[c] // 25500, 0, 255)
    if vineta and h > 1 and w > 1:
        dy, dx = 2 * np.arange(h) - (h - 1), 2 * np.arange(w) - (w - 1)
        d2 = dy[:, None] ** 2 + dx[None, :] ** 2
        f = 256 - (vineta * 256 * d2 // ((h - 1) ** 2 + (w - 1) ** 2)) // 100
        img = (img * f[:, :, None] + 128) >> 8
    if grano:
        amp = grano * GRANO_MAX * lum * (255 - lum) // 1625600
        y, x = np.mgrid[0:h, 0:w]
        r = (_hash(x % 512, y % 512, semilla) & U32(0xFF)) % (2 * amp + 1).astype(U32)   # igual que el tile del C
        img += (r.astype(np.int64) - amp)[:, :, None]
    out = np.clip(img, 0, 255).astype(np.uint8)
    return out[:, :, 0] if mono else out


def mide(h: int = 1080, w: int = 1920) -> dict:
    """Coste por píxel del modelo numpy en este equipo: referencia de orden, no el tiempo en cámara."""
    rng = np.random.default_rng(7)
    px = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    t = time.perf_counter()
    aplica(px, *PRESETS["bn"])
    dt = time.perf_counter() - t
    mp = h * w / 1e6
    return {"mp": round(mp, 2), "s": round(dt, 3), "s_por_mp": round(dt / mp, 3)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="FILM-3: grano, halation, bloom y viñeta sobre un JPEG")
    ap.add_argument("foto", nargs="?")
    for f in ("grano", "halation", "bloom", "vineta"):
        ap.add_argument(f"--{f}", type=int, default=0)
    ap.add_argument("--preset", choices=sorted(PRESETS))
    ap.add_argument("--salida")
    ap.add_argument("--mide", action="store_true")
    a = ap.parse_args()
    if a.mide or not a.foto:
        print(mide(), flush=True)
        sys.exit(0)
    from PIL import Image
    im = Image.open(a.foto)
    p = PRESETS[a.preset] if a.preset else (a.grano, a.halation, a.bloom, a.vineta)
    out = aplica(np.asarray(im.convert("RGB")), *p)
    destino = Path(a.salida) if a.salida else Path(a.foto).with_name(Path(a.foto).stem + "-textura.jpg")
    Image.fromarray(out).save(destino, quality=95, subsampling=0)
    print(destino, p, flush=True)
