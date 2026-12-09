#!/usr/bin/env python3
"""Sonda de la tabla de teclas de `input.ko` en la máquina completa (¿el S2 llega al userland?).

Pregunta que contesta: **¿la tabla que `input.ko` carga en el invitado tiene una fila para el
disparador (S1/S2)?** Si no la tiene, el S2 físico no puede convertirse en la tecla `0xA7`
(`KEY_TACT_CAP`) que `libObj`/`ScalarDaemon` reparten como `0x15010030` (`ISV_KEY_S2`), y entonces
`pvt_ActionExeCaptureStart` (`0x67DBF0`) no es la ruta del pulso físico ni en la cámara.

Método (sin tocar el modelo ni el invitado): se arranca la NAND sellada, se deja que `kbd_init`
cargue la tabla desde `Backup.bin` (es la del Backup de la cámara: `/setting/Backup.bin`) y se
**busca en la DDR la entrada conocida `P10.10 -> 0x1F0`** (`STARTSTOP`, la única fila GPIO verificada
en `docs/reference/RE_INPUT_I2C_POWER.md` §7). Con la base de esa fila se decodifican las 64 entradas
de 64 B (`id, src, port, bit, active_low, lo, hi, period, debounce, keycode, ?, opt`).

Uso:
    python3 scripts/g57/sonda_claves_s2.py [CARPETA] [--nand NAND] [--espera 60]
"""
from __future__ import annotations

import argparse
import json
import shutil
import struct
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
EMU = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu")
sys.path[:0] = [str(EMU), str(EMU.parent)]

import completa as K

NAND_435 = RAIZ / "build/emu435/usb/escalera.nand"
TROZO = 0x4000000          # 64 MiB por `pmemsave`
N_ENTRADAS = 64            # 64 x 64 B = 4096; la región declarada son 4120 B


def filas(d: bytes, base: int) -> list[dict]:
    """Decodifica `N_ENTRADAS` filas de 64 B desde `base` (offset dentro de `d`)."""
    fuera = []
    for i in range(N_ENTRADAS):
        o = base + 64 * i
        if o + 64 > len(d):
            break
        fuera.append({
            "i": i,
            "id": struct.unpack_from("<I", d, o)[0],
            "src": d[o + 1], "port": d[o + 2], "bit": d[o + 3], "activo_bajo": d[o + 4],
            "lo": struct.unpack_from("<H", d, o + 6)[0],
            "hi": struct.unpack_from("<H", d, o + 8)[0],
            "periodo": d[o + 10], "rebote": d[o + 11],
            "tecla": struct.unpack_from("<I", d, o + 12)[0],
            "opt": struct.unpack_from("<H", d, o + 44)[0],
        })
    return fuera


def plausible(d: bytes, base: int) -> int:
    """Cuántas de las 8 filas de alrededor encajan con el formato declarado (0..8)."""
    n = 0
    for k in range(-4, 4):
        o = base + 64 * k
        if o < 0 or o + 64 > len(d):
            continue
        if (d[o + 1] in (1, 2, 4, 7) and d[o + 2] <= 0x10 and d[o + 3] < 32
                and d[o + 4] in (0, 1) and d[o + 10] in (10, 20, 100)):
            n += 1
    return n


def busca_tabla(s: K.Sesion, desde: int, hasta: int, diario) -> list[dict]:
    import numpy as np

    halladas = []
    for pa in range(desde, hasta, TROZO):
        d = s.memoria(pa, TROZO)
        if len(d) < TROZO:
            continue
        v = np.frombuffer(d, dtype="<u4")
        for j in np.flatnonzero(v == 0x1F0)[:40]:
            a = int(j) * 4
            for base_rel in (a - 12, a - 8, a - 4, a + 4, a + 8, a + 12, a):
                p = plausible(d, base_rel)
                if p >= 6:
                    halladas.append({"pa": pa + base_rel, "plausibles": p,
                                     "filas": filas(d, base_rel)})
        diario(fase="barrido", pa=hex(pa), candidatas=len(halladas))
    return halladas


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("carpeta", nargs="?", type=Path, default=RAIZ / "build/emu435/sonda-s2")
    ap.add_argument("--nand", type=Path, default=NAND_435)
    ap.add_argument("--espera", type=float, default=70.0, help="s desde el arranque antes de barrer")
    ap.add_argument("--desde", type=lambda x: int(x, 0), default=0x80000000)
    ap.add_argument("--hasta", type=lambda x: int(x, 0), default=0x88000000)
    a = ap.parse_args(argv)

    carpeta = a.carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    nand, sd = carpeta / "camara.nand", carpeta / "sd.img"
    if not nand.exists():
        shutil.copyfile(a.nand, nand)
    if not sd.exists():
        K.sd_crea(sd)

    def diario(**kw):
        print(json.dumps(kw, ensure_ascii=False), flush=True)

    extra = ("-M", (f"sony-a6000,rtc-persist={carpeta/'reloj.bin'},"
                    f"submicro-mem={carpeta/'micro.bin'},lens=ekit"))
    s = K.Sesion(nand, carpeta / "vm", sd=sd, extra=extra, rtc_lost=True)
    res: dict = {"carpeta": str(carpeta), "nand": str(nand), "nand_origen": str(a.nand)}
    try:
        t0 = time.monotonic()
        while time.monotonic() - t0 < a.espera:
            time.sleep(5)
            diario(fase="espera", t_s=round(time.monotonic() - t0, 1), klog=s.klog()[-1:])
        res["tablas"] = busca_tabla(s, a.desde, a.hasta, diario)
        res["klog"] = s.klog()[-8:]
    finally:
        (carpeta / "sonda.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        s.para()
    # resumen legible
    for t in res.get("tablas", []):
        print(f"\n== tabla en PA {t['pa']:#x} (plausibles {t['plausibles']})")
        for f in t["filas"]:
            if f["src"] in (2, 4) or f["tecla"]:
                print(f"   i={f['i']:02d} src={f['src']} port={f['port']} bit={f['bit']} "
                      f"ab={f['activo_bajo']} [{f['lo']}..{f['hi']}] tecla={f['tecla']:#x} opt={f['opt']:#x}")
    print(f"{len(res.get('tablas', []))} tabla(s)")
    return 0 if res.get("tablas") else 1


if __name__ == "__main__":
    raise SystemExit(main())
