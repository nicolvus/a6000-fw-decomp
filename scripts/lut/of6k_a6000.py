#!/usr/bin/env python3
"""OF — las películas de OpenFilm6K (phaseneko, GPL-3.0) llevadas a la LUT 5×9×9 + curva T de la A6000, **en paralelo** a los 38 looks propios (sosang/G97).

OpenFilm6K renderiza en un teléfono a partir del JPEG de la cámara: el `.cube` (64³) espera la señal de pantalla de la A6000 (sRGB), así que el objetivo es
`f(x) = cube(x)` sin adaptador de escena (a diferencia de `sosang_a6000`, que parte de V-Log). El ajuste del hardware es el mismo de `sosang_a6000.ajusta_look`
(tres candidatos sin T / T del eje neutro / T por intervalos; gana el menor ΔE2000 medio mitad colores al azar, mitad píxeles reales).
Solo se transfiere el **nodo `lut`** de la cadena (`chain=vig,lut,grain…`): viñeta, grano y nodos `grade` no tienen equivalente en la LUT 5×9×9 y se anotan en el informe.
Licencia: los datos de salida derivan de OpenFilm6K (GPL-3.0): `analysis/lut/of6k/` no se versiona en este repo (MIT); el repo GPL `a6000-extras-gpl` es su sitio.
uso: of6k_a6000.py SALIDA [--clon references/external/OpenFilm6K] [--fotos CARPETA_ARW] [--solo ID,ID] [--fusiona analysis/lut/g97/looks.npz]
  → SALIDA/looks.npz (mismo formato que G97), catalogo.json (id → nombre de menú «OF …», película, LUT), informe.json; con --fusiona además SALIDA/looks-todos.npz (G97 + OF).
shortcut: la entrada de la cámara se toma como sRGB (como el resto de G89/G97); el balance de blancos y el grano de OpenFilm6K no se modelan.
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import cube_a6000 as C
import sosang_a6000 as S
import tono_post

CLON = ROOT / "references/external/OpenFilm6K"
PREFIJO = "OF "


def _props(texto: str) -> dict[str, str]:
    out, pend = {}, ""
    for linea in texto.splitlines():
        linea = pend + linea.strip()
        pend = ""
        if linea.endswith("\\"):
            pend = linea[:-1]
            continue
        if linea and linea[0] not in "#!":
            k, _, v = linea.partition("=")
            out[re.sub(r"\\(.)", r"\1", k.strip())] = re.sub(r"\\(.)", r"\1", v.strip())
    return out


def catalogo(clon: Path = CLON) -> list[dict]:
    """Una entrada por película con cadena propia (los 5 envoltorios `daynight=split` remiten a `.day`/`.night`, que sí entran)."""
    pip = clon / "host/films/pipelines"
    out, vistos = [], set()
    for f in sorted(pip.glob("*.properties")):
        p = _props(f.read_text(errors="replace"))
        nombre = f.name[:-len(".properties")]
        if p.get("daynight") == "split" or "chain" not in p:
            continue
        lut = p.get("lut@1.file") or p.get("lut")
        cadena = [n.split(":")[0] for n in p["chain"].split(",")]
        ign = [n for n in cadena if n not in ("lut",)]
        grade = [k for k in p if k.startswith("grade@") and p[k] not in ("0", "0.0", "1.0") and not k.endswith("enable")]
        if not lut or not (clon / "host/films/luts" / lut).is_file():
            continue
        if lut in vistos:          # dos películas pueden apuntar a la misma LUT (ET-64 y PX-I D): se queda la primera, el resultado sería idéntico
            continue
        vistos.add(lut)
        ident = "of_" + re.sub(r"[^a-z0-9]+", "_", nombre.lower()).strip("_")
        out.append({"id": ident, "pelicula": nombre, "nombre": PREFIJO + nombre.replace(".day", " D").replace(".night", " N"), "lut": lut,
                    "nodos_ignorados": ign, "grade_no_neutro": len(grade)})
    return out


def lee_cube(ruta: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Como `cube_a6000.lee_cube`, tolerante: siete LUT de OpenFilm6K traen basura de `adb`/`dd` (`exit:0`, `… records in/out`) antes y después de los datos;
    solo cuentan las líneas con tres números y se exige el total n³."""
    n, lo, hi, filas = 0, np.zeros(3), np.ones(3), []
    for lin in Path(ruta).read_text(errors="replace").splitlines():
        t = lin.split("#")[0].split()
        if not t:
            continue
        if t[0] == "LUT_3D_SIZE":
            n = int(t[1])
        elif t[0] == "DOMAIN_MIN":
            lo = np.array(t[1:4], float)
        elif t[0] == "DOMAIN_MAX":
            hi = np.array(t[1:4], float)
        elif len(t) == 3:
            try:
                filas.append([float(v) for v in t])
            except ValueError:
                pass
    if len(filas) != n ** 3:
        raise ValueError(f"{ruta.name}: {len(filas)} datos y se esperaban {n ** 3}")
    return np.array(filas).reshape(n, n, n, 3).transpose(2, 1, 0, 3), lo, hi


def objetivo(look: dict, clon: Path = CLON):
    tab, lo, hi = lee_cube(clon / "host/films/luts" / look["lut"])
    return lambda x: np.clip(C.aplica_cube(tab, lo, hi, np.clip(x, 0, 1)), 0, 1)


def ajusta(look: dict, foto: np.ndarray, clon: Path = CLON) -> dict:
    return ajusta_f(objetivo(look, clon), foto)


def ajusta_f(f, foto: np.ndarray) -> dict:
    """Ajusta T + LUT 5×9×9 a un objetivo `f(x)` cualquiera (el de una LUT de OpenFilm o uno ya modificado)."""
    x = np.random.default_rng(7).random((20000, 3))
    yt, yf = f(x), f(foto)
    mejor = None
    for nombre, ch in (("sin_T", S._con_t(f, None, foto)), ("T_grises", S._con_t(f, S.t_grises(f), foto)),
                       ("T_intervalos", C.descompone(f, usa_M=False, usa_T=True, usa_L=True, foto=foto))):
        e, ef = C.de2000(yt, ch(x)), C.de2000(yf, ch(foto))
        r = {"curva": nombre, "q": ch.q, "T": None if nombre == "sin_T" else tono_post.curva_post(ch), "de_medio": float(e.mean()),
             "de_p95": float(np.percentile(e, 95)), "de_max": float(e.max()), "de_fotos": float(ef.mean()), "nodos_al_tope": int(ch.rec)}
        r["criterio"] = (r["de_medio"] + r["de_fotos"]) / 2
        if mejor is None or r["criterio"] < mejor["criterio"]:
            mejor = r
    return mejor


def _trabajo(a):
    look, foto, clon = a
    return look["id"], ajusta(look, foto, clon)


def guarda(salida: Path, looks: list[dict], res: dict) -> None:
    np.savez_compressed(salida / "looks.npz", ids=np.array([lk["id"] for lk in looks]), nombres=np.array([lk["nombre"] for lk in looks]),
                        q=np.stack([res[lk["id"]]["q"] for lk in looks]),
                        T=np.stack([res[lk["id"]]["T"] if res[lk["id"]]["T"] is not None else np.arange(1024, dtype=np.uint16) for lk in looks]),
                        curva=np.array([res[lk["id"]]["curva"] for lk in looks]))


def fusiona(a: Path, b: Path, salida: Path) -> None:
    za, zb = np.load(a), np.load(b)
    np.savez_compressed(salida, **{k: np.concatenate([za[k], zb[k]]) for k in ("ids", "nombres", "q", "T", "curva")})


def main(salida: Path, clon: Path, fotos: Path, solo: list[str] | None, g97: Path | None, hilos: int = 2) -> dict:
    salida.mkdir(parents=True, exist_ok=True)
    looks = [lk for lk in catalogo(clon) if not solo or lk["id"] in solo]
    foto = S.pixeles(sorted(fotos.glob("*.ARW")))
    with ProcessPoolExecutor(hilos) as ex:
        res = dict(ex.map(_trabajo, [(lk, foto, clon) for lk in looks]))
    guarda(salida, looks, res)
    (salida / "catalogo.json").write_text(json.dumps(looks, indent=1, ensure_ascii=False))
    inf = {"origen": "phaseneko/OpenFilm6K c79581f (GPL-3.0)", "n": len(looks), "looks": {}}
    for lk in looks:
        r = res[lk["id"]]
        inf["looks"][lk["id"]] = {**{k: lk[k] for k in ("nombre", "lut", "nodos_ignorados", "grade_no_neutro")}, "curva": r["curva"],
                                  "de_medio": round(r["de_medio"], 3), "de_p95": round(r["de_p95"], 3), "de_max": round(r["de_max"], 2),
                                  "de_fotos": round(r["de_fotos"], 3), "nodos_al_tope": r["nodos_al_tope"]}
    (salida / "informe.json").write_text(json.dumps(inf, indent=1, ensure_ascii=False))
    if g97:
        fusiona(g97, salida / "looks.npz", salida / "looks-todos.npz")
    return inf


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    op = lambda k: a[a.index(k) + 1] if k in a else None
    r = main(Path(a[0]), Path(op("--clon") or CLON), Path(op("--fotos") or ""), op("--solo").split(",") if op("--solo") else None,
             Path(op("--fusiona")) if op("--fusiona") else None)
    print(json.dumps({k: v["de_medio"] for k, v in r["looks"].items()}, indent=1))
