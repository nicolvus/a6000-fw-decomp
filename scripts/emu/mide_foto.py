"""Cuánto tarda una foto y qué consume la espera (ficha EMU-FID-FOTO-RAPIDA).

Arranca la cámara con la NAND y la SD indicadas, la deja en la pantalla de disparo, dispara y
muestrea cada 2 s, hasta que el JPEG aparece en la tarjeta:

* `t` en segundos desde el disparo,
* CPU de QEMU en ese intervalo (de `/proc/<pid>/stat`, 100 = un núcleo entero),
* líneas de `ulog` y de `klog` del invitado (para ver si avanza).

Con eso se distingue «el anfitrión está calculando» (CPU ~100 %) de «el invitado espera algo»
(CPU baja) — que es justo lo que la ficha dejó pendiente.

    python3 mide_foto.py NAND CARPETA [--segundos 120] [--espera 180]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from completa import Sesion, listo, negra, sd_crea, sd_lista  # noqa: E402


def _qemu_pid(nand: Path) -> int:
    """El `run.sh` lanza QEMU como hijo: los ticks que interesan son los del hijo, no los del guion."""
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            cmd = (d / "cmdline").read_bytes().decode(errors="replace")
        except OSError:
            continue
        if "qemu-system-arm" in cmd and str(nand) in cmd:
            return int(d.name)
    raise RuntimeError("no encuentro el proceso de QEMU")


def _ticks(pid: int) -> int:
    campos = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()
    return int(campos[11]) + int(campos[12])      # utime + stime (tras el paréntesis son 11 y 12)


def mide(nand: Path, carpeta: Path, *, segundos: int = 120, espera: int = 180,
         sensor: Path | None = None) -> dict:
    carpeta.mkdir(parents=True, exist_ok=True)
    copia, sd = carpeta / "foto.nand", carpeta / "sd.img"
    shutil.copyfile(nand, copia)
    sd_crea(sd)
    s = Sesion(copia, carpeta / "vm", sd=sd, sensor=sensor)
    filas: list[dict] = []
    try:
        time.sleep(segundos)
        # mismos pasos que `completa.prueba`: bajar una vez (Cancela el diálogo de fecha) y dejar que
        # `listo` cierre el resto; si la pantalla sigue negra no se dispara en el vacío.
        s.tecla("down")
        time.sleep(2)
        listo(s, carpeta, 4)
        png = s.captura(carpeta / "antes.png")
        if negra(png):
            s.tecla("down")
            time.sleep(5)
            listo(s, carpeta)
            png = s.captura(carpeta / "antes.png")
        if negra(png):
            raise RuntimeError("la cámara no está en la pantalla de disparo (pantalla negra)")
        pid = _qemu_pid(copia.resolve())
        antes = sd_lista(sd)
        t0 = time.time()
        s.tecla("spc", 1500)
        prev = _ticks(pid)
        tprev = time.time()
        fotos: list[str] = []
        while time.time() - t0 < espera:
            time.sleep(2)
            ahora, t = _ticks(pid), time.time()
            fotos = [f for f in sd_lista(sd) if f.upper().startswith("DCIM/") and f not in antes]
            filas.append({"t": round(t - t0, 1),
                          "cpu": round((ahora - prev) / (t - tprev), 1),   # % de un núcleo
                          "ulog": len(s.ulog()), "klog": len(s.klog()),
                          "fotos": len(fotos)})
            prev, tprev = ahora, t
            if fotos:
                break
        try:
            s.captura(carpeta / "fin.png")
        except Exception:                       # noqa: BLE001 — la captura es solo evidencia
            pass
    finally:
        s.para()
    res = {"segundos_hasta_la_foto": filas[-1]["t"] if filas and filas[-1]["fotos"] else None,
           "fotos": fotos, "muestras": filas}
    (carpeta / "foto.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nand", type=Path)
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--segundos", type=int, default=120, help="arranque y diálogos antes del disparo")
    ap.add_argument("--espera", type=int, default=180, help="tope de espera a que la foto llegue a la SD")
    ap.add_argument("--sensor", type=Path)
    x = ap.parse_args()
    r = mide(x.nand, x.carpeta, segundos=x.segundos, espera=x.espera, sensor=x.sensor)
    print(json.dumps(r, indent=1, ensure_ascii=False))
    return 0 if r["fotos"] else 1


if __name__ == "__main__":
    os.environ.setdefault("A6K_AUDIO", "none")
    raise SystemExit(main())
