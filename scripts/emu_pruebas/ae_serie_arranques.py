#!/usr/bin/env python3
"""ae_serie_arranques.py — un punto de la serie por ARRANQUE (la captura sólo da una toma).

Por qué así: medido el 09-12-2026, la captura de la máquina completa se atasca tras la
**primera** foto: la segunda pulsación de S2 no arranca ningún trabajo del ISP (0 comandos
`cxd_sa_command` nuevos), el par publicado no cambia y la pantalla deja de refrescar
(`build/emu434/ae-arm[AB]/atasco/arm-*.json`).  Mientras eso no esté arreglado, la serie se
mide con **un arranque por punto**: cada punto es una QEMU nueva desde la NAND sellada, una
toma, la lectura del par y el apagado.  Se paga el arranque (~90 s) y se gana que cada fila
sea independiente y reproducible.

Uso:
    python3 scripts/emu_pruebas/ae_serie_arranques.py --puntos build/emu434/ae-m3/puntos.json

Formato de `puntos.json` (lista):

    [{"nombre": "clara-off", "escena": "build/emu434/ae-med/escenas/clara.png",
      "minss": "00", "teclas": [], "levers": "on"}, …]

`levers` = "on" enciende el modelo (202/203/204/205/206) con k=113 y las cotas 0x0B08/0x1BF7;
"off" arranca el emulador tal cual (palanca apagada).  Evidencia en
`build/emu434/<sesión>/serie-arranques/{puntos.json,resultados.json}`.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ae_api

RAIZ = Path(__file__).resolve().parents[2]
EMU = RAIZ / "build/emu434"
PY = sys.executable
OFF = 0x40000000
ID_MINSS = 0x1070205
PL_OBJ = 0x43EA5B4C
AE_PTR = 0x43EAE26C

LEVERS = ("-global cxd90014-opd.medida-ae-techo=0x1BF7 "
          "-global cxd90014-opd.medida-ae-suelo=0x0B08 "
          "-global cxd90014-opd.medida-ae-pl=on")


def u16(ses: str, va: int) -> int:
    return int.from_bytes(ae_api.mem(ses, va + OFF, 2), "little")


def u32(ses: str, va: int) -> int:
    return int.from_bytes(ae_api.mem(ses, va + OFF, 4), "little")


def ev100(out0: int, out2: int, f: float = 3.5) -> float:
    import math
    t = 2.0 ** ((0x1000 - out0) / 256.0)
    iso = 100.0 * 2.0 ** (out2 / 256.0)
    return math.log2(f * f / t) - math.log2(iso / 100.0)


def ocr(png: Path) -> str:
    r = subprocess.run(["tesseract", str(png), "stdout", "--psm", "11"],
                       capture_output=True, text=True, check=False)
    return " ".join(r.stdout.split())


def _sin_qemu(tope: float = 20) -> None:
    """Espera (por condición, no 3 s fijos) a que no quede ninguna QEMU: la regla es una a la vez."""
    fin = time.time() + tope
    while time.time() < fin and subprocess.run(["pgrep", "-x", "qemu-a6000-audi"], capture_output=True, check=False).returncode == 0:
        time.sleep(0.3)


def _par_estable(nombre: str, tope: float = 15) -> None:
    """Tras la toma, espera a que el par publicado (`pl_74`) sea distinto de 0 y no cambie en dos lecturas a 1 s."""
    fin = time.time() + tope
    ant = None
    while time.time() < fin:
        v = u16(nombre, PL_OBJ + 0x74)
        if v and v == ant:
            return
        ant = v
        time.sleep(1)


def _despierta(nombre: str, k: int, tope: int = 20) -> bool:
    """`system_wakeup` en cada vuelta hasta que la pantalla redibuje (brillo > 20); False si no vuelve en ~2·tope s."""
    for _ in range(tope):
        ae_api.api(nombre, {"cmd": "hmp", "orden": "system_wakeup"})
        time.sleep(2)
        cap = ae_api.api(nombre, {"cmd": "captura", "nombre": f"{k:02d}-despierta"})
        if cap.get("ok") and _brillo(Path(cap["png"])) > 20:
            return True
    return False


def _brillo(png: Path) -> float:
    from PIL import Image, ImageStat
    return ImageStat.Stat(Image.open(png).convert("L")).mean[0]


def _extra(p: dict) -> str:
    return (LEVERS if p.get("levers", "on") == "on" else "").strip()


def _arranca(nombre: str, p: dict, snap: str | None = None) -> bool:
    """Lanza la sesión (`snap` = arranque desde snapshot) y espera a que escuche; False si no llega."""
    env = {**os.environ, **({"SNAP": snap} if snap else {})}
    subprocess.run(["sh", str(RAIZ / "scripts/emu_pruebas/arranca_ae.sh"), nombre,
                    p["escena"], str(p.get("k", 113)), _extra(p)],
                   capture_output=True, text=True, timeout=180, check=False, env=env)
    # `arranca_ae.sh` lanza el servidor y vuelve: hay que esperar a que escuche, o `listo`
    # se come un «Connection refused» y deja una QEMU huérfana arrancando (medido: 8 en 20 s).
    srv_log = EMU / nombre / "srv.log"
    fin = time.time() + 120
    while time.time() < fin:
        if srv_log.is_file() and "escuchando" in srv_log.read_text(errors="replace"):
            return True
        time.sleep(0.3)
    return False


def prepara_snap(p: dict, snap: str) -> bool:
    """Un arranque en frío hasta `listo` (antes de escribir Min.SS), guarda la cámara en `snap` y la para."""
    nombre = f"{snap}-base"
    _arranca(nombre, p)
    r = ae_api.api(nombre, {"cmd": "listo", "tope": 240}, tope=280)
    destino = EMU / snap
    destino.mkdir(parents=True, exist_ok=True)
    if r.get("ok"):
        _despierta(nombre, 0)   # que la base se guarde con la cámara despierta, no suspendida
    g = ae_api.api(nombre, {"cmd": "guardar", "mig": str(destino / "estado.mig")}) if r.get("ok") else {}
    ok = bool(g.get("ok") and g.get("completado"))
    if ok:
        for f in ("camara.nand", "sd.img"):
            subprocess.run(["cp", "--reflink=auto", str(EMU / nombre / f), str(destino / f)], check=True)
    ae_api.api(nombre, {"cmd": "parar"})
    _sin_qemu()
    return ok


def un_punto(p: dict, k: int, snap: str | None = None) -> dict:
    nombre = p["nombre"]
    if snap:
        _arranca(nombre, p, snap)
        r = ae_api.api(nombre, {"cmd": "estado"})
        # Medido el 09-12-2026: el estado restaurado llega con la cámara en `paused (suspended)` (apagado automático
        # por inactividad, con el contador de antes de guardar): sin `system_wakeup` la pantalla sale negra y no hay
        # medida. Se despierta y se espera a que redibuje; si no vuelve, el punto se descarta con error.
        vivo = _despierta(nombre, k)
        if not vivo:
            ae_api.api(nombre, {"cmd": "parar"})
            _sin_qemu()
            return {"punto": nombre, "error": "snapshot restaurado sin pantalla tras system_wakeup"}
    else:
        _arranca(nombre, p)
        r = ae_api.api(nombre, {"cmd": "listo", "tope": 240}, tope=280)
    if not r.get("ok"):
        ae_api.api(nombre, {"cmd": "parar"})
        _sin_qemu()
        return {"punto": nombre, "error": f"listo: {str(r)[:200]}"}
    if "minss" in p:
        ae_api.api(nombre, {"cmd": "ajuste", "id": ID_MINSS, "valor": str(p["minss"])})
    leido = ae_api.api(nombre, {"cmd": "backup", "id": ID_MINSS}).get("hex")
    for tecla in p.get("teclas", []):
        t, _, ms = str(tecla).partition(":")
        ae_api.api(nombre, {"cmd": "tecla", "k": t, "ms": int(ms or 250)})
        time.sleep(0.7)
    time.sleep(1.5)
    cap = ae_api.api(nombre, {"cmd": "captura", "nombre": f"{k:02d}-{nombre}"})
    texto = ocr(Path(cap["png"])) if cap.get("ok") else ""
    ae_api.api(nombre, {"cmd": "tecla", "k": "s", "ms": 400})
    time.sleep(0.8)
    ae_api.api(nombre, {"cmd": "tecla", "k": "spc", "ms": 1500})
    time.sleep(3)
    _par_estable(nombre)
    obj = u32(nombre, AE_PTR)
    par = {"pl_74": u16(nombre, PL_OBJ + 0x74), "pl_76": u16(nombre, PL_OBJ + 0x76),
           "pl_22": u16(nombre, PL_OBJ + 0x22), "pl_24": u16(nombre, PL_OBJ + 0x24)}
    if 0x80000000 <= obj < 0xC0000000:
        par.update({"ae_38": u16(nombre, obj + 0x38), "ae_3a": u16(nombre, obj + 0x3A),
                    "ae_154": u16(nombre, obj + 0x154), "ae_164": u16(nombre, obj + 0x164)})
    ae_api.api(nombre, {"cmd": "parar"})
    _sin_qemu()
    fila = {"punto": nombre, "escena": p["escena"], "levers": p.get("levers", "on"),
            "minss_escrito": p.get("minss"), "minss_leido": leido,
            "teclas": p.get("teclas", []), "ocr": texto, **par}
    if par["pl_74"]:
        fila["ev100"] = round(ev100(par["pl_74"], par["pl_76"], p.get("f", 3.5)), 3)
    return fila


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--puntos", required=True)
    ap.add_argument("--snapshot", action="store_true", help="arranca desde snapshot los puntos con la misma escena, k y palancas")
    a = ap.parse_args()
    puntos = json.loads(Path(a.puntos).read_text())
    carpeta = EMU / (puntos[0].get("sesion") or "ae-serie-arranques")
    (carpeta / "serie-arranques").mkdir(parents=True, exist_ok=True)
    destino = carpeta / "serie-arranques"
    (destino / "puntos.json").write_text(json.dumps(puntos, indent=1))
    # Puntos que comparten escena, k y palancas parten del mismo estado: una sola vez en frío (con `--snapshot`) y el
    # resto, y también el primero, desde el snapshot (7 s en vez de ~90 s). Los grupos de un solo punto van en frío.
    grupos: dict[tuple, list[int]] = {}
    for i, p in enumerate(puntos):
        grupos.setdefault((p["escena"], p.get("k", 113), p.get("levers", "on"), p.get("f")), []).append(i)
    snaps: dict[int, str] = {}
    if a.snapshot:
        for g, idx in enumerate(v for v in grupos.values() if len(v) > 1):
            nombre = f"{puntos[0].get('sesion') or 'ae-serie-arranques'}-snap{g}"
            if prepara_snap(puntos[idx[0]], nombre):
                snaps.update({i: nombre for i in idx})
            else:
                print(f"snapshot {nombre}: no se pudo guardar; esos puntos van en frío", flush=True)
    filas = []
    for k, p in enumerate(puntos):
        fila = un_punto(p, k, snaps.get(k))
        fila["arranque"] = "snapshot" if k in snaps else "frio"
        filas.append(fila)
        (destino / "resultados.json").write_text(json.dumps(filas, indent=1, ensure_ascii=False))
        print(json.dumps(fila, ensure_ascii=False)[:700], flush=True)
    print(json.dumps({"puntos": len(filas), "json": str(destino / "resultados.json")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
