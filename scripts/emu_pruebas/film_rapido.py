#!/usr/bin/env python3
"""film_rapido.py — la prueba corta de Film (< 5 min): un look propio y uno OF, el blob y lo que el firmware programa.

Sirve para lo que cambia un look: se le pasa un paquete y mide, de la lista única al ISP, **sin USB ni escalera**.
Cuatro pasos, con el paquete y la NAND que se le den:

1. **Arranque** con `arranca_paquete.arranca()` (imagen lógica cacheada → inyección → `provision.sh` → `srv.py`):
   26,7 s medidos en caliente (`reports/arranque-paquete-20261211.md`).  Se exige que la cámara esté viva y que
   la identidad del CFW cuadre: versión del paquete, `/usr` de la NAND igual al del paquete y la fila Film.
2. **Dos looks por la lista única** (`Film Simulation`, `film_userland.ajuste_todas()`, id `0x1070219`): uno
   **propio** (por omisión el 1) y el primero **`of_*`** del catálogo con el que se construyó el CFW.
3. **El blob `0x150005`** del Backup contra `film_userland.blob_esperado(look, npz)`, byte a byte y sin la copia
   de los ajustes del usuario (`0x1800…0x182B`, 44 B): magia `FILM`, look, tabla `i16[405][3]` a 21 bits (`0x10…`)
   y curva T (`0x1000…0x17FF`).  Se informa aparte si el único byte distinto es el **6** (nº de looks con el que se
   construyó el CFW, que no tiene por qué ser el del `npz` de esta medida: medido 70 en el blob frente a 69 en
   `analysis/lut/of6k/looks-todos.npz`, `reports/evidence/isp-film-20261211/resumen.txt`).
4. **Lo que el firmware programa**: `lee_isp_film.lee_isp_film()` — los 8 bancos del ISP (`0xF3017000…0xF3017800`,
   1620 B = 405 palabras) y la curva T leídos del invitado, comparados con `cube_a6000.empaqueta_hw` (el modelo) y
   con las 405 palabras del blob.  Ese es el límite conocido: el emulador no ejecuta el ISP (D-38), así que se
   prueba que el firmware **programa** la tabla del look, no cómo queda la foto.

Salida: `film-rapido.json` en la carpeta (o `--json`), con `ok`, `motivo`, los dos looks (`blob` + `isp` de cada
uno) y los tiempos por fase; código 0 solo si los dos looks están en verde y el total no pasa del tope (`--tope`,
300 s por omisión).

Cerrojo: todo QEMU va bajo `flock /tmp/emu.lock` — el mismo fichero que toma `arranca_paquete.arranca()` con
`fcntl.flock`.  Este guion **toma el cerrojo él mismo** para el tramo entero (arranque + medidas) y, mientras,
sustituye el `bloqueo()` interno de `arranca_paquete` por un `nullcontext`: dos `flock` sobre el mismo fichero en
procesos distintos se esperan **3600 s** el uno al otro (medido el 11-12-2026 en el bloque 6 del humo: 653 s de
espera y el punto en rojo).  Si quien llama ya lo tiene (`flock -c '… film_rapido.py …'`, como hace el bloque 6 de
`humo.py`), `--sin-cerrojo`: se salta el cerrojo **propio** y se sigue sustituyendo el interno.

Uso (raíz del repo; `$P` = el python del venv):

    A6000_FILM_OF=analysis/lut/of6k/catalogo.json \\
    sh scripts/agent/pesado.sh -m 5G $P scripts/emu_pruebas/film_rapido.py \\
        build/cfw-of/film-of/pkg-4.35 build/emu436/film-rapido/r1 \\
        --nand-base build/emu435/isp-film/ctl/camara.nand \\
        --looks analysis/lut/of6k/looks-todos.npz --catalogo analysis/lut/of6k/catalogo.json

(`--sock CARPETA` mide sobre una sesión ya viva, sin arrancar nada y **sin** pararla.  `--look-propio/--look-of` eligen los números
de la lista única; `--deja` deja la sesión viva al terminar.)
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(AQUI),
                str(RAIZ / "scripts/lut"), str(RAIZ / "scripts/gui")]

import arranca_paquete as AP
import film_userland as FU
import lee_isp_film as L

LOOK_PROPIO = 1                    # kodak_ektachrome_100: el primero de la lista única
TOPE_S = 300.0                     # la prueba corta promete < 5 min
ESPERA_S = 240.0                   # tope de la espera a la cámara viva
MAGIA = "46494c4d"                 # «FILM» en el blob 0x150005


def pon_catalogo(catalogo: Path | None) -> list[str]:
    """Fija `A6000_FILM_OF` y recalcula `LOOKS_OF` (que `film_userland` deriva del entorno al importarse)."""
    if catalogo is not None:
        os.environ["A6000_FILM_OF"] = str(Path(catalogo).resolve())
    FU.LOOKS_OF = FU._looks_of()
    return FU.orden()


# --------------------------------------------------------------------------- puro (sin QEMU)
def compara_blob(blob: bytes, esperado: bytes) -> dict:
    """El blob del Backup contra `blob_esperado`, byte a byte y sin la copia de los ajustes del usuario.

    `solo_el_n_looks` distingue el caso medido en que lo único que no cuadra es el byte 6 (el nº de looks del
    catálogo con el que se construyó el CFW): la tabla, la curva T y el look son los del modelo igual.
    """
    ign = range(FU.OFF_REC, FU.OFF_REC + FU.COPIA_TAM)
    difs = [i for i in range(len(esperado)) if i not in ign and (i >= len(blob) or blob[i] != esperado[i])]
    tabla = slice(16, 16 + FU.TAM_TABLA)
    t = slice(FU.OFF_T, FU.OFF_T + L.T_BYTES)
    return {"bytes": len(blob), "esperado_bytes": len(esperado),
            "magia": blob[:4].hex(), "look": blob[5] if len(blob) > 5 else None,
            "n_looks_blob": blob[6] if len(blob) > 6 else None,
            "n_looks_catalogo": esperado[6] if len(esperado) > 6 else None,
            "sha256": hashlib.sha256(blob).hexdigest() if blob else None,
            "esperado_sha256": hashlib.sha256(esperado).hexdigest(),
            "look_igual": len(blob) > 5 and blob[5] == esperado[5],
            "tabla_igual": blob[tabla] == esperado[tabla],
            "t_igual": blob[t] == esperado[t],
            "n_difs": len(difs), "difs": difs[:16],
            "offsets_ignorados": [ign.start, ign.stop],
            "solo_el_n_looks": difs == [6],
            "igual": len(blob) == len(esperado) and not difs}


def elige_looks(orden: list[str], propio: int = LOOK_PROPIO, of: int | None = None) -> dict:
    """El look propio y el primero `of_*` de la lista única (o el que se pida), por número de look."""
    primero = next((k for k, i in enumerate(orden, 1) if i.startswith("of_")), None)
    de = of or primero
    return {"n_looks": len(orden), "propio": propio, "of": de,
            "nombre_propio": orden[propio - 1] if 0 < propio <= len(orden) else None,
            "nombre_of": orden[de - 1] if de and 0 < de <= len(orden) else None,
            "n_of": sum(1 for i in orden if i.startswith("of_"))}


def veredicto_look(r: dict) -> dict:
    """Un look en verde: el blob es el del modelo (tabla, curva y look) **y** el ISP es el del modelo."""
    b, i = r.get("blob") or {}, r.get("isp") or {}
    blob_ok = (b.get("magia") == MAGIA and bool(b.get("look_igual")) and bool(b.get("tabla_igual"))
               and bool(b.get("t_igual")) and bool(b.get("igual") or b.get("solo_el_n_looks")))
    isp_ok = (bool(i.get("implementada")) and i.get("modelo_igual") is True
              and i.get("tabla_blob_vs_21bits") is True and i.get("curva_t_igual_al_blob") is not False)
    nota = ""
    if blob_ok and not b.get("igual"):
        nota = (f"; ojo: n_looks del blob {b.get('n_looks_blob')} ≠ {b.get('n_looks_catalogo')} del catálogo "
                f"(byte 6, lo único distinto)")
    v = {"ok": bool(blob_ok and isp_ok),
         "veredicto": (f"{r.get('papel')} {r.get('look')} ({r.get('nombre')}): blob "
                       f"{'igual' if b.get('igual') else 'a 21 bits igual' if b.get('solo_el_n_looks') else 'NO igual'} "
                       f"a blob_esperado (tabla {'sí' if b.get('tabla_igual') else 'NO'}, T "
                       f"{'sí' if b.get('t_igual') else 'NO'}, {b.get('n_difs')} B distintos); ISP "
                       f"{'implementado' if i.get('implementada') else 'no implementado'}, "
                       f"{i.get('bytes_no_cero')} B no cero, modelo {'igual' if i.get('modelo_igual') else 'NO'}"
                       f"{nota}")}
    if not v["ok"]:
        v["por_que"] = {"blob_ok": blob_ok, "isp_ok": isp_ok,
                        "tabla_blob_vs_21bits": i.get("tabla_blob_vs_21bits"),
                        "curva_t_igual_al_blob": i.get("curva_t_igual_al_blob"),
                        "modelo_difs": i.get("modelo_difs"), "difs_blob": b.get("difs")}
    return v


def veredicto(res: dict) -> dict:
    """Los dos looks (propio y OF) en verde y el total dentro del tope: es lo que la prueba corta promete."""
    looks = res.get("looks") or []
    por_papel = {r.get("papel"): r for r in looks}
    propio, of = por_papel.get("propio"), por_papel.get("of")
    if of is None or propio is None:
        falta = "`of_*`" if of is None else "propio"
        return {"ok": False, "looks": [r.get("papel") for r in looks],
                "motivo": (f"no hay ningún look {falta}: o el paquete se construyó sin OF o falta "
                           "`A6000_FILM_OF=<catalogo.json>` (o `--catalogo`)")}
    malos = [r.get("papel") for r in (propio, of) if not (r.get("veredicto_look") or {}).get("ok")]
    tiempos = res.get("tiempos") or {}
    tope = float(res.get("tope_s") or TOPE_S)
    dentro = float(tiempos.get("total_s") or 0) <= tope
    ok = not malos and dentro
    motivo = None
    if malos:
        motivo = f"looks en rojo: {', '.join(malos)}"
    elif not dentro:
        motivo = f"tarda {tiempos.get('total_s')} s: pasa del tope de {tope:.0f} s"
    return {"ok": ok, "motivo": motivo, "malos": malos, "dentro_del_tope": dentro,
            "veredicto": (f"propio {propio.get('look')} y OF {of.get('look')} "
                          f"{'verdes' if not malos else 'en rojo'}: blob del modelo y lo que el firmware programa "
                          f"igual al del modelo; {tiempos.get('total_s')} s en total (tope {tope:.0f} s)")}


def acepta_curva_t(igual_primera, releida: dict | None) -> tuple:
    """(valor que se informa, si hubo que releer): la primera lectura de T puede coger la del look anterior.

    `lee_isp_film` lee la curva T del invitado **antes** de cambiar al look de prueba, así que en un arranque recién
    hecho el puntero puede tener todavía la curva del look anterior (medido el 11-12-2026: `curva_t_vs_blob` False
    con la tabla del ISP idéntica al modelo).  Se vuelve a leer con el look ya puesto y manda esa lectura.
    """
    if igual_primera is not False:
        return igual_primera, False
    if releida and releida.get("igual_al_blob"):
        return True, True
    return False, bool(releida)


def resumen_isp(medida: dict) -> dict:
    """Lo del dict de `lee_isp_film` que decide el veredicto, sin los `datos` (que son 1,6 kB por banco)."""
    b = medida.get("bancos_isp") or {}
    c = medida.get("comparacion") or {}
    e = c.get("empaqueta_hw") or {}
    t = medida.get("curva_t") or {}
    return {"implementada": b.get("implementada"), "bytes_no_cero": b.get("bytes_no_cero"),
            "bytes": sum(x.get("n", 0) for x in b.get("bancos") or []),
            "bancos": [x.get("sha256") for x in b.get("bancos") or []],
            "sonda_gamma": (b.get("sonda_gamma") or {}).get("palabras_no_cero"),
            "modelo_igual": e.get("igual"), "modelo_difs": e.get("n_bytes_distintos"), "modelo_de": e.get("de"),
            "tabla_blob_vs_21bits": (c.get("tabla_del_blob_vs_21bits_del_isp") or {}).get("igual"),
            "curva_t_igual_al_blob": (c.get("curva_t_vs_blob") or {}).get("igual"),
            "curva_t": {"n": t.get("n"), "sha256": t.get("sha256"),
                        "es_la_identidad_de_fabrica": t.get("es_la_identidad_de_fabrica")},
            "repetida_igual": (medida.get("bancos_isp_repetida") or {}).get("igual_a_la_primera"),
            "coincide_modelo": c.get("coincide_modelo"),
            "veredicto": c.get("veredicto") or medida.get("veredicto"),
            "segundos": (medida.get("tiempos") or {}).get("total_s")}


# --------------------------------------------------------------------------- con la cámara
def esperado_hw(n: int, npz: Path) -> bytes:
    """El búfer de `0x654` B que el modelo dice para el look `n` (`cube_a6000.empaqueta_hw` de su tabla q)."""
    import cube_a6000 as C
    import numpy as np

    z = np.load(npz)
    ids = [str(i) for i in z["ids"]]
    return C.empaqueta_hw(z["q"][ids.index(FU.orden()[n - 1])], C.BIN.read_bytes())


def _relee_isp(ses, n: int, npz: Path, blob: bytes) -> dict:
    """Fuerza el cambio de look (otro y vuelta) y vuelve a leer los 8 bancos: el invitado a veces tarda en programar.

    Medido el 11-12-2026 (bloque 6 del humo, arranque recién hecho): la SRAM se quedó con la tabla de Off (507 B no
    cero) en los dos looks aunque el blob ya era el del look; con el cambio de look forzado, `av-cam` la reprograma.
    """
    ses.pide({"cmd": "ajuste", "id": FU.ajuste_todas().backup, "valor": bytes([L.otro_look(n)]).hex()})
    time.sleep(1.5)
    ses.pide({"cmd": "ajuste", "id": FU.ajuste_todas().backup, "valor": bytes([n & 0xFF]).hex()})
    hw = esperado_hw(n, npz)
    isp = L.lee_bancos_isp_esperando(ses, look=n, esperado=hw, tope=30.0)
    perm = L.permutacion_de_la_imagen()
    tabla = slice(16, 16 + FU.TAM_TABLA)
    return {"implementada": isp["implementada"], "bytes_no_cero": isp["bytes_no_cero"],
            "modelo_igual": L.compara(isp["datos"], hw)["igual"],
            "modelo_difs": L.compara(isp["datos"], hw)["n_bytes_distintos"],
            "tabla_blob_vs_21bits": L._b21(L.palabras_21(isp["datos"], perm)) == blob[tabla],
            "bancos": [b["sha256"] for b in isp["bancos"]]}

def mide_look(ses, n: int, npz: Path, papel: str, guardar: Path | None = None) -> dict:
    """Un look: `elige` (blob contra `blob_esperado`) y `lee_isp_film` (los 8 bancos del ISP contra el modelo)."""
    t0 = time.monotonic()
    sel = L.elige(ses, n, npz)
    blob = compara_blob(sel["blob"], sel["esperado"])
    medida = L.lee_isp_film(ses, n, npz=npz, guardar=guardar)
    isp = resumen_isp(medida)
    if isp.get("curva_t_igual_al_blob") is False:      # racha: la T se leyó antes del cambio al look de prueba
        try:
            curva = L.lee_curva_t(ses)
            datos = curva.pop("datos", b"")
        except (OSError, ValueError, KeyError, TypeError) as e:
            curva, datos = {"error": f"{type(e).__name__}: {e}"}, b""
        t = slice(FU.OFF_T, FU.OFF_T + L.T_BYTES)
        releida = {**{k: curva.get(k) for k in ("n", "sha256", "puntero", "es_la_identidad_de_fabrica")},
                   "igual_al_blob": bool(datos) and datos == sel["esperado"][t]}
        isp["curva_t_igual_al_blob"], isp["curva_t_releida"] = acepta_curva_t(isp["curva_t_igual_al_blob"], releida)
        if isp["curva_t_igual_al_blob"] is not True:
            isp["curva_t_releida"] = releida
    if isp.get("modelo_igual") is not True:       # el invitado no programó la SRAM: se fuerza y se relee una vez
        t = time.monotonic()
        try:
            otra = _relee_isp(ses, n, npz, sel["blob"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            otra = {"error": f"{type(e).__name__}: {e}"}
        otra["segundos"] = round(time.monotonic() - t, 2)
        isp["relectura_isp"] = otra
        if otra.get("modelo_igual") and otra.get("tabla_blob_vs_21bits"):
            for k in ("implementada", "bytes_no_cero", "modelo_igual", "modelo_difs", "tabla_blob_vs_21bits"):
                isp[k] = otra[k]
    r = {"papel": papel, "look": n, "nombre": medida.get("nombre"), "blob": blob, "isp": isp,
         "ajuste": {k: sel.get(k) for k in ("id", "orden", "ok", "antes", "despues", "escrituras", "segundos",
                                            "blob_ok", "n_looks_blob", "n_looks_catalogo")},
         "segundos": round(time.monotonic() - t0, 2)}
    r["veredicto_look"] = veredicto_look(r)
    print(json.dumps({"look": n, "papel": papel, "nombre": r["nombre"],
                      "blob_igual": blob["igual"], "solo_byte6": blob["solo_el_n_looks"],
                      "isp_modelo_igual": r["isp"]["modelo_igual"],
                      "segundos": r["segundos"], "ok": r["veredicto_look"]["ok"]}, ensure_ascii=False), flush=True)
    return r


@contextlib.contextmanager
def _sin_bloqueo_interno(activo: bool):
    """`arranca_paquete.bloqueo` → `nullcontext` mientras dura (el cerrojo ya lo tiene este proceso)."""
    if not activo:
        yield
        return
    from unittest import mock

    with mock.patch.object(AP, "bloqueo", contextlib.nullcontext):
        yield


def corre(paquete: Path | None, carpeta: Path, *, sock: Path | None = None,
         nand_base: Path = AP.NAND_BASE, sd: Path | None = None, npz: Path = AP.LOOKS,
         catalogo: Path | None = None, look_propio: int = LOOK_PROPIO, look_of: int | None = None,
         espera: float = ESPERA_S, tope: float = TOPE_S, parar: bool = True,
         sin_cerrojo: bool = False, guardar: Path | None = None) -> dict:
    """El tramo entero: arranque (si no hay `sock`), dos looks y veredicto.  No imprime: devuelve el dict."""
    lista = pon_catalogo(catalogo)
    t0 = time.monotonic()
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    salida: dict = {"que": "prueba corta de Film: un look propio y uno OF, el blob y lo que el firmware programa",
                    "ahora": time.strftime("%FT%T"), "carpeta": str(carpeta), "paquete": str(paquete or ""),
                    "npz": str(npz), "catalogo": os.environ.get("A6000_FILM_OF"),
                    "nand_base": str(nand_base), "tope_s": tope, "looks": [], "tiempos": {}, "ok": False}
    ses = None
    arranque = None
    try:
        if sock is None:
            if paquete is None:
                raise ValueError("hace falta un paquete (o --sock de una sesión viva)")
            t = time.monotonic()
            # `arranca_paquete.arranca()` toma `/tmp/emu.lock` él mismo: aquí el cerrojo ya es de este proceso
            # (o de quien llama, con `--sin-cerrojo`), así que se sustituye siempre — si no, se espera 3600 s.
            with (contextlib.nullcontext() if sin_cerrojo else AP.bloqueo(), _sin_bloqueo_interno(True)):
                arranque = AP.arranca(Path(paquete), carpeta, nand_base=Path(nand_base),
                                      espera=espera, npz=Path(npz), sd=sd, parar=False)
            salida["tiempos"]["arranque_s"] = round(time.monotonic() - t, 2)
            salida["arranque"] = {"ok": arranque.get("ok"), "motivo": arranque.get("motivo"),
                                  "viva": bool(((arranque.get("pasos") or {}).get("espera") or {}).get("ok")),
                                  "cfw": {k: (arranque.get("cfw") or {}).get(k)
                                          for k in ("version", "usr_igual", "looks_en_blob")},
                                  "fila_film": (arranque.get("fila_film") or {}).get("ok"),
                                  "blob_arranque": {k: (arranque.get("blob") or {}).get(k)
                                                    for k in ("look", "cabecera", "igual_al_esperado")},
                                  "tiempos": arranque.get("tiempos")}
            print(json.dumps({"arranque": salida["arranque"]["viva"], "ok_cfw": salida["arranque"]["ok"],
                              "cfw": salida["arranque"]["cfw"], "segundos": salida["tiempos"]["arranque_s"]},
                             ensure_ascii=False), flush=True)
            if not salida["arranque"]["viva"]:
                salida["motivo"] = f"la cámara no llegó a estar viva: {arranque.get('motivo')}"
                return salida
            sock = carpeta / "api.sock"
        ses = L.Sesion(Path(sock))
        looks = elige_looks(lista, look_propio, look_of)
        salida["lista"] = looks
        if not looks["of"]:
            salida["motivo"] = ("no hay ningún look `of_*`: falta `A6000_FILM_OF=<catalogo.json>` o el paquete "
                                "se construyó sin OF")
            return salida
        t = time.monotonic()
        for papel, n in (("propio", looks["propio"]), ("of", looks["of"])):
            salida["looks"].append(mide_look(ses, n, Path(npz), papel, guardar))
        salida["tiempos"]["medidas_s"] = round(time.monotonic() - t, 2)
        return salida
    finally:
        if ses is not None:
            ses.cierra()
        if parar and arranque is not None:          # la sesión la arrancó este guion: se para por la API
            with (contextlib.nullcontext() if sin_cerrojo else AP.bloqueo()):
                AP._para(carpeta)
        salida["tiempos"]["total_s"] = round(time.monotonic() - t0, 2)
        v = veredicto(salida)
        salida["ok"] = v["ok"]
        if v.get("motivo") and not salida.get("motivo"):
            salida["motivo"] = v["motivo"]
        salida["resumen"] = v.get("veredicto")
        destino = Path(guardar) / "film-rapido.json" if guardar else carpeta / "film-rapido.json"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(salida, indent=1, ensure_ascii=False, default=str))
        salida["_json"] = str(destino)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="La prueba corta de Film (< 5 min): un look propio y uno OF, blob + ISP.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paquete", nargs="?", type=Path, help="paquete del CFW (carpeta, firmware.tar o .dat)")
    ap.add_argument("carpeta", nargs="?", type=Path,
                    help="carpeta de la sesión (NAND programada, api.sock, JSON); con --sock, por omisión la suya")
    ap.add_argument("--sock", type=Path, help="api.sock (o carpeta) de una sesión ya viva: no arranca nada")
    ap.add_argument("--nand-base", type=Path, default=AP.NAND_BASE, help="chip de partida (no se toca)")
    ap.add_argument("--sd", type=Path, help="sd.img que se usa (por omisión CARPETA/sd.img)")
    ap.add_argument("--looks", type=Path, default=AP.LOOKS, help="npz del catálogo con el que se construyó el CFW")
    ap.add_argument("--catalogo", type=Path, help="catalogo.json de los looks OF (`A6000_FILM_OF`)")
    ap.add_argument("--look-propio", type=int, default=LOOK_PROPIO, help="nº de look propio (1…N)")
    ap.add_argument("--look-of", type=int, help="nº de look OF (por omisión, el primero `of_*`)")
    ap.add_argument("--espera", type=float, default=ESPERA_S, help="tope de la espera a la cámara viva (s)")
    ap.add_argument("--tope", type=float, default=TOPE_S, help="tope de la prueba corta (s)")
    ap.add_argument("--json", type=Path, help="dónde dejar el JSON (por omisión CARPETA/film-rapido.json)")
    ap.add_argument("--deja", action="store_true", help="deja la sesión viva al terminar (por omisión se para)")
    ap.add_argument("--sin-cerrojo", action="store_true",
                    help="no toma /tmp/emu.lock (quien llama ya lo tiene, p. ej. el bloque 6 de humo.py)")
    a = ap.parse_args(argv)
    if a.sock is None and (a.paquete is None or a.carpeta is None):
        ap.error("hace falta un paquete y una carpeta, o --sock de una sesión viva")
    carpeta = a.carpeta or (a.sock.parent if a.sock.is_socket() else a.sock)
    try:
        r = corre(a.paquete, carpeta, sock=a.sock, nand_base=a.nand_base, sd=a.sd, npz=a.looks,
                  catalogo=a.catalogo, look_propio=a.look_propio, look_of=a.look_of, espera=a.espera,
                  tope=a.tope, parar=not a.deja, sin_cerrojo=a.sin_cerrojo)
    except (OSError, RuntimeError, ValueError, TimeoutError, KeyError) as e:
        r = {"ok": False, "motivo": f"{type(e).__name__}: {e}", "tiempos": {}}
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(r, indent=1, ensure_ascii=False, default=str))
        r["_json"] = str(a.json)
    print(json.dumps({"ok": r.get("ok"), "motivo": r.get("motivo"), "resumen": r.get("resumen"),
                      "tiempos": r.get("tiempos"),
                      "looks": [{"papel": x.get("papel"), "look": x.get("look"), "nombre": x.get("nombre"),
                                 "blob_igual": (x.get("blob") or {}).get("igual"),
                                 "solo_byte6": (x.get("blob") or {}).get("solo_el_n_looks"),
                                 "isp_modelo_igual": (x.get("isp") or {}).get("modelo_igual"),
                                 "ok": (x.get("veredicto_look") or {}).get("ok")} for x in r.get("looks") or []],
                      "json": r.get("_json")}, ensure_ascii=False, default=str), flush=True)
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
