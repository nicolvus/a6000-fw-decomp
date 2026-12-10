#!/usr/bin/env python3
"""diag_restaura.py — qué pasa entre «el servidor escucha» y «la cámara está viva» en una restauración.

Origen: el fallo intermitente del humo (`no hay cabecera BK4 en 0x82EC0000`, y su hermano
`snapshot restaurado sin pantalla tras system_wakeup`).  El `qemu.log` de una restauración fallida
enseña la causa:

    cxd4115-wdt: watchdog expired at N ms, 500 ms after the last restart (cmp 500500 at 1000000 Hz);
    CPU0 pc …, resetting system

O sea: el vigilante del SoC **vence al restaurar** y reinicia el invitado; la cámara repite la
escalera y el userland tarda ~90 s en volver a copiar el Backup a la DDR (de ahí los 16 B a cero) y
en pintar.  Este guion mide la ventana: con **una sola conexión** al `api.sock` (una muestra cada
~2 ms; con un intérprete Python por orden el coste de cada muestra —~100 ms— se come la ventana) y
`--wake` para elegir cuándo se despierta la cámara:

    no       no se manda nada: se ve la ventana cruda (el arnés de antes del arreglo)
    tarde    primero `estado`, después `system_wakeup` (lo que hacía `un_punto`)
    (nada)   con `srv.py` arreglado, la cámara ya viene despierta y no hace falta nada

Por restauración guarda `{t, status, bk4_ok, cab, brillo}` y las líneas de `watchdog` del
`qemu.log`.  `--frio` tira el `.mig` de la caché de páginas (`posix_fadvise(DONTNEED)`): es la
restauración que lee de disco, como la primera tras crear la base.

Uso:

    sh scripts/agent/pesado.sh -m 4G python3 scripts/emu_pruebas/diag_restaura.py \\
        build/emu435/diagrest --base build/emu434/humo-snap1 --restauraciones 3 --wake no --fino
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ae_serie_arranques as A

BASE_BACKUP = 0x82EC0000
ESCENA = "build/emu434/ae-med/escenas/clara.png"


class Cliente:
    """Conexión **persistente** al `api.sock` de la sesión: una orden por línea, ~2 ms por vuelta."""

    def __init__(self, sock: Path, tope: float = 120) -> None:
        self.con = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.con.settimeout(tope)
        self.con.connect(str(sock))
        self.f = self.con.makefile("rwb")

    def pide(self, peticion: dict) -> dict:
        self.f.write((json.dumps(peticion, ensure_ascii=False) + "\n").encode())
        self.f.flush()
        return json.loads(self.f.readline() or b"{}")

    def cierra(self) -> None:
        self.f.close()
        self.con.close()


def _status(c: Cliente) -> str:
    salida = c.pide({"cmd": "hmp", "orden": "info status"}).get("salida", "")
    return " ".join(ln.strip() for ln in salida.splitlines() if ln.strip().startswith("VM status")) or salida.strip()[:120]


def _bk4(c: Cliente) -> tuple[bool, str]:
    r = c.pide({"cmd": "memoria", "pa": BASE_BACKUP, "n": 16})
    crudo = bytes.fromhex(r.get("hex") or "")
    return crudo[0xC:0x10] == b"BK4\x00", crudo.hex() or str(r.get("error"))[:80]


def _brillo(c: Cliente, etiqueta: str) -> float | None:
    cap = c.pide({"cmd": "captura", "nombre": etiqueta})
    if not cap.get("ok"):
        return None
    try:
        return round(A._brillo(Path(cap["png"])), 1)
    except (OSError, ValueError):
        return None


def _vigilante(nombre: str, desde: int = 0) -> list[str]:
    """Líneas del vigilante del SoC en el `qemu.log` de la sesión (son la prueba del reinicio)."""
    log = (A.EMU / nombre / "vm" / "qemu.log")
    if not log.is_file():
        return []
    return [ln.strip() for ln in log.read_text(errors="replace").splitlines()[desde:]
            if "cxd4115-wdt" in ln or "watchdog" in ln]


def _escucha(nombre: str, tope: float = 120.0) -> float | None:
    """Segundos hasta que el servidor imprime «escuchando» (sondeo de 5 ms, no de 300)."""
    log = A.EMU / nombre / "srv.log"
    t0 = time.time()
    while time.time() - t0 < tope:
        if log.is_file() and "escuchando" in log.read_text(errors="replace"):
            return round(time.time() - t0, 3)
        time.sleep(0.005)
    return None


def _enfria(mig: Path) -> int:
    """Tira las páginas limpias del `.mig`: la restauración siguiente lo lee del disco."""
    fd = os.open(mig, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, mig.stat().st_size, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)
    return mig.stat().st_size


def timeline(nombre: str, wake: str, tope: float = 60.0) -> dict:
    """Desde «el servidor escucha»: la orden que fallaba, y cuándo hay Backup, pantalla y vigilante."""
    fuera: dict = {"punto": nombre, "wake": wake, "muestras": [], "t_bk4": None, "t_pantalla": None,
                   "estado_en_t0": None, "t_wake": None}
    c = Cliente(A.EMU / nombre / "api.sock")
    t0 = time.time()
    try:
        if wake == "tarde":
            # Lo que hacía `un_punto`: `estado` (captura + Backup) nada más escuchar.
            r = c.pide({"cmd": "estado"})
            fuera["estado_en_t0"] = {"ok": bool(r.get("ok")), "t": round(time.time() - t0, 3),
                                     "error": str(r.get("error"))[:200] if r.get("error") else None}
        elif wake == "pronto":
            c.pide({"cmd": "hmp", "orden": "system_wakeup"})
            fuera["t_wake"] = round(time.time() - t0, 3)
        while time.time() - t0 < tope:
            t = round(time.time() - t0, 3)
            st = _status(c)
            ok, cab = _bk4(c)
            b = _brillo(c, "diag")
            fuera["muestras"].append({"t": t, "status": st, "bk4_ok": ok, "cab": cab, "brillo": b})
            if ok and fuera["t_bk4"] is None:
                fuera["t_bk4"] = t
            if b is not None and b > 20 and fuera["t_pantalla"] is None:
                fuera["t_pantalla"] = t
            if ok and fuera["t_pantalla"] is not None:
                break
            time.sleep(0.25)
    finally:
        c.cierra()
    fuera["vigilante"] = _vigilante(nombre)
    fuera["log_lineas"] = len((A.EMU / nombre / "vm" / "qemu.log").read_text(errors="replace").splitlines())
    return fuera


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--restauraciones", type=int, default=3)
    ap.add_argument("--wake", choices=("no", "tarde", "pronto"), default="no")
    ap.add_argument("--escena", default=ESCENA,
                    help="la misma con la que se guardó la base: el sensor entra en el `EXTRA` y la AE lo lee")
    ap.add_argument("--k", type=int, default=113)
    ap.add_argument("--frio", action="store_true", help="tira el `.mig` de la caché antes de restaurar")
    ap.add_argument("--tope", type=float, default=25.0, help="segundos de línea de tiempo por restauración")
    a = ap.parse_args()
    a.carpeta = a.carpeta.resolve()
    a.carpeta.mkdir(parents=True, exist_ok=True)
    p = {"nombre": "diag", "escena": a.escena, "minss": "00", "levers": "on", "k": a.k}
    base = a.base.resolve()
    res: dict = {"base": str(base), "wake": a.wake, "frio": a.frio, "restauraciones": []}
    res["mig"] = {"bytes": (base / "estado.mig").stat().st_size,
                  "mtime": time.strftime("%FT%T", time.localtime((base / "estado.mig").stat().st_mtime))}
    for i in range(1, a.restauraciones + 1):
        A._sin_qemu()
        nombre = f"diag-rest{i}"
        fila: dict = {"n": i, "sesion": nombre}
        if a.frio:
            fila["frio_bytes"] = _enfria(base / "estado.mig")
        t_lanz = time.time()
        env = {**os.environ, "SNAP": base.name}
        subprocess.run(["sh", str(RAIZ / "scripts/emu_pruebas/arranca_ae.sh"), nombre, p["escena"],
                        str(p["k"]), A._extra(p)], capture_output=True, text=True, timeout=180,
                       check=False, env=env)
        fila["escucha_s"] = _escucha(nombre)
        if fila["escucha_s"] is None:
            res["restauraciones"].append(fila)
            continue
        fila["total_hasta_escucha_s"] = round(time.time() - t_lanz, 2)
        fila["linea"] = timeline(nombre, a.wake, tope=a.tope)
        c = Cliente(A.EMU / nombre / "api.sock")
        c.pide({"cmd": "parar"})
        c.cierra()
        A._sin_qemu()
        res["restauraciones"].append(fila)
        (a.carpeta / "diag.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        print(json.dumps({"n": i, "escucha_s": fila["escucha_s"], "t_bk4": fila["linea"]["t_bk4"],
                          "t_pantalla": fila["linea"]["t_pantalla"], "t_wake": fila["linea"]["t_wake"],
                          "estado_en_t0": fila["linea"]["estado_en_t0"],
                          "vigilante": fila["linea"]["vigilante"]}, ensure_ascii=False)[:900], flush=True)
    (a.carpeta / "diag.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(json.dumps({"json": str(a.carpeta / "diag.json")}, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
