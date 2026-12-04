#!/usr/bin/env python3
"""G127 — el raster 3:2 (1440×960) **en la RAM del invitado**, por el gdbstub de QEMU, hasta donde llega el emulador.

Qué se mide y qué no:

- **Se mide**: que el `av-cam` con los **cinco ganchos y las cinco cuevas** (OpenGate C2 + A1 + raster R1/R2/R3) arranca,
  llega al Live View, sigue vivo al pulsar MOVIE y al pararlo, no cuelga, no llena el klog/dmesg de errores y que el
  byte del ajuste en On **no** cambia el modo de lectura en foto (la guarda de G125 sigue haciendo su trabajo).
- **No se puede medir aquí**: el pipeline de vídeo (en el emulador no hay grabación: la petición de modo se queda en
  `0x01` también en modo película), así que el raster 1440×960 **no se ejercita**; lo que se prueba de él es estático
  (`tests/test_opengate_raster.py`). El informe `reports/opengate-raster-3-2-20261205.md` lo dice con esas palabras.

Todo se escribe en la RAM física de la máquina virtual (idéntico al `/dev/mem` que usó el proyecto externo en la cámara),
se relee y se devuelve a fábrica al final. Se apunta **cada dirección** tocada, con sus bytes de fábrica y los puestos.

Uso: sesion_raster.py [CARPETA]   (por defecto `build/emu/R127/ram`)
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu"), str(ROOT / "scripts"), str(ROOT / "scripts/gui"),
                str(Path(__file__).resolve().parent)]

import cfw_ajustes  # noqa: F401  (antes que og_avcam_patch: cfw_ajustes ← avcam_dinamico)
import completa as K
import gdbmem
import og_avcam_patch as OG
import og_raster_patch as R
import ram
from harness import Camara, bloqueo

SELLADA = ROOT / "build/emu425/escalera/escalera.nand"
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
ALU = 0x40000000                 # offset KSEG0 (0x80000000 físico → 0xC0000000 virtual; av-cam en 0x43xxxxxx)
PUERTO_GDB = 46313
PTR_MODO, CELDA_MODO = 0x43E99210, 0x43E9BB30
PETICION = OG.PETICION           # 0x43e994d0: petición de modo (byte 0 = modo)
RUIDO = ("assert", "BUG", "wdt", "ResourceManager", "ZIMA does not accept", "[RC][ERROR]", "canvas", "MOJITO",
         "Mojito", "encoder", "Encoder", "VIDENC", "video")


def u32(d: bytes, i: int = 0) -> int:
    return struct.unpack_from("<I", d, i)[0]


def modo(c: Camara) -> dict:
    ptr = c.memoria(PTR_MODO + ALU, 4)
    val = c.memoria(CELDA_MODO + ALU, 4)
    return {"ptr": ptr.hex(), "es_0x43e9baec": u32(ptr) == 0x43E9BAEC, "modo": f"{u32(val):#04x}"}


def peticion(c: Camara) -> str:
    return f"{c.memoria(PETICION + ALU, 1)[0]:#04x}"


def _distinta(a: Path, b: Path) -> bool:
    """¿Cambia la pantalla? El framebuffer del emulador es estático en reposo (mismo sha que en sesiones anteriores),
    así que sólo se puede decir «la UI ha respondido» cuando la imagen cambia."""
    import hashlib
    return hashlib.sha256(a.read_bytes()).hexdigest() != hashlib.sha256(b.read_bytes()).hexdigest()


def bloques(fabrica: bytes, puesto: bytes) -> list[tuple[int, bytes, bytes]]:
    """[(va, fábrica, puesto)] de los tramos de 4 B que cambian (y las cuevas enteras, que empiezan a cero)."""
    fuera = []
    vistos = set()
    for va, datos in R.cuevas() + OG.cuevas():
        fuera.append((va, bytes(fabrica[va - OG.BASE:va - OG.BASE + len(datos)]),
                      bytes(puesto[va - OG.BASE:va - OG.BASE + len(datos)])))
        vistos |= set(range(va, va + len(datos)))
    i = 0
    while i * 4 < len(fabrica):
        va = OG.BASE + i * 4
        if va not in vistos and fabrica[i * 4:i * 4 + 4] != puesto[i * 4:i * 4 + 4]:
            fuera.append((va, fabrica[i * 4:i * 4 + 4], puesto[i * 4:i * 4 + 4]))
        i += 1
    return sorted(fuera)


def main(argv: list[str]) -> int:
    carpeta = Path(argv[0]) if argv else ROOT / "build/emu/R127/ram"
    fabrica = AVCAM.read_bytes()
    puesto = R.apply_bytes(OG.apply_bytes(fabrica))
    trozos = bloques(fabrica, puesto)
    m: dict = {"nand": str(SELLADA), "id": f"{OG.ID_BACKUP:#x}", "gdb": f"127.0.0.1:{PUERTO_GDB}",
               "constructor": "og_avcam_patch.apply_bytes + og_raster_patch.apply_bytes",
               "trozos": len(trozos), "bytes": sum(len(p) for _v, _f, p in trozos),
               "sitios": {f"{va:#x}": {"fabrica": f.hex(), "puesto": p.hex()} for va, f, p in trozos}}

    def guarda() -> None:
        (carpeta / "sesion-raster.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))

    with bloqueo(), Camara(carpeta, nand=SELLADA, sd=True, extra=("-gdb", f"tcp:127.0.0.1:{PUERTO_GDB}")) as c:
        try:
            c.listo()
            m["arranque"] = c.resumen()["tiempos_s"]
            g = gdbmem.Gdb(PUERTO_GDB)
            m["gdb.saludo"] = (g.saluda() or "")[:40]
            g.para()
            m["gdb.fisica"] = g.fisica(True)
            m["antes"] = {f"{va:#x}": {"gdb": g.lee(va + ALU, len(f)).hex(), "fabrica": f.hex()}
                          for va, f, _p in trozos}
            m["antes.backup"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            m["antes.modo"] = modo(c)
            m["antes.peticion"] = peticion(c)
            klog0, dmesg0 = c.klog(), c.dmesg()
            m["antes.klog_lineas"], m["antes.dmesg_lineas"] = len(klog0), len(dmesg0)
            c.captura("00-antes.png")
            m["antes.negra"] = K.negra(carpeta / "00-antes.png")
            c.tecla("m"); time.sleep(3)                        # ¿la UI responde antes del parche?
            c.captura("00b-menu.png")
            m["antes.menu_sale"] = _distinta(carpeta / "00-antes.png", carpeta / "00b-menu.png")
            c.tecla("m"); time.sleep(2)
            guarda()

            # 1) los cinco ganchos y las cinco cuevas, en RAM
            for va, _f, p in trozos:
                g.escribe(va + ALU, p)
            g.sigue()
            time.sleep(3)
            g.para()
            m["puesto"] = {f"{va:#x}": g.lee(va + ALU, len(p)).hex() == p.hex() for va, _f, p in trozos}
            m["puesto_todo"] = all(m["puesto"].values())
            # 2) el byte del ajuste en On (lo que escribe la fila del menú)
            pa = ram.propiedad(c.lector_backup(), OG.ID_BACKUP)
            m["backup.direccion"] = None if pa is None else f"{pa:#x}"
            if pa is not None:
                g.escribe(pa, b"\x01")
            g.sigue()
            time.sleep(5)
            m["on.backup"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            m["on.foto"] = {"modo": modo(c), "peticion": peticion(c)}
            c.captura("01-on-foto.png")
            m["on.foto.negra"] = K.negra(carpeta / "01-on-foto.png")
            time.sleep(2)                                      # ¿el Live View se mueve o está congelado?
            c.captura("01b-on-foto.png")
            m["on.foto.lv_vivo"] = (hashlib.sha256((carpeta / "01-on-foto.png").read_bytes()).hexdigest()
                                    != hashlib.sha256((carpeta / "01b-on-foto.png").read_bytes()).hexdigest())
            guarda()

            # 3) MOVIE: el camino de vídeo del emulador no arranca, pero se mira si algo se cuelga o se queja
            c.tecla("r")
            muestras = []
            for i in range(20):
                time.sleep(0.4)
                muestras.append({"t": round((i + 1) * 0.4, 1), **modo(c), "peticion": peticion(c)})
            c.captura("02-video.png")
            m["video.muestras"] = muestras
            m["video.modos_pedidos"] = sorted({s["peticion"] for s in muestras})
            m["video.modos_de_lectura"] = sorted({s["modo"] for s in muestras})
            m["video.negra"] = K.negra(carpeta / "02-video.png")
            m["video.viva"] = bool(c.memoria(PTR_MODO + ALU, 4))
            c.tecla("r")
            time.sleep(4)
            c.captura("03-video-parado.png")
            m["video.parado.negra"] = K.negra(carpeta / "03-video-parado.png")
            m["video.parado.modo"] = modo(c)
            m["video.parado.peticion"] = peticion(c)
            m["video.ficheros"] = c.sd_ficheros()[:8]
            c.tecla("m"); time.sleep(3)                        # ¿la UI responde con el parche puesto?
            c.captura("05-menu-on.png")
            m["con_parche.menu_sale"] = _distinta(carpeta / "01-on-foto.png", carpeta / "05-menu-on.png")
            c.tecla("m"); time.sleep(2)
            klog1, dmesg1 = c.klog(), c.dmesg()
            m["klog.nuevas"] = [ln for ln in klog1 if ln not in set(klog0)][-40:]
            m["dmesg.nuevas"] = [ln for ln in dmesg1 if ln not in set(dmesg0)][-40:]
            m["avisos"] = [ln for ln in m["klog.nuevas"] + m["dmesg.nuevas"] if any(x in ln for x in RUIDO)]
            guarda()

            # 4) devolver todo a fábrica y comprobar (mismo cliente: el stub de QEMU admite uno solo)
            g.para()
            if pa is not None:
                g.escribe(pa, b"\x00")
            for va, f, _p in trozos:
                g.escribe(va + ALU, f)
            m["devuelto"] = all(g.lee(va + ALU, len(f)) == f for va, f, _p in trozos)
            g.sigue()
            time.sleep(3)
            m["devuelto.backup"] = (c.backup(OG.ID_BACKUP) or b"").hex()
            m["devuelto.modo"] = modo(c)
            c.captura("04-devuelto.png")
            m["gdb.diario"] = g.diario[:24]
        except Exception as e:                                    # se apunta y se relanza
            m["error"] = f"{type(e).__name__}: {e}"
            guarda()
            raise
    guarda()
    print(json.dumps({k: v for k, v in m.items() if k not in ("sitios", "video.muestras")},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
