#!/usr/bin/env python3
"""FILM-17 — ΔE2000 **predicho** por look: qué parte de la desviación medida es la receta y qué parte es la cadena.

Parte de la única medida en cámara que hay (`analysis/lut/g97/medida-20261202.json`, del informe FILM-11: 38 looks,
fotos 4222…4260) y la descompone con el modelo del núcleo, sin volver a tocar las fotos (no están versionadas):

1. **Reproducción** (`pitagoras`): la foto real frente a la referencia se descompone en cuadratura,
   ΔE(real, ref)² ≈ ΔE(real, LUT)² + ΔE(LUT, ref)², donde el primer sumando es lo que la receta nativa suma encima de la
   LUT y el segundo es la cadena curva + LUT 5×9×9 frente a la película. La misma columna `de_lut_ref` es, por tanto, la
   predicción de la foto **sin** receta — y el residuo contra la descomposición mide si el modelo sirve.
2. **Causas** (`causas`): DRO, A-B/G-M y estilo+saturación+contraste de la receta, con regresión y validación de deja-uno-fuera;
   el sesgo común de b* que no explica ningún término (NO_VERIFICADO); el orden curva/LUT (medido: cuánto costaría invertirlo)
   y el alcance de la rejilla 5×9×9 (cuánto del sesgo común cabe en ella).
3. **Antes/después** (`informe`): ΔE medido con la receta de RecipeLab (antes) y ΔE predicho con la receta neutra que escribe
   `film_userland.receta_gui` desde G119 (después), más el escenario de solo quitar un término.

Shortcut: el acoplamiento es a nivel de **vectores medios de Lab** sobre la máscara común, no por píxel; un ΔE2000 por píxel
necesita las tomas y los ARW, que no están en el árbol. Y el sesgo común de b* puede ser del adaptador o de la referencia
(NO_VERIFICADO): no se corrige ninguna LUT con él.
uso: film_medida.py [--json SALIDA] [--pixeles N]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut")]
MEDIDA = ROOT / "analysis/lut/g97/medida-20261202.json"
NPZ = ROOT / "analysis/lut/g97/looks.npz"
#: Campos de la receta de la GUI que **no** son neutros y por tanto separan la foto de la LUT: (índice, nombre, neutro).
CAMPOS = ((0, "balance", 1), (1, "kelvin", 5500), (2, "A-B", 0), (3, "G-M", 0), (4, "estilo", 1), (5, "contraste", 0), (6, "saturación", 0), (8, "DRO", 0))
NEUTRA = (1, 5500, 0, 0, 1, 0, 0, 0, 0)          # la que deja `film_userland.receta_gui` (nitidez aparte)


def medida() -> list[dict]:
    """Las 38 filas medidas, con el id del catálogo (el orden de las tomas es el del menú, `film_userland.orden()`)."""
    import film_userland as FU
    d = json.loads(MEDIDA.read_text())
    ids = FU.orden()[:len(d["looks"])]
    return [r | {"id": i} for r, i in zip(d["looks"], ids)]


def receta_medida(i: str) -> list[int]:
    """La receta que el CFW escribía al hacer las tomas (pre-G119): RECIPELAB pasado a los setters de la GUI."""
    import film_userland as FU
    est, sat, con, nit, wb, k, ab, gm, _ev, dro = FU.RECIPELAB[FU.RECETA_DE[i]]
    kel = wb == 14
    return [FU.WB_KELVIN if kel else FU.WB_AWB, k if kel else FU.K_AWB, ab, gm, est, con, sat, nit,
            0 if dro == 0 else 1 if dro == 6 else dro + 1]


def receta_actual(i: str) -> list[int]:
    """La receta que el CFW escribe hoy (G119: color y tono neutros, solo la nitidez de RecipeLab)."""
    import film_userland as FU
    return FU.receta_gui(FU.RECETA_DE.get(i, i))


def desvios(rec: list[int]) -> dict[str, int]:
    """Campos de la receta que no son neutros → cuánto se apartan (la nitidez no entra: no toca color)."""
    return {n: int(rec[j] - v) for j, n, v in CAMPOS if rec[j] != v}


# ---------------------------------------------------------------- 1. reproducción
def pitagoras(filas: list[dict] | None = None) -> dict:
    """ΔE(real,ref) frente a su descomposición en cuadratura; devuelve el residuo por look y su RMS."""
    filas = filas if filas is not None else medida()
    out = []
    for r in filas:
        pred = float(max(r["de_real_ref"] ** 2 - r["de_real_lut"] ** 2, 0.0) ** 0.5)
        out.append({"id": r["id"], "look": r["look"], "de_real_ref": r["de_real_ref"], "de_receta": r["de_real_lut"],
                    "de_cadena": r["de_lut_ref"], "de_predicho": round(pred, 2), "residuo": round(pred - r["de_lut_ref"], 2)})
    e = np.array([o["residuo"] for o in out])
    return {"por_look": out, "rms": round(float(np.sqrt(np.mean(e ** 2))), 2), "max": round(float(np.abs(e).max()), 2),
            "corr": round(float(np.corrcoef([o["de_predicho"] for o in out], [o["de_cadena"] for o in out])[0, 1]), 3)}


# ---------------------------------------------------------------- 2. causas
_X = ("1", "A-B", "G-M", "sat", "con", "DRO3", "DRO6", "kelvin")


def _fila(r: dict, rec: list[int]) -> list[float]:
    """Una fila del diseño: A-B, G-M, saturación, contraste, DRO en nivel 3 / DRO Auto (frente a Off) y modo Kelvin.

    El DRO sale del **código de la GUI** (0 Off, 1 Auto, k+1 = nivel k), no de la tabla medida: así el escenario «quitar el DRO»
    cambia de verdad el término.
    """
    return [1, rec[2], rec[3], rec[6], rec[5], rec[8] == 4, rec[8] == 1, rec[0] == 12]


def _diseno(filas: list[dict]) -> np.ndarray:
    """Matriz del diseño con las recetas **medidas** (las que estaban en la cámara al hacer las tomas)."""
    return np.array([_fila(r, receta_medida(r["id"])) for r in filas], float)


def _coefs(filas: list[dict]) -> np.ndarray:
    """Coeficientes (3 filas de dL/dC/db × 8 términos) de la receta medida, ajustados a las tres columnas medidas."""
    return np.stack([np.array([regresion(filas, y)["coef"][n] for n in _X]) for y in ("dL", "dC", "db")])


def regresion(filas: list[dict], y: str) -> dict:
    """Ajuste de una columna medida (dL/dC/db) a los términos de la receta, con deja-uno-fuera y rango del diseño."""
    X = _diseno(filas)
    v = np.array([r[y] for r in filas])
    c = np.linalg.lstsq(X, v, rcond=None)[0]
    pred = X @ c
    loo = []
    for i in range(len(v)):
        m = np.ones(len(v), bool)
        m[i] = False
        loo.append(float(X[i] @ np.linalg.lstsq(X[m], v[m], rcond=None)[0] - v[i]))
    return {"coef": {n: round(float(k), 2) for n, k in zip(_X, c)}, "r2": round(float(1 - ((v - pred) ** 2).sum() / ((v - v.mean()) ** 2).sum()), 2),
            "loo_rms": round(float(np.sqrt(np.mean(np.square(loo)))), 2), "sd": round(float(v.std()), 2),
            "rango": int(np.linalg.matrix_rank(X)), "cond": round(float(np.linalg.cond(X)), 1)}


def _desvio_receta(filas: list[dict], M: np.ndarray | None = None) -> np.ndarray:
    """|Δ(L*,C*,b*)| que la receta medida impone, sin el término común (el intercepto se le achaca a la cadena)."""
    M = _coefs(filas) if M is None else M
    X = _diseno(filas)
    return np.linalg.norm(X[:, 1:] @ M[:, 1:].T, axis=1)


def orden_y_alcance(n_pixeles: int = 8000) -> dict:
    """Coste de invertir curva y LUT (orden del núcleo) y alcance de la rejilla 5×9×9, medidos sobre píxeles reales."""
    import cube_a6000 as C
    from PIL import Image
    jp = sorted((ROOT / "analysis/camera-dumps").glob("*/*.jpg"))[:8]
    if not jp:
        return {"no_verificado": "sin JPEG de la cámara en analysis/camera-dumps"}
    x = np.concatenate([np.asarray(Image.open(f).convert("RGB").reduce(8), float).reshape(-1, 3) / 255 for f in jp])
    x = x[np.random.default_rng(3).permutation(len(x))[:n_pixeles]]
    z = np.load(NPZ)
    inv, tope, peor = [], {}, {}
    for k, lid in enumerate(z["ids"]):
        q, T = z["q"][k], z["T"][k]
        con_t = str(z["curva"][k]) != "sin_T"
        c = x if not con_t else np.interp(np.clip(x, 0, 1) * 1023, np.arange(1024), T / 1023)
        y_ok = np.clip(C.aplica_lut3d(q, c), 0, 1)                 # orden del núcleo: gamma/T y luego la LUT
        y_sw = c if not con_t else np.interp(np.clip(C.aplica_lut3d(q, x), 0, 1) * 1023, np.arange(1024), T / 1023)
        inv.append(float(C.de2000(y_ok, y_sw).mean()))
        tope[str(lid)] = int(np.sum((q == -64) | (q == 63)))
        peor[str(lid)] = round(inv[-1], 2)
    # cuánto croma hay que mover para +1 Δb* en gris medio, en unidades s7 y como fracción del recorrido de la tabla
    g = np.array([[0.5, 0.5, 0.5]])
    b0 = float(C.a_lab(g)[0, 2])
    b1 = float(C.a_lab(np.array([[0.5, 0.5, 0.515]]))[0, 2])
    db_por_croma = float(C.de2000(np.array([[0.5, 0.5, 0.515]]), g).mean())
    ycc = C.rgb2ycc(np.array([[0.5, 0.5, 0.515]]))[0, 1] - C.rgb2ycc(g)[0, 1]
    alcance = float(np.sum(np.abs(z["q"]) >= 63)) / z["q"].size
    return {"de_orden_invertido_media": round(float(np.mean(inv)), 2), "de_orden_invertido_max": round(float(np.max(inv)), 2),
            "look_peor": max(peor, key=lambda k: peor[k]),
            "nodos_al_tope_por_look": tope, "fraccion_nodos_al_tope": round(alcance, 4),
            "croma_por_db": {"db_por_croma": round(db_por_croma, 2), "delta_cb": round(abs(float(ycc)), 5),
                             "fraccion_de_0_1875": round(abs(float(ycc)) / 0.1875, 4), "b0": round(b0, 2), "b1": round(b1, 2)}}


def causas() -> dict:
    """Qué explica cada término, con sus límites: la tabla está confundida por familias y solo A-B/G-M varían por dentro."""
    filas = medida()
    rl, rc, rb = regresion(filas, "dL"), regresion(filas, "dC"), regresion(filas, "db")
    dro3 = [r["dL"] for r in filas if r["dro"] == 3]
    dro6 = [r["dL"] for r in filas if r["dro"] == 6]
    ab0 = [r["db"] for r in filas if r["ab"] == 0]
    return {"n": len(filas), "rango_diseno": rl["rango"], "cond_diseno": rl["cond"],
            "dL": rl, "dC": rc, "db": rb,
            "dro": {"n3": len(dro3), "n6": len(dro6), "dL_3": round(float(np.mean(dro3)), 2), "dL_6": round(float(np.mean(dro6)), 2),
                    "dL_0": round(float(np.mean([r["dL"] for r in filas if r["dro"] == 0])), 2)},
            "sesgo_comun_b": {"n_ab0": len(ab0), "db_ab0": round(float(np.mean(ab0)), 2),
                              "coef_A_B": rb["coef"]["A-B"], "r2_A_B": rb["r2"],
                              "loo_rms": rb["loo_rms"], "sd": rb["sd"],
                              "nota": "el intercepto de db* NO se explica por la receta (LOO ≥ sd): se le achaca a la cadena/referencia (NO_VERIFICADO)"},
            "bloques": bloques(filas),
            "orden_y_alcance": orden_y_alcance()}


#: Bloques de la receta con línea base neutra (0) y por tanto atribuibles: (nombre, índices de `_X`). El DRO no entra aquí
#: porque su línea base es el único look con DRO Off, y el estilo porque es una categórica de 14 niveles para 38 muestras.
BLOQUES = {"A-B/G-M": (1, 2), "saturación+contraste": (3, 4)}


def bloques(filas: list[dict] | None = None) -> dict:
    """Cuánto impone cada bloque atribuible de la receta: media del vector (ΔL, ΔC, Δb) y módulo medio."""
    filas = filas if filas is not None else medida()
    M, X = _coefs(filas), _diseno(filas)
    out = {}
    for nom, idx in BLOQUES.items():
        v = np.stack([M[:, list(idx)] @ X[i, list(idx)] for i in range(len(filas))])
        out[nom] = {"dL": round(float(v[:, 0].mean()), 2), "dC": round(float(v[:, 1].mean()), 2), "db": round(float(v[:, 2].mean()), 2),
                    "modulo_medio": round(float(np.linalg.norm(v, axis=1).mean()), 2)}
    a = np.stack([M[:, 1:3] @ X[i, 1:3] for i in range(len(filas))])
    b = np.stack([M[:, 3:5] @ X[i, 3:5] for i in range(len(filas))])
    cos = (a * b).sum(1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-9)
    out["cos_ABGM_satcon"] = round(float(cos.mean()), 2)
    out["no_atribuible"] = "estilo creativo (categórica de 14 niveles, 38 muestras) y nitidez; NO_VERIFICADO"
    return out


# ---------------------------------------------------------------- 3. antes / después
def _de_predicha(filas: list[dict], recetas: list[list[int]], k: float) -> list[float]:
    """ΔE predicho por look con la receta dada: cadena medida + la desviación que impone la receta (en cuadratura)."""
    M = _coefs(filas)
    out = []
    for r, rec in zip(filas, recetas):
        d = M[:, 1:] @ np.array(_fila(r, rec)[1:], float)
        out.append(float(np.hypot(r["de_lut_ref"], k * float(np.linalg.norm(d)))))
    return out


def informe() -> dict[str, Any]:
    """Tabla por look (antes/después) y los escenarios de la separación de causas."""
    filas = medida()
    pit = pitagoras(filas)
    # k: cuánto ΔE2000 real supone cada unidad de desviación media que impone la receta (calibrado en la propia medida)
    d_med = _desvio_receta(filas)
    k = float(np.mean([r["de_real_lut"] / max(d, 1e-6) for r, d in zip(filas, d_med)]))
    antes = [r["de_real_ref"] for r in filas]                                        # medido (la columna de la evidencia)
    antes_pred = _de_predicha(filas, [receta_medida(r["id"]) for r in filas], k)      # el modelo con la receta que había
    despues = _de_predicha(filas, [receta_actual(r["id"]) for r in filas], k)         # el modelo con la receta que escribe hoy
    tabla = []
    for r, a, ap, d, p in zip(filas, antes, antes_pred, despues, pit["por_look"]):
        tabla.append({"id": r["id"], "look": r["look"], "dro": r["dro"], "A-B": r["ab"], "G-M": r["gm"],
                      "de_antes": a, "de_antes_predicho": round(ap, 1), "de_despues": round(d, 1),
                      "de_pitagoras": p["de_predicho"], "de_receta": r["de_real_lut"], "mejora": round(a - d, 1)})
    # escenarios: qué pasa si solo se quita un término (el resto se queda como estaba en las tomas)
    esc = {}
    for nom, campos in (("solo_DRO", (8,)), ("solo_A_B_G_M", (2, 3)), ("solo_estilo_sat_con", (4, 5, 6)), ("todo", tuple(range(9)))):
        recs = []
        for r in filas:
            rec = list(receta_medida(r["id"]))
            for j in campos:
                rec[j] = NEUTRA[j]
            recs.append(rec)
        e = _de_predicha(filas, recs, k)
        esc[nom] = {"de_medio": round(float(np.mean(e)), 2), "mejora_media": round(float(np.mean(antes) - np.mean(e)), 2),
                    "de_max": round(float(np.max(e)), 1)}
    e_med = _de_predicha(filas, [receta_medida(r["id"]) for r in filas], k)
    return {"reproduccion": {k2: v for k2, v in pit.items() if k2 != "por_look"},
            "reproduccion_con_receta": {"de_medio": round(float(np.mean(e_med)), 2), "de_medido": round(float(np.mean(antes)), 2),
                                        "rms_error": round(float(np.sqrt(np.mean(np.square(np.array(e_med) - np.array(antes))))), 2),
                                        "k": round(k, 2)},
            "tabla": tabla,
            "resumen": {"de_medio_antes": round(float(np.mean(antes)), 2), "de_medio_antes_predicho": round(float(np.mean(antes_pred)), 2),
                        "de_medio_despues": round(float(np.mean(despues)), 2),
                        "baja_en": int(sum(1 for a, d in zip(antes, despues) if d < a)), "n": len(antes),
                        "de_max_antes": round(float(np.max(antes)), 1), "de_max_despues": round(float(np.max(despues)), 1)},
            "escenarios": esc, "causas": causas()}


def hoja(salida: Path, base: Path | None = None, lado: int = 240) -> Path:
    """Hoja de contactos de los 41 looks aplicando la **cadena del CFW** (curva sobre el código de gamma + LUT 5×9×9) a un JPEG real.

    Es el modelo del CFW, **no** el BIONZ: la cadena es la que `film_patch` escribe en `av-cam` (T donde el firmware pone su gamma
    extendida y la LUT del ISP), aplicada al JPEG que la cámara ya escribió. Sirve para mirar los looks y ver que el color no se
    va; no mide color ni sustituye a la toma de confirmación.
    """
    import cube_a6000 as C
    import film_userland as FU
    from PIL import Image, ImageDraw
    base = base or min((ROOT / "analysis/camera-dumps").glob("*/*.jpg"))
    im = Image.open(base).convert("RGB")
    im = im.resize((lado, max(1, round(lado * im.height / im.width))), Image.LANCZOS)
    x = (np.asarray(im, float) / 255).reshape(-1, 3)
    forma = (im.height, im.width)
    z = np.load(NPZ)
    nombre = {i: n for _, looks in FU.FILAS for i, n in looks}
    piezas = []
    for k, lid in enumerate(z["ids"]):
        T, con_t = z["T"][k], str(z["curva"][k]) != "sin_T"
        c = x if not con_t else np.interp(np.clip(x, 0, 1) * 1023, np.arange(1024), T / 1023)
        y = np.clip(C.aplica_lut3d(z["q"][k], c), 0, 1).reshape(forma[0], forma[1], 3)
        t = Image.fromarray((y * 255 + 0.5).astype(np.uint8))
        lona = Image.new("RGB", (t.width, t.height + 14), (0, 0, 0))
        lona.paste(t, (0, 14))
        ImageDraw.Draw(lona).text((3, 2), f"{k + 1}. {nombre.get(str(lid), lid)[:22]}", fill=(230, 230, 230))
        piezas.append(lona)
    cols = 7
    filas = (len(piezas) + cols - 1) // cols
    w, h = piezas[0].size
    out = Image.new("RGB", (cols * w, filas * h), (0, 0, 0))
    for i, t in enumerate(piezas):
        out.paste(t, ((i % cols) * w, (i // cols) * h))
    salida.write_bytes(b"")
    out.save(salida, quality=88)
    return salida


def main(json_out: Path | None) -> dict:
    inf = informe()
    print(f"{'look':16s} DRO AB GM  antes  después  pitágoras  receta")
    for t in inf["tabla"]:
        print(f"{t['look'][:16]:16s} {t['dro']:3d} {t['A-B']:2d} {t['G-M']:2d} {t['de_antes']:6.1f} {t['de_despues']:8.1f} {t['de_pitagoras']:10.1f} {t['de_receta']:7.1f}")
    r, s = inf["reproduccion"], inf["resumen"]
    print(f"\npitágoras: rms {r['rms']} · máx {r['max']} · corr {r['corr']}")
    print(f"con la receta medida: medio {inf['reproduccion_con_receta']['de_medio']} frente a {inf['reproduccion_con_receta']['de_medido']} medido "
          f"(rms {inf['reproduccion_con_receta']['rms_error']}, k {inf['reproduccion_con_receta']['k']})")
    print(f"ΔE medio antes {s['de_medio_antes']} → después {s['de_medio_despues']}; baja en {s['baja_en']}/{s['n']}; máx {s['de_max_antes']} → {s['de_max_despues']}")
    print("escenarios:", json.dumps(inf["escenarios"], ensure_ascii=False))
    c = inf["causas"]
    print(f"DRO: dL {c['dro']['dL_0']} (Off, 1 look) / {c['dro']['dL_3']} (n={c['dro']['n3']}) / {c['dro']['dL_6']} (n={c['dro']['n6']})")
    print(f"A-B sobre b*: {c['db']['coef']['A-B']:+.2f} por unidad (R² {c['db']['r2']}, LOO {c['db']['loo_rms']} vs sd {c['db']['sd']})")
    print(f"sesgo común de b* con A-B=0: {c['sesgo_comun_b']['db_ab0']} (n={c['sesgo_comun_b']['n_ab0']})")
    oa = c["orden_y_alcance"]
    print(f"orden invertido: ΔE {oa.get('de_orden_invertido_media')} medio, {oa.get('de_orden_invertido_max')} máx ({oa.get('look_peor')}); "
          f"nodos al tope {oa.get('fraccion_nodos_al_tope')}; croma por Δb* 1: {oa.get('croma_por_db')}")
    if json_out:
        json_out.write_text(json.dumps(inf, indent=1, ensure_ascii=False) + "\n")
    return inf


if __name__ == "__main__":
    a = sys.argv[1:]
    op = lambda key: a[a.index(key) + 1] if key in a else None
    main(Path(op("--json")) if op("--json") else None)
    if op("--hoja"):
        print("hoja:", hoja(Path(op("--hoja"))))
