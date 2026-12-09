#!/usr/bin/env python3
"""ae_atasco.py — ¿en qué toma se atasca la captura de la máquina completa, y qué queda parado?

Qué mide: por cada disparo guarda **tres** cosas independientes, para no confundir «no
disparó» con «disparó y dio lo mismo» ni con «la cámara se durmió»:

  * `pases_foto` — líneas `cxd_opd_done … units 0xf` del log de QEMU: el pase de detección
    con **las cuatro** unidades habilitadas es el de la foto (la vista en vivo va con
    `0xb`; medido en `build/emu434/s3/vm/qemu.log`).  Es el testigo de que la captura
    arrancó aunque la decisión devuelva el mismo par.
  * el par publicado (`[0x43EA5B4C+0x74]`/`[+0x76]`) y los campos de la AE, por la API.
  * el hash de dos capturas de pantalla separadas 3 s: si son iguales, la interfaz está
    congelada (atasco) y no dormida (dormida = pantalla negra, media 0).

Uso:
    python3 scripts/emu_pruebas/ae_atasco.py ae-m3 --fotos 6 --espera 12 --latido 6

Evidencia en `build/emu434/<sesión>/atasco/atasco.json`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ae_api

RAIZ = Path(__file__).resolve().parents[2]
AE_PTR = 0x43EAE26C
PL_OBJ = 0x43EA5B4C
OFF = 0x40000000


def u16(ses: str, va: int) -> int:
    return int.from_bytes(ae_api.mem(ses, va + OFF, 2), "little")


def u32(ses: str, va: int) -> int:
    return int.from_bytes(ae_api.mem(ses, va + OFF, 4), "little")


def estado(ses: str) -> dict:
    obj = u32(ses, AE_PTR)
    d = {"pl_74": u16(ses, PL_OBJ + 0x74), "pl_76": u16(ses, PL_OBJ + 0x76),
         "pl_22": u16(ses, PL_OBJ + 0x22), "pl_24": u16(ses, PL_OBJ + 0x24)}
    if 0x80000000 <= obj < 0xC0000000:
        d.update({"ae_38": u16(ses, obj + 0x38), "ae_3a": u16(ses, obj + 0x3A),
                  "ae_154": u16(ses, obj + 0x154), "ae_164": u16(ses, obj + 0x164)})
    return d


def pases_foto(ses: str) -> int:
    """Pases de detección con las cuatro unidades (el de la foto) en el log de QEMU."""
    log = RAIZ / "build/emu434" / ses / "vm/qemu.log"
    if not log.is_file():
        return 0
    return log.read_bytes().count(b"cxd_opd_done done, status bit 0 set in units 0xf")


def pantalla(ses: str, nombre: str) -> str:
    r = ae_api.api(ses, {"cmd": "captura", "nombre": nombre})
    return hashlib.sha256(Path(r["png"]).read_bytes()).hexdigest()[:12] if r.get("ok") else "?"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sesion")
    ap.add_argument("--fotos", type=int, default=6)
    ap.add_argument("--espera", type=float, default=12.0)
    ap.add_argument("--latido", type=float, default=6.0,
                    help="s entre medios disparos de «no te duermas» (0 = sin latido)")
    a = ap.parse_args()
    carpeta = RAIZ / "build/emu434" / a.sesion / "atasco"
    carpeta.mkdir(parents=True, exist_ok=True)

    ultimo_latido = time.time()
    filas = []
    for i in range(a.fotos):
        # medio disparo de mantenimiento (no dispara foto: S1 solo)
        if a.latido > 0 and time.time() - ultimo_latido >= a.latido:
            ae_api.api(a.sesion, {"cmd": "tecla", "k": "s", "ms": 120})
            ultimo_latido = time.time()
        h1 = pantalla(a.sesion, f"a{i}-1")
        time.sleep(3)
        h2 = pantalla(a.sesion, f"a{i}-2")
        antes = estado(a.sesion)
        pases0 = pases_foto(a.sesion)
        ae_api.api(a.sesion, {"cmd": "tecla", "k": "s", "ms": 400})
        time.sleep(0.8)
        ae_api.api(a.sesion, {"cmd": "tecla", "k": "spc", "ms": 1500})
        time.sleep(a.espera)
        despues = estado(a.sesion)
        pases = pases_foto(a.sesion) - pases0
        fila = {"foto": i + 1, "pantalla": [h1, h2], "congelada": h1 == h2,
                "pases_foto": pases, "antes": antes, "despues": despues}
        filas.append(fila)
        (carpeta / "atasco.json").write_text(json.dumps(filas, indent=1))
        print(json.dumps(fila, ensure_ascii=False)[:400], flush=True)
        ultimo_latido = time.time()
    print(json.dumps({"sesion": a.sesion, "fotos": len(filas),
                      "json": str(carpeta / "atasco.json")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
