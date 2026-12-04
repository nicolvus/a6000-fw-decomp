#!/usr/bin/env python3
"""G125 — la guarda de OpenGate y la persistencia del ajuste, en el emulador de máquina completa.

Tres cosas que el entregable tiene que contestar sin cámara real:

1. **¿La guarda mira lo que dice?** Se lee `DAT_43e994d0` (la petición de modo que `0x4380f440` acaba de copiar) en el
   Live View de foto: si vale `0x01` (o `0x03`), la guarda bloquea y el ajuste en On **no** cambia el modo de lectura
   (antes, sin guarda, pasaba a `0x03`); el paso a vídeo es el que pide `0x1a` y ahí el gancho sí fuerza `0x03`
   (eso se prueba en Unicorn, aquí el camino de vídeo no existe).
2. **¿El byte del ajuste sobrevive al apagado?** Se escribe `0x01` en la imagen del Backup que el userland tiene en RAM
   (lo mismo que hace la fila del menú a través del descriptor nativo «solo respaldo»), se apaga por la vía normal y se
   vuelve a arrancar: se lee el id `0x107021B` por la API del arnés y en la copia de la NAND.
3. **¿Queda algo que dependa de fuera de la cámara?** El parche vive en `av-cam` (firmware) y el ajuste en la NVRAM;
   el stub de GDB de QEMU es sólo la herramienta de desarrollo que hace de `/dev/mem`, no algo que la cámara necesite.

La NAND es la **sellada** (`build/emu425/escalera/escalera.nand`, copiada a la carpeta de la sesión). El JSON se escribe
tras cada paso, para no perder lo medido si el stub se cae al reiniciar. Uso: sesion_guarda.py [CARPETA]
"""
from __future__ import annotations

import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu"), str(ROOT / "scripts"), str(ROOT / "scripts/gui"),
                str(Path(__file__).resolve().parent)]

import cfw_ajustes  # noqa: F401  (antes que og_avcam_patch: cfw_ajustes ← avcam_dinamico)
import gdbmem
import og_avcam_patch as OG
import ram
from harness import Camara, bloqueo

SELLADA = ROOT / "build/emu425/escalera/escalera.nand"
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
ALU = 0x40000000
PUERTO_GDB = 46313
PTR_MODO, CELDA_MODO = 0x43E99210, 0x43E9BB30
PETICION = OG.PETICION                  # 0x43e994d0: petición de modo (0x44 B; el byte 0 es el modo)


def u32(d: bytes, i: int = 0) -> int:
    return struct.unpack_from("<I", d, i)[0]


def modo(c: Camara) -> dict:
    ptr = c.memoria(PTR_MODO + ALU, 4)
    val = c.memoria(CELDA_MODO + ALU, 4)
    return {"ptr": ptr.hex(), "es_0x43e9baec": u32(ptr) == 0x43E9BAEC, "modo": f"{u32(val):#04x}"}


def peticion(c: Camara) -> dict:
    d = c.memoria(PETICION + ALU, 0x44)
    return {"bytes0_15": d[:16].hex(), "modo": f"{d[0]:#04x}", "crudo": d.hex()}


def main(argv: list[str]) -> int:
    carpeta = Path(argv[0]) if argv else ROOT / "build/emu/OG125/guarda"
    m: dict = {"nand": str(SELLADA), "id": f"{OG.ID_BACKUP:#x}", "peticion": f"{PETICION:#x}",
               "modos_video": [f"{x:#04x}" for x in OG.MODOS_VIDEO]}
    puesto = OG.apply_bytes(AVCAM.read_bytes())
    fabrica = AVCAM.read_bytes()
    trozos = [(va, puesto[va - OG.BASE:va - OG.BASE + 4]) for va, _, _ in OG.sitios()]
    trozos += [(va, cueva) for va, cueva in OG.cuevas()]

    def guarda() -> None:
        (carpeta / "sesion-guarda.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))

    with bloqueo(), Camara(carpeta, nand=SELLADA, sd=True, extra=("-gdb", f"tcp:127.0.0.1:{PUERTO_GDB}")) as c:
        try:
            c.listo()
            m["arranque"] = c.resumen()["tiempos_s"]
            g = gdbmem.Gdb(PUERTO_GDB)
            m["gdb.saludo"] = (g.saluda() or "")[:40]
            g.para()
            g.fisica(True)

            # 0) de fábrica: qué pide Sony en el Live View de foto
            m["antes"] = {"modo": modo(c), "peticion": peticion(c), "backup": (c.backup(OG.ID_BACKUP) or b"").hex()}
            c.captura("01-antes.png")
            guarda()

            # 1) el av-cam del paquete, en RAM, y el byte del ajuste a 1 (lo que escribe la fila del menú)
            g.para()
            for va, datos in trozos:
                g.escribe(va + ALU, datos)
            m["puesto"] = all(g.lee(va + ALU, len(d)) == d for va, d in trozos)
            g.sigue()
            pa = ram.propiedad(c.lector_backup(), OG.ID_BACKUP)
            m["backup.direccion"] = None if pa is None else f"{pa:#x}"
            if pa is not None:
                g.para()
                g.escribe(pa, b"\x01")
                g.sigue()
            time.sleep(4)
            m["on.backup"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            m["on.foto"] = {"modo": modo(c), "peticion": peticion(c)}
            c.captura("02-on-foto.png")
            guarda()

            # 2) intento de vídeo: se pulsa MOVIE y se muestrea la petición y el modo
            c.tecla("r")
            muestras = []
            for i in range(20):
                time.sleep(0.4)
                muestras.append({"t": round((i + 1) * 0.4, 1), **modo(c), "peticion": peticion(c)["modo"]})
            c.captura("03-on-video.png")
            m["video.muestras"] = muestras
            m["video.modos_pedidos"] = sorted({s["peticion"] for s in muestras})
            m["video.modos_de_lectura"] = sorted({s["modo"] for s in muestras})
            m["video.ficheros"] = c.sd_ficheros()[:8]
            c.tecla("r")
            time.sleep(4)
            c.captura("04-on-video-parado.png")
            guarda()

            # 3) persistencia: apagado normal y arranque, con el byte a 1
            m["apagado"] = c.apaga()
            m["backup.tras_apagar"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            c.enciende()
            c.listo()
            m["tras_arranque"] = {"backup": (c.backup(OG.ID_BACKUP) or b"").hex(), "modo": modo(c),
                                  "peticion": peticion(c)}
            c.captura("05-tras-arranque.png")
            guarda()

            # 4) dejar el byte como estaba y el av-cam de fábrica (la NAND es una copia, pero se deja limpia)
            g2 = gdbmem.Gdb(PUERTO_GDB)
            g2.saluda()
            g2.para()
            g2.fisica(True)
            if pa is not None:
                g2.escribe(pa, b"\x00")
            for va, datos in trozos:
                g2.escribe(va + ALU, fabrica[va - OG.BASE:va - OG.BASE + len(datos)])
            m["devuelto"] = all(g2.lee(va + ALU, len(datos)) == fabrica[va - OG.BASE:va - OG.BASE + len(datos)]
                                for va, datos in trozos)
            g2.sigue()
            time.sleep(2)
            m["devuelto.backup"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            c.captura("06-devuelto.png")
            m["gdb.diario"] = (g.diario + g2.diario)[:20]
        except Exception as e:
            m["error"] = f"{type(e).__name__}: {e}"
            guarda()
            raise
        m["dmesg_errores"] = [ln for ln in c.dmesg(120)
                              if any(x in ln for x in ("assert", "BUG", "wdt", "ResourceManager"))]
    guarda()
    print(json.dumps({k: v for k, v in m.items() if k != "video.muestras"}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
