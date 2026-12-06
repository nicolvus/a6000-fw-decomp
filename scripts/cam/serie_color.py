#!/usr/bin/env python3
"""Serie de color para el emulador (C-05 sin carta): misma escena, RAW+JPEG, Film automático y PP a mano.

Necesita la cámara en Wi-Fi con el telnet de OpenMemories Tweak y RemoteShutter v10 abierta (puerto 8080).
Pasos: datos de solo lectura (dmesg, /proc, área de log del userland) → respaldo de los ids de Film →
foto base → un look de Film por toma (escribe la fila única `film_todas` con `bk w` y espera al ACK
de `films.c`) → grano → restaura los ids → PP a mano (el usuario cambia el PP en el menú y reabre la app).

Uso: serie_color.py --out analysis/camera-dumps/AAAAMMDD-serie-color [--host 192.168.1.29] [--looks 1,5,16] [--sin-pp]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from camera_telnet import run as telnet

FILM_TODAS, ACK, GRANO = 0x1070219, 0x1070218, 0x107021A   # film_userland.ajustes(): fila única Off+looks, ACK de films.c, grano
NLOOKS = 41
GRANOS = (20, 50)


def http(host: str, ruta: str, t: float = 60) -> bytes:
    with urllib.request.urlopen(f"http://{host}:8080{ruta}", timeout=t) as r:
        return r.read()


def sh(host: str, *cmds: str) -> list[str]:
    return telnet(host, list(cmds), timeout=30)


def bk_r(host: str, ident: int) -> int:
    out = sh(host, f"bk.elf r {ident:x}")[0]
    hexes = [x for x in out.replace("\n", ",").split(",") if len(x.strip()) == 2]
    if not hexes:
        raise RuntimeError(f"bk r {ident:#x} sin dato: {out!r}")
    return int(hexes[0], 16)


def bk_w(host: str, ident: int, v: int) -> None:
    out = sh(host, f"bk.elf w {ident:x} {v:02x}")[0]
    if "error" in out.lower():
        raise RuntimeError(f"bk w {ident:#x} {v}: {out!r}")


def lista_dcim(host: str) -> dict[str, int]:
    """{ruta: tamaño} de todos los ficheros de DCIM."""
    res = {}
    for d in http(host, "/ls?p=/mnt/sdcard/DCIM").decode().splitlines():
        nombre = d.split("\t")[0]
        if nombre.endswith("/"):
            for f in http(host, f"/ls?p=/mnt/sdcard/DCIM/{nombre}").decode().splitlines():
                c = f.split("\t")
                res[f"/mnt/sdcard/DCIM/{nombre}{c[0]}"] = int(c[1])
    return res


def dispara(host: str, destino: Path, etiqueta: str, registro: list) -> None:
    antes = lista_dcim(host)
    n0 = int(http(host, "/info").decode().split("count=")[1].split()[0])
    http(host, "/shoot")
    for _ in range(120):
        time.sleep(0.5)
        info = http(host, "/info").decode()
        if int(info.split("count=")[1].split()[0]) > n0:
            break
    else:
        raise RuntimeError(f"{etiqueta}: la foto no llegó en 60 s ({info.strip()})")
    nuevos: dict[str, int] = {}
    for _ in range(40):                       # el ARW puede tardar más que el callback del JPEG
        time.sleep(0.5)
        previo, nuevos = nuevos, {k: v for k, v in lista_dcim(host).items() if k not in antes}
        listos = any(k.upper().endswith(".ARW") for k in nuevos) and all(v > 0 for v in nuevos.values())
        if listos and nuevos == previo:       # tamaños estables en dos lecturas: la cámara terminó de escribir
            break
    destino.mkdir(parents=True, exist_ok=True)
    for ruta in sorted(nuevos):
        time.sleep(1)
        (destino / f"{etiqueta}_{Path(ruta).name}").write_bytes(http(host, f"/file?p={ruta}", 120))
    registro.append({"etiqueta": etiqueta, "ficheros": sorted(nuevos), "t": time.time()})
    print(f"  {etiqueta}: {', '.join(Path(r).name for r in sorted(nuevos)) or 'sin ficheros nuevos en DCIM'}")


def datos(host: str, out: Path) -> None:
    """Solo lectura: C-17 (dmesg NAND), C-14 (log del userland por /dev/mem), /proc."""
    d = out / "datos"
    d.mkdir(parents=True, exist_ok=True)
    cmds = {"dmesg.txt": "dmesg", "modules.txt": "cat /proc/modules", "iomem.txt": "cat /proc/iomem",
            "partitions.txt": "cat /proc/partitions", "mounts.txt": "cat /proc/mounts", "cpuinfo.txt": "cat /proc/cpuinfo",
            "meminfo.txt": "cat /proc/meminfo", "cmdline.txt": "cat /proc/cmdline", "version.txt": "cat /proc/version"}
    for nombre, salida in zip(cmds, sh(host, *cmds.values())):
        (d / nombre).write_text(salida)
    # C-14: 4 MiB desde 0x83400000 (anillos de log del userland y del núcleo), por la SD y la app
    sd = next((p for p in ("/mnt/sdcard", "/android/mnt/sdcard") if "SD_2" in sh(host, f"[ -d {p}/DCIM ] && echo SD_$((1+1))")[0]), None)
    if sd:
        sh(host, f"dd if=/dev/mem of={sd}/RAM834.BIN bs=65536 skip={0x83400000 // 65536} count=64 2>&1")
        (d / "ram_0x83400000.bin").write_bytes(http(host, "/file?p=/mnt/sdcard/RAM834.BIN", 300))
        sh(host, f"rm -f {sd}/RAM834.BIN")
    print(f"datos en {d} ({len(list(d.iterdir()))} ficheros)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.1.29")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--looks", default=",".join(map(str, range(1, NLOOKS + 1))))
    ap.add_argument("--sin-datos", action="store_true")
    ap.add_argument("--sin-pp", action="store_true")
    ap.add_argument("--iso", type=int, default=100)
    ap.add_argument("--wb", default="daylight")
    a = ap.parse_args()
    h, out, reg = a.host, a.out, []
    out.mkdir(parents=True, exist_ok=True)

    print("app:", http(h, "/info").decode().strip())
    if "BK_2" not in sh(h, "[ -x /usr/bin/bk.elf ] && echo BK_$((1+1))")[0]:
        raise SystemExit("no encuentro bk.elf en la cámara: no escribo nada")
    if not a.sin_datos:
        datos(h, out)

    inicial = {hex(i): bk_r(h, i) for i in (FILM_TODAS, ACK, GRANO)}
    (out / "backup_inicial.json").write_text(json.dumps(inicial, indent=1))
    print("respaldo de Film:", inicial)
    for ruta in ("/fmt?v=rawjpeg", f"/iso?v={a.iso}", f"/wb?v={a.wb}", "/nr?v=0", "/params"):
        r = http(h, ruta).decode()
        if ruta == "/params":
            (out / "params.txt").write_text(r)
        else:
            print(" ", r.strip())

    def look(v: int) -> None:
        bk_w(h, FILM_TODAS, v)
        for _ in range(25):                   # films.c sondea cada 0,3 s
            time.sleep(0.4)
            if bk_r(h, ACK) == v:
                return
        raise RuntimeError(f"films.c no confirmó el look {v} (ACK {bk_r(h, ACK)})")

    try:
        look(0)
        bk_w(h, GRANO, 0)
        dispara(h, out / "film", "base", reg)
        for v in map(int, a.looks.split(",")):
            look(v)
            dispara(h, out / "film", f"look{v:02d}", reg)
        look(0)
        for g in GRANOS:
            bk_w(h, GRANO, g)
            time.sleep(2)
            dispara(h, out / "grano", f"grano{g}", reg)
        dispara(h, out / "film", "base_final", reg)
    finally:
        bk_w(h, GRANO, inicial[hex(GRANO)])
        look(inicial[hex(FILM_TODAS)]) if inicial[hex(FILM_TODAS)] == inicial[hex(ACK)] else bk_w(h, FILM_TODAS, inicial[hex(FILM_TODAS)])
        (out / "serie.json").write_text(json.dumps(reg, indent=1))
        print("Film y grano restaurados:", {hex(i): bk_r(h, i) for i in (FILM_TODAS, ACK, GRANO)})

    if not a.sin_pp:
        print("\nPP a mano: sal de la app, elige el PP en el menú (Film en Off), vuelve a abrir RemoteShutter y pulsa Enter.")
        print("Escribe la etiqueta (p. ej. pp1, pp7) y Enter; «fin» para terminar.")
        while (et := input("PP> ").strip()) and et != "fin":
            for _ in range(60):
                try:
                    http(h, "/info", 3)
                    break
                except OSError:
                    time.sleep(1)
            for ruta in ("/fmt?v=rawjpeg", f"/iso?v={a.iso}", f"/wb?v={a.wb}"):
                http(h, ruta)
            dispara(h, out / "pp", et, reg)
            (out / "serie.json").write_text(json.dumps(reg, indent=1))
    print(f"serie en {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
