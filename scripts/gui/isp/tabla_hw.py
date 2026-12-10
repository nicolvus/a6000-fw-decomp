"""Gamma que el firmware deja escrita en el ISP (96 palabras de 10 bits en `0xF3015300`/`0xF3115300`) → curva de 2048 puntos de `modelo.py`.

Medido el 10-12-2026 en el emulador (parche 213, `build/emu434/isp3/barrido_pp.json`): la tabla es **igual con los 11 Picture Profile** (00…0A) y su inversa
sobre `sr2_std` da pasos de abscisa que **se doblan cada 16 nudos** (8,7 → 17,7 → 39,3 entradas de 2048): rejilla de 6 grupos de 16 con paso 2^k.
Ajuste de `sr2_std` sobre esa rejilla: RMSE 0,019 (de 1) con ganancia 1,2; el tramo bajo (primeros 32 nudos) no encaja (negro/toe aparte).
shortcut: el paso base se toma como 2047/1008 por nudo (rejilla que cubre 0…2047); validar la abscisa real con una tabla de cámara (la cámara no la expone)."""
from __future__ import annotations

import numpy as np

N_NUDOS, GRUPO = 96, 16
PASOS = np.repeat([2 ** k for k in range(N_NUDOS // GRUPO)], GRUPO)
ABSCISAS = np.cumsum(PASOS) * 2047 / PASOS.sum()          # entradas de la curva de 2048 puntos


def curva_2048(tabla: list[int]) -> np.ndarray:
    """Curva monótona 0…1 de 2048 puntos a partir de los 96 nudos (origen en 0, interpolación lineal, 1023 = 1,0)."""
    if len(tabla) != N_NUDOS:
        raise ValueError(f"se esperaban {N_NUDOS} palabras, llegaron {len(tabla)}")
    y = np.minimum.accumulate(np.asarray(tabla, float)[::-1])[::-1] / 1023     # monótona por construcción
    return np.interp(np.arange(2048), np.r_[0, ABSCISAS], np.r_[0, y])


def con_tabla(t, tabla: list[int], nombre: str = "sr2_std"):
    """`Tablas` de `modelo.py` con la curva `nombre` sustituida por la que escribió el firmware."""
    t.curvas[nombre] = curva_2048(tabla)
    return t
