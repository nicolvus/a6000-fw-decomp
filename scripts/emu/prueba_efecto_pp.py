#!/usr/bin/env python3
"""Escribir un ajuste en el Backup **de la cámara en marcha** y medir su efecto en el JPEG.

Para qué: el efecto de una función del CFW (Picture Profile, Film, NR…) sobre la foto, que es la parte
que ningún selector leído del Backup demuestra. Se hace en **una sola sesión** y en diferencial: se
dispara con el ajuste de partida, se cambia el byte en la copia de RAM del Backup —que es la tabla que
el userland lee, igual que cuando la interfaz escribe un ajuste—, y se vuelve a disparar la misma escena.
Si el JPEG cambia, el ajuste manda; si no cambia, el CFW no lo lee (o lo cachea) y eso también es un dato.

Cómo se escribe en RAM sin tocar QEMU: el **gdbstub** del propio QEMU (`-gdb tcp::PORT`). El protocolo
remoto es mínimo: `$M<dir>,<n>:<hexa>#<suma>`. El gdbstub para la máquina al conectar, así que al terminar
se manda `c` y se cierra: la cámara sigue como estaba (medido el 06-12).

Uso: prueba_efecto_pp.py CARPETA [--nand NAND] [--pid 0x107031C] [--valor 06] [--puerto 12345]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent)]

import camara as C
import completa as K

LITO = Path.home() / ".cache/a6000-emu/emu-fidelidad/runs/estado-listo/camara.nand"


def _suma(datos: bytes) -> str:
    return f"{sum(datos) & 0xFF:02x}"


def dispara(s, sd: Path, carpeta: Path, nombre: str, tope: int = 12) -> list[str]:
    """Pulsa el disparador y espera el JPEG nuevo en la SD; devuelve la lista de ficheros nuevos."""
    antes = K.sd_lista(sd)
    s.tecla("spc", 1500)
    for _ in range(tope):
        time.sleep(5)
        nuevos = [f for f in K.sd_lista(sd) if f not in antes and f.upper().startswith("DCIM/")]
        if nuevos:
            return nuevos
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--nand", type=Path, default=LITO)
    ap.add_argument("--pid", type=lambda s: int(s, 0), default=0x107031C)
    ap.add_argument("--valor", default="06")
    ap.add_argument("--puerto", type=int, default=12345)
    ap.add_argument("--segundos", type=int, default=240)
    a = ap.parse_args()
    out = a.carpeta.resolve()
    out.mkdir(parents=True, exist_ok=True)
    nand, sd = out / "camara.nand", out / "sd.img"
    subprocess.run(["cp", "--reflink=auto", str(a.nand), str(nand)], check=True)
    K.sd_crea(sd)
    fuera: dict = {"pid": hex(a.pid), "valor": a.valor}
    s = K.Sesion(nand, out / "vm", sd=sd, extra=("-gdb", f"tcp::{a.puerto}"))
    try:
        fin = time.time() + a.segundos
        while time.time() < fin and s.vivo() and not (any("init (1)" in ln for ln in s.klog()) or s.ulog()):
            time.sleep(5)
        C.listo(s, out)
        b = C.lector_backup(s)
        entrada = b.entrada(a.pid)
        if entrada is None:
            fuera["error"] = f"el Backup no tiene 0x{a.pid:X}"
            return 1
        fuera["antes"] = b.get(a.pid).hex()
        fuera["vivo"] = not K.negra(s.captura(out / "vivo.png"))
        base = dispara(s, sd, out, "base")
        fuera["foto_base"] = base
        if not base:
            fuera["error"] = "sin foto antes del cambio"
            return 1
        # escribir el byte en la copia de RAM del Backup (la tabla que lee el userland).
        # La entrada es `u16 attr` + `u32 puntero`, y el puntero lleva el tamaño arriba y el offset del
        # dato dentro de la imagen abajo: el byte va en BASE_BACKUP + offset, no en la entrada.
        _, ptr = struct.unpack_from("<HI", b.d, entrada)
        tam, off = ptr >> 24, ptr & 0xFFFFFF
        valor = bytes.fromhex(a.valor)
        if tam != len(valor):
            fuera["error"] = f"0x{a.pid:X} mide {tam} B y se intenta escribir {len(valor)} B"
            return 1
        fuera["offset_en_backup"] = hex(off)
        echo = C.pon_en_ram(s, a.pid, valor, puerto=a.puerto)
        fuera["escritura"] = echo
        if not echo.get("ok"):
            fuera["error"] = f"la escritura no cuajó: {echo}"
            return 1
        # al desconectar, el gdbstub puede dejar la máquina parada: se reanuda por el monitor y se
        # comprueba, porque con la VM parada la cámara no dispara ni se apaga (medido en
        # `runs/efecto-pp2`: el byte quedó escrito pero no hubo segunda foto).
        s.hmp("cont")
        time.sleep(2)
        fuera["estado_tras_escritura"] = [ln.strip() for ln in s.hmp("info status").splitlines() if "status" in ln]
        fuera["despues"] = C.backup(s, a.pid).hex()
        tras = dispara(s, sd, out, "tras")
        fuera["foto_tras"] = tras
        if tras:
            a1 = subprocess.run(["mtype", "-i", f"{sd}@@{K.SD_OFFSET}", f"::/{base[0]}"],
                                capture_output=True, check=True).stdout
            a2 = subprocess.run(["mtype", "-i", f"{sd}@@{K.SD_OFFSET}", f"::/{tras[0]}"],
                                capture_output=True, check=True).stdout
            fuera["sha_base"] = hashlib.sha256(a1).hexdigest()[:16]
            fuera["sha_tras"] = hashlib.sha256(a2).hexdigest()[:16]
            fuera["bytes_base"], fuera["bytes_tras"] = len(a1), len(a2)
            fuera["distintas"] = a1 != a2
        fuera["apagado"] = bool(s.apaga())
    finally:
        s.para()
        (out / "efecto.json").write_text(json.dumps(fuera, indent=1, ensure_ascii=False))
        print(json.dumps(fuera, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
