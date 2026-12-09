#!/usr/bin/env python3
"""fb_qemu.py — manejo de una sesión del emulador de máquina completa por **nombre**.

Evita `c.py` (que lleva una ruta fija y la reescribe otro guion) y evita reescribir la
lógica de `api.py`: cada orden va a `build/emu434/NOMBRE/api.sock`.

Órdenes:
    arranca NOMBRE [--escena PNG]   copia la NAND sellada, lanza `srv.py`, espera la pantalla
                                    de disparo y deja el **latido** (medio disparo cada 20 s,
                                    D-43t: sin latido la cámara suspende a los ~94 s)
    latido_para NOMBRE
    estado|sd|para NOMBRE
    tecla NOMBRE K [MS]
    ajuste NOMBRE ID VALOR_HEX      escribe en la copia de RAM del Backup (no en la NAND)
    mem NOMBRE PA N                 lectura de memoria física, hex
    pmem NOMBRE PA N FICHERO        volcado de memoria física a un fichero (por HMP)
    hmp NOMBRE ORDEN
    espera NOMBRE PATRON [TOPE]

El latido corre en un proceso aparte (`setsid`) y su PID queda en `<carpeta>/latido.pid`;
se mata por **PID**, nunca por patrón.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
PY = "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python"
NAND_MAESTRA = RAIZ / "build/emu434/usb/escalera.nand"
SESIONES = RAIZ / "build/emu434"
sys.path[:0] = [str(EMU)]


def carpeta(nombre: str) -> Path:
    return SESIONES / nombre


def api(nombre: str, peticion: dict, tope: float = 300) -> dict:
    import api as A

    return A.cliente(carpeta(nombre) / "api.sock", peticion, tope=tope)


def espera_api(nombre: str, segundos: float = 180) -> None:
    sock = carpeta(nombre) / "api.sock"
    t0 = time.time()
    while time.time() - t0 < segundos:
        if sock.exists():
            try:
                api(nombre, {"cmd": "pc"}, tope=20)
                return
            except (OSError, ValueError):
                pass
        time.sleep(2)
    raise SystemExit(f"la API de {nombre} no responde")


def arranca(nombre: str, escena: Path | None = None, nand: Path | None = None) -> None:
    """Sesión nueva desde la NAND sellada, hasta la pantalla de disparo, con latido."""
    d = carpeta(nombre)
    if (d / "api.sock").exists():
        try:
            api(nombre, {"cmd": "parar"}, tope=60)
        except (OSError, ValueError):
            pass
        time.sleep(4)
    d.mkdir(parents=True, exist_ok=True)
    (d / "camara.nand").unlink(missing_ok=True)
    subprocess.run(["cp", "--reflink=auto", str(nand or NAND_MAESTRA), str(d / "camara.nand")], check=True)
    (d / "sd.img").unlink(missing_ok=True)
    (d / "srv.log").unlink(missing_ok=True)
    env = dict(os.environ, A6000_COMPLETO=str(Path.home() / ".cache/a6000-emu/maq-pruebas"),
               A6000_ANALISIS="/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis")
    if escena:
        env["SENSOR"] = str(escena)
    log = (d / "srv.log").open("wb")
    subprocess.Popen([PY, str(RAIZ / "scripts/emu_pruebas/srv.py"), str(d / "camara.nand"),
                      str(d / "sd.img"), str(d), str(d / "api.sock")],
                     cwd=str(EMU.parent.parent), env=env, stdout=log, stderr=subprocess.STDOUT,
                     start_new_session=True)
    t0 = time.time()
    while time.time() - t0 < 120 and "escuchando" not in (d / "srv.log").read_text(errors="replace"):
        time.sleep(2)
    espera_api(nombre)
    print("servidor listo:", d)
    latido(nombre)


def latido(nombre: str, cada: float = 20.0) -> int:
    """Medio disparo cada `cada` s en un proceso aparte; el PID se guarda para matarlo."""
    d = carpeta(nombre)
    codigo = (
        f"import sys,time,json;sys.path.insert(0,{str(EMU)!r});import api;from pathlib import Path\n"
        f"s=Path({str(d / 'api.sock')!r})\n"
        "while True:\n"
        f"    time.sleep({cada!r})\n"
        "    try: api.cliente(s,{'cmd':'tecla','k':'s','ms':120},tope=30)\n"
        "    except (OSError, ValueError): pass\n"
    )
    p = subprocess.Popen([PY, "-c", codigo], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    (d / "latido.pid").write_text(str(p.pid))
    return p.pid


def latido_para(nombre: str) -> int | None:
    f = carpeta(nombre) / "latido.pid"
    if not f.exists():
        return None
    pid = int(f.read_text().strip())
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    f.unlink(missing_ok=True)
    return pid


def main(argv: list[str] | None = None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if not a:
        print(__doc__)
        return 2
    orden, resto = a[0], a[1:]
    if orden == "arranca":
        escena = nand = None
        for bandera in ("--escena", "--nand"):
            if bandera in resto:
                i = resto.index(bandera)
                valor = Path(resto[i + 1]).resolve()
                if bandera == "--escena":
                    escena = valor
                else:
                    nand = valor
                resto = resto[:i] + resto[i + 2:]
        arranca(resto[0], escena, nand)
        return 0
    nombre = resto[0]
    resto = resto[1:]
    if orden == "latido_para":
        print(latido_para(nombre))
        return 0
    if orden == "estado":
        print(json.dumps(api(nombre, {"cmd": "estado"}), ensure_ascii=False))
    elif orden == "sd":
        print(json.dumps(api(nombre, {"cmd": "sd"}), ensure_ascii=False))
    elif orden == "para":
        print(json.dumps(api(nombre, {"cmd": "parar"}), ensure_ascii=False))
    elif orden == "tecla":
        print(json.dumps(api(nombre, {"cmd": "tecla", "k": resto[0],
                                      "ms": int(resto[1]) if len(resto) > 1 else 300})))
    elif orden == "ajuste":
        print(json.dumps(api(nombre, {"cmd": "ajuste", "id": int(resto[0], 0),
                                      "valor": resto[1]}), ensure_ascii=False))
    elif orden == "mem":
        r = api(nombre, {"cmd": "memoria", "pa": int(resto[0], 0), "n": int(resto[1], 0)})
        print(r.get("hex") or r)
    elif orden == "pmem":
        pa, n, destino = int(resto[0], 0), int(resto[1], 0), Path(resto[2]).resolve()
        print(api(nombre, {"cmd": "hmp",
                           "orden": f"pmemsave {pa:#x} {n:#x} {destino}"}).get("salida"))
    elif orden == "hmp":
        print(api(nombre, {"cmd": "hmp", "orden": " ".join(resto)}).get("salida"))
    elif orden == "espera":
        print(json.dumps(api(nombre, {"cmd": "espera", "patron": resto[0],
                                      "tope": float(resto[1]) if len(resto) > 1 else 120})))
    else:
        raise SystemExit(f"orden desconocida: {orden}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
