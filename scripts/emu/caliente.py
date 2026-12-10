#!/usr/bin/env python3
"""Cámaras **prearrancadas**: la cámara «lista» en un segundo, sin `savevm` (D-23).

La Fase 3 pide «arrancar una vez y restaurar el estado cámara encendida en un segundo». El snapshot por
migración de QEMU **no** sirve todavía: mide y guarda la RAM y los temporizadores (`180-…patch`) pero
las CPU no vuelven a ejecutar (`pc` en espacio del invitado, pantalla negra y `ulog` congelado;
`runs/reanudar/reanudar.json`). Lo que sí funciona es **no apagar**: se arranca la cámara una vez, se
deja en la pantalla de disparo y se **pausa** (`stop`, que para también el reloj virtual), y cada prueba
la reanuda con `cont` en milisegundos.

Un proceso servidor (`prepara`) deja N cámaras pausadas, cada una con su copia reflink de la NAND y su
tarjeta, y escribe `caliente.json` con el PID y los sockets de cada una. Un cliente (`toma`) se lleva
una libre del registro (con cerrojo de fichero), la reanuda y habla con ella por el monitor de QEMU:
el mismo `Sesion` del arnés, pero **sin arrancar QEMU**.

Órdenes:
  caliente.py prepara NAND CARPETA [--cuantas 2] [--segundos 240]
  caliente.py lista CARPETA
  caliente.py toma CARPETA [--json]          # imprime la carpeta de la cámara y la reanuda
  caliente.py suelta CARPETA --indice 0      # la apaga limpiamente (guarda ajustes) y libera el hueco
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent)]

import camara as C
import completa as K

SELLADA = K.SELLADA_NAND        # runs/esc184/escalera.nand (184, chip de la cámara)


class _Pid:
    """Lo mínimo de `subprocess.Popen` que usa `Sesion` (`poll`/`wait`/`kill`), para un QEMU ajeno."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.returncode: int | None = None

    def poll(self) -> int | None:
        if self.returncode is not None:
            return self.returncode
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            self.returncode = 0
        except PermissionError:
            pass
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        fin = None if timeout is None else time.monotonic() + timeout
        while self.poll() is None:
            if fin is not None and time.monotonic() > fin:
                raise subprocess.TimeoutExpired("qemu", timeout)
            time.sleep(0.05)
        return self.returncode or 0

    def kill(self) -> None:
        try:
            os.kill(self.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


class Externa(K.Sesion):
    """Un QEMU que ya está en marcha: mismos métodos que `Sesion`, sin lanzarlo ni esperarlo."""

    def __init__(self, carpeta: Path, pid: int) -> None:
        self.dir = Path(carpeta)          # CARPETA/vm es la del monitor; se guarda la del run
        self.qemu_dir = self.dir / "vm"
        self.sock = self.qemu_dir / "mon.sock"
        self.qmp = self.qemu_dir / "qmp.sock"
        self.p = _Pid(pid)
        self.rtc_lost = True
        self.sd = self.dir / "sd.img"

    def qemu_log(self) -> str:
        return (self.qemu_dir / "qemu.log").read_text(errors="replace")


def _registro(carpeta: Path) -> Path:
    return Path(carpeta) / "caliente.json"


def _con_cerrojo(carpeta: Path, fn):
    """Lee-modifica-escribe el registro con cerrojo exclusivo (varios clientes a la vez)."""
    carpeta = Path(carpeta)
    ruta = _registro(carpeta)
    with open(carpeta / ".caliente.lock", "w") as cerrojo:
        fcntl.flock(cerrojo, fcntl.LOCK_EX)
        datos = json.loads(ruta.read_text()) if ruta.is_file() else {"camaras": []}
        salida = fn(datos)
        ruta.write_text(json.dumps(datos, indent=1, ensure_ascii=False))
    return salida


def prepara(nand: Path, carpeta: Path, cuantas: int = 1, segundos: int = 240) -> dict:
    """Arranca `cuantas` cámaras en paralelo, las deja en la pantalla de disparo y las pausa."""
    carpeta = Path(carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    camaras = [{"indice": i, "estado": "arrancando", "dir": str(carpeta / f"cam{i}")} for i in range(cuantas)]
    _con_cerrojo(carpeta, lambda d: d.update(camaras=camaras))
    errores: list[str] = []

    def arranca(item: dict) -> None:
        directorio = Path(item["dir"])
        directorio.mkdir(parents=True, exist_ok=True)
        copia, sd = directorio / "camara.nand", directorio / "sd.img"
        subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
        K.sd_crea(sd)
        try:
            s = K.Sesion(copia, directorio / "vm", sd=sd, nueva_sesion=True)
            fin = time.time() + segundos
            while time.time() < fin and s.vivo() and not (any("init (1)" in ln for ln in s.klog()) or s.ulog()):
                time.sleep(2)
            C.listo(s, directorio)
            if getattr(s, "dialogos_incompletos", False):
                raise RuntimeError("los diálogos de primera vez no se cerraron")
            png = s.captura(directorio / "listo.png")
            firma = C.estado(s, png)["firma"]
            s.hmp("stop")                       # se queda pausada: reloj virtual y CPU congelados
            item.update(estado="libre", pid=s.p.pid, firma=firma,
                        mon=str(s.sock), qmp=str(s.qmp), sd=str(sd),
                        nand_sha=subprocess.run(["sha256sum", str(copia)], capture_output=True, text=True,
                                                check=True).stdout.split()[0])
        except Exception as exc:                # noqa: BLE001 - se anota y se sigue con las demás
            item.update(estado="error", causa=f"{type(exc).__name__}: {exc}")
            errores.append(item["causa"])

    hilos = [threading.Thread(target=arranca, args=(c,)) for c in camaras]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    _con_cerrojo(carpeta, lambda d: d.update(camaras=camaras))
    return {"camaras": camaras, "errores": errores}


def lista(carpeta: Path) -> list[dict]:
    ruta = _registro(carpeta)
    datos = json.loads(ruta.read_text()) if ruta.is_file() else {"camaras": []}
    for c in datos["camaras"]:
        if c.get("estado") in ("libre", "usada") and c.get("pid") and _Pid(c["pid"]).poll() is not None:
            c["estado"] = "muerta"
    return datos["camaras"]


def toma(carpeta: Path) -> Externa | None:
    """Se lleva la primera cámara libre, la reanuda con `cont` y la devuelve montada."""
    def elige(datos: dict) -> dict | None:
        for c in datos["camaras"]:
            if c.get("estado") == "libre" and c.get("pid") and _Pid(c["pid"]).poll() is None:
                c["estado"] = "usada"
                return dict(c)
        return None

    item = _con_cerrojo(carpeta, elige)
    if item is None:
        return None
    s = Externa(Path(item["dir"]), item["pid"])
    s.hmp("cont")
    s.indice = item["indice"]
    s.firma_guardada = item.get("firma")
    return s


def suelta(carpeta: Path, indice: int) -> dict:
    """Apaga la cámara con la palanca (guardado limpio), libera el hueco y deja el registro."""
    item = next((c for c in lista(carpeta) if c["indice"] == indice), None)
    if item is None or not item.get("pid"):
        return {"ok": False, "causa": "no existe esa cámara"}
    s = Externa(Path(item["dir"]), item["pid"])
    apagada = s.apaga()
    s.para()
    _con_cerrojo(carpeta, lambda d: [c.update(estado="apagada") for c in d["camaras"] if c["indice"] == indice])
    return {"ok": True, "apagado_limpio": bool(apagada)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("prepara")
    p.add_argument("nand", type=Path, nargs="?", default=K.nand_sellada())
    p.add_argument("carpeta", type=Path)
    p.add_argument("--cuantas", type=int, default=1)
    p.add_argument("--segundos", type=int, default=240)
    for nombre in ("lista", "toma", "suelta"):
        q = sub.add_parser(nombre)
        q.add_argument("carpeta", type=Path)
        if nombre == "suelta":
            q.add_argument("--indice", type=int, required=True)
    a = ap.parse_args()
    if a.orden == "prepara":
        print(json.dumps(prepara(a.nand, a.carpeta, a.cuantas, a.segundos), indent=1, ensure_ascii=False))
    elif a.orden == "lista":
        print(json.dumps(lista(a.carpeta), indent=1, ensure_ascii=False))
    elif a.orden == "toma":
        s = toma(a.carpeta)
        if s is None:
            print(json.dumps({"ok": False, "causa": "no hay cámaras libres"}, ensure_ascii=False))
            return 1
        print(json.dumps({"ok": True, "indice": s.indice, "dir": str(s.dir), "mon": str(s.sock),
                          "pid": s.p.pid, "firma_guardada": getattr(s, "firma_guardada", None),
                          "firma_ahora": C.estado(s, s.captura(Path(s.dir) / "ahora.png"))["firma"]},
                         ensure_ascii=False, indent=1))
    else:
        print(json.dumps(suelta(a.carpeta, a.indice), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
