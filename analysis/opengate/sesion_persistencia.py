#!/usr/bin/env python3
"""G125 — ¿el byte del ajuste `0x107021B` sobrevive a un apagado normal?

Escenario mínimo, sin tocar `av-cam` ni el modo de vídeo (que es lo que dejó la palanca rara la vez anterior):

1. arranque de la NAND **sellada** (copia en la carpeta de la sesión);
2. se lee el id por la API del arnés (imagen BK4 de la RAM): de fábrica, `00`;
3. se escribe `01` en su dirección —lo mismo que hace la fila del menú, que lo escribe por el servicio de Backup—;
4. se apaga con la palanca ON/OFF (la vía normal, la que guarda ajustes en la NAND) y se vuelve a arrancar;
5. se lee otra vez: si sigue `01`, el id persiste con la NVRAM; si vuelve a `00`, la escritura cruda por `/dev/mem` no
   marca el registro (el camino de la UI sí lo hace: es el mismo de los demás ajustes g56).

Uso: sesion_persistencia.py [CARPETA]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu"), str(ROOT / "scripts"), str(ROOT / "scripts/gui"),
                str(Path(__file__).resolve().parent)]

import cfw_ajustes  # antes que og_avcam_patch no hace falta aquí; el id sale de este módulo
import gdbmem
import ram
from harness import Camara, bloqueo

SELLADA = ROOT / "build/emu425/escalera/escalera.nand"
PUERTO_GDB = 46313
ID = cfw_ajustes.ID_OPEN_GATE


def lee(c: Camara) -> str:
    return (c.backup(ID) or b"").hex()


def main(argv: list[str]) -> int:
    carpeta = Path(argv[0]) if argv else ROOT / "build/emu/OG125/persistencia"
    m: dict = {"nand": str(SELLADA), "id": f"{ID:#x}"}
    with bloqueo(), Camara(carpeta, nand=SELLADA, sd=True, arranque=240,
                           extra=("-gdb", f"tcp:127.0.0.1:{PUERTO_GDB}")) as c:
        c.listo(espera=8)
        m["arranque"] = c.resumen()["tiempos_s"]
        m["de_fabrica"] = lee(c)
        pa = ram.propiedad(c.lector_backup(), ID)
        m["direccion"] = None if pa is None else f"{pa:#x}"
        g = gdbmem.Gdb(PUERTO_GDB)
        g.saluda()
        g.para()
        g.fisica(True)
        g.escribe(pa, b"\x01")
        g.sigue()
        time.sleep(3)
        m["escrito"] = lee(c)
        c.captura("01-escrito.png")
        m["apagado"] = c.apaga(espera=150)
        m["apagado.tiempos"] = c.tiempos
        try:
            c.enciende()
        except Exception as e:                       # noqa: BLE001 — se reintenta una vez por si el socket no estaba
            m["enciende.error"] = f"{type(e).__name__}: {e}"
            c.para()
            c.arranca()
            c.listo()
        m["tras_arranque"] = lee(c)
        c.captura("02-tras-arranque.png")
        if m["tras_arranque"] == "01":               # dejar la copia como estaba
            g2 = gdbmem.Gdb(PUERTO_GDB)
            g2.saluda()
            g2.para()
            g2.fisica(True)
            g2.escribe(pa, b"\x00")
            g2.sigue()
            time.sleep(3)
            m["devuelto"] = lee(c)
            m["apagado2"] = c.apaga(espera=150)
        m["dmesg_errores"] = [ln for ln in c.dmesg(120)
                              if any(x in ln for x in ("assert", "BUG", "wdt", "ResourceManager"))]
    (carpeta / "sesion-persistencia.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))
    print(json.dumps(m, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
