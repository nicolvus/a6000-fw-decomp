#!/usr/bin/env python3
"""FILM-3 — textura de película (grano, halation, bloom, viñeta) sobre el JPEG ya procesado.

Referencia en numpy del mismo algoritmo que `userland/textura.c` (el que corre en la cámara dentro de `lutjpg`, tras aplicar el
`.cube`). Todo va en **enteros** para que las dos implementaciones den el mismo byte: la equivalencia la comprueba
`tests/test_g120_textura.py` compilando el C a nativo.

- **grano** (modelo `pelicula`, el de entrega): ruido **de banda limitada** —un campo de 512×512 píxeles difuminado `tam` veces
  con `[1,2,1]²` y normalizado a σ conocida, que se muestrea en mosaico— escalado por una **curva de σ(l)** con meseta en medios
  tonos y caída a cero en los extremos (tabla `curva_l`, 0…256). Monocromo: la misma Δ a R, G y B, así que no hay croma inventado.
  El modelo `plano` (el anterior, ruido blanco por píxel con amplitud `l·(255−l)`) se conserva para comparar y para las regresiones.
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

GRANO_MAX = 26          # amplitud (máximo) en LSB con grano = 100 del modelo `plano`
GRANO_SIGMA = 15        # σ del grano en medios tonos con grano = 100 (modelo `pelicula`): la misma que medía el `plano` (26/√3)
GRANO_TAM = 1           # difuminados [1,2,1]² del campo fino (1 = grano de 2 px); el grueso lo fija GRANO_ESCALAS
# Dos escalas independientes (semilla y semilla+1): estructura fina + grumos, que es lo que tiene una emulsión. Pesos en σ:
# 3/4 para la fina (grano de 2 px) y 3/5 para la gruesa (grumos de ~4 px); calibrado para que el pico de σ(l) sea
# el objetivo GRANO_SIGMA (medido: 15,02 a grano 100) y la caída del espectro en 0,02-0,12 cyc/px sea -0,95 (ley de Selwyn).
GRANO_ESCALAS = ((GRANO_TAM, 3, 4), (8, 3, 5))
GRANO_LADO = 512        # el campo es periódico de 512×512 (mosaico)
GRANO_CURVA = (8, 80, 176, 248)   # curva de σ(l): 0 hasta 8, rampa hasta 80, meseta hasta 176, rampa hasta 248, 0 después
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


def curva_l() -> np.ndarray:
    """σ(l) normalizada a 0…256: meseta en medios tonos (`GRANO_CURVA`) y rampas lineales hasta cero en los extremos."""
    a, b, c, d = GRANO_CURVA
    l = np.arange(256)
    v = np.where(l <= a, 0, np.where(l < b, (l - a) * 256 // (b - a),
                 np.where(l <= c, 256, np.where(l < d, (d - l) * 256 // (d - c), 0))))
    return v.astype(np.int64)


def isqrt(n: int) -> int:
    """Raíz entera por Newton (idéntica a la del C; sin coma flotante para que el mosaico sea el mismo byte)."""
    if n <= 0:
        return 0
    x = 1 << ((n.bit_length() + 1) // 2)
    while True:
        y = (x + n // x) // 2
        if y >= x:
            return x
        x = y


def _hash_malla(n: int, semilla: int) -> np.ndarray:
    """`hash(x, y, semilla) >> 24` como entero 0…255 para una malla n×n (el mismo lowbias32 que el C)."""
    y, x = np.mgrid[0:n, 0:n]
    return (_hash(x, y, semilla) >> U32(24)).astype(np.int64)


def campo_grano(semilla: int = 1, tam: int = GRANO_TAM) -> np.ndarray:
    """Campo de grano de `GRANO_LADO`² con σ ≈ 256, int16: ruido uniforme difuminado `tam` veces con [1,2,1]² (torus).

    Dos implementaciones dan el mismo byte: todas las operaciones son enteras con el mismo redondeo (`+2 >> 2`) y la
    normalización usa la raíz entera del RMS, no coma flotante.
    """
    n, k = GRANO_LADO, max(1, int(tam))
    a = _hash_malla(n, semilla) - 128
    for _ in range(k):
        a = (np.roll(a, 1, 0) + 2 * a + np.roll(a, -1, 0) + 2) >> 2
        a = (np.roll(a, 1, 1) + 2 * a + np.roll(a, -1, 1) + 2) >> 2
    rms = isqrt(int((a * a).sum()) // (n * n))
    return ((a * 256) // max(rms, 1)).astype(np.int16)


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


def aplica(px: np.ndarray, grano: int = 0, halation: int = 0, bloom: int = 0, vineta: int = 0, semilla: int = 1,
           modelo: str = "pelicula", tam: int | None = None) -> np.ndarray:
    """Aplica la textura a una imagen uint8 (h, w, 3) o (h, w) y devuelve otra del mismo tipo y forma.

    `modelo="pelicula"` (por defecto): grano de banda limitada con curva de σ(l). `modelo="plano"`: el modelo anterior
    (ruido blanco por píxel, amplitud `l·(255−l)`), que se conserva para comparar y para las regresiones.
    """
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
    if grano and modelo == "pelicula":
        escalas = GRANO_ESCALAS if tam is None else ((tam, 3, 4), GRANO_ESCALAS[1])
        yy, xx = np.arange(h) % GRANO_LADO, np.arange(w) % GRANO_LADO
        base = (GRANO_SIGMA * grano * curva_l()) // 100                   # σ(l) en 1/256 de LSB
        r = np.zeros((h, w), np.int64)
        for k, (t_, num, den) in enumerate(escalas):
            campo = campo_grano(semilla + k, t_).astype(np.int64)[np.ix_(yy, xx)]
            r += (campo * ((base * num) // den)[lum]) >> 16               # misma Δ en los tres canales: sólo luma
        img += r[:, :, None]
    elif grano:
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
    ap.add_argument("--grano-tam", type=int, default=GRANO_TAM, help=f"tamaño del grano: difuminados del campo (por defecto {GRANO_TAM})")
    ap.add_argument("--modelo", choices=("pelicula", "plano"), default="pelicula")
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
    out = aplica(np.asarray(im.convert("RGB")), *p, modelo=a.modelo, tam=a.grano_tam)
    destino = Path(a.salida) if a.salida else Path(a.foto).with_name(Path(a.foto).stem + "-textura.jpg")
    Image.fromarray(out).save(destino, quality=95, subsampling=0)
    print(destino, p, flush=True)
