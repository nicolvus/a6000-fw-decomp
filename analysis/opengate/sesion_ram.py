#!/usr/bin/env python3
"""G125 — A/B del OpenGate en el emulador de máquina completa, en RAM y por el stub de GDB de QEMU.

Por qué así: la única NAND que arranca hoy es la **sellada** de SA-0/SA-3 (`build/emu425/escalera/escalera.nand`), cuyo WBI
corresponde a *otro* `/usr`; una NAND hecha con nuestro paquete se queda en negro (el cargador reanuda el WBI viejo, `LD3: Load
Image WBI1 MODE#11`) y volver a sellar está bloqueado (la escalera BIS no sella desde las 22:45). El shell del invitado tampoco
sirve aquí: al reanudar el WBI la consola del snapshot no es `ttyAM1` y no hay intérprete. Así que la RAM se toca por el **stub
de GDB** de QEMU (`-gdb`, `Qqemu.PhyMemMode:1`, paquetes `m`/`M`), que es el mismo mecanismo de escritura por `/dev/mem` que el
proyecto externo usó en la cámara real, sin el invitado de por medio.

Lo que se demuestra: se escriben en RAM los dos ganchos y las dos cuevas **del paquete**, se pone a 1 el byte del ajuste en la
imagen del Backup que el userland tiene en RAM (lo mismo que escribe la fila del menú) y se leen las celdas que publica `av-cam`:
modo de lectura del sensor y rectángulo de recorte. Después se devuelve todo a su sitio y se comprueba.

Uso: sesion_ram.py [CARPETA]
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

import gdbmem
import og_avcam_patch as OG
import ram
from harness import Camara, bloqueo

SELLADA = ROOT / "build/emu425/escalera/escalera.nand"
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
ALU = 0x40000000
PUERTO_GDB = 46313
PTR_MODO, CELDA_MODO, RECT_FLUJO, RECT_CROP = 0x43E99210, 0x43E9BB30, 0x83F7BED0, 0x83F7BCE0


def u32(d: bytes, i: int = 0) -> int:
    return struct.unpack_from("<I", d, i)[0]


def modo(c: Camara) -> dict:
    ptr = c.memoria(PTR_MODO + ALU, 4)
    val = c.memoria(CELDA_MODO + ALU, 4)
    return {"ptr": ptr.hex(), "es_0x43e9baec": u32(ptr) == 0x43E9BAEC, "modo": f"{u32(val):#04x}"}


def rect(c: Camara) -> dict:
    """Las dos copias que deja `0x4354a678` (como las lee el proyecto externo): tamaño del flujo y rectángulo del recorte."""
    a, b = c.memoria(RECT_FLUJO, 16), c.memoria(RECT_CROP, 16)
    alto, x, y, ancho = struct.unpack_from("<4H", a, 0)
    l, h = struct.unpack_from("<2H", b, 8)
    return {"flujo_u16": list(struct.unpack_from("<4H", a, 0)), "crop_u16": list(struct.unpack_from("<4H", b, 0)),
            "flujo": [ancho, alto], "recorte": [l, h], "x": x, "y": y, "crudo": f"{a.hex()} {b.hex()}"}


def main(argv: list[str]) -> int:
    carpeta = Path(argv[0]) if argv else ROOT / "build/emu/OG125/ram"
    m: dict = {"nand": str(SELLADA), "id": f"{OG.ID_BACKUP:#x}", "gdb": f"127.0.0.1:{PUERTO_GDB}"}
    puesto = OG.apply_bytes(AVCAM.read_bytes())
    fabrica = AVCAM.read_bytes()
    trozos = [(va, puesto[va - OG.BASE:va - OG.BASE + 4]) for va, _, _ in OG.sitios()]
    trozos += [(va, cueva) for va, cueva in OG.cuevas()]
    with bloqueo(), Camara(carpeta, nand=SELLADA, sd=True, extra=("-gdb", f"tcp:127.0.0.1:{PUERTO_GDB}")) as c:
            c.listo()
            m["arranque"] = c.resumen()["tiempos_s"]
            g = gdbmem.Gdb(PUERTO_GDB)
            m["gdb.saludo"] = (g.saluda() or "")[:40]
            m["gdb.parada"] = g.para()[:24]
            m["gdb.fisica"] = g.fisica(True)
            m["gdb.leer_gancho_anfitrion_y_gdb"] = {"gdb": g.lee(OG.HOOK_A1 + ALU, 4).hex(),
                                                    "anfitrion": c.memoria(OG.HOOK_A1 + ALU, 4).hex()}

            # 0) de partida: ganchos de fábrica y cuevas a cero
            m["antes"] = {f"{va:#x}": {"gdb": g.lee(va + ALU, len(d)).hex(),
                                       "fabrica": fabrica[va - OG.BASE:va - OG.BASE + len(d)].hex()}
                          for va, d in trozos}
            m["backup.antes"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            m["estado.foto"] = {"modo": modo(c), "rect": rect(c)}
            c.captura("01-live-view.png")

            # 1) el byte del ajuste en la imagen del Backup que el userland tiene en RAM (lo que escribe la fila del menú)
            pa = ram.propiedad(c.lector_backup(), OG.ID_BACKUP)
            m["backup.direccion"] = None if pa is None else f"{pa:#x}"
            g.escribe(pa, b"\x01")
            g.sigue()
            time.sleep(3)
            m["backup.on"] = (c.backup(OG.ID_BACKUP) or b"").hex()

            # 2) los cuatro trozos del parche C2+A1 en RAM
            g.para()
            g.fisica(True)
            for va, datos in trozos:
                g.escribe(va + ALU, datos)
            m["puesto"] = {f"{va:#x}": g.lee(va + ALU, len(d)).hex() == d.hex() for va, d in trozos}
            g.sigue()
            time.sleep(3)
            m["puesto_ok"] = all(m["puesto"].values())

            # 3) OpenGate On: foto y vídeo
            m["on.foto"] = {"modo": modo(c), "rect": rect(c)}
            c.captura("02-on-live-view.png")
            m["on.video"] = video(c, "03-on-video")

            # 4) OpenGate Off: el byte a 0; la celda del modo es pegajosa hasta el próximo cálculo, así que se
            #    fuerza un cambio de estado (menú abierto y cerrado) y, al final, un ciclo de apagado/encendido
            g.para()
            g.fisica(True)
            g.escribe(pa, b"\x00")
            g.sigue()
            time.sleep(3)
            m["backup.off"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            c.tecla("m")
            time.sleep(5)
            c.tecla("m")
            time.sleep(5)
            m["off.foto"] = {"modo": modo(c), "rect": rect(c)}
            c.captura("04-off-live-view.png")
            m["off.video"] = video(c, "05-off-video")

            # 5) devolver el av-cam a fábrica y el byte a 0, comprobado
            g.para()
            g.fisica(True)
            for va, datos in trozos:
                g.escribe(va + ALU, fabrica[va - OG.BASE:va - OG.BASE + len(datos)])
            m["devuelto"] = {f"{va:#x}": g.lee(va + ALU, len(d)) == fabrica[va - OG.BASE:va - OG.BASE + len(d)]
                             for va, d in trozos}
            g.sigue()
            time.sleep(2)
            m["backup.devuelto"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            c.captura("06-devuelto.png")
            # 6) cierre: ciclo de apagado/encendido; el av-cam vuelve a ser el de fábrica y el modo, 0x01
            m["apagado"] = c.apaga()
            c.enciende()
            m["tras_reinicio"] = {"modo": modo(c), "rect": rect(c), "backup": (c.backup(OG.ID_BACKUP) or b"").hex(),
                                  "ganchos": {f"{va:#x}": c.memoria(va + ALU, 4).hex() for va, _, _n in OG.sitios()}}
            c.captura("07-tras-reinicio.png")
            m["dmesg_errores"] = [l for l in c.dmesg(96)
                                  if any(x in l for x in ("assert", "BUG", "wdt", "ResourceManager"))]
            m["gdb.diario"] = g.diario[:20]
    (carpeta / "sesion-ram.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))
    print(json.dumps(m, indent=1, ensure_ascii=False))
    return 0


def video(c: Camara, base: str) -> dict:
    """MOVIE (tecla «r»): lee modo y rectángulo durante la grabación y para."""
    c.tecla("r")
    time.sleep(12)
    c.captura(f"{base}-durante.png")
    r = {"modo": modo(c), "rect": rect(c), "ficheros": c.sd_ficheros()[:10]}
    c.tecla("r")
    time.sleep(6)
    c.captura(f"{base}-parado.png")
    return r


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
