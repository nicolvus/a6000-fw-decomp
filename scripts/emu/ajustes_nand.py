#!/usr/bin/env python3
"""Ajustes del CFW en la NAND **fuera de la cámara**: leer y escribir `/setting/Backup.bin`.

Para qué: los «estados de partida predefinidos» de la Fase 3 (cámara con PP elegido, con Film activo…)
sin pasar por el menú, y para poder medir el **efecto** de cada función sobre el JPEG con dos corridas
idénticas salvo el selector.

Dónde está: la cámara monta `nflasha2` (FAT12) en `0x640000`, pero la NAND del **modelo** no usa esa
disposición (D-25). Medido el 06-12 barriendo sectores de arranque FAT válidos: la FAT de `/setting`
—con `Backup.bin` (852 647 B) y `updater/`— está en **`0x12D00000`**. Se comprueba al abrir (`Backup.bin`
tiene que estar ahí) y si no, se falla en vez de escribir en otro sitio.

Formato del Backup: `BK4`, cabecera de 0x100 B, tabla de subsistemas (6 B), tabla de propiedades
(6 B: `u16 attr`, `u32 puntero = tamaño<<24 | offset`), datos; `Data_CalChecksum` (0x20..0x23) es la suma
de los bytes con ese campo a cero, así que **se recalcula al escribir** o la cámara puede rechazarlo.

Uso:
  ajustes_nand.py lee   NAND [--nombre Backup.bin] [--salida F]
  ajustes_nand.py pon   NAND PID VALOR_HEX [--salida NAND_SALIDA]      # valor de 1..4 B
  ajustes_nand.py get   NAND PID
"""
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent)]

import camara as C

FAT_SETTING = 0x12D00000     # medido en la NAND del modelo (D-25); no es el 0x640000 de la cámara



def lee(nand: Path, nombre: str = "Backup.bin", inicio: int = FAT_SETTING) -> bytes:
    """Bytes del fichero `nombre` de la FAT de `/setting` de la imagen `nand`."""
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(["mcopy", "-o", "-i", f"{nand}@@{inicio:#x}", f"::/{nombre}", Path(t) / nombre],
                       check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=180,
                       env=os.environ | {"MTOOLS_SKIP_CHECK": "1"})
        return (Path(t) / nombre).read_bytes()


def escribe(nand: Path, datos: bytes, nombre: str = "Backup.bin", inicio: int = FAT_SETTING) -> None:
    """Deja `datos` como `nombre` de la FAT de `/setting` (mismo nombre: no crea ni borra nada)."""
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / nombre
        f.write_bytes(datos)
        subprocess.run(["mcopy", "-o", "-i", f"{nand}@@{inicio:#x}", str(f), "::/"],
                       check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=180,
                       env=os.environ | {"MTOOLS_SKIP_CHECK": "1"})


def pon_backup(datos: bytes, pid: int, valor: bytes) -> bytes:
    """Devuelve el Backup con la propiedad `pid` = `valor` y el checksum recalculado.

    Solo vale para propiedades de tamaño fijo igual a `len(valor)`: las de longitud variable (tamaño 0
    o `0xFF` en el puntero) quedan fuera a propósito — mover datos cambiaría todos los offsets.
    """
    b = C.Backup(datos)
    e = b.entrada(pid)
    if e is None:
        raise KeyError(f"el Backup no tiene la propiedad 0x{pid:X}")
    _, ptr = struct.unpack_from("<HI", datos, e)
    sz, off = ptr >> 24, ptr & 0xFFFFFF
    if sz in (0x00, 0xFF):
        raise ValueError(f"0x{pid:X} es de longitud variable ({sz:#x}): no se toca")
    if sz != len(valor):
        raise ValueError(f"0x{pid:X} mide {sz} B y se intenta escribir {len(valor)} B")
    fuera = bytearray(datos)
    fuera[off:off + sz] = valor
    struct.pack_into("<I", fuera, 0x20, 0)
    struct.pack_into("<I", fuera, 0x20, sum(fuera[:b.total]) & 0xFFFFFFFF)
    return bytes(fuera)


def pon(nand: Path, pid: int, valor: bytes, salida: Path | None = None) -> dict:
    """Escribe la propiedad en la NAND (por omisión, sobre una copia reflink; `salida` manda)."""
    destino = salida or nand.with_name(nand.stem + "-ajustes.nand")
    if destino != nand and not destino.exists():
        subprocess.run(["cp", "--reflink=auto", str(nand), str(destino)], check=True)
    datos = lee(destino)
    antes = C.Backup(datos).get(pid)
    nuevo = pon_backup(datos, pid, valor)
    escribe(destino, nuevo)
    leido = C.Backup(lee(destino)).get(pid)
    return {"nand": str(destino), "pid": hex(pid), "antes": antes.hex(), "despues": leido.hex(),
            "ok": leido == valor}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("lee")
    p.add_argument("nand", type=Path)
    p.add_argument("--nombre", default="Backup.bin")
    p.add_argument("--salida", type=Path)
    q = sub.add_parser("pon")
    q.add_argument("nand", type=Path)
    q.add_argument("pid", type=lambda s: int(s, 0))
    q.add_argument("valor", help="bytes en hexa, p. ej. 06")
    q.add_argument("--salida", type=Path)
    r = sub.add_parser("get")
    r.add_argument("nand", type=Path)
    r.add_argument("pid", type=lambda s: int(s, 0))
    a = ap.parse_args()
    if a.orden == "lee":
        datos = lee(a.nand, a.nombre)
        (a.salida.write_bytes(datos) if a.salida else sys.stdout.write(datos.hex()))
        print(f"\n{len(datos)} B", file=sys.stderr)
    elif a.orden == "pon":
        print(pon(a.nand, a.pid, bytes.fromhex(a.valor), a.salida))
    else:
        print(C.Backup(lee(a.nand)).get(a.pid).hex())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
