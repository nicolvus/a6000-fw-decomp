#!/usr/bin/env python3
"""G125 — sesión de emulador del OpenGate: fila del menú, byte del Backup, modo de sensor y rectángulo de recorte.

Lo que se mide, en la máquina completa y con la NAND construida a partir del paquete (`completa.py nand`):

1. el `av-cam` que corre en la cámara emulada **es** el del paquete (magia `0a 00 00 ea ORIL` en `0x43541000` y los
   dos ganchos de OpenGate en `0x4354ab06` / `0x437937c2`, leídos por su dirección física `VA|0x40000000`);
2. la fila «OpenGate» está en la carpeta «CFW» del menú y al elegir «On» **la UI escribe el byte del Backup**
   (`0x107021B`), que se lee de la NVRAM viva antes y después (y tras un ciclo de apagado/encendido);
3. el modo de sensor que av-cam publica (`[0x43e99210] → celda`) y el rectángulo de recorte que calcula
   (`0x43f7bed0`/`0x43f7bce0`) con el ajuste en Off y en On, en la misma sesión.

Uso: sesion_emulador.py [CARPETA] (por defecto `build/emu/OG125/sesion`).
"""
from __future__ import annotations

import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "build/emu425"), str(ROOT / "scripts/emu"), str(ROOT / "scripts"), str(ROOT / "scripts/gui")]

import og_avcam_patch as OG
from harness import Camara, bloqueo

NAND = ROOT / "build/emu/OG125/firmware.nand"
ID = OG.ID_BACKUP
ALU = 0x40000000                              # VA del av-cam → PA en la DDR de la cámara (nathan-real, medido en cámara)
MAGIA = bytes.fromhex("0a0000ea") + b"ORIL"
PTR_MODO, CELDA_MODO, RECT_FLUJO, RECT_CROP = 0x43E99210, 0x43E9BB30, 0x83F7BED0, 0x83F7BCE0


def u32(d: bytes, i: int = 0) -> int:
    return struct.unpack_from("<I", d, i)[0]


def main(argv: list[str]) -> int:
    carpeta = Path(argv[0]) if argv else ROOT / "build/emu/OG125/sesion"
    fuera = {"nand": str(NAND), "id_backup": f"{ID:#x}", "medidas": {}}
    with bloqueo(), Camara(carpeta, nand=NAND, sd=True) as c:
            c.listo()
            c.marca("live view")
            m = fuera["medidas"]

            # 1) el av-cam que corre es el del paquete, con los dos ganchos
            cab = c.memoria(0x43541000 + ALU, 16)
            m["avcam.cabecera"] = cab.hex()
            m["avcam.es_el_del_paquete"] = cab.startswith(MAGIA)
            m["avcam.ganchos"] = {f"{va:#x}": {"leido": c.memoria(va + ALU, 4).hex(), "esperado": nuevo.hex(),
                                               "igual": c.memoria(va + ALU, 4) == nuevo}
                                  for va, _, nuevo in OG.sitios()}
            m["avcam.cuevas"] = {f"{va:#x}": {"leido": c.memoria(va + ALU, 16).hex(), "esperado": cueva[:16].hex(),
                                              "igual": c.memoria(va + ALU, len(cueva)) == cueva}
                                 for va, cueva in OG.cuevas()}
            m["backup.antes"] = (c.backup(ID) or b"").hex()
            m["modo.foto"] = lectura_modo(c)
            c.captura("01-live-view.png")

            # 2) la fila del menú y la escritura del Backup
            abre = c.abre_ajuste("OpenGate", dentro_de="CFW")
            m["menu.fila"] = {k: abre.get(k) for k in ("ok", "pestana", "pagina", "renglon", "origen", "destino", "vacia", "pantalla")}
            elegido = elige(c, "On", [("02-lista-opciones.png", "lista"), ("03-on-elegido.png", "on")])
            m["menu.opcion_on"] = elegido
            m["backup.on"] = (c.backup(ID) or b"").hex()
            c.tecla("m")                      # cerrar el menú (dos veces: lista y menú si hiciera falta)
            time.sleep(3)
            c.tecla("m")
            time.sleep(5)
            c.captura("04-fuera-del-menu.png")
            m["modo.on_foto"] = lectura_modo(c)

            # 3) vídeo: la MOVIE (tecla R en este modelo de QEMU), con OpenGate On y con Off
            m["video.on"] = graba(c, "05-video-on")
            m["modo.on_video"] = lectura_modo(c)
            m["rect.on"] = rectangulo(c)

            # 4) OpenGate Off y el mismo trayecto (control en la misma sesión)
            c.tecla("m")
            time.sleep(4)
            abre = c.abre_ajuste("OpenGate", dentro_de="CFW")
            m["menu.fila_off"] = {k: abre.get(k) for k in ("ok", "pestana", "pagina", "renglon", "origen", "destino")}
            m["menu.opcion_off"] = elige(c, "Off", [("06-lista-off.png", "lista"), ("07-off-elegido.png", "off")])
            m["backup.off"] = (c.backup(ID) or b"").hex()
            c.tecla("m")
            time.sleep(3)
            c.tecla("m")
            time.sleep(5)
            m["modo.off_foto"] = lectura_modo(c)
            m["video.off"] = graba(c, "08-video-off")
            m["modo.off_video"] = lectura_modo(c)
            m["rect.off"] = rectangulo(c)

            # 5) persistencia: apagado normal y arranque, el byte sigue escrito
            ok = c.apaga()
            m["apagado"] = ok
            c.enciende()
            m["backup.tras_reinicio"] = (c.backup(ID) or b"").hex()
            m["avcam.ganchos_tras_reinicio"] = {f"{va:#x}": c.memoria(va + ALU, 4) == nuevo
                                               for va, _, nuevo in OG.sitios()}
            c.captura("09-tras-reinicio.png")
            fuera["resumen"] = c.resumen()
            fuera["dmesg_errores"] = [l for l in c.dmesg(96) if any(x in l for x in ("assert", "BUG", "wdt", "ResourceManager"))]
    (carpeta / "sesion.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
    print(json.dumps(fuera, indent=1, ensure_ascii=False))
    return 0


def lectura_modo(c: Camara) -> dict:
    """Celda del modo de lectura del sensor, como la lee el repo externo: puntero en 0x43e99210 y valor en 0x43e9bb30."""
    ptr = c.memoria(PTR_MODO + ALU, 4)
    val = c.memoria(CELDA_MODO + ALU, 4)
    return {"ptr": ptr.hex(), "ptr_es_0x43e9baec": u32(ptr) == 0x43E9BAEC, "modo": val.hex(), "modo_u32": u32(val)}


def rectangulo(c: Camara) -> dict:
    """Rectángulo que calcula `0x4354a678` (copias en 0x43f7bed0/0x43f7bce0): tamaño del flujo y recorte."""
    a, b = c.memoria(RECT_FLUJO, 16), c.memoria(RECT_CROP, 16)
    alto, _x, _y, ancho = struct.unpack_from("<4H", a, 0)
    return {"flujo": list(struct.unpack_from("<4H", a, 0)), "crop": list(struct.unpack_from("<4H", b, 0)),
            "crudo": a.hex() + " " + b.hex(), "ancho": ancho, "alto": alto}


def elige(c: Camara, opcion: str, fotos) -> dict:
    """Con la lista de opciones abierta, se mueve hasta `opcion` leyendo la fila resaltada y confirma."""
    visto = []
    for n in range(6):
        txt = c.resaltado(f"opcion-{n}")
        visto.append(txt)
        if opcion.lower() in txt.lower():
            c.tecla("ret")
            time.sleep(2)
            for nombre, _ in fotos:
                c.captura(nombre)
            return {"encontrada": True, "visto": visto}
        c.tecla("down")
        time.sleep(1)
    return {"encontrada": False, "visto": visto}


def graba(c: Camara, base: str) -> dict:
    """Pulsa MOVIE (tecla «r»), espera a que la cámara entre en vídeo y vuelve a pulsar para parar."""
    c.tecla("r")
    time.sleep(12)
    c.captura(f"{base}-grabando.png")
    modo = lectura_modo(c)
    rect = rectangulo(c)
    c.tecla("r")
    time.sleep(6)
    c.captura(f"{base}-parado.png")
    return {"modo_durante": modo, "rect_durante": rect, "ficheros": c.sd_ficheros()[:20]}


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
