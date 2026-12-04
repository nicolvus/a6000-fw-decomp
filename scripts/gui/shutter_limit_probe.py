#!/usr/bin/env python3
"""F5 — sonda dinámica: modo de exposición y velocidad elegida por la AE dentro de `av-cam` (arnés SA-0).

Por qué existe: el ajuste «velocidad mín./máx. de obturador en modo A» no está en el userland de la
A6000 (G13/G14: la vista `view/ISO_AUTO_MIN_SS` y su clase son solo de la A6300) y la AE vive en
`av-cam`, que va sin símbolos. Para limitarla solo en modo A hacen falta dos datos que no están en
los documentos: **qué byte guarda el modo de exposición** y **qué campo lleva la velocidad que la AE
ha elegido** (el que luego consume el control de exposición `0x4383fe10`, que lee su Tv en
`[r8+0x15e]`).

La sonda no parchea nada: arranca la NAND que se le pase (por defecto la 4.25 sellada) en el arnés,
gira el dial por QOM (`qom-set /machine mode-dial N`), y en cada modo guarda dos volcados de la
zona de datos de `av-cam` separados por unos segundos (el segundo mide el *ruido* del live view) más
la captura y el OCR de la pantalla y la imagen del Backup. Después compara los modos entre sí
descontando el ruido: los bytes que cambian con el dial son el modo y la velocidad.

Mapeo de direcciones: el userland de BIONZ corre con +0x40000000 (QEMU: «av-cam.bin still
0x83541000»), así que VA `0x43edf684` se lee en PA `0x83edf684`.

Uso (siempre dentro del bloqueo del arnés):

    P=/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python
    $P scripts/gui/shutter_limit_probe.py build/emu/SA4/f5 [--nand OTRa.nand] [--sin-ocr]

Todo lo que escribe va bajo la carpeta que se pasa como primer argumento.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu")]

import camara as C
import completa as K
from harness import Camara, bloqueo

PHP = 0x40000000               # VA de av-cam 0x43541000 → PA 0x83541000 (modelo sony-a6000)
INI, FIN = 0x43B00000, 0x44000000      # .data/.bss de av-cam: 5 MiB donde viven sus globales
MODOS = [("P", 3), ("A", 5), ("S", 4), ("M", 6)]   # posiciones del dial del modelo sony-a6000


def despeja(c: Camara, carpeta: Path, tope: int = 24) -> str:
    """Deja la cámara en la pantalla de disparo.

    `harness.Camara.listo()` pulsa «abajo» una vez y a ciegas: si el arranque real tarda más que la
    estimación, la pulsación llega antes del diálogo de fecha y el «Intro» siguiente abre el ajuste
    de fecha en vez de cancelarlo (medido: dos pantallas alternándose). Aquí se espera a que el
    diálogo esté en pantalla y solo entonces se baja a «Cancelar» y se confirma."""
    for i in range(tope):
        png = c.captura(carpeta / f"dlg-{i:02d}.png")
        if K.negra(png):
            c.sesion.hmp("system_wakeup")
            time.sleep(6)
            continue
        if not K.dialogo(png):
            time.sleep(6)
            png2 = c.captura(carpeta / "dlg-estable.png")
            if not K.dialogo(png2) and C.cambia(png, png2) < 0.02:
                return c.ocr(png2)
            continue
        c.tecla("down")
        time.sleep(1.5)
        c.tecla("ret")
        time.sleep(10)
    return ""


def campos_distintos(a: bytes, b: bytes, tope: int = 400) -> list[int]:
    """Índices (relativos) en los que difieren dos volcados, hasta `tope`."""
    out: list[int] = []
    for i in range(min(len(a), len(b))):
        if a[i] != b[i]:
            out.append(i)
            if len(out) >= tope:
                break
    return out


def _exif(c: Camara, ficheros: list[str], carpeta: Path) -> dict:
    """`ExposureTime`/`ShutterSpeedValue`/`ISO` de las fotos nuevas (calibración de la unidad de Tv)."""
    from PIL import ExifTags, Image

    out: dict = {}
    if not ficheros:
        return out
    destino = c.extrae_sd(carpeta / "sd")
    for f in ficheros:
        jpg = next(destino.rglob(Path(f).name), None)
        if jpg is None:
            continue
        with Image.open(jpg) as im:
            ex = im.getexif()
            nombres = {v: k for k, v in ExifTags.TAGS.items()}
            d = {}
            for etiqueta in ("ExposureTime", "ShutterSpeedValue", "FNumber", "ISOSpeedRatings", "PhotographicSensitivity"):
                if etiqueta in nombres and nombres[etiqueta] in ex:
                    v = ex[nombres[etiqueta]]
                    d[etiqueta] = str(v) if not isinstance(v, tuple) else v
            out[f] = {"ruta": str(jpg), "exif": d}
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("carpeta", nargs="?", default=str(ROOT / "build/emu/SA4/f5"), type=Path)
    ap.add_argument("--nand", type=Path, help="NAND a emular (por defecto, la 4.25 sellada del arnés)")
    ap.add_argument("--espera-modo", type=float, default=8.0, help="segundos tras girar el dial")
    ap.add_argument("--sin-ocr", action="store_true")
    ap.add_argument("--foto", action="store_true", help="con SD: una foto en modo A y su ExposureTime (calibración)")
    a = ap.parse_args(argv[1:])
    carpeta = a.carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    n = FIN - INI
    res: dict = {"carpeta": str(carpeta), "region": [f"{INI:#x}", f"{FIN:#x}"],
                 "base_fisica": f"{PHP:#x}", "nand": str(a.nand) if a.nand else "sellada 4.25",
                 "modos": {}, "candidatos": {}}
    tomas: dict[str, bytes] = {}
    ruido: dict[str, list[int]] = {}
    with bloqueo(), Camara(carpeta / "p0", sd=a.foto, nand=a.nand) as c:
            falta = c.arranque - (time.monotonic() - c.t0)      # ARRANQUE = 150 s hasta live view
            if falta > 0:
                time.sleep(falta)
            res["pantalla_inicial"] = despeja(c, carpeta)
            for nombre, pos in MODOS:
                c.sesion.hmp(f"qom-set /machine mode-dial {pos}")
                time.sleep(a.espera_modo)
                png = c.captura(carpeta / f"{nombre}.png")
                texto = "" if a.sin_ocr else c.ocr(png)
                (carpeta / f"{nombre}.txt").write_text(texto)
                v1 = c.memoria(PHP + INI, n)
                time.sleep(4)
                v2 = c.memoria(PHP + INI, n)
                lec = c.lector_backup()
                (carpeta / f"{nombre}.backup.bin").write_bytes(lec.d)
                (carpeta / f"{nombre}.bin").write_bytes(v1)
                tomas[nombre] = v1
                ruido[nombre] = campos_distintos(v1, v2)
                res["modos"][nombre] = {"posicion_dial": pos, "ocr": texto,
                                        "ruido_bytes": len(ruido[nombre])}
            if a.foto:
                c.sesion.hmp("qom-set /machine mode-dial 5")     # A antes de disparar
                time.sleep(4)
                antes = set(c.fotos())
                c.dispara()
                nuevas = [f for f in c.foto(espera=120, pausa=5) if f not in antes]
                res["foto"] = {"ficheros": nuevas, "exif": _exif(c, nuevas, carpeta)}
            ref = "P"
            for otro in ("A", "S", "M"):
                dif = campos_distintos(tomas[ref], tomas[otro], tope=600)
                fuera = [i for i in dif if i not in set(ruido[ref])]
                res["candidatos"][f"{ref}-{otro}"] = [
                    {"pa": f"{PHP + INI + i:#x}", "P": tomas[ref][i], otro: tomas[otro][i]}
                    for i in fuera[:120]]
                res["modos"][f"{ref}-{otro}"] = {"bytes_distintos": len(dif),
                                                 "fuera_del_ruido": len(fuera)}
    (carpeta / "sonda.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    for k, v in res["modos"].items():
        if isinstance(v, dict) and "fuera_del_ruido" in v:
            print(f"== {k}: {v['bytes_distintos']} bytes distintos, {v['fuera_del_ruido']} fuera del ruido")
    print(json.dumps({k: v.get("ocr", "")[:120] for k, v in res["modos"].items() if "ocr" in v},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
