"""Tamaños DMM de la tabla sellada en una WBI (volcado de nflasha5 concatenado): los 7 pools padre 0x14 y los 2 extents
0x10C de Zima. Mapa corregido = 0xA00000 ×7 y 0xAF000 ×2; mapa de 2013 = 0x800000 y 0x70800.
Uso: dmm_en_wbi.py VOLCADO.bin   (imprime también la dirección física de cada palabra, para leerla por SWD)"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
from audita_wbi import Ram, ZonaModulos, lista_modulos

PARENTS = {0x2AB, 0x3CA, 0x3CB, 0x3CC, 0x3CD, 0x3CE, 0x3D0}


def tamanos(volcado: Path) -> list[tuple[int, int, int]]:
    ram = Ram(volcado)
    _, mm = next(ram.tasks(b"im.elf"))
    zone = ZonaModulos(ram, ram.u(mm + 0x24))
    base = zone.u(dict(lista_modulos(zone))["dmm"] + 0xC4)
    table = zone.u(zone.u(base + 0xF4B0) + 0xEAC)
    salida = []
    for i in range(550):
        rows, _, pool, _ = struct.unpack("<4I", zone.lee(table + 0x50 * i, 16))
        if pool not in PARENTS and pool != 0x14:
            continue
        for j in range(100):
            rec = rows + 20 * j
            _, _, extent, size, _ = struct.unpack("<5I", zone.lee(rec, 20))
            if extent == 0xFFFFFFFF:
                break
            if (pool in PARENTS and extent == 0x14) or (pool == 0x14 and extent == 0x10C):
                va = rec + 12
                salida.append((va, zone.lin[va & ~4095] + (va & 4095) + 0x40000000, size))
    return salida


if __name__ == "__main__":
    t = tamanos(Path(sys.argv[1]))
    for va, pa, size in t:
        print(f"va={va:#x} fis={pa:#x} tamaño={size:#x}")
    vals = sorted(s for *_, s in t)
    print("CORREGIDO" if vals == [0xAF000] * 2 + [0xA00000] * 7 else
          "MAPA 2013" if vals == [0x70800] * 2 + [0x800000] * 7 else f"DESCONOCIDO {len(t)} palabras")
