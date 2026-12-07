#!/usr/bin/env python3
"""Leer la RAM de un volcado de la cámara por dirección **virtual** (y por física), sin cámara.

`ram_0x80000000.bin` es 1 GiB desde PA `0x80000000`. La traducción VA→PA sale de las tablas de
páginas que están **dentro del propio volcado**: `swapper_pg_dir` en PA **`0x80034000`** (una L1 de
4096 descriptores ARMv7 de formato corto; se comprobó con `Kernel text` en `0x80038000` y con la zona
de módulos `0x3f000000`–`0x3fffffff`, que va con tablas L2 coarse).

Comprobación que vale de prueba: `traduce(0x3f339588) == 0x8d0d3588`, que es la cadena de `upm` que
se había localizado por contenido (ficha C-18/C-02).

Y como ahora se puede leer un módulo por VA, también se localizan sus secciones: `.text` empieza en la
base que da `/proc/modules` (`upm` = `0x3f326000`, medido igual a igual con el `.ko`), y `this_module`
se encuentra por su `struct module` (nombre `upm` a +12), de donde `.data = this_module - size(.data)`.

Uso:
    python3 va_pa.py datos/ram_0x80000000.bin 0x3f339588 [bytes]
    python3 va_pa.py datos/ram_0x80000000.bin --modulo upm --campo data+0x346 4
"""

from __future__ import annotations

import argparse
import mmap
import struct
from pathlib import Path

L1_PA = 0x80034000        # swapper_pg_dir (medido: L1 válida con coarse en la zona de módulos)
PAGE = 0x1000


class Volcado:
    """RAM de la cámara leída del fichero (mmap), con traducción VA→PA por sus tablas de páginas."""

    def __init__(self, imagen: Path, base: int = 0x80000000, l1: int = L1_PA):
        self.ruta, self.base, self.l1 = Path(imagen), base, l1
        self._f = self.ruta.open("rb")
        self.ram = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)

    # --- acceso físico ---
    def lee_pa(self, pa: int, n: int) -> bytes | None:
        off = pa - self.base
        if off < 0 or off + n > len(self.ram):
            return None
        return self.ram[off:off + n]

    def u32_pa(self, pa: int) -> int | None:
        b = self.lee_pa(pa, 4)
        return None if b is None else struct.unpack("<I", b)[0]

    # --- traducción ---
    def traduce(self, va: int) -> int | None:
        """VA → PA con descriptores cortos: secciones de 1 MiB, coarse → small (4 KiB) o large (64 KiB)."""
        l1 = self.u32_pa(self.l1 + ((va >> 20) & 0xFFF) * 4)
        if l1 is None:
            return None
        if l1 & 0x3 == 0x2:                      # sección de 1 MiB
            return (l1 & 0xFFF00000) | (va & 0xFFFFF)
        if l1 & 0x3 != 0x1:                      # fault o fine (no usado por este kernel)
            return None
        l2 = l1 & 0xFFFFFC00
        d = self.u32_pa(l2 + ((va >> 12) & 0xFF) * 4)
        if d is None:
            return None
        if d & 0x3 == 0x2:                       # página pequeña de 4 KiB
            return (d & 0xFFFFF000) | (va & 0xFFF)
        if d & 0x3 == 0x1:                       # página grande de 64 KiB
            return (d & 0xFFFF0000) | (va & 0xFFFF)
        return None

    def lee(self, va: int, n: int) -> bytes | None:
        """Bytes desde una VA, saltando de página en página."""
        out = bytearray()
        while n:
            pa = self.traduce(va)
            if pa is None:
                return None
            trozo = min(n, PAGE - (va & (PAGE - 1)))
            b = self.lee_pa(pa, trozo)
            if b is None:
                return None
            out += b
            va += trozo
            n -= trozo
        return bytes(out)

    def u32(self, va: int) -> int | None:
        b = self.lee(va, 4)
        return None if b is None else struct.unpack("<I", b)[0]

    # --- módulos ---
    def this_module(self, nombre: str) -> int | None:
        """VA de `.gnu.linkonce.this_module` del módulo: se busca su `struct module` por el nombre."""
        base = None
        for va in range(0x3F000000, 0x3F400000, 4):
            b = self.lee(va, 12 + 56)
            if b is None or b[12:12 + len(nombre)] != nombre.encode() or b[12 + len(nombre)] != 0:
                continue
            estado = struct.unpack_from("<I", b, 0)[0]
            if estado <= 5:                       # MODULE_STATE_*; el primero con punteros detrás
                base = va
                break
        return base

    def secciones(self, nombre: str, ko: Path, base_texto: int) -> dict[str, int]:
        """VA de las secciones del módulo cargado: `.text` en la base de `/proc/modules`,
        `.data` justo antes de `this_module` (el cargador coloca las secciones no ejecutables detrás
        del texto, y `.data` precede a `.gnu.linkonce.this_module`)."""
        ko = Path(ko).read_bytes()
        e_shoff = struct.unpack_from("<I", ko, 0x20)[0]
        entsz, num, strndx = struct.unpack_from("<HHH", ko, 0x2E)
        secs = [struct.unpack_from("<IIIIIIIIII", ko, e_shoff + i * entsz) for i in range(num)]
        st = secs[strndx]

        def tam(n: str) -> int:
            for name, _t, _f, _a, _o, size, *_ in secs:
                p = st[4] + name
                if ko[p:ko.index(b"\0", p)].decode() == n:
                    return size
            raise KeyError(n)

        tm = self.this_module(nombre)
        if tm is None:
            raise LookupError(f"no encuentro el módulo {nombre} en el volcado")
        return {"texto": base_texto, "this_module": tm,
                "data": tm - tam(".data"), "bss": tm + tam(".gnu.linkonce.this_module")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("imagen", type=Path)
    ap.add_argument("va", nargs="?", type=lambda s: int(s, 0))
    ap.add_argument("n", nargs="?", type=lambda s: int(s, 0), default=16)
    x = ap.parse_args()
    v = Volcado(x.imagen)
    if x.va is None:
        print(f"L1 en {v.l1:#x}; 0x3f339588 → {v.traduce(0x3f339588) or 0:#x}")
        return 0
    b = v.lee(x.va, x.n)
    print(f"{x.va:#x} → PA {(v.traduce(x.va) or 0):#x}: {(b or b'').hex(' ')}")
    return 0 if b is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
