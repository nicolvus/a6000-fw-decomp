"""F4/ICON-1 — ¿está dibujado un icono propio en una captura? Correlación cruzada normalizada (NCC) de su máscara alfa con el brillo.

Uso: busca_icono.py CAPTURA.png [--zona X0,Y0,X1,Y1] [--todos]

Para cada icono de `scripts/gui/iconos/` da el mejor encaje: posición y NCC (1 = idéntico, 0 = sin relación). El icono propio es un glifo blanco con
contorno oscuro sobre el fondo del panel; con NCC el icono correcto gana en su casilla a los demás, que solo comparten la forma general del marco.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parents[3]
ICONOS = RAIZ / "scripts/gui/iconos"


def _integral(a: np.ndarray) -> np.ndarray:
    return np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0)))


def _suma_ventana(integ: np.ndarray, h: int, w: int) -> np.ndarray:
    return integ[h:, w:] - integ[:-h, w:] - integ[h:, :-w] + integ[:-h, :-w]


def ncc(gris: np.ndarray, mascara: np.ndarray) -> tuple[float, tuple[int, int]]:
    """Mejor NCC de `mascara` (0…1) sobre `gris` (0…1) y su esquina."""
    h, w = mascara.shape
    a = mascara - mascara.mean()
    n = float(h * w)
    # Σ(I·a) por correlación: FFT de la imagen y de la máscara invertida
    forma = (gris.shape[0] + h, gris.shape[1] + w)
    corr = np.fft.irfft2(np.fft.rfft2(gris, forma) * np.fft.rfft2(a[::-1, ::-1], forma), forma)
    sia = corr[h - 1:gris.shape[0], w - 1:gris.shape[1]]
    integ, integ2 = _integral(gris), _integral(gris * gris)
    si, si2 = _suma_ventana(integ, h, w), _suma_ventana(integ2, h, w)
    media = si / n
    var = np.maximum(si2 / n - media * media, 1e-12)
    num = sia - media * a.sum()                        # Σ(I - media)·a
    den = np.sqrt(var * n) * np.sqrt((a * a).sum())
    v = num / (den + 1e-12)
    y, x = np.unravel_index(int(v.argmax()), v.shape)
    return float(v[y, x]), (int(x), int(y))


def mascaras() -> dict[str, np.ndarray]:
    """Máscaras alfa de los 53 iconos menos la media (el marco común se cancela y queda el glifo que distingue a cada uno)."""
    crudas = {p.stem: np.asarray(Image.open(p).convert("RGBA"))[..., 3].astype(np.float32) / 255.0
              for p in sorted(ICONOS.glob("*.png"))}
    tam = {v.shape for v in crudas.values()}
    if len(tam) != 1:
        return crudas
    media = np.mean(list(crudas.values()), 0)
    return {k: v - media for k, v in crudas.items()}


def analiza(png: Path, zona: tuple[int, int, int, int] | None = None, cuantos: int = 5) -> list[dict]:
    img = Image.open(png).convert("L")
    if zona:
        img = img.crop(zona)
    gris = np.asarray(img, np.float32) / 255.0
    salida = []
    for nombre, alfa in mascaras().items():
        if np.abs(alfa).max() < 0.05:
            continue
        valor, (x, y) = ncc(gris, alfa / max(np.abs(alfa).max(), 1e-6))
        salida.append({"icono": nombre, "ncc": round(valor, 4), "x": x + (zona[0] if zona else 0),
                       "y": y + (zona[1] if zona else 0)})
    return sorted(salida, key=lambda d: -d["ncc"])[:cuantos]


if __name__ == "__main__":
    z = None
    if "--zona" in sys.argv:
        z = tuple(int(v) for v in sys.argv[sys.argv.index("--zona") + 1].split(","))
    print(json.dumps(analiza(Path(sys.argv[1]), z, 8 if "--todos" in sys.argv else 5), indent=1))
