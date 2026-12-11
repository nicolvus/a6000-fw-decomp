#!/usr/bin/env python3
"""OF — prueba en el emulador de que el CFW con la fila «OpenFilm» pone en el Backup el blob correcto de cada look, propio u OF.

Arranca la NAND con el CFW ya instalado (`instala_435_sobre_434.py --dat …full-of…`), elige looks por la lista única «Film» (`film_todas`, `FU.ajuste_todas()`),
lee el blob `0x150005` por la copia de RAM del Backup y lo compara con `film_userland.blob_esperado` (cabecera, tabla 5×9×9 a 21 bits y curva T), sin la copia del usuario.
Límite: el emulador no ejecuta el ISP (D-38), así que prueba que **el userland entrega la tabla**, no cómo queda la foto.
uso: A6000_FILM_OF=analysis/lut/of6k/catalogo.json film_of.py NAND SD CARPETA LOOKS.npz [n n …]   (por omisión: 1, el primero de OF, uno de enmedio y el último)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/emu"), str(ROOT / "scripts/lut"), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import api
import film_userland as FU

PY = "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python"


def main(nand: Path, sd: Path, carpeta: Path, npz: Path, looks: list[int]) -> dict:
    carpeta = carpeta.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(nand, carpeta / "camara.nand")      # sin cargar los 539 MB de la NAND en RAM (un `read_bytes` aquí tumbó la sesión)
    shutil.copyfile(sd, carpeta / "sd.img")
    sock = carpeta / "api.sock"
    srv = subprocess.Popen([PY, str(ROOT / "scripts/emu_pruebas/srv.py"), str(carpeta / "camara.nand"), str(carpeta / "sd.img"), str(carpeta), str(sock)],
                           stdout=(carpeta / "srv.log").open("w"), stderr=subprocess.STDOUT, env=os.environ | {"A6000_COMPLETO": os.environ.get("A6000_COMPLETO", ""),
                                                                                                          "A6000_ANALISIS": os.environ.get("A6000_ANALISIS", "")},
                           start_new_session=True)
    try:
        for _ in range(600):
            if "escuchando" in (carpeta / "srv.log").read_text(errors="replace") or srv.poll() is not None:
                break
            time.sleep(2)
        cli = lambda p, tope=900: api.cliente(str(sock), p, tope=tope)
        listo = cli({"cmd": "estado"})
        todas = FU.ajuste_todas().backup
        for _ in range(60):                      # el hilo del userland tarda en dejar el blob «FILM»: la primera elección se perdía si llegaba antes
            if (cli({"cmd": "backup", "id": FU.BK_ID}).get("hex") or "")[:8] == "46494c4d":
                break
            time.sleep(5)
        resultados = {}
        for n in looks:
            esperado = FU.blob_esperado(n, npz)
            cli({"cmd": "ajuste", "id": todas, "valor": f"{n:02x}"})
            ok, hx = False, ""
            for _ in range(30):
                time.sleep(2)
                r = cli({"cmd": "backup", "id": FU.BK_ID})
                hx = r.get("hex") or ""
                blob = bytes.fromhex(hx) if hx else b""
                if len(blob) == FU.BK_TAM and blob[4:7] == esperado[4:7]:
                    ok = True
                    break
            blob = bytes.fromhex(hx) if hx else b""
            ign = slice(FU.OFF_REC, FU.OFF_REC + FU.COPIA_TAM)
            igual = ok and blob[:ign.start] == esperado[:ign.start] and blob[ign.stop:] == esperado[ign.stop:]
            ack = cli({"cmd": "backup", "id": FU.ACK_ID}).get("hex")
            resultados[n] = {"look": FU.orden()[n - 1], "cabecera": blob[:8].hex(), "blob_igual_al_esperado": bool(igual), "ack": ack}
            print(n, resultados[n], flush=True)
        out = {"estado": listo.get("estado"), "n_looks": len(FU.orden()), "resultados": resultados}
        (carpeta / "film_of.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
        return out
    finally:
        try:
            api.cliente(str(sock), {"cmd": "parar"}, tope=60)
        except OSError:
            pass
        time.sleep(3)
        if srv.poll() is None:
            srv.terminate()


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 4:
        sys.exit(__doc__)
    orden = FU.orden()
    primero_of = next((k for k, i in enumerate(orden, 1) if i.startswith("of_")), None)
    por_omision = [1] + ([primero_of, (primero_of + len(orden)) // 2, len(orden)] if primero_of else [len(orden)])
    main(Path(a[0]), Path(a[1]), Path(a[2]), Path(a[3]), [int(x) for x in a[4:]] or por_omision)
