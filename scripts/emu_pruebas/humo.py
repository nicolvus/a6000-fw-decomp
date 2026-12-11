#!/usr/bin/env python3
"""humo.py — el humo de la 4.35 en un solo comando, punto por punto y con veredicto.

Corre, en este orden, y escribe un JSON con el veredicto de cada punto y su ruta de evidencia:

1. **Min.SS** (`minss`) — los seis puntos clara/tenue × Off/1-125/1-1000 con
   `ae_serie_arranques.py --snapshot`; el `pl_74` de cada uno contra `humo-referencia.json`.
2. **Modo A→P** (`modo`) — `barrido_modo.py` 120 s sobre una sesión restaurada de la base, con dial A y
   latido: **ningún** estado `P`, con el número de capturas y de estados.
3. **Focus Bracket** (`focus`) — `scripts/g57/serie_435.py --pulsos 2`: un pulso, una toma; la serie de
   3 queda **NO_VERIFICADO** por D-43ai/D-43ao, con la orden de solo lectura que falta.
4. **Escalera** (`escalera`) — `frias.py --arranques 3`: la NAND sellada arranca en frío directa a
   `WBI1`, sin repetir la escalera y sin volver a sellar, y el interruptor apaga.
5. **Film/PP por bytes** (`film`) — `scripts/lut/receta_paquete.py` (tabla `i16[41][9]` de
   `viewUnified2.so+0x7D7FA0` contra `film_userland.receta_gui(orden())`, 0 diferencias) y
   `scripts/lut/etiquetas_menu.py` (las etiquetas de las filas del CFW en el `string_english.uxc` del
   paquete).
6. **Film en la emulada** (`film_emu`) — **arranca el paquete** con `scripts/emu_pruebas/film_rapido.py`
   (paquete → cámara emulada con `arranca_paquete.py`, sin USB ni escalera: 26,7 s medidos,
   `reports/arranque-paquete-20261211.md`), elige **un look propio y uno OF por la lista única**
   (`film_userland.ajuste_todas()`, id `0x1070219`), compara el blob `0x150005` del Backup con
   `film_userland.blob_esperado` y lee con `lee_isp_film.py` los 8 bancos del ISP (`0xF3017000…`) y la
   curva T para compararlos con el modelo (`cube_a6000.empaqueta_hw`).  Es la cadena entera:
   lista única → blob → ISP.

**`humo-referencia.json` no se toca** y sigue siendo la referencia de los puntos 1-5 (`pl_74` exacto de
cada punto clara/tenue).  El punto 6 se documenta aparte porque **no tiene referencia numérica de una
corrida**: su referencia es el *modelo* (`film_userland.blob_esperado` + `cube_a6000.empaqueta_hw`), que
no depende de una medida, y el tope de tiempo (300 s) del propio `film_rapido.py`.  Lo que se guarda de
cada corrida del punto 6 — tiempos y hashes — está en `CARPETA/film-rapido/film-rapido.json` (medido el
11-12-2026: `build/emu436/film-rapido/r1/film-rapido.json`).  Los looks y la NAND del punto 6 se eligen con
`A6000_HUMO_FILM_PAQUETE`, `A6000_HUMO_FILM_NAND`, `A6000_HUMO_FILM_LOOKS` y `A6000_HUMO_FILM_CATALOGO`
(por omisión el paquete con OF, su chip `invl` y el catálogo de `analysis/lut/of6k/`).

Salida: `humo.json` en la carpeta de la corrida, con `ok`, `fallo_en` y, por punto, `veredicto`,
`detalle` y `evidencia` (rutas).  Código 0 solo si todos los puntos están en verde; 1 y el punto exacto
si alguno no.  Lánzalo acotado:

    sh scripts/agent/pesado.sh -m 4G python3 scripts/emu_pruebas/humo.py

Todo el humo (y los guiones que lanza) va bajo `flock /tmp/emu.lock`: lo toma `main` para el tramo entero, así que
**no lo envuelvas en otro `flock -c`** —dos `flock` sobre el mismo fichero se esperan 3600 s—; si ya lo tiene quien
llama, `--sin-cerrojo`.  El bloque 6 le pasa `--sin-cerrojo` a `film_rapido.py` por lo mismo.

Lo que la restauración de snapshot espera **por condición** (`restaura.espera`) y por qué está en
`reports/humo-436-20261213.md` §2: el fallo intermitente de `clara-off` no era ruido.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ae_serie_arranques as A
import arranca_paquete as AP
import restaura

REF = json.loads((AQUI / "humo-referencia.json").read_text())
PY = sys.executable
NAND = RAIZ / "build/emu435/usb2/escalera.nand"
ESCENAS = RAIZ / "build/emu434/ae-med/escenas"
PAQUETE = RAIZ / "build/cfw435/final/package-4.35/firmware_packed.dat"
SO = RAIZ / "build/cfw435/stage/files/lib/viewUnified2.so"
UXC_PAQUETE = RAIZ / "build/cfw435/stage/files/share/app/string_english.uxc"
UXC_SONY = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/"
            "nflasha15_unpacked_unpacked/share/app/string_english.uxc")
# Punto 6: el paquete con OF (y su chip ya en `invl`, que es lo que ese paquete necesita: sin `nflasha5` en el
# paquete, un chip con `WBI1` se atasca en `stage 1`, medido en `arranca_paquete.exige_wbi_coherente`), el npz y el
# catálogo con el que se numeró la lista única.  Se cambian por variable de entorno para probar otro paquete.
PAQUETE_FILM = Path(os.environ.get("A6000_HUMO_FILM_PAQUETE")
                    or RAIZ / "build/cfw-of/film-of/pkg-4.35")
NAND_FILM = Path(os.environ.get("A6000_HUMO_FILM_NAND") or RAIZ / "build/emu435/isp-film/ctl/camara.nand")
LOOKS_FILM = Path(os.environ.get("A6000_HUMO_FILM_LOOKS") or RAIZ / "analysis/lut/of6k/looks-todos.npz")
CATALOGO_FILM = Path(os.environ.get("A6000_HUMO_FILM_CATALOGO") or RAIZ / "analysis/lut/of6k/catalogo.json")

# El plan del barrido del modo: un disparo para despertar la pantalla y latidos de medio disparo, que es
# lo que la mantiene viva (el ahorro de energía del modelo duerme la cámara a los ~40 s y no vuelve).
PLAN_MODO = [
    {"t": 2.0, "tipo": "tecla", "k": "spc", "ms": 600},
    {"t": 14.0, "tipo": "tecla", "k": "s", "ms": 300},
    {"t": 26.0, "tipo": "tecla", "k": "bracket_left", "ms": 200},
    {"t": 38.0, "tipo": "tecla", "k": "s", "ms": 300},
    {"t": 50.0, "tipo": "tecla", "k": "spc", "ms": 800},
    {"t": 64.0, "tipo": "tecla", "k": "bracket_right", "ms": 200},
    {"t": 78.0, "tipo": "tecla", "k": "s", "ms": 300},
    {"t": 92.0, "tipo": "tecla", "k": "s", "ms": 300},
    {"t": 108.0, "tipo": "tecla", "k": "s", "ms": 300},
]


# --------------------------------------------------------------------------- veredictos (puros)
def veredicto_minss(filas: list[dict], ref: dict | None = None) -> dict:
    """Cada punto con el `pl_74` exacto de la referencia; un punto sin medida no es un punto en verde."""
    ref = ref or REF["puntos"]
    puntos, malos = {}, []
    for nombre, v in ref.items():
        fila = next((f for f in filas if f.get("punto") == f"humo-{nombre}"), None)
        medido = (fila or {}).get("pl_74")
        ok = fila is not None and medido == v["pl_74"]
        puntos[nombre] = {"esperado": v["pl_74"], "medido": medido, "ok": ok,
                          "arranque": (fila or {}).get("arranque"),
                          "error": (fila or {}).get("error"),
                          "restauracion": (fila or {}).get("restauracion")}
        if not ok:
            malos.append(nombre)
    return {"ok": not malos, "veredicto": f"{len(puntos) - len(malos)}/{len(puntos)} puntos con el pl_74 de la referencia",
            "detalle": puntos, "malos": malos}


def veredicto_modo(res: dict, log: Path) -> dict:
    """Sin salto A→P: ningún estado `P` y al menos un `A` leído en el icono."""
    estados = res.get("estados")
    capturas = res.get("capturas")
    texto = log.read_text(errors="replace") if log.is_file() else ""
    p = sum(1 for ln in texto.splitlines() if " OCR=P" in ln)
    a = sum(1 for ln in texto.splitlines() if " OCR=A" in ln)
    ok = bool(capturas) and bool(estados) and p == 0 and a >= 1
    return {"ok": ok, "veredicto": f"{capturas} capturas, {estados} estados, {p} con P, {a} con A",
            "detalle": {"capturas": capturas, "estados": estados, "estados_P": p, "estados_A": a,
                        "log": str(log)}, "evidencia": [str(log)]}


def veredicto_focus(serie: dict, pulsos: int) -> dict:
    """Un pulso, una toma; la serie de 3 se queda NO_VERIFICADA (D-43ai/D-43ao) con la orden que falta."""
    disparos = serie.get("disparos") or {}
    s2 = int(disparos.get("s2req", 0) or 0)
    exp = int(disparos.get("exp_ready", 0) or 0)
    jpegs = int(serie.get("n_jpegs", 0) or 0)
    ajustes = serie.get("ajustes_antes_del_disparo") or {}
    leidos = ajustes.get("0x107020E"), ajustes.get("0x107020F")
    un_pulso_una_toma = s2 == pulsos and exp == pulsos and jpegs == pulsos
    orden = ("Orden de solo lectura que falta (D-43ai/D-43ao): (1) `sha256sum /usr/lib/libsdcom.so "
             "/usr/lib/libScalarDaemon.so` y copia de los dos por la shell del actualizador, para confirmar el "
             "despacho `0xF9E44`/`0xF9AE4` y la tabla de clases `0x163F04`; (2) una toma con Focus Bracket = 3 y "
             "paso Grueso leyendo la cola OSAL del objeto (`0x7A0020`) o el mensaje con `0x9502`.  Sin eso, "
             "modelar al consumidor de `0x3100:0x750a` es inventar: la serie de 3 sigue NO_VERIFICADA.")
    return {"ok": un_pulso_una_toma,
            "veredicto": (f"{pulsos} pulsos = {s2} S2REQ / {exp} EXP_READY / {jpegs} JPEG (un pulso, una toma); "
                          f"ajustes leídos 0x107020E={leidos[0]} 0x107020F={leidos[1]}; serie de 3 NO_VERIFICADA"),
            "detalle": {"s2req": s2, "exp_ready": exp, "jpegs": jpegs, "pulsos": pulsos,
                        "tramas_1d": len(serie.get("tramas_1d") or []),
                        "serie_de_3": "NO_VERIFICADO", "orden_solo_lectura": orden},
            "evidencia": [serie.get("_json", "")]}


def veredicto_escalera(frias: dict, arranques: int) -> dict:
    """La NAND sellada arranca en frío directa a `WBI1`, no repite la escalera y el interruptor apaga."""
    filas = frias.get("arranques") or []
    malos = []
    detalle = {}
    for f in filas:
        ld3 = " ".join(f.get("ld3") or [])
        directo = "WBI1 MODE#11" in ld3
        escalera = bool(f.get("escalera"))
        sella = bool(f.get("re_sella"))
        apaga = bool(f.get("apaga"))
        ok = directo and not escalera and not sella and apaga
        ld3_lin = next((ln for ln in (f.get("ld3") or []) if "LD3:" in ln), (f.get("ld3") or [""])[-1])
        detalle[f"arranque{f.get('n')}"] = {"ld3": ld3_lin, "directo_wbi1": directo,
                                            "escalera": escalera, "re_sella": sella, "apaga": apaga, "ok": ok}
        if not ok:
            malos.append(f.get("n"))
    ok = len(filas) == arranques and not malos
    return {"ok": ok,
            "veredicto": (f"{len(filas) - len(malos)}/{arranques} fríos directos a WBI1 sin escalera, "
                          f"sin re-sellar y con el interruptor apagando"),
            "detalle": detalle, "malos": malos, "evidencia": [frias.get("_json", "")]}


def veredicto_film(receta: dict, etiquetas: dict) -> dict:
    """La tabla de la receta idéntica a `film_userland.receta_gui(orden())` y las etiquetas en el uxc."""
    dif = receta.get("diferencias")
    faltan = etiquetas.get("faltan") or []
    ok = dif == 0 and bool(etiquetas.get("ok"))
    return {"ok": ok,
            "veredicto": (f"tabla i16[{receta.get('filas')}][9] con {dif} diferencias frente a "
                          f"film_userland.receta_gui(orden()); etiquetas del CFW en el uxc del paquete: "
                          f"{'todas' if not faltan else 'faltan ' + ', '.join(faltan)}"),
            "detalle": {"diferencias": dif, "sha256_so": receta.get("sha256_so"),
                        "filas": {f["fila"]: [f["en_paquete"], f["en_sony"]] for f in etiquetas.get("filas") or []},
                        "faltan": faltan},
            "evidencia": [receta.get("_json", ""), etiquetas.get("_json", "")]}


def veredicto_film_emu(res: dict) -> dict:
    """El paquete arrancado **y** los dos looks (propio y OF) con el blob y el ISP del modelo.

    Se exige la identidad del CFW que comprueba `arranca_paquete` (`/usr` de la NAND igual al del paquete y la
    fila Film en el Backup), no solo que la cámara esté viva: si no, se mediría Film sobre otro `/usr`.
    """
    arranque = res.get("arranque") or {}
    looks = res.get("looks") or []
    cfw = arranque.get("cfw") or {}
    por_papel = {r.get("papel"): r for r in looks}
    propio, of = por_papel.get("propio"), por_papel.get("of")
    identidad = bool(arranque.get("viva")) and cfw.get("usr_igual") is True and arranque.get("fila_film") is True
    verdes = [r.get("papel") for r in (propio, of) if r is not None and (r.get("veredicto_look") or {}).get("ok")]
    ok = bool(res.get("ok")) and identidad and propio is not None and of is not None and len(verdes) == 2
    detalle = {"paquete_ok": res.get("ok"), "motivo": res.get("motivo"), "identidad_cfw": identidad,
               "cfw": cfw, "fila_film": arranque.get("fila_film"),
               "blob_arranque": arranque.get("blob_arranque"),
               "arranque_s": (res.get("tiempos") or {}).get("arranque_s"),
               "medidas_s": (res.get("tiempos") or {}).get("medidas_s"),
               "total_s": (res.get("tiempos") or {}).get("total_s"), "tope_s": res.get("tope_s"),
               "looks": {r.get("papel"): {"look": r.get("look"), "nombre": r.get("nombre"),
                                          "ok": (r.get("veredicto_look") or {}).get("ok"),
                                          "blob_igual": (r.get("blob") or {}).get("igual"),
                                          "solo_el_byte_6": (r.get("blob") or {}).get("solo_el_n_looks"),
                                          "n_difs": (r.get("blob") or {}).get("n_difs"),
                                          "blob_sha256": (r.get("blob") or {}).get("sha256"),
                                          "isp_modelo_igual": (r.get("isp") or {}).get("modelo_igual"),
                                          "isp_bytes_no_cero": (r.get("isp") or {}).get("bytes_no_cero"),
                                          "segundos": r.get("segundos")}
                          for r in looks}}
    partes = []
    for papel in ("propio", "of"):
        r = detalle["looks"].get(papel) or {}
        partes.append(f"{papel} {r.get('look')} ({r.get('nombre')}): blob "
                      f"{'igual' if r.get('blob_igual') else 'solo byte 6' if r.get('solo_el_byte_6') else 'NO'}"
                      f" al modelo, ISP {'igual' if r.get('isp_modelo_igual') else 'NO'}")
    return {"ok": ok,
            "veredicto": (f"paquete con el CFW {'arrancado' if identidad else 'SIN identidad'}"
                          f" ({detalle['arranque_s']} s); " + "; ".join(partes)
                          + f"; {detalle['total_s']} s en total"),
            "detalle": detalle,
            "malos": [] if ok else ([] if identidad else ["identidad_cfw"]) + [
                papel for papel, r in (("propio", propio), ("of", of))
                if r is None or not (r.get("veredicto_look") or {}).get("ok")]}


# --------------------------------------------------------------------------- los bloques
def _limpia_sin_qemu() -> bool:
    """Ninguna QEMU viva antes de medir; si queda alguna de una sesión `humo*`, se termina por PID."""
    if A._sin_qemu():
        return True
    return A._sin_qemu(matar=A.EMU / "humo")


def _json_con_ruta(p: Path) -> dict:
    d = json.loads(p.read_text()) if p.is_file() else {}
    d["_json"] = str(p)
    return d


def bloque_minss(carpeta: Path, env: dict) -> dict:
    puntos = [{"sesion": "humo", "nombre": f"humo-{n}", "escena": v["escena"], "minss": v["minss"], "levers": "on"}
              for n, v in REF["puntos"].items()]
    f = carpeta / "humo-puntos.json"
    f.write_text(json.dumps(puntos, indent=1))
    r = subprocess.run([PY, str(AQUI / "ae_serie_arranques.py"), "--puntos", str(f), "--snapshot"],
                       env=env, capture_output=True, text=True, check=False)
    (carpeta / "minss.log").write_text(r.stdout + r.stderr)
    res = RAIZ / "build/emu434/humo/serie-arranques/resultados.json"
    filas = json.loads(res.read_text()) if res.is_file() else []
    # Copia por corrida: `resultados.json` es una ruta fija del arnés y tres humos seguidos se pisan.
    copia = carpeta / "minss-resultados.json"
    if res.is_file():
        copia.write_text(json.dumps(filas, indent=1, ensure_ascii=False))
    v = veredicto_minss(filas)
    v["evidencia"] = [str(copia), str(carpeta / "minss.log")]
    return v


def bloque_modo(carpeta: Path, env: dict, base: str) -> dict:
    """Barrido del icono de modo con el dial en A: el veredicto es que **nunca** aparezca una `P`."""
    nombre = "humo436-modo"
    # La base la crea el bloque de Min.SS, que corre antes: se mira **ahora**, no al empezar el humo.
    base = base if (RAIZ / "build/emu434" / base / "estado.mig").is_file() else None
    # Aquí se ignoraba el resultado y se seguía con una QEMU viva: medido el 13-12-2026, el bloque de
    # Min.SS dejó la QEMU de su verificación huérfana y el barrido midió con dos máquinas a la vez.
    if not _limpia_sin_qemu():
        return {"ok": False, "veredicto": "hay una QEMU viva que no se va: no se mide con dos",
                "detalle": {"sesion": nombre}, "evidencia": [str(A.EMU / nombre / "srv.log")]}
    p = {"nombre": nombre, "escena": "build/emu434/ae-med/escenas/clara.png", "k": 113, "levers": "on"}
    try:
        if not A._arranca(nombre, p, base):
            return {"ok": False, "veredicto": "la sesión del barrido no llegó a escuchar",
                    "detalle": {"sesion": nombre}, "evidencia": [str(A.EMU / nombre / "srv.log")]}
        # El servidor de la API atiende **una conexión cada vez** (`api.sirve`): si la sonda sigue
        # abierta, `barrido_modo.py` se queda en la cola y su primera captura vence (medido el
        # 13-12-2026: 300 s de `TimeoutError` y el barrido con 0 capturas). Se cierra en cuanto sobra.
        sonda = restaura.SondaApi(nombre, RAIZ)
        try:
            if base:
                info = restaura.espera(sonda, tope=240)
            else:
                # Sin base (no debería pasar: la crea el bloque de Min.SS) se arranca en frío.
                c = restaura.Cliente(A.EMU / nombre / "api.sock", tope=500)
                c.pide({"cmd": "listo", "tope": 240})
                c.cierra()
                info = restaura.espera(sonda, tope=120)
        finally:
            sonda.cierra()
        if not info["ok"]:
            return {"ok": False, "veredicto": f"la cámara no quedó lista para el barrido: {info['motivo']}",
                    "detalle": info, "evidencia": [str(A.EMU / nombre / "srv.log")]}
        plan = carpeta / "plan-modo.json"
        plan.write_text(json.dumps(PLAN_MODO, indent=1))
        out = carpeta / "modo"
        r = subprocess.run([PY, str(AQUI / "barrido_modo.py"), "120", str(plan), str(out),
                            "--sesion", nombre], capture_output=True, text=True, timeout=400, check=False)
        (carpeta / "barrido.log").write_text(r.stdout + r.stderr)
        res = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
        log = out / res["log"] if res.get("log") else max(out.glob("barrido-*.log"), default=Path("/dev/null"))
        v = veredicto_modo(res, log)
        v["evidencia"].append(str(out))
        v["detalle"]["restauracion"] = {k: info[k] for k in ("segundos", "t_migracion", "t_backup",
                                                            "t_pantalla", "reinicios")}
        return v
    finally:
        subprocess.run([PY, str(AQUI / "ae_api.py"), nombre, '{"cmd":"parar"}'], capture_output=True,
                       text=True, timeout=120, check=False)
        # Si el servidor murió (BrokenPipe), `parar` no llega y su QEMU queda viva: se termina por PID.
        A._sin_qemu(matar=A.EMU / nombre)


def bloque_focus(carpeta: Path, pulsos: int = 2, n: int = 2) -> dict:
    """`serie_435.py` sobre la NAND sellada; si el arranque en frío no pinta, un reintento (y se dice)."""
    intentos = []
    for i in (1, 2):
        if not _limpia_sin_qemu():
            return {"ok": False, "veredicto": "hay una QEMU viva que no se va: no se mide con dos",
                    "detalle": {"intentos": intentos}, "evidencia": [str(carpeta / "fb.log")]}
        destino = carpeta / ("fb" if i == 1 else "fb-reintento")
        r = subprocess.run([PY, str(RAIZ / "scripts/g57/serie_435.py"), str(destino), "--nand", str(NAND),
                            "--pulsos", str(pulsos), "--n", str(n), "--espera-aviso", "200",
                            "--espera-serie", "120"], capture_output=True, text=True, timeout=900, check=False)
        (carpeta / ("fb.log" if i == 1 else "fb-reintento.log")).write_text(r.stdout + r.stderr)
        serie = _json_con_ruta(destino / "serie.json")
        intentos.append({"intento": i, "rc": r.returncode, "n_jpegs": serie.get("n_jpegs"),
                         "vivo": (serie.get("vivo") or {}).get("a_los_s"), "json": str(destino / "serie.json")})
        if not serie.get("disparos"):
            continue
        if serie.get("n_jpegs") == 0 and i == 1:
            continue          # el arranque no llegó a la pantalla de disparo: se repite una vez
        v = veredicto_focus(serie, pulsos)
        v["detalle"]["intentos"] = intentos
        return v
    _limpia_sin_qemu()
    return {"ok": False, "veredicto": "la serie no dejó ninguna toma en dos intentos (ver fb.log)",
            "detalle": {"intentos": intentos},
            "evidencia": [str(carpeta / "fb.log"), str(carpeta / "fb-reintento.log")]}


def bloque_escalera(carpeta: Path, arranques: int = 3) -> dict:
    if not _limpia_sin_qemu():
        return {"ok": False, "veredicto": "hay una QEMU viva que no se va: no se mide con dos",
                "detalle": {}, "evidencia": []}
    destino = carpeta / "frias"
    r = subprocess.run([PY, str(AQUI / "frias.py"), str(NAND), str(destino), "--arranques", str(arranques)],
                       capture_output=True, text=True, timeout=900, check=False)
    (carpeta / "frias.log").write_text(r.stdout + r.stderr)
    A._sin_qemu()
    return veredicto_escalera(_json_con_ruta(destino / "frias.json"), arranques)


def bloque_film(carpeta: Path) -> dict:
    receta_json = carpeta / "receta-paquete.json"
    etiquetas_json = carpeta / "filas-menu.json"
    r = subprocess.run([PY, str(RAIZ / "scripts/lut/receta_paquete.py"), str(SO), str(receta_json),
                        "--paquete", str(PAQUETE)], capture_output=True, text=True, check=False)
    (carpeta / "receta.log").write_text(r.stdout + r.stderr)
    r2 = subprocess.run([PY, str(RAIZ / "scripts/lut/etiquetas_menu.py"), "--paquete", str(UXC_PAQUETE),
                         "--sony", str(UXC_SONY), "--salida", str(etiquetas_json)],
                        capture_output=True, text=True, check=False)
    (carpeta / "etiquetas.log").write_text(r2.stdout + r2.stderr)
    return veredicto_film(_json_con_ruta(receta_json), _json_con_ruta(etiquetas_json))


def bloque_film_emu(carpeta: Path, env: dict) -> dict:
    """6. Film en la emulada: arranca el paquete y mide el blob `0x150005` y el ISP de un look propio y uno OF.

    Todo el trabajo lo hace `film_rapido.py` (arranque con `arranca_paquete.py` + `lee_isp_film.py` con los dos
    looks); aquí solo se elige con qué paquete/NAND/catálogo, se lee su JSON y se aplica `veredicto_film_emu`.  Va
    con `--sin-cerrojo` porque el cerrojo de `/tmp/emu.lock` ya lo tiene este humo (ver `main`).
    """
    if not _limpia_sin_qemu():
        return {"ok": False, "veredicto": "hay una QEMU viva que no se va: no se mide con dos",
                "detalle": {"paquete": str(PAQUETE_FILM)}, "evidencia": []}
    for ruta, que in ((PAQUETE_FILM, "paquete"), (NAND_FILM, "NAND"), (LOOKS_FILM, "npz"), (CATALOGO_FILM, "catálogo")):
        if not ruta.exists():
            return {"ok": False, "veredicto": f"falta el {que}: {ruta}",
                    "detalle": {"paquete": str(PAQUETE_FILM), "nand": str(NAND_FILM)}, "evidencia": []}
    j = carpeta / "film-rapido" / "film-rapido.json"
    orden = [PY, str(AQUI / "film_rapido.py"), str(PAQUETE_FILM), str(carpeta / "sesion-film"),
             "--nand-base", str(NAND_FILM), "--looks", str(LOOKS_FILM), "--catalogo", str(CATALOGO_FILM),
             "--json", str(j), "--sin-cerrojo"]
    r = subprocess.run(orden, env=env, capture_output=True, text=True, timeout=900, check=False)
    (carpeta / "film-rapido.log").write_text(r.stdout + r.stderr)
    if not j.is_file():            # ni JSON: lo que diga el log, sin inventar veredicto
        res = {"ok": False, "motivo": (r.stdout[-600:] or r.stderr[-600:] or f"rc={r.returncode}"),
               "looks": [], "tiempos": {}}
        v = veredicto_film_emu(res)
        v["evidencia"] = [str(carpeta / "film-rapido.log")]
        return v
    res = _json_con_ruta(j)
    v = veredicto_film_emu(res)
    v["evidencia"] = [str(j), str(carpeta / "film-rapido.log")]
    return v


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", type=Path, help="carpeta de la corrida (por omisión build/emu435/humo436/<fecha>)")
    ap.add_argument("--solo", help="bloques a correr, separados por comas "
                                   "(minss,modo,focus,escalera,film,film_emu)")
    ap.add_argument("--base", default="humo-snap0", help="base de snapshot de la escena clara para el barrido del modo")
    ap.add_argument("--pulsos", type=int, default=2)
    ap.add_argument("--sin-cerrojo", action="store_true",
                    help="no toma /tmp/emu.lock (quien llama ya lo tiene: `flock -c '… humo.py …'`)")
    a = ap.parse_args()
    carpeta = (a.salida or RAIZ / "build/emu435/humo436" / time.strftime("%Y%m%d-%H%M%S")).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    solo = {s.strip() for s in (a.solo or "minss,modo,focus,escalera,film,film_emu").split(",") if s.strip()}
    env = {**os.environ, "NAND": os.environ.get("NAND", str(NAND)),
           "A6000_COMPLETO": os.environ.get("A6000_COMPLETO", str(Path.home() / ".cache/a6000-emu/maq-ae"))}
    base = a.base
    orden = [("minss", "1. Min.SS (6 puntos, clara/tenue × Off/1-125/1-1000)", lambda: bloque_minss(carpeta, env)),
             ("modo", "2. Modo A→P (barrido del icono, dial A)", lambda: bloque_modo(carpeta, env, base)),
             ("focus", "3. Focus Bracket (un pulso, una toma)", lambda: bloque_focus(carpeta, a.pulsos, a.pulsos)),
             ("escalera", "4. Escalera (3 fríos y el interruptor)", lambda: bloque_escalera(carpeta)),
             ("film", "5. Film/PP por bytes (tabla + etiquetas)", lambda: bloque_film(carpeta)),
             ("film_emu", "6. Film en la emulada (paquete → blob 0x150005 → ISP)", lambda: bloque_film_emu(carpeta, env))]
    salida = {"que": "humo de la 4.35 en QEMU, punto por punto", "carpeta": str(carpeta),
              "nand": str(NAND), "ahora": time.strftime("%FT%T"), "puntos": {}, "orden": [n for n, _, _ in orden]}
    t0 = time.time()
    # Una sola sesión QEMU viva: todo el humo (y los guiones que lanza) va bajo `flock /tmp/emu.lock`, el mismo
    # fichero que toma `arranca_paquete.py`.  Se toma aquí, una vez, y no se anida: por eso el bloque 6 le pasa
    # `--sin-cerrojo` a `film_rapido.py` y por eso NO hay que envolver el humo en otro `flock -c`.
    with (contextlib.nullcontext() if a.sin_cerrojo else AP.bloqueo()):
        _corre_bloques(carpeta, orden, solo, salida, t0)
    (carpeta / "humo.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    print(json.dumps({"ok": salida["ok"], "fallo_en": salida["fallo_en"], "json": str(carpeta / "humo.json"),
                      "segundos": salida["segundos"]}, indent=1, ensure_ascii=False), flush=True)
    return 0 if salida["ok"] else 1


def _corre_bloques(carpeta: Path, orden: list, solo: set, salida: dict, t0: float) -> None:
    for clave, titulo, fn in orden:
        if clave not in solo:
            continue
        t = time.time()
        print(f"== {titulo}", flush=True)
        try:
            v = fn()
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as e:
            v = {"ok": False, "veredicto": f"{type(e).__name__}: {e}", "detalle": {}, "evidencia": []}
        v["titulo"] = titulo
        v["segundos"] = round(time.time() - t)
        salida["puntos"][clave] = v
        (carpeta / "humo.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
        print(json.dumps({k: v[k] for k in ("ok", "veredicto")} | {"segundos": v["segundos"]},
                         ensure_ascii=False), flush=True)
    salida["segundos"] = round(time.time() - t0)
    salida["fallo_en"] = [k for k, v in salida["puntos"].items() if not v.get("ok")]
    salida["ok"] = not salida["fallo_en"] and set(solo) <= set(salida["puntos"])


if __name__ == "__main__":
    sys.exit(main())
