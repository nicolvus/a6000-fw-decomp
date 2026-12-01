#!/usr/bin/env python3
"""Injerta en una WBI1 sellada en el PC el estado de batería de `upm` que guarda la WBI genuina de la cámara (4.11).

Por qué: el PC no modela el sub-micro. La WBI sellada allí lleva en `upm.ko:.data` una batería inventada (tipo `0x09`,
id `0xff02`, autenticación `0xffff`); la cámara, al reanudar con su batería real, lo trata como un cambio de batería,
`upm` añade el factor de apagado `0x13` (aviso «calentamiento») y cae a apagado frío con `SUS_ERROR` (CAM-418, MEDIDO
con el 4.19). La WBI sellada por la propia cámara trae el estado de su batería y reanuda bien.

Qué hace: localiza `.data` de `upm` en la RAM de las dos WBI, copia de la genuina las palabras del grupo de batería
(`CAMPOS`) y sustituye solo las páginas afectadas con `wbi_parche.parchea`. No toca punteros ni otros módulos.
Uso: injerta_bateria.py WBI_PC SALIDA   (la genuina sale de `wbi_parche.carga_volcado()`)
"""
from __future__ import annotations

import io
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
import audita_wbi as A
import wbi_parche as P
from elftools.elf.elffile import ELFFile

KO = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"
# desplazamientos de `.data` de upm del grupo de batería (upm_seq_battery_type/_authentication/_level_option,
# upm_calc_battery_level_watt, k_upm_sus_battery): los que difieren entre la WBI del PC y la de la cámara y no son punteros
CAMPOS = (0x088, 0x0CC, 0x0E0, 0x0FC, 0x130, 0x134, 0x138, 0x2EC, 0x348, 0x350, 0x370, 0x390, 0x3BC, 0x454)


def _data_ko() -> tuple[bytes, set[int]]:
    ko = ELFFile(io.BytesIO(KO.read_bytes()))
    rel = ko.get_section_by_name(".rel.data")
    reub = {e["r_offset"] for e in rel.iter_relocations()} if rel else set()
    return ko.get_section_by_name(".data").data(), reub


def upm_data(wbi: Path) -> tuple[A.Ram, A.ZonaModulos, int, int, bytes]:
    """(RAM, zona, VA de .data de upm, tamaño, contenido). `.data` se localiza por una ventana única sin reubicar."""
    r = A.Ram(wbi)
    base, _ = next(r.tasks(b"im.elf"))
    pgd = r.u(r.u(base + A.T_MM) + A.MM_PGD)
    z = A.ZonaModulos(r, pgd)
    m = dict(A.lista_modulos(z))["upm"]
    core, size = z.u(m + A.M_CORE), z.u(m + A.M_CORE_SIZE)
    blob = z.lee(core, size)
    d, reub = _data_ko()
    for o in range(0, len(d) - 24, 4):
        w = d[o:o + 24]
        if any(w) and len(set(w)) > 6 and not any((o + k) in reub for k in range(0, 24, 4)):
            hallazgos = [i for i in range(0, len(blob) - 24, 4) if blob[i:i + 24] == w]
            if len(hallazgos) == 1:
                va = core + hallazgos[0] - o
                return r, z, va, len(d), blob[va - core:va - core + len(d)]
    raise ValueError("`.data` de upm no encontrado en la RAM")


def injerta(wbi_pc: bytes, wbi_cam: bytes) -> tuple[bytes, dict]:
    with tempfile.TemporaryDirectory() as t:
        pc, cam = Path(t) / "pc", Path(t) / "cam"
        pc.write_bytes(wbi_pc)
        cam.write_bytes(wbi_cam)
        r_pc, z_pc, va, n, d_pc = upm_data(pc)
        _, _, va_cam, n_cam, d_cam = upm_data(cam)
        if (va, n) != (va_cam, n_cam):
            raise ValueError(f"upm no está en la misma dirección en las dos WBI: {va:#x} frente a {va_cam:#x}")
        nuevo = bytearray(d_pc)
        cambios = {}
        for o in CAMPOS:
            antes, despues = d_pc[o:o + 4], d_cam[o:o + 4]
            if antes != despues:
                cambios[hex(o)] = (antes.hex(), despues.hex())
                nuevo[o:o + 4] = despues
        paginas: dict[int, bytes] = {}
        for pg in range(va & ~4095, va + n, 4096):
            pa = z_pc.lin[pg]
            pag = bytearray(r_pc.read(pa, 4096))
            lo, hi = max(pg, va), min(pg + 4096, va + n)
            pag[lo - pg:hi - pg] = nuevo[lo - va:hi - va]
            paginas[pa + 0x40000000] = bytes(pag)   # tablas() da la dirección de la instantánea (PA − 0x40000000)
    salida, info = P.parchea(wbi_pc, {}, [], por_pa=paginas)
    return salida, {"campos": cambios, **info}


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    wbi = Path(sys.argv[1]).read_bytes()
    out, info = injerta(wbi, P.carga_volcado())
    Path(sys.argv[2]).write_bytes(out)
    print(f"{len(info['campos'])} campos injertados; páginas sustituidas {info['paginas_sustituidas']}")
    for o, (a, b) in info["campos"].items():
        print(f"  upm.data+{o}: {struct.unpack('<I', bytes.fromhex(a))[0]:#010x} -> {struct.unpack('<I', bytes.fromhex(b))[0]:#010x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
