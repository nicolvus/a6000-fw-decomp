#!/usr/bin/env python3
"""ae_serie.py — corre una SERIE de tomas medidas sobre una sesión ya arrancada.

Qué mide, y por qué sin gdb:

  * la decisión del par de la AE (`0x437B061C`) corre **una vez por foto** y publica su
    salida en el objeto del getter `0x4383fb6c` (`0x43EA5B4C`).  Los bytes del llamador
    `0x4383FF60` no dejan duda:

        4383ff8e: bl    #0x437b061c
        4383ff96: ldrh.w r3, [sp, #0x48]      ; out0 = Tv que devuelve la decisión
        4383ff92: ldrh.w r2, [sp, #0x4a]      ; out2 = Sv
        4383ff9e: strh.w r2, [r6, #0x76]      ; → [0x43EA5B4C+0x76]
        4383ffb6: strh.w r3, [r6, #0x74]      ; → [0x43EA5B4C+0x74]

    con `r6 = 0x43EA5B4C`.  Así que el par se lee de la memoria publicada **después** de la
    toma: no hace falta parar la CPU, y por eso no se repite el cuelgue de la captura que
    deja un gdb mal soltado (medido el 09-12-2026: con `continue` rechazado por el gdbstub
    la cámara se quedaba sin disparar, `build/emu434/ae-m3/vm/qemu.log`).
  * la ventana del modelo (parche 204/206) se comprueba en cada paso: `[0x43EA5B4C+0x22]`
    y `[+0x24]` tienen que ser las cotas del modelo (0x0B08/0x1BF7) y los dos campos que
    lee la decisión `[AE+0x154]`/`[AE+0x164]` los sirve `opd_ae_ventana_read`.
  * en cada paso se guarda además el OCR de la barra inferior (lo que la cámara *enseña*) y
    la lista de la tarjeta, para no confundir «la AE decidió» con «la toma salió».

Formato del plan (lista de pasos, JSON):

    [{"nombre": "auto-off", "minss": "00"},
     {"nombre": "iso-25600", "teclas": ["right", "down", …], "espera": 2}]

Claves por paso: `nombre`, `minss` (hex de 1 B del Backup 0x1070205), `teclas` (lista
`tecla` o `tecla:ms`), `espera` (s), `foto` (bool; por omisión sí), `qom` (nombre→valor).

Uso:
    python3 scripts/emu_pruebas/ae_serie.py ae-m3 --plan build/emu434/ae-m3/plan.json

Evidencia en `build/emu434/<sesión>/serie/{serie.json,ocr/NNN-*.txt,paso-NNN-*.txt}`.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ae_api

RAIZ = Path(__file__).resolve().parents[2]
EMU = RAIZ / "build/emu434"

AE_PTR = 0x43EAE26C        # puntero del .bss al objeto de la AE (av-cam 3.21 = el de la 4.34)
PL_OBJ = 0x43EA5B4C        # objeto del getter 0x4383fb6c: cotas +0x22/+0x24, par +0x74/+0x76
OFF = 0x40000000           # VA → PA del invitado (DDR en 0x80000000)
ID_MINSS = 0x1070205       # «Vel. mín. A»: índice de OPCIONES del parche (Off=0, 1/125=3, 1/1000=6)
GRID = 0xF30317D4          # R(0x17D4): puntero al contexto donde el OPD deja la rejilla 9×11

SESION = ""
LATIDO = 0.0            # segundos entre medios disparos de «no te duermas» (0 = sin latido)
LATIDO_PARADO = None    # threading.Event: se para mientras hay una toma en curso


def ocr(png: Path) -> str:
    r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11"],
                       capture_output=True, text=True, check=False)
    return " ".join(r.stdout.split())


def _mem(va: int, n: int) -> bytes:
    return ae_api.mem(SESION, va + OFF, n)


def u16(va: int) -> int:
    return int.from_bytes(_mem(va, 2), "little")


def u32(va: int) -> int:
    return int.from_bytes(_mem(va, 4), "little")


def sondea() -> dict:
    """Lo que hay en los sitios de la medida, de la decisión y en la tarjeta."""
    obj = u32(AE_PTR)
    d: dict = {"ae": f"0x{obj:x}" if obj else None,
               "pl_22": u16(PL_OBJ + 0x22), "pl_24": u16(PL_OBJ + 0x24),
               "pl_74": u16(PL_OBJ + 0x74), "pl_76": u16(PL_OBJ + 0x76)}
    if 0x80000000 <= obj < 0xC0000000:
        d.update({"ae_38": u16(obj + 0x38), "ae_3a": u16(obj + 0x3a),
                  "ae_154": u16(obj + 0x154), "ae_15e": u16(obj + 0x15e),
                  "ae_164": u16(obj + 0x164), "ae_4c": u16(obj + 0x4C),
                  "ae_4e": u16(obj + 0x4E)})
    try:
        ctx = u32(GRID)
        d["grid_ctx"] = f"0x{ctx:x}" if ctx else None
        if 0x80000000 <= ctx < 0xC0000000:
            z = _mem(ctx + 0x1EC, 12)
            d["zona0"] = {"count": int.from_bytes(z[0:2], "little"),
                          "sum": int.from_bytes(z[4:8], "little")}
    except RuntimeError as e:
        d["zona0"] = {"error": str(e)[:60]}
    return d


def tarjeta() -> list[str]:
    r = ae_api.api(SESION, {"cmd": "sd"})
    return r.get("ficheros") or []


def ev100(out0: int, out2: int, f: float = 3.5) -> float:
    """Ev100 del par publicado: `log2(F²/t) − log2(ISO/100)`."""
    t = 2.0 ** ((0x1000 - out0) / 256.0)
    iso = 100.0 * 2.0 ** (out2 / 256.0)
    return math.log2(f * f / t) - math.log2(iso / 100.0)


def latido() -> None:
    """Mantiene despierta la cámara: el ahorro de energía del modelo la duerme a los ~40 s
    sin teclas y **no vuelve** (`scripts/emu_pruebas/README.md`).  Un medio disparo cada
    pocos segundos, parado mientras dura una toma."""
    while not LATIDO_PARADO.is_set():
        if not LATIDO_PARADO.wait(LATIDO):
            ae_api.api(SESION, {"cmd": "tecla", "k": "s", "ms": 120}, tope=60)


def foto(espera_s: float = 45.0) -> tuple[dict, dict]:
    """Medio disparo + disparo y espera a que el par publicado cambie (o a que salga JPEG)."""
    if LATIDO_PARADO is not None:
        LATIDO_PARADO.set()
    antes = sondea()
    ficheros = len(tarjeta())
    ae_api.api(SESION, {"cmd": "tecla", "k": "s", "ms": 400})
    time.sleep(0.7)
    ae_api.api(SESION, {"cmd": "tecla", "k": "spc", "ms": 1500})
    fin = time.time() + espera_s
    despues = sondea()
    while time.time() < fin:
        time.sleep(2.0)
        despues = sondea()
        if (despues["pl_74"], despues["pl_76"]) != (antes["pl_74"], antes["pl_76"]):
            break
        if len(tarjeta()) > ficheros:
            time.sleep(2.0)
            despues = sondea()
            break
    if LATIDO_PARADO is not None:
        LATIDO_PARADO.clear()
    return antes, despues


def main() -> int:
    global SESION
    ap = argparse.ArgumentParser()
    ap.add_argument("sesion")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--espera", type=float, default=45.0, help="tope de espera por toma (s)")
    ap.add_argument("--f", type=float, default=3.5, help="apertura para Ev100 (la del ancla)")
    ap.add_argument("--latido", type=float, default=6.0,
                    help="s entre medios disparos que evitan que la cámara se duerma (0 = no)")
    ap.add_argument("--etiqueta", default="serie",
                    help="prefijo del JSON de salida (no sobrescribe corridas anteriores)")
    a = ap.parse_args()
    SESION = a.sesion

    carpeta = EMU / a.sesion / "serie"
    (carpeta / "ocr").mkdir(parents=True, exist_ok=True)
    plan = json.loads(Path(a.plan).read_text())
    salida = []
    global LATIDO, LATIDO_PARADO
    hilo = None
    if a.latido > 0:
        LATIDO, LATIDO_PARADO = a.latido, threading.Event()
        hilo = threading.Thread(target=latido, daemon=True)
        hilo.start()

    for i, paso in enumerate(plan):
        nombre = paso.get("nombre", f"paso-{i:02d}")
        etiqueta = f"{i:02d}-{nombre}"
        print(f"== {etiqueta}", flush=True)
        if LATIDO_PARADO is not None and paso.get("latido") is False:
            LATIDO_PARADO.set()          # los menús no aguantan un medio disparo cada 6 s
        leido = None
        if "minss" in paso:
            ae_api.api(SESION, {"cmd": "ajuste", "id": ID_MINSS, "valor": str(paso["minss"])})
            leido = ae_api.api(SESION, {"cmd": "backup", "id": ID_MINSS}).get("hex")
        for k, v in (paso.get("qom") or {}).items():
            ae_api.api(SESION, {"cmd": "hmp", "orden": f"qom-set /machine {k} {v}"})
        for tecla in paso.get("teclas", []):
            t, _, ms = str(tecla).partition(":")
            ae_api.api(SESION, {"cmd": "tecla", "k": t, "ms": int(ms or 250)})
            time.sleep(0.9)
        time.sleep(float(paso.get("espera", 1.0)))

        texto = ""
        r = ae_api.api(SESION, {"cmd": "captura", "nombre": etiqueta})
        if r.get("ok"):
            texto = ocr(Path(r["png"]))
        (carpeta / f"ocr/{etiqueta}.txt").write_text(texto + "\n")

        if LATIDO_PARADO is not None and paso.get("latido") is False:
            LATIDO_PARADO.clear()
        antes = despues = None
        if paso.get("foto", True):
            antes, despues = foto(a.espera)
            (carpeta / f"paso-{etiqueta}.txt").write_text(
                json.dumps({"antes": antes, "despues": despues}, indent=1))

        registro: dict = {"paso": etiqueta, "minss_escrito": paso.get("minss"),
                          "minss_leido": leido, "teclas": paso.get("teclas", []),
                          "ocr": texto}
        base = despues or antes or sondea()
        registro.update({k: base[k] for k in ("pl_22", "pl_24", "pl_74", "pl_76",
                                              "ae_38", "ae_3a", "ae_154", "ae_164")
                         if k in base})
        if antes is not None:
            registro["antes_74_76"] = [antes.get("pl_74"), antes.get("pl_76")]
        if base.get("pl_74"):
            registro["ev100"] = round(ev100(base["pl_74"], base.get("pl_76", 0), a.f), 3)
        salida.append(registro)
        (carpeta / f"{a.etiqueta}.json").write_text(
            json.dumps(salida, indent=1, ensure_ascii=False))
        print(json.dumps(registro, ensure_ascii=False)[:700], flush=True)

    if hilo is not None:
        LATIDO_PARADO.set()
    print(json.dumps({"sesion": a.sesion, "pasos": len(salida),
                      "serie": str(carpeta / f"{a.etiqueta}.json")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
