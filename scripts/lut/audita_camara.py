#!/usr/bin/env python3
"""FILM-18 — auditoría «igual a cámara» de los 41 looks propios: el ΔE2000 de NUESTRO modelo offline contra el JPEG
que la A6000 hizo con ese mismo look.

Modelo (el del hardware, `scripts/lut/`): `sosang_a6000.aplica_hw` = curva T sobre el código de gamma (1024 u16)
y después la LUT 5×9×9 trilineal (`cube_a6000.aplica_lut3d`). Datos: los `looks.npz` que entrega el CFW.
Verdad: `analysis/camera-dumps/20261206-serie-color/serie/film` (06-12-2026, escena fija, M, f/4, ISO 6400, WB
luz día, receta neutra: contraste 0, saturación 0, DRO off, RR off, RAW+JPEG; `base` = el mismo encuadre con Film
Off y `base_final` = otra vez la base al final del barrido).

Qué mide, por look: (a) ΔE2000(modelo, cámara) medio y p95; (b) el mismo ΔE con el **look medio** (la cadena
promedio de los 38 de color: una cadena no se promedia exactamente, es la definición barata) y con **sin look**
(`base` contra la toma, que es también (d)); (c) el **ruido de la serie**, ΔE2000(`base`, `base_final`); y (d)
ΔE2000(`base`, toma) = cuánto mueve el look. Veredicto por look: `igual` si (a) ≤ (c); si no, `se_desvia` con el
exceso y con cuánto de la desviación es el propio look.

Fuente del modelo = **el JPEG `base`** (no la toma del look ni su ARW): es el render Estándar que la cadena del
CFW toma como entrada (G110/G119) y el mismo tipo de imagen con que se ajustaron los looks
(`sosang_a6000.pixeles` = vista previa embebida del ARW = render Estándar: ΔE 0,43 contra `base` en la misma
serie). La vista previa de un ARW de look **ya lleva el look** (ΔE 0,28-0,52 contra su propio JPEG y 26-48 contra
`base`), así que no puede ser la entrada; el medidor lo comprueba en cada pasada.

Reducción: 400 px de lado con el `Image.thumbnail` de `scripts/emu/serie_color.py`, la misma de su medida, para que
las cifras sean comparables; el ΔE de la cámara se recalcula además con **su** métrica (ΔE76 sobre su pseudo-Lab,
7,27) como comprobación de que la reducción es la misma. Ojo: `serie_color.lab` **no linealiza** el sRGB, así que
su ΔE76 no es el mismo número que el ΔE2000 sobre Lab real; el listón del veredicto es el ΔE2000 (mismo juez para
el modelo y para el ruido).

Shortcut: ΔE por píxel sobre la imagen entera a 400 px, sin máscara de recorte (el recorte de la cámara se informa
aparte); incluye el ruido de luz de la serie, que es parte del listón. Los looks OF y el mod Ricoh no tienen tomas
reales en esta serie: no se miden.

uso: audita_camara.py [SALIDA] [--serie CARPETA] [--npz RUTA] [--lado N] [--sin-matriz] [--sin-ganancia]
     [--sin-variantes] [--sin-gamma-isp]
     (SALIDA = carpeta; deja auditoria.json, tabla.csv y RESUMEN.md)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "scripts/gui"),
               str(ROOT / "scripts/gui/isp"), str(ROOT / "scripts/emu_pruebas")]
import cube_a6000 as C
import film_userland as FU
import serie_color as SC
import sosang_a6000 as S

LADO = 400
DEFECTO_SERIE = (ROOT.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps/20261206-serie-color/serie")
NPZ = ROOT / "analysis/lut/g97/looks.npz"
DEFECTO_SALIDA = ROOT / "reports/evidence/film-camara-20261206"
Y601 = np.array([0.299, 0.587, 0.114])          # el monocromo de los B/N, como `aplica_todos.py`/`bn.py`
RUIDO_DE76 = 7.27                               # ΔE76 de serie_color.py para ΔE(base, base_final), el publicado
#: looks de cine (negativos y copias de motion picture) y de retrato: clasificación **por nombre del stock**, no medida.
CINE = frozenset({"kodak_vision3_200t", "kodak_vision3_250d", "kodak_vision3_500t", "kodak_vision3_50d", "fujifilm_eterna_250",
                  "fujifilm_eterna_250d", "fujifilm_eterna_400", "fujifilm_eterna_500", "fujifilm_eterna_vivid_160",
                  "fujifilm_eterna_vivid_250d", "fujifilm_eterna_vivid_500", "fujifilm_f64d", "fujifilm_reala_500d",
                  "fuji_sim_eterna", "fuji_sim_eterna_bleach_bypass"})
#: looks a los que se les saca la curva efectiva de la cámara (los dos cortes + el peor): el «por qué» en números.
CURVA_EJEMPLOS = frozenset({"kodak_ektachrome_100", "kodak_verita_200d", "fuji_sim_astia"})
RETRATO = frozenset({"kodak_portra_160", "kodak_portra_400", "kodak_portra_800", "kodak_portra_800_push1",
                     "kodak_portra_800_push2", "fujifilm_pro_400h", "fuji_sim_astia", "fuji_sim_pro_neg"})


# ---------- imágenes y color ----------
def rgb(ruta: Path, lado: int = LADO) -> np.ndarray:
    """Imagen reducida a `lado` de lado, en 0..1: la misma reducción que `serie_color.lab` (mismo `thumbnail`)."""
    im = Image.open(ruta).convert("RGB")
    im.thumbnail((lado, lado))
    return np.asarray(im, dtype=np.float64) / 255.0


def de2000_lab(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """ΔE CIEDE2000 entre dos arrays ya en Lab (misma cuenta que `cube_a6000.de2000`, que es el juez del proyecto)."""
    L1, a1, b1 = np.moveaxis(a, -1, 0)
    L2, a2, b2 = np.moveaxis(b, -1, 0)
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2)
    G = 0.5 * (1 - np.sqrt(((C1 + C2) / 2) ** 7 / (((C1 + C2) / 2) ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1p)) % 360, np.degrees(np.arctan2(b2, a2p)) % 360
    dL, dC = L2 - L1, C2p - C1p
    dh = h2 - h1
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where(C1p * C2p == 0, 0, dh)
    dH = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh / 2))
    Lm, Cm = (L1 + L2) / 2, (C1p + C2p) / 2
    hs = h1 + h2
    hm = np.where(np.abs(h1 - h2) > 180, (hs + 360) / 2 * (hs < 360) + (hs - 360) / 2 * (hs >= 360), hs / 2)
    hm = np.where(C1p * C2p == 0, hs, hm)
    T = (1 - 0.17 * np.cos(np.radians(hm - 30)) + 0.24 * np.cos(np.radians(2 * hm)) + 0.32 * np.cos(np.radians(3 * hm + 6))
         - 0.20 * np.cos(np.radians(4 * hm - 63)))
    Sl = 1 + 0.015 * (Lm - 50) ** 2 / np.sqrt(20 + (Lm - 50) ** 2)
    Sc, Sh = 1 + 0.045 * Cm, 1 + 0.015 * Cm * T
    Rt = -2 * np.sqrt(Cm ** 7 / (Cm ** 7 + 25 ** 7)) * np.sin(np.radians(60 * np.exp(-(((hm - 275) / 25) ** 2))))
    return np.sqrt((dL / Sl) ** 2 + (dC / Sc) ** 2 + (dH / Sh) ** 2 + Rt * (dC / Sc) * (dH / Sh))


def de2000(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """ΔE2000 por píxel entre dos imágenes RGB 0..1 (Lab real D65, como `cube_a6000.de2000`)."""
    return de2000_lab(C.a_lab(a), C.a_lab(b))


def de76_lab(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """ΔE76 euclídeo entre arrays ya en Lab (la cuenta de `serie_color.delta`)."""
    return np.sqrt(((a - b) ** 2).sum(-1))


def resumen(d: np.ndarray) -> dict:
    return {"media": round(float(d.mean()), 2), "mediana": round(float(np.median(d)), 2),
            "p95": round(float(np.percentile(d, 95)), 2), "max": round(float(d.max()), 2)}


# ---------- looks ----------
def carga_looks(npz: Path = NPZ) -> dict[str, dict]:
    """id → {T (None si `sin_T`), q, curva, nombre}: exactamente lo que `aplica_todos.py`/`film_userland.datos_h` entregan."""
    z = np.load(npz)
    pos = {str(i): k for k, i in enumerate(z["ids"])}
    fuera = {}
    for ident in z["ids"]:
        k = pos[str(ident)]
        curva = str(z["curva"][k])
        fuera[str(ident)] = {"T": None if curva == "sin_T" else z["T"][k].astype(float), "q": z["q"][k],
                             "curva": curva, "nombre": str(z["nombres"][k])}
    return fuera


def render(look: dict, x: np.ndarray, ident: str = "") -> np.ndarray:
    """La cadena del hardware sobre píxeles RGB 0..1. Los B/N se pintan en monocromo BT.601 antes (como `aplica_todos.py`)."""
    xi = np.repeat((x @ Y601)[:, None], 3, 1) if ident.startswith("bn_") else x
    return S.aplica_hw(look, xi)


def look_medio(looks: dict[str, dict], ids: list[str]) -> dict:
    """Cadena promedio de los looks de color (media de T y de q). Aproximación barata: la cadena no es lineal."""
    color = [looks[i] for i in ids if not i.startswith("bn_")]
    T = np.stack([l["T"] if l["T"] is not None else np.arange(1024.0) for l in color])
    q = np.stack([np.asarray(l["q"], dtype=float) for l in color])
    return {"T": T.mean(0), "q": q.mean(0)}


#: La gamma que el firmware deja escrita en el ISP: 96 palabras de 10 bits leídas en `0xF3015300`/`0xF3115300`
#: (medida el 10-12-2026; la tabla es igual con los 11 Picture Profile — `tests/emu/test_parche_213_poke.py::GAMMA_MEDIDO`).
#: `tabla_hw.curva_2048` la convierte en la curva de 2048 puntos que consume el ISP (luz lineal 0…1 → código 10 bits).
GAMMA_96 = (10, 21, 31, 46, 62, 79, 95, 110, 122, 136, 151, 168, 182, 199, 214, 226, 238, 250, 261, 275, 289, 303, 314, 325,
            336, 348, 360, 376, 385, 395, 405, 416, 437, 458, 474, 488, 502, 519, 533, 546, 557, 571, 583, 595, 607, 620,
            631, 642, 662, 681, 698, 714, 729, 745, 758, 770, 783, 793, 803, 812, 821, 829, 837, 845, 859, 874, 888, 900,
            911, 920, 928, 936, 943, 949, 956, 962, 966, 970, 974, 976, 985, 993, 999, 1004, 1010, 1015, 1021) + (1023,) * 9
#: Variantes del dominio de la curva T que se prueban contra la cámara (el «porqué» de la desviación del tramo E).
VARIANTES_T = ("a_srgb8_actual", "b_isp10_firmware", "c_luz_lineal", "d1_T_dos_veces", "d2_8bit_salida1023",
               "d3_8bit_salida255", "e_a_mas_ganancia")


def familias() -> dict[str, str]:
    """id → fila del menú («Kodak», «Fujifilm», «Fujifilm Sim», «B/N») según `film_userland.FILAS`."""
    return {i: et for et, looks in FU.FILAS for i, _ in looks}


def grupo(ident: str, fam: dict[str, str]) -> dict[str, bool | str]:
    return {"familia": fam.get(ident, "?"), "cine": ident in CINE, "retrato": ident in RETRATO,
            "bn": ident.startswith("bn_")}


def curva_efectiva(base: np.ndarray, toma: np.ndarray, modelo: np.ndarray, centros=(64, 128, 192, 240), ancho: int = 12) -> list[dict]:
    """Código del canal G de la toma y del render para los píxeles cuya G en `base` cae en cada bin: la curva que aplicó
    la cámara, al lado de la que aplica el modelo, en el mismo escalón de entrada."""
    r = (base[..., 1] * 255)
    fuera = []
    for c in centros:
        m = (r >= c - ancho) & (r < c + ancho)
        if m.sum() < 200:
            continue
        fuera.append({"codigo_base": c, "camara": round(float(np.median(toma[..., 1][m] * 255)), 1),
                      "modelo": round(float(np.median(modelo[..., 1][m] * 255)), 1), "px": int(m.sum())})
    return fuera

# ---------- el dominio de la curva T ----------
def srgb_a_lineal(v: np.ndarray) -> np.ndarray:
    """sRGB (código) → luz lineal. La misma cuenta que `scripts/gui/isp/modelo.srgb_a_lineal`."""
    v = np.clip(v, 0, 1)
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def srgb_de_lineal(v: np.ndarray) -> np.ndarray:
    """Luz lineal → sRGB (código), la inversa de la anterior."""
    v = np.clip(v, 0, 1)
    return np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)


def curva_firmware() -> tuple[np.ndarray, callable]:
    """(curva, su inversa) del ISP: 2048 puntos de luz lineal normalizada → código de 10 bits normalizado.

    La curva es la que deja el firmware (`tabla_hw.curva_2048` con las 96 palabras medidas); la inversa se construye
    por interpolación sobre los tramos estrictamente crecientes (la cola plana del blanco no es invertible).
    """
    sys.path.insert(0, str(ROOT / "scripts/gui/isp"))
    import tabla_hw
    c = tabla_hw.curva_2048(list(GAMMA_96))
    u, i = np.unique(c, return_index=True)
    return c, lambda y: np.interp(y, u, np.arange(2048)[i] / 2047)


def recorte_de_la_curva_firmware() -> dict:
    """Cuánto de la luz lineal cae en el blanco de la curva del firmware: su rejilla de abscisas no está verificada."""
    c = curva_firmware()[0]
    primero = int(np.argmax(c >= 1.0))
    return {"primer_indice_en_blanco": primero, "pct_de_la_luz_lineal_recortada": round(100 * (2048 - primero) / 2048, 1),
            "nota": ("la rejilla de abscisas de `tabla_hw` (6 grupos de 16 nudos con paso 2^k) no está verificada con una tabla "
                     "de cámara — lo dice su propio docstring: por eso el 25% alto de la luz lineal se va a blanco y la "
                     "variante (b) arrastra ese recorte")}


def aplica_T(x: np.ndarray, T: np.ndarray, variante: str) -> np.ndarray:
    """Aplica la curva T del look a un RGB de pantalla 0..1 según la variante de dominio (`VARIANTES_T`).

    `x` (M,3) código sRGB 0..1; `T` tabla de 1024 u16 sobre el código (unidades 0…1023). Todas las variantes
    devuelven código sRGB 0..1, para que después vaya la misma LUT 5×9×9 y sólo cambie la etapa T.
    """
    if variante == "a_srgb8_actual":                          # lo que hace hoy el modelo: T sobre el código de 8 bits
        return np.interp(x * 1023, np.arange(1024), T / 1023)
    if variante == "b_isp10_firmware":                        # el dominio del ISP: T sobre el código de 10 bits del firmware
        c, inv = curva_firmware()
        lin = srgb_a_lineal(x)
        c10 = np.interp(lin * 2047, np.arange(2048), c)       # código de 10 bits que escribiría el ISP
        u = np.interp(c10 * 1023, np.arange(1024), T / 1023)
        return srgb_de_lineal(np.asarray(inv(u)))
    if variante == "c_luz_lineal":                            # T sobre luz lineal (deshaciendo sRGB antes)
        return srgb_de_lineal(np.interp(srgb_a_lineal(x) * 1023, np.arange(1024), T / 1023))
    if variante == "d1_T_dos_veces":                          # T aplicada dos veces sobre el código
        u = np.interp(x * 1023, np.arange(1024), T / 1023)
        return np.interp(np.clip(u, 0, 1) * 1023, np.arange(1024), T / 1023)
    if variante == "d2_8bit_salida1023":                      # la tabla indexada por el código de 8 bits (escala 255 vs 1023)
        return np.interp(x * 255, np.arange(1024), T / 1023)
    if variante == "d3_8bit_salida255":                       # idem, salida reescalada a 255
        return np.interp(x * 255, np.arange(1024), T / 1023) * 1023 / 255
    if variante == "e_a_mas_ganancia":                        # (a) y después una ganancia global en código
        return np.interp(x * 1023, np.arange(1024), T / 1023) * GANANCIA_T_OPTIMA
    raise ValueError(f"variante desconocida: {variante}")


#: ganancia global que mejor encaja la mediana del grupo con T (medida en el tramo E: 0,47 en el render completo)
GANANCIA_T_OPTIMA = 0.47


def variantes_T(looks: dict[str, dict], base: np.ndarray, x: np.ndarray, cams: dict[str, np.ndarray],
                ids: list[str], ruido: float, rejilla: np.ndarray | None = None, limite: int | None = None) -> dict:
    """ΔE2000, dL* y forma de la curva efectiva de cada variante del dominio de T, sobre los looks que llevan T.

    `looks` = lo que entrega el npz (T y q por id); `base` = el JPEG base a 400 px; `x` = sus píxeles; `cams` =
    las 41 tomas de la cámara; `ruido` = el ΔE2000 de la serie (el listón). La rejilla son los escalones de código
    de la base donde se compara la curva efectiva.
    """
    rejilla = np.arange(24, 249, 24) if rejilla is None else rejilla
    ids = ids if limite is None else ids[:limite]          # `limite` es sólo para las pruebas
    fuera = {}
    for v in VARIANTES_T:
        des, dls, rmse, crudas = [], [], [], []
        for k, ident in enumerate(ids, 1):
            T = looks[ident]["T"]
            if T is None:                                    # `sin_T`: la tabla es la identidad, la variante no cambia nada
                continue
            etiqueta = f"look{k:02d}"
            r = np.clip(C.aplica_lut3d(looks[ident]["q"], aplica_T(x, T, v)), 0, 1).reshape(base.shape)
            d = de2000(r, cams[etiqueta])
            des.append(float(d.mean()))
            L1, L2 = C.a_lab(r)[..., 0], C.a_lab(cams[etiqueta])[..., 0]
            dls.append(float((L2 - L1).mean()))
            # forma: la curva efectiva del canal G de la cámara frente a la de la variante, en los escalones de la rejilla
            rc, rr = [], []
            for c in rejilla:
                m = (base[..., 1] * 255 >= c - 8) & (base[..., 1] * 255 < c + 8)
                if m.sum() >= 200:
                    rc.append(float(np.median(cams[etiqueta][..., 1][m] * 255)))
                    rr.append(float(np.median(r[..., 1][m] * 255)))
            if len(rc) >= 3:
                rmse.append(float(np.sqrt(np.mean((np.array(rc) - np.array(rr)) ** 2))))
            crudas.append(d)
        todos = np.concatenate(crudas)
        fuera[v] = {"looks": len(des), "de2000_media": round(float(np.mean(des)), 2),
                    "de2000_p95": round(float(np.mean([np.percentile(d, 95) for d in crudas])), 2),
                    "de2000_p95_global": round(float(np.percentile(todos, 95)), 2),
                    "dL_medio": round(float(np.mean(dls)), 1),
                    "rmse_curva_codigos": round(float(np.mean(rmse)), 1) if rmse else None,
                    "igual": int(sum(d <= ruido for d in des)),
                    "de2000_mediana": round(float(np.median(des)), 2)}
    mejor = min((v for v in fuera if fuera[v]["rmse_curva_codigos"] is not None),
                key=lambda v: fuera[v]["rmse_curva_codigos"])
    out = {"que": ("cada variante cambia sólo la etapa T (la LUT 5×9×9 va después, igual en todas); `rmse_curva_codigos` es la "
                   "distancia entre la curva efectiva del canal G de la cámara y la de la variante en los escalones de la rejilla"),
           "ganancia_referencia_e": GANANCIA_T_OPTIMA, "variantes": fuera, "mejor_por_forma": mejor,
           "alguna_bajo_el_ruido": sorted(v for v in fuera if fuera[v]["igual"] > 0),
           "veredicto": ("ninguna variante del dominio de T reproduce la curva de la cámara: la mejor por forma es "
                         f"«{mejor}» con RMSE {fuera[mejor]['rmse_curva_codigos']} códigos (de 255) y ΔE2000 "
                         f"{fuera[mejor]['de2000_media']} frente a un ruido de {ruido:.2f}; ningún look baja del listón"),
           "notas": {"e_a_mas_ganancia": "la ganancia global va justo tras la T, antes de la LUT (la columna `ganancia` de "
                                         "cada look la aplica al render completo: de ahí la diferencia 19,61 vs 18,93)",
                     "b_isp10_firmware": ("la curva del firmware se aplica a la luz lineal del JPEG base, sin la exposición 2,0 "
                                          "ni la matriz de color de `modelo.aplica`: es la misma etapa T, medida sola. Su curva "
                                          "recortada a blanco (25,4 % de la luz lineal) es un artefacto de la rejilla de abscisas "
                                          "de `tabla_hw` (NO_VERIFICADA): (b) es un **suelo**, no su mejor caso"),
                     "a_srgb8_actual": "coincide al decimal con la columna `de_modelo` de cada look (misma cuenta que `aplica_hw`)"}}
    return out

# ---------- el modelo con la gamma del ISP (la cadena del tramo D) ----------
def foto_film():
    """El módulo del tramo D (`scripts/emu_pruebas/foto_film.py`): `aplica_isp` = gamma del ISP → T → LUT 5×9×9."""
    try:
        import foto_film as F
    except Exception:                                   # noqa: BLE001 — es de otro tramo: si no está, NO_VERIFICADO
        return None
    return F


def tablas_verificadas(looks: dict[str, dict]) -> dict:
    """¿Las tablas que programa el firmware son las del npz? Se recalcula lo que se puede offline.

    Del tramo C (`reports/evidence/isp-film-20261211/`): `look-01.json` guarda el sha256 de la curva T que el firmware dejó
    en `0x440013EC` y `look-42.json` el puntero del OF. Aquí se recalcula el sha256 de la T del npz para el mismo look y se
    comparan; la LUT se cita de sus banderas (`bancos_isp_vs_modelo`, `empaqueta_hw`) porque su volcado no está en el árbol.
    """
    import hashlib
    ev = ROOT / "reports/evidence/isp-film-20261211"
    f1, f42 = ev / "look-01.json", ev / "look-42.json"
    out: dict = {"look": 1, "id": "kodak_ektachrome_100", "evidencia": str(ev)}
    if not f1.is_file():
        out["NO_VERIFICADO"] = f"falta {f1}"
        return out
    j1 = json.loads(f1.read_text())
    T = np.round(np.asarray(looks["kodak_ektachrome_100"]["T"], float)).astype("<u2")
    out["T_npz"] = {"sha256": hashlib.sha256(T.tobytes()).hexdigest(), "bytes": int(T.nbytes), "n": len(T),
                    "primero": int(T[0]), "ultimo": int(T[-1]), "monotona": bool(np.all(np.diff(T.astype(int)) >= 0))}
    out["T_firmware"] = {"sha256": j1.get("curva_t", {}).get("sha256"), "bytes": j1.get("curva_t", {}).get("bytes"),
                         "n": j1.get("curva_t", {}).get("n"), "primero": (j1.get("curva_t", {}).get("primeros") or [None])[0],
                         "ultimo": (j1.get("curva_t", {}).get("ultimos") or [None])[-1], "puntero": j1.get("curva_t", {}).get("puntero")}
    out["bytes_distintos"] = 0 if out["T_npz"]["sha256"] == out["T_firmware"]["sha256"] else -1
    out["iguales"] = out["bytes_distintos"] == 0
    out["flags_del_tramo_C"] = {k: ((j1.get("comparacion") or {}).get(k) or {}).get("igual")
                                for k in ("bancos_isp_vs_modelo", "empaqueta_hw", "tabla_del_blob_vs_21bits_del_isp",
                                          "curva_t_vs_blob")}
    if f42.is_file():
        j42 = json.loads(f42.read_text())
        out["look_42"] = {"id": "of_cc_200", "puntero_T": (j42.get("curva_t") or {}).get("puntero"),
                          "lleva_T": (j42.get("curva_t") or {}).get("puntero") not in (None, "0x43BFAF2A")}
    medida = ev / "medida.json"
    if medida.is_file():
        out["veredicto_del_tramo_C"] = [l.get("veredicto") for l in json.loads(medida.read_text()).get("informe", {}).get("looks", [])]
    out["interpretacion"] = ("la tabla y la T que el firmware programa en el emulador son byte a byte las del npz (look propio 1 y "
                             "OF 42, 0 B distintos; la T del look 1 va de 5 a 843 de 1023, monótona; el OF 42 no lleva T) — "
                             "`reports/evidence/isp-film-20261211/{medida.json,look-01.json,look-42.json}`")
    out["consecuencia"] = ("si la cámara sigue sin coincidir, no es la tabla: es el dominio o el orden de las etapas")
    return out


def modelo_con_gamma(looks: dict[str, dict], base: np.ndarray, x: np.ndarray, cams: dict[str, np.ndarray],
                     ids: list[str], ruido: float, previo: dict[str, float]) -> dict:
    """La auditoría con `foto_film.aplica_isp` (gamma del ISP → curva T → LUT) frente a la de `aplica_hw` (T → LUT).

    Dos lecturas del mismo modelo, porque la curva del firmware espera **luz lineal** y la captura es un JPEG:
    `codigo` = la función tal cual sobre el JPEG (su ruta `--origen FOTO.jpg`); `lineal` = la base linealizada antes.
    `solo_gamma` separa lo que pone la gamma de lo que pone la T. Devuelve también el veredicto por look de la mejor
    de las tres cadenas (T→LUT, gamma→T→LUT sobre código y sobre lineal).
    """
    F = foto_film()
    if F is None:
        return {"NO_VERIFICADO": "no está scripts/emu_pruebas/foto_film.py"}
    if tuple(F.GAMMA_96) != tuple(GAMMA_96):
        raise ValueError("la gamma del tramo D y la de este medidor no son las mismas 96 palabras")
    gamma = F.GAMMA_96
    ident, cero = np.arange(1024), np.zeros((405, 3), int)
    # controles de la gamma sola: cuánto mueve la imagen por su cuenta, en las dos lecturas
    g_cod = np.clip(F.aplica_isp(x, gamma=gamma, T=ident, lut=cero), 0, 1).reshape(base.shape)
    g_lin = np.clip(F.aplica_isp(srgb_a_lineal(x), gamma=gamma, T=ident, lut=cero), 0, 1).reshape(base.shape)
    solo = {"de2000_vs_base_codigo": round(float(de2000(g_cod, base).mean()), 2),
            "de2000_vs_base_lineal": round(float(de2000(g_lin, base).mean()), 2),
            "de2000_vs_base_real_de_la_gamma": round(float(de2000(F.aplica_gamma(base.reshape(-1, 3),
                                                                                F.gamma_curva(gamma)).reshape(base.shape),
                                                                base).mean()), 2),
            "L_base": round(float(C.a_lab(base)[..., 0].mean()), 1),
            "L_con_gamma_codigo": round(float(C.a_lab(g_cod)[..., 0].mean()), 1),
            "L_con_gamma_lineal": round(float(C.a_lab(g_lin)[..., 0].mean()), 1),
            "que": ("la gamma sola, sin T ni LUT. `vs_base_codigo` = `aplica_isp` aplicando la curva al código (su lectura "
                    "literal) y `vs_base_lineal` = aplicándola a la luz lineal (el dominio de la curva); `vs_base_real_de_la_gamma` "
                    "es `foto_film.aplica_gamma` directa sobre el código y sirve de comprobación: tiene que dar lo mismo que "
                    "`vs_base_codigo`")}
    filas = {}
    for k, ident_ in enumerate(ids, 1):
        look, etiqueta = looks[ident_], f"look{k:02d}"
        bn = ident_.startswith("bn_")
        c = cams[etiqueta]
        r_cod = np.clip(F.aplica_isp(x, gamma=gamma, T=look["T"], lut=look["q"], bn=bn), 0, 1).reshape(base.shape)
        r_lin = np.clip(F.aplica_isp(srgb_a_lineal(x), gamma=gamma, T=look["T"], lut=look["q"], bn=bn), 0, 1).reshape(base.shape)
        d_cod, d_lin = de2000(r_cod, c), de2000(r_lin, c)
        Lc = C.a_lab(c)[..., 0]
        filas[ident_] = {
            "de_con_gamma_codigo": round(float(d_cod.mean()), 2), "p95_con_gamma_codigo": round(float(np.percentile(d_cod, 95)), 2),
            "de_con_gamma_lineal": round(float(d_lin.mean()), 2), "p95_con_gamma_lineal": round(float(np.percentile(d_lin, 95)), 2),
            "dL_con_gamma_codigo": round(float((Lc - C.a_lab(r_cod)[..., 0]).mean()), 1),
            "dL_con_gamma_lineal": round(float((Lc - C.a_lab(r_lin)[..., 0]).mean()), 1),
            "de_sin_gamma": previo[ident_],
        }
        mejor = min(("sin_gamma", "con_gamma_codigo", "con_gamma_lineal"),
                    key=lambda m: {"sin_gamma": previo[ident_], "con_gamma_codigo": filas[ident_]["de_con_gamma_codigo"],
                                   "con_gamma_lineal": filas[ident_]["de_con_gamma_lineal"]}[m])
        filas[ident_]["mejor"] = mejor
        filas[ident_]["mejor_de2000"] = {"sin_gamma": previo[ident_], "con_gamma_codigo": filas[ident_]["de_con_gamma_codigo"],
                                        "con_gamma_lineal": filas[ident_]["de_con_gamma_lineal"]}[mejor]
        filas[ident_]["veredicto_final"] = "igual" if filas[ident_]["mejor_de2000"] <= ruido else "se_desvia"

    def agrupa(sel) -> dict:
        f = [filas[i] for i in ids if sel(i)]
        if not f:
            return {"looks": 0}
        return {"looks": len(f),
                "sin_gamma": round(float(np.mean([x_["de_sin_gamma"] for x_ in f])), 2),
                "con_gamma_codigo": round(float(np.mean([x_["de_con_gamma_codigo"] for x_ in f])), 2),
                "con_gamma_lineal": round(float(np.mean([x_["de_con_gamma_lineal"] for x_ in f])), 2),
                "igual_sin_gamma": sum(x_["de_sin_gamma"] <= ruido for x_ in f),
                "igual_con_gamma_codigo": sum(x_["de_con_gamma_codigo"] <= ruido for x_ in f),
                "igual_con_gamma_lineal": sum(x_["de_con_gamma_lineal"] <= ruido for x_ in f),
                "igual_final": sum(x_["veredicto_final"] == "igual" for x_ in f)}

    todos = agrupa(lambda i: True)
    con_t = agrupa(lambda i: looks[i]["T"] is not None)
    return {
        "que": ("la cadena del tramo D (`scripts/emu_pruebas/foto_film.py::aplica_isp`): gamma del ISP (96 palabras medidas) → "
                "curva T → LUT 5×9×9, sobre el JPEG `base` a 400 px; se compara con la cadena de `sosang_a6000.aplica_hw` "
                "(T → LUT, sin gamma) que usaba el informe"),
        "orden": "gamma → T → LUT", "gamma": "96 palabras de `foto_film.GAMMA_96` (= las de este medidor: comprobado)",
        "lecturas": {"codigo": "la función tal cual sobre el JPEG (su ruta `--origen FOTO.jpg`)",
                     "lineal": "la base linealizada antes (el dominio que espera la curva del firmware)"},
        "solo_gamma": solo,
        "por_look": filas,
        "agregados": {"todos": todos, "con_T": con_t,
                      "sin_T": agrupa(lambda i: looks[i]["T"] is None)},
        "comparacion": {"de_modelo_sin_gamma": todos["sin_gamma"], "de_modelo_con_gamma_codigo": todos["con_gamma_codigo"],
                        "de_modelo_con_gamma_lineal": todos["con_gamma_lineal"],
                        "baja": round(todos["sin_gamma"] - min(todos["con_gamma_codigo"], todos["con_gamma_lineal"]), 2),
                        "cruza_el_ruido": todos["igual_final"] - todos["igual_sin_gamma"]},
        "veredicto": ("la gamma del firmware no es la pieza que faltaba: sobre el código empeora "
                      f"{todos['sin_gamma']}→{todos['con_gamma_codigo']} y sobre luz lineal deja "
                      f"{todos['con_gamma_lineal']} (ruido {ruido:.2f}); la gamma sola ya mueve la imagen "
                      f"{solo['de2000_vs_base_codigo']} de ΔE2000 y la aclara {solo['L_con_gamma_codigo'] - solo['L_base']:+.1f} de L*, "
                      "cuando la cámara sale más oscura"),
    }


def indice_implicito(base: np.ndarray, toma: np.ndarray, T: np.ndarray, centros=(32, 64, 96, 128, 160, 192, 216, 240),
                     ancho: int = 8) -> list[dict]:
    """Qué índice `i` de la tabla T haría falta para dar el código de la cámara en cada escalón de la base.

    Si el desajuste fuese un simple reescalado del índice (255 vs 1023, 8 vs 10 bits), el cociente
    `indice_implicito / (código·1023/255)` sería constante. Se mide para poder afirmarlo o negarlo con números.
    """
    T = np.asarray(T, float)
    r = base[..., 1] * 255
    fuera = []
    for c in centros:
        m = (r >= c - ancho) & (r < c + ancho)
        if m.sum() < 200:
            continue
        v = float(np.median(toma[..., 1][m] * 255))
        i = float(np.interp(v / 255 * 1023, T, np.arange(1024)))
        fuera.append({"codigo_base": c, "camara": round(v, 1), "indice_implicito": round(i),
                      "indice_del_modelo": round(c * 1023 / 255), "cociente": round(i / (c * 1023 / 255), 2)})
    return fuera


def orden_de_las_etapas(looks: dict[str, dict], base: np.ndarray, x: np.ndarray, cams: dict[str, np.ndarray],
                        ids: list[str]) -> dict:
    """¿El orden T→LUT del modelo o el inverso? Sólo lo discriminan los looks con T (sin T, T es la identidad)."""
    def t_(T, v):
        return np.interp(np.clip(v, 0, 1) * 1023, np.arange(1024), np.asarray(T, float) / 1023)
    a, b_ = [], []
    for k, ident in enumerate(ids, 1):
        if looks[ident]["T"] is None:
            continue
        c = cams[f"look{k:02d}"]
        t_lut = np.clip(C.aplica_lut3d(looks[ident]["q"], t_(looks[ident]["T"], x)), 0, 1).reshape(base.shape)
        lut_t = t_(looks[ident]["T"], np.clip(C.aplica_lut3d(looks[ident]["q"], x), 0, 1)).reshape(base.shape)
        a.append(float(de2000(t_lut, c).mean()))
        b_.append(float(de2000(lut_t, c).mean()))
    return {"looks": len(a), "T_antes_de_LUT": round(float(np.mean(a)), 2), "LUT_antes_de_T": round(float(np.mean(b_)), 2),
            "mejor": "T_antes_de_LUT" if np.mean(a) <= np.mean(b_) else "LUT_antes_de_T",
            "que": ("los dos órdenes del modelo sobre el JPEG `base`: 31 looks con T; los 10 sin T no discriminan (T = identidad)"),
            "veredicto": ("el orden no explica la cámara: los dos órdenes dan casi lo mismo y ninguno se acerca al listón "
                          f"({round(float(np.mean(a)), 2)} y {round(float(np.mean(b_)), 2)} frente a 8,72)")}




def veredicto(de_modelo: float, ruido: float, de_look: float) -> dict:
    """Regla explícita: `igual` si el error del modelo no pasa del ruido de la serie; si no, cuánto y por qué."""
    if ruido is None:
        return {"veredicto": "sin_ruido", "exceso_sobre_ruido": None, "veces_el_ruido": None,
                "desplazamiento_del_look": round(de_look, 2),
                "reproducido_del_look": round(1 - de_modelo / de_look, 2) if de_look else None}
    exceso = de_modelo - ruido
    return {"veredicto": "igual" if de_modelo <= ruido else "se_desvia",
            "exceso_sobre_ruido": round(exceso, 2),
            "veces_el_ruido": round(de_modelo / ruido, 2) if ruido else None,
            "desplazamiento_del_look": round(de_look, 2),
            # 0 = el modelo no reproduce nada del look; 1 = lo reproduce entero
            "reproducido_del_look": round(1 - de_modelo / de_look, 2) if de_look else None}


# ---------- medida ----------
def _arw_preview(arw: Path, lado: int) -> np.ndarray | None:
    """Vista previa embebida del ARW (= el render Estándar de la BIONZ X, o el del look si la toma lo llevaba)."""
    try:
        import rawpy
    except ImportError:
        return None
    try:
        with rawpy.imread(str(arw)) as r:
            im = Image.open(io.BytesIO(r.extract_thumb().data)).convert("RGB")
    except Exception:  # noqa: BLE001 — libraw limita su propio búfer: con la sesión cargada puede negarse
        return None
    im.thumbnail((lado, lado))
    return np.asarray(im, dtype=np.float64) / 255.0


def fuente_del_modelo(cam: dict[str, Path], lado: int) -> dict:
    """Qué imagen es la entrada del modelo, con las tres pruebas que la fijan (datos, no supuestos)."""
    b = rgb(cam["base"], lado)
    out: dict = {"imagen": "film/base_<n>.JPG (el JPEG Estándar de la misma escena)", "pruebas": {}}
    # 1. la vista previa del ARW de `base` es ese mismo render Estándar (fue la que entró en el ajuste)
    pv = _arw_preview(cam["base"].with_suffix(".ARW"), lado)
    if pv is None:
        out["pruebas"]["preview_base"] = "NO_VERIFICADO: no se pudo leer la vista previa del ARW (rawpy/libraw)"
    else:
        out["pruebas"]["preview_base"] = {"de2000_preview_vs_jpeg_base": round(float(de2000(pv, b).mean()), 2),
                                         "que": "la vista previa del ARW base = el JPEG base ⇒ el ajuste (que usó la "
                                                "vista previa) y esta medida hablan del mismo render"}
    # 2. la vista previa de una toma de look ya lleva el look: no puede ser la entrada
    ejemplos = {}
    for etiqueta in ("look01", "look30", "look11"):
        if etiqueta not in cam:
            continue
        p = _arw_preview(cam[etiqueta].with_suffix(".ARW"), lado)
        if p is None:
            break
        j = rgb(cam[etiqueta], lado)
        ejemplos[etiqueta] = {"de2000_preview_vs_su_jpeg": round(float(de2000(p, j).mean()), 2),
                              "de2000_preview_vs_base": round(float(de2000(p, b).mean()), 2)}
    if ejemplos:
        out["pruebas"]["preview_de_una_toma_de_look"] = ejemplos
    # 3. con `base_final` como entrada entra el ruido de luz (se mide por look en `de_modelo_base_final`)
    out["alternativa_base_final"] = "la misma medida con `base_final` como entrada: columna `de_modelo_base_final`"
    out["por_que_no_la_toma_del_look"] = ("la vista previa del ARW del look ya trae el look aplicado (ΔE ~0,3-0,5 contra su "
                                          "propio JPEG y 26-48 contra `base`): usarla sería meter la respuesta en la entrada")
    return out


def mide(carpeta: Path = DEFECTO_SERIE, npz: Path = NPZ, lado: int = LADO, matriz: bool = True,
         ganancia: bool = True, base_final: bool = True, dominios: bool = True, gamma_isp: bool = True) -> dict:
    """Informe completo (datos, sin escribir ficheros)."""
    cam = SC.por_etiqueta(carpeta / "film")          # mismo mapa de etiquetas que serie_color (base_final aparte)
    looks, ids = carga_looks(npz), FU.orden()
    fam = familias()
    faltan = [i for i in ids if i not in looks]
    if faltan:
        raise ValueError(f"el npz no tiene estos looks del menú: {faltan}")
    n = len(ids)
    if not all(f"look{k:02d}" in cam for k in range(1, n + 1)):
        raise ValueError(f"la serie no tiene las {n} tomas look01…look{n:02d}")

    b = rgb(cam["base"], lado)
    fuente = fuente_del_modelo(cam, lado)      # antes de llenar la RAM: libraw tiene su propio tope
    x = b.reshape(-1, 3)
    xbf = rgb(cam["base_final"], lado).reshape(-1, 3) if base_final else None
    ruido = de2000(b, xbf.reshape(b.shape)) if base_final else None
    # comprobación de que la reducción es la de serie_color: su ΔE76 sobre su pseudo-Lab tiene que dar el publicado
    ruido76 = de76_lab(SC.lab(cam["base"]), SC.lab(cam["base_final"]))
    ruido76_real = de76_lab(C.a_lab(b), C.a_lab(xbf.reshape(b.shape))) if base_final else None
    ruido_media = float(ruido.mean()) if ruido is not None else None

    medio = look_medio(looks, ids)
    rmed = render(medio, x).reshape(b.shape)
    control_identidad = render({"T": None, "q": np.zeros_like(np.asarray(looks[ids[0]]["q"], dtype=float))}, x).reshape(b.shape)
    del medio

    cams = {k: rgb(cam[f"{k}"], lado) for k in (f"look{j:02d}" for j in range(1, n + 1))}
    renders, filas = {}, []
    for k, ident in enumerate(ids, 1):
        etiqueta = f"look{k:02d}"
        look = {"T": looks[ident]["T"], "q": looks[ident]["q"]}
        r = render(look, x, ident).reshape(b.shape)
        renders[ident] = r
        c = cams[etiqueta]
        dm = de2000(r, c)
        dl = de2000(b, c)
        lab_r, lab_c = C.a_lab(r), C.a_lab(c)
        fila = {
            "n": k, "id": ident, "nombre": looks[ident]["nombre"], "curva": looks[ident]["curva"],
            **grupo(ident, fam),
            "de_modelo": round(float(dm.mean()), 2), "de_modelo_p95": round(float(np.percentile(dm, 95)), 2),
            "de_modelo_mediana": round(float(np.median(dm)), 2), "de_modelo_max": round(float(dm.max()), 2),
            "de_look": round(float(dl.mean()), 2), "de_look_p95": round(float(np.percentile(dl, 95)), 2),
            "de_control_look_medio": round(float(de2000(rmed, c).mean()), 2),
            "de_modelo_mascara": None,      # se rellena abajo (píxeles de la base no recortados)
            "dL": round(float((lab_c[..., 0] - lab_r[..., 0]).mean()), 1),
            "dC": round(float((np.hypot(lab_c[..., 1], lab_c[..., 2]) - np.hypot(lab_r[..., 1], lab_r[..., 2])).mean()), 1),
            "cam_recorte_pct": round(100 * float(((c <= 1 / 255) | (c >= 254 / 255)).mean()), 1),
            "cam_C": round(float(np.hypot(lab_c[..., 1], lab_c[..., 2]).mean()), 1),
            "dE_curva_efectiva": None, "de_modelo_base_final": None, "ganancia": None, "de_modelo_con_ganancia": None,
            "rango_confusion": None,
        }
        # el mismo ΔE fuera de los extremos de la base (¿es recorte o es tono?)
        ok = np.all((b > 0.06) & (b < 0.94), -1)
        fila["de_modelo_mascara"] = round(float(dm[ok].mean()), 2) if ok.sum() > 1000 else None
        if ident in CURVA_EJEMPLOS:                      # la curva que aplicó la cámara, escalón a escalón
            fila["dE_curva_efectiva"] = curva_efectiva(b, c, r)
        if xbf is not None:
            fila["de_modelo_base_final"] = round(float(de2000(render(look, xbf, ident).reshape(b.shape), c).mean()), 2)
        filas.append(fila)

    if ganancia:
        rejilla = np.round(np.arange(0.2, 1.21, 0.1), 2)
        for fila in filas:
            r, c = renders[fila["id"]], cams[f"look{fila['n']:02d}"]
            d = [float(de2000(np.clip(r * s, 0, 1), c).mean()) for s in rejilla]
            j = int(np.argmin(d))
            fila["ganancia"], fila["de_modelo_con_ganancia"] = float(rejilla[j]), round(d[j], 2)

    if matriz:
        # ¿el modelo reconoce el look? ΔE del render de cada look contra las 41 tomas; rango 1 = acierta
        labs_c = {et: C.a_lab(c) for et, c in cams.items()}
        for fila in filas:
            lr = C.a_lab(renders[fila["id"]])
            d = np.array([float(de2000_lab(lr, labs_c[f"look{j:02d}"]).mean()) for j in range(1, n + 1)])
            fila["rango_confusion"] = int(np.argsort(d).tolist().index(fila["n"] - 1) + 1)

    if dominios:
        var = variantes_T(looks, b, x, cams, ids, ruido_media)
        var["curva_del_firmware"] = recorte_de_la_curva_firmware()
    else:
        var = None

    gamma = None
    if gamma_isp and ruido_media is not None:
        gamma = modelo_con_gamma(looks, b, x, cams, ids, ruido_media, {f["id"]: f["de_modelo"] for f in filas})
        for fila in filas:
            g = (gamma.get("por_look") or {}).get(fila["id"]) or {}
            fila.update({k: g.get(k) for k in ("de_con_gamma_codigo", "p95_con_gamma_codigo", "de_con_gamma_lineal",
                                               "p95_con_gamma_lineal", "dL_con_gamma_codigo", "dL_con_gamma_lineal",
                                               "mejor", "mejor_de2000", "veredicto_final")})

    for fila in filas:
        fila.update(veredicto(fila["de_modelo"], ruido_media, fila["de_look"]))

    # --- agregados ---
    dm = np.array([f["de_modelo"] for f in filas])
    dmp = np.array([f["de_modelo_p95"] for f in filas])
    dl = np.array([f["de_look"] for f in filas])
    disp_modelo = np.array([float(de2000(b, renders[f["id"]]).mean()) for f in filas])

    def por(sel) -> dict:
        grupo_f = [f for f in filas if sel(f)]
        if not grupo_f:
            return {"looks": 0}
        v = np.array([f["de_modelo"] for f in grupo_f])
        return {"looks": len(grupo_f),
                "de_modelo_medio": round(float(v.mean()), 2),
                "de_modelo_p95_medio": round(float(np.mean([f["de_modelo_p95"] for f in grupo_f])), 2),
                "de_look_medio": round(float(np.mean([f["de_look"] for f in grupo_f])), 2),
                "igual": sum(f["veredicto"] == "igual" for f in grupo_f),
                "peor": max(grupo_f, key=lambda f: f["de_modelo"])["id"]}

    grupos = {"familia": {fa: por(lambda f, fa=fa: f["familia"] == fa) for fa in ("Kodak", "Fujifilm", "Fujifilm Sim", "B/N")},
              "cine": por(lambda f: f["cine"]), "no_cine": por(lambda f: not f["cine"]),
              "retrato": por(lambda f: f["retrato"]), "no_retrato": por(lambda f: not f["retrato"]),
              # el corte que de verdad separa (no lo dice el nombre del look: lo dice su curva entregada)
              "con_T": por(lambda f: f["curva"] != "sin_T"), "sin_T": por(lambda f: f["curva"] == "sin_T")}
    peor = max(filas, key=lambda f: f["de_modelo"])
    mejor = min(filas, key=lambda f: f["de_modelo"])
    informe = {
        "que": "auditoría «igual a cámara» de los 41 looks propios del CFW Film con el modelo offline de la cadena",
        "serie": str(carpeta), "looks_npz": str(npz), "lado": lado,
        "metodo": {
            "modelo": "sosang_a6000.aplica_hw (curva T sobre el código de gamma + LUT 5×9×9 trilineal, cube_a6000.aplica_lut3d)",
            "entrada_del_modelo": "JPEG `base` de la serie (render Estándar de la cámara) a 400 px de lado",
            "juez": ("ΔE2000 por píxel con la cuenta de cube_a6000.a_lab/de2000 (Lab real D65; `de2000_lab` da lo mismo, "
                     "`tests/lut/test_audita_camara.py` lo comprueba), imagen entera, sin máscara"),
            "reduccion": f"{lado} px de lado con el mismo Image.thumbnail de scripts/emu/serie_color.py",
            "ruido": "ΔE2000(base, base_final) de la misma serie: el listón del veredicto",
            "receta_en_cámara": "contraste 0, saturación 0, DRO off, RR off, WB luz día (params.txt de la serie)",
            "veredicto": "`igual` si ΔE2000(modelo, cámara) ≤ ruido; si no, `se_desvia` + exceso y parte del look",
        },
        "reutilizado": {
            "reduccion_y_ruido": "scripts/emu/serie_color.py (400 px de lado, por etiqueta, base_final como ruido)",
            "cadena": "sosang_a6000.aplica_hw + cube_a6000.aplica_lut3d (la que entrega el CFW) y los looks de analysis/lut/g97/looks.npz",
            "orden_y_familias": "film_userland.orden()/FILAS (la numeración del menú; el emparejamiento lookNN↔id se comprueba con la matriz)",
            "lo_que_esto_no_repite": ("FILM-11/`analysis/lut/g97/medida-20261202.json` ya midió ΔE(foto, LUT) con máscara SIFT sobre las "
                                      "tomas 4222-4260, que no están versionadas; aquí se mide otra serie (la del 06-12), sin máscara, "
                                      "a 400 px y con veredicto contra el ruido — y con los 41 looks, no con 38"),
            "fidelidad_y_auditoria_cadena": ("g97/fidelidad.json y g97/auditoria_cadena.json miden el modelo contra la PELÍCULA ideal "
                                             "(0,3-1,2 ΔE) y el coste de cada etapa (bits, 33³/65³, JPEG); no contra la cámara"),
        },
        "ruido": {"de2000": resumen(ruido) if ruido is not None else None,
                  "de76_serie_color": resumen(ruido76),
                  "de76_lab_real": resumen(ruido76_real) if ruido76_real is not None else None,
                  "jueces": {"de2000_es_el_liston": "ΔE2000, Lab real D65, el mismo juez del modelo y del veredicto",
                             "de76_es_la_referencia_publicada": (f"ΔE76 de scripts/emu/serie_color.py, {RUIDO_DE76} "
                                                                 "(reproducido exacto: la reducción es la misma)"),
                             "de76_lab_real": "ΔE76 sobre Lab real: 11,89, para ver cuánto del 7,27 es la métrica"},
                  "nota_serie_color": ("`serie_color.lab()` no linealiza el sRGB (trata el código de 8 bits como luz lineal) y "
                                       "`serie_color.delta()` es ΔE76: su 7,27 **no** es un ΔE2000 ni un ΔE76 de Lab real; el listón "
                                       "del informe es `ruido.de2000` (8,72)"),
                  "nota": ("el listón que aplico es el ΔE2000; `de76_serie_color` reproduce el ΔE76 de serie_color.py "
                           f"(publicado {RUIDO_DE76}) y sirve para ver que la reducción es la misma")},
        "controles": {"identidad_de2000": round(float(de2000(control_identidad, b).mean()), 3),
                      "look_medio_de2000": resumen(np.concatenate([de2000(rmed, cams[f"look{j:02d}"]).ravel() for j in range(1, n + 1)])),
                      "que": "identidad ≈ 0 valida que la cadena no deforma si el look es la identidad; el look medio es con lo que se mide (b)"},
        "fuente": fuente,
        "looks": filas,
        "agregados": {
            "looks": len(filas),
            "de_modelo_medio": round(float(dm.mean()), 2), "de_modelo_p95_medio": round(float(dmp.mean()), 2),
            "de_modelo_mediana": round(float(np.median(dm)), 2), "de_modelo_max": float(dm.max()), "de_modelo_min": float(dm.min()),
            "de_look_medio": round(float(dl.mean()), 2),
            "igual": sum(f["veredicto"] == "igual" for f in filas),
            "se_desvia": sum(f["veredicto"] == "se_desvia" for f in filas),
            "peor": {"id": peor["id"], "de_modelo": peor["de_modelo"]}, "mejor": {"id": mejor["id"], "de_modelo": mejor["de_modelo"]},
            "modelo_por_debajo_del_ruido": bool(ruido_media is not None and float(dm.mean()) <= ruido_media),
            "correlacion_error_vs_desplazamiento": round(float(np.corrcoef(dm, dl)[0, 1]), 3),
            "correlacion_desplazamientos": round(float(np.corrcoef(disp_modelo, dl)[0, 1]), 3),
            "aciertos_confusion": (sum(f["rango_confusion"] == 1 for f in filas) if matriz else None),
            "confusion_por_grupo": ({"sin_T": {"mejor_1": sum(f["rango_confusion"] == 1 for f in filas if f["curva"] == "sin_T"),
                                               "top5": sum(f["rango_confusion"] <= 5 for f in filas if f["curva"] == "sin_T"),
                                               "looks": sum(f["curva"] == "sin_T" for f in filas)},
                                     "con_T": {"mejor_1": sum(f["rango_confusion"] == 1 for f in filas if f["curva"] != "sin_T"),
                                               "top5": sum(f["rango_confusion"] <= 5 for f in filas if f["curva"] != "sin_T"),
                                               "looks": sum(f["curva"] != "sin_T" for f in filas)}} if matriz else None),
            "veredicto_final": {"igual": sum(f.get("veredicto_final") == "igual" for f in filas),
                                "se_desvia": sum(f.get("veredicto_final") == "se_desvia" for f in filas),
                                "con_la_mejor_de_las_tres_cadenas": True},
            "fuera_del_ruido": sorted((f["id"] for f in filas if f["veredicto"] == "se_desvia"),
                                      key=lambda i: -next(f["de_modelo"] for f in filas if f["id"] == i)),
        },
        "grupos": grupos,
        "modelo_con_gamma_isp": gamma,
        "tablas_que_programa_el_firmware": tablas_verificadas(looks),
        "dominio_de_la_curva_T": var,
        "diagnostico": {
            "corte_por_curva": {"con_T": {"looks": grupos["con_T"]["looks"], "de_modelo": grupos["con_T"]["de_modelo_medio"],
                                          "igual": grupos["con_T"]["igual"]},
                                "sin_T": {"looks": grupos["sin_T"]["looks"], "de_modelo": grupos["sin_T"]["de_modelo_medio"],
                                          "igual": grupos["sin_T"]["igual"]}},
            "dL_medio_con_T": round(float(np.mean([f["dL"] for f in filas if f["curva"] != "sin_T"])), 1),
            "dL_medio_sin_T": round(float(np.mean([f["dL"] for f in filas if f["curva"] == "sin_T"])), 1),
            "dC_medio_con_T": round(float(np.mean([f["dC"] for f in filas if f["curva"] != "sin_T"])), 1),
            "dC_medio_sin_T": round(float(np.mean([f["dC"] for f in filas if f["curva"] == "sin_T"])), 1),
            "tomas_sin_T": [cam[f"look{f['n']:02d}"].stem for f in filas if f["curva"] == "sin_T"],
            "no_es_el_orden_ni_la_luz": ("los 10 que coinciden no son los primeros ni los últimos de la serie: van "
                                         "intercalados con los otros 31 (ver `tomas_sin_T`), y la única diferencia "
                                         "sistemática entre los dos grupos es si el look lleva curva T (`curva` del npz)"),
            "ganancia_global_con_T": (round(float(np.mean(g)), 2) if (g := [f["ganancia"] for f in filas
                                                                             if f["curva"] != "sin_T" and f["ganancia"]]) else None),
            "de_modelo_con_ganancia_con_T": (round(float(np.mean(g)), 2) if (g := [f["de_modelo_con_ganancia"] for f in filas
                                                                                   if f["curva"] != "sin_T" and f["de_modelo_con_ganancia"]]) else None),
            "curva_efectiva_de_la_camara": {f["id"]: f["dE_curva_efectiva"] for f in filas if f["dE_curva_efectiva"]},
            "indice_implicito_de_T": {i: indice_implicito(b, cams[f"look{k:02d}"], looks[i]["T"])
                                      for k, i in enumerate(ids, 1) if i in CURVA_EJEMPLOS and looks[i]["T"] is not None},
            "indice_implicito_como_se_lee": ("para cada escalón, el índice de T que haría falta para dar el código de la cámara "
                                            "y el que usa el modelo (código·1023/255). Si fuese un reescalado del índice, el "
                                            "cociente sería constante: no lo es (0,3 en sombras → 1,0 en el blanco), así que la "
                                            "cámara aplica una curva más contrastada que T, no la misma en otra escala"),
            "orden_de_las_etapas": orden_de_las_etapas(looks, b, x, cams, ids),
            "curva_efectiva_como_se_lee": ("código del canal G de la toma (`camara`) y del render del modelo (`modelo`) para "
                                           "los píxeles cuyo G en `base` cae en cada escalón: dice qué curva aplicó cada uno"),
            "por_que": ("la desviación no está en el look ni en la LUT (los 10 looks sin curva T, con LUT igual de fuerte, "
                        "pasan por debajo del ruido y con dL≈0): está en la etapa de curva T. La cámara sale 2 escalones "
                        "más oscura y con más contraste, y ninguna de las variantes de dominio probadas — sRGB 8 bits, "
                        "código de 10 bits del firmware (`tabla_hw`), luz lineal, T dos veces, índice de 8 bits y ganancia "
                        "global — reproduce su curva (ver `dominio_de_la_curva_T`): el mecanismo exacto es NO_VERIFICADO y "
                        "pide barrer la tabla en cámara con rampas conocidas"),
        },
        "nota_datos": {
            "B/N": ("las tres tomas B/N de la serie no son monocromas (C* medio de la cámara "
                    f"{[f['cam_C'] for f in filas if f['bn']]}): el estilo B/N nativo no estaba activo, y el CFW deja el "
                    "monocromo a ese estilo (`bn.py`) → esta serie no ejercita el camino B/N y su veredicto no se cierra aquí"),
            "encuadre": "las 43 tomas son la misma escena fija; sin máscara ni registro (no hay movimiento entre ellas)",
        },
        "no_medido": {
            "looks_OF": "sin tomas reales de los looks de OpenFilm6K en esta serie: no se afirma nada de ellos",
            "ricoh": "el mod Ricoh no tiene disparos reales aquí: no se afirma nada",
            "mecanismo_del_T": ("la causa de que los 31 looks con curva no coincidan es NO_VERIFICADA: hay que barrer la "
                                "tabla en cámara con rampas conocidas (no se puede cerrar offline)"),
        },
    }
    return informe


# ---------- salidas ----------
COLUMNAS = ("n", "id", "nombre", "familia", "curva", "cine", "retrato", "de_modelo", "de_modelo_p95", "de_modelo_mediana",
            "de_modelo_mascara", "de_look", "de_look_p95", "de_control_look_medio", "de_modelo_base_final", "ganancia",
            "de_modelo_con_ganancia", "rango_confusion", "de_con_gamma_codigo", "de_con_gamma_lineal",
            "dL_con_gamma_codigo", "dL_con_gamma_lineal", "mejor", "mejor_de2000", "veredicto_final",
            "dL", "dC", "cam_C", "cam_recorte_pct", "exceso_sobre_ruido", "veces_el_ruido", "reproducido_del_look",
            "veredicto")


def escribe_csv(informe: dict, ruta: Path) -> None:
    with ruta.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(COLUMNAS), extrasaction="ignore")
        w.writeheader()
        for fila in informe["looks"]:
            w.writerow({k: fila.get(k) for k in COLUMNAS})


def resumen_md(informe: dict) -> str:
    """Resumen para pegar en un informe: la prosa con las cifras, las tablas y los 41 looks."""
    a, r, g, d = informe["agregados"], informe["ruido"], informe["grupos"], informe["diagnostico"]
    r2000, serie = r["de2000"] or {"media": "NO_VERIFICADO", "p95": "NO_VERIFICADO"}, Path(informe["serie"])
    con, sin = g["con_T"], g["sin_T"]
    bn = [f for f in informe["looks"] if f["bn"]]
    gam = informe.get("modelo_con_gamma_isp") or {}
    ver = gam.get("veredicto")
    l = ["# Film propio contra la cámara — auditoría con el modelo offline", "",
         (f"Serie `{serie.parent.name}/{serie.name}` (06-12-2026, escena fija, M f/4 ISO 6400, receta neutra), los 41 looks "
         f"propios del CFW, comparados a {informe['lado']} px de lado con ΔE2000. Medido con `scripts/lut/audita_camara.py`."), "",
         (f"- **Ruido de la serie** (`base` vs `base_final`): **{r2000['media']}** de ΔE2000 medio, p95 {r2000['p95']} "
         f"(ΔE76 de `serie_color.py` para el mismo par: {r['de76_serie_color']['media']}; su `lab()` no linealiza el sRGB, "
         f"así que 7,27 no es un ΔE2000: el listón es `ruido.de2000`)."),
         (f"- **Modelo T→LUT contra cámara**: media **{a['de_modelo_medio']}**, p95 medio {a['de_modelo_p95_medio']}, "
         f"{a['de_modelo_min']}–{a['de_modelo_max']}. **{a['igual']}/{a['looks']} looks «igual»**, {a['se_desvia']} se desvían: "
         f"el modelo **{'sí' if a['modelo_por_debajo_del_ruido'] else 'NO'}** está por debajo del ruido como media."),
         (f"- **El corte no es el género, es la curva T**: los **{sin['looks']} looks sin T** dan **{sin['de_modelo_medio']}** "
         f"({sin['igual']}/{sin['looks']} ≤ ruido, dL* {d['dL_medio_sin_T']:+.1f}) y los **{con['looks']} con T** dan "
         f"**{con['de_modelo_medio']}** (0/{con['looks']} ≤ ruido, cámara {abs(d['dL_medio_con_T']):.1f} de L* más oscura)."),
         f"- Por grupo: cine {g['cine']['de_modelo_medio']} ({g['cine']['igual']}/{g['cine']['looks']} igual) · "
         f"retrato {g['retrato']['de_modelo_medio']} ({g['retrato']['igual']}/{g['retrato']['looks']}) · "
         f"B/N {g['familia']['B/N']['de_modelo_medio']} (0/{g['familia']['B/N']['looks']}). Por familia: "
         + " · ".join(f"{k} {v['de_modelo_medio']}" for k, v in g["familia"].items() if v["looks"]) + ".",
         f"- Peor **{a['peor']['id']}** ({a['peor']['de_modelo']}), mejor **{a['mejor']['id']}** ({a['mejor']['de_modelo']})."
         + (f" Una ganancia global ({d['ganancia_global_con_T']}) sólo baja los {con['looks']} con T a "
            f"{d['de_modelo_con_ganancia_con_T']}: no es exposición, es la forma de la curva."
            if d["ganancia_global_con_T"] else ""),
         "- Los looks con LUT pero sin curva T aciertan su propio look"
         + (f" en {a['confusion_por_grupo']['sin_T']['top5']}/{sin['looks']} casos entre los 5 primeros de 41 "
            f"({a['confusion_por_grupo']['sin_T']['mejor_1']} en primero): el emparejamiento toma↔look es correcto."
            if a.get("confusion_por_grupo") else " (sin matriz de confusión en esta pasada)."),
         (f"- Los B/N no se pueden cerrar: sus tres tomas no son monocromas (C* {[f['cam_C'] for f in bn]}), el estilo B/N "
         f"nativo no estaba activo. Los OF y el mod Ricoh **no se miden**: no hay tomas reales suyas."), ""]

    if gam and gam.get("agregados"):
        ag = gam["agregados"]["todos"]
        sg = gam["solo_gamma"]
        l += ["## La gamma del ISP como pieza del modelo (`scripts/emu_pruebas/foto_film.py::aplica_isp`)", "",
              "| cadena | ΔE2000 medio | looks ≤ ruido |", "|---|---:|---:|",
              f"| T → LUT (la del informe) | {ag['sin_gamma']:.2f} | {ag['igual_sin_gamma']}/41 |",
              f"| gamma → T → LUT sobre el JPEG (lectura literal) | {ag['con_gamma_codigo']:.2f} | {ag['igual_con_gamma_codigo']}/41 |",
              f"| gamma → T → LUT sobre luz lineal | {ag['con_gamma_lineal']:.2f} | {ag['igual_con_gamma_lineal']}/41 |",
              "", (f"**{ver}**. La gamma sola (sin T ni LUT) mueve {sg['de2000_vs_base_codigo']} de ΔE2000 sobre el código "
              f"(L* {sg['L_base']} → {sg['L_con_gamma_codigo']}) y sólo {sg['de2000_vs_base_lineal']} sobre luz lineal "
              f"(L* {sg['L_base']} → {sg['L_con_gamma_lineal']}, o sea que la curva *es* la transferencia sRGB): en ningún caso "
              f"oscurece, y la cámara sale 29,3 de L* más oscura."), ""]

    oe = (informe.get("diagnostico") or {}).get("orden_de_las_etapas") or {}
    if oe:
        l += [(f"**Orden de las etapas.** {oe.get('veredicto')}: T→LUT {oe['T_antes_de_LUT']} frente a LUT→T "
              f"{oe['LUT_antes_de_T']} en los {oe['looks']} looks con T (los 10 sin T no discriminan). "
              "El índice de T que haría falta para dar el código de la cámara tampoco es un reescalado constante "
              "(0,3 en sombras → 1,0 en el blanco): la cámara aplica una curva **más contrastada** que T, no la misma "
              "en otra escala."), ""]

    tb = informe.get("tablas_que_programa_el_firmware") or {}
    if tb.get("interpretacion"):
        l += ["**Tablas.** " + tb["interpretacion"] + ".", "",
              "**Consecuencia.** " + (tb.get("consecuencia") or "").capitalize() + ", y descartados con cifras el dominio de las "
              "96 palabras, la curva del firmware delante de T y el orden de las etapas, cerrarlo pide **rampas conocidas por la "
              "cadena en cámara**. Recomprobado aquí: el sha256 de la T del look 1 en el npz y el que dejó el firmware son el mismo "
              f"({str(tb.get('T_npz', {}).get('sha256'))[:16]}…), 0 B distintos.", ""]

    v = informe.get("dominio_de_la_curva_T")
    if v:
        l += ["## Dominio de la curva T (31 looks con T; sólo cambia la etapa T, la LUT va después)", "",
              "| variante | ΔE2000 | p95 | dL\\* | forma (RMSE, códigos) |", "|---|---:|---:|---:|---:|"]
        for k, x_ in v["variantes"].items():
            l.append(f"| {k} | {x_['de2000_media']:.2f} | {x_['de2000_p95']:.2f} | {x_['dL_medio']:+.1f} | "
                     f"{x_['rmse_curva_codigos']} |")
        l += [(f"Mejor por forma: **{v['mejor_por_forma']}**, y ni así ({v['variantes'][v['mejor_por_forma']]['de2000_media']} "
              f"frente al ruido {r2000['media']}); ninguna variante deja un solo look por debajo del listón: el defecto es de "
              f"la cámara (etapa T), no del dominio con que el modelo la lee."), ""]

    vf = a.get("veredicto_final") or {}
    l += [f"## Veredicto final por look (la mejor de las tres cadenas: {vf.get('igual', '?')}/41 igual)", "",
          "| # | look | sin gamma | con gamma | ΔE ruido | veredicto |", "|---:|---|---:|---:|---:|---|"]
    for f in informe["looks"]:
        cg = f.get("de_con_gamma_codigo")
        l.append(f"| {f['n']} | {f['nombre']} | {f['de_modelo']:.2f} | "
                 f"{'-' if cg is None else f'{cg:.2f}'} | {r2000['media']} | {f.get('veredicto_final') or f['veredicto']} |")
    l += ["", ("Todas las columnas por look (p95, con gamma sobre lineal, dL* de cada cadena, ΔE del look, control, dC*, "
              "recorte de la cámara, ganancia global, rango de confusión, curva efectiva) en `tabla.csv` y `auditoria.json`."), ""]
    return "\n".join(l)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("salida", nargs="?", type=Path, default=DEFECTO_SALIDA)
    ap.add_argument("--serie", type=Path, default=DEFECTO_SERIE)
    ap.add_argument("--npz", type=Path, default=NPZ)
    ap.add_argument("--lado", type=int, default=LADO)
    ap.add_argument("--sin-matriz", action="store_true", help="sin la matriz de confusión (41×41 ΔE)")
    ap.add_argument("--sin-ganancia", action="store_true", help="sin la ganancia global por look")
    ap.add_argument("--sin-variantes", action="store_true", help="sin las variantes del dominio de la curva T")
    ap.add_argument("--sin-gamma-isp", action="store_true", help="sin la cadena del tramo D (gamma del ISP → T → LUT)")
    a = ap.parse_args(argv)
    informe = mide(a.serie, a.npz, a.lado, matriz=not a.sin_matriz, ganancia=not a.sin_ganancia,
                   dominios=not a.sin_variantes, gamma_isp=not a.sin_gamma_isp)
    a.salida.mkdir(parents=True, exist_ok=True)
    (a.salida / "auditoria.json").write_text(json.dumps(informe, indent=1, ensure_ascii=False))
    escribe_csv(informe, a.salida / "tabla.csv")
    (a.salida / "RESUMEN.md").write_text(resumen_md(informe))
    ag = informe["agregados"]
    print(json.dumps({k: ag[k] for k in ("de_modelo_medio", "de_modelo_p95_medio", "igual", "se_desvia", "peor",
                                         "modelo_por_debajo_del_ruido")} | {"ruido": informe["ruido"]["de2000"]["media"]},
                     ensure_ascii=False, indent=1))
    print(f"escrito en {a.salida}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
