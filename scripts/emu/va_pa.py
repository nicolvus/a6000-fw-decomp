#!/usr/bin/env python3
"""Leer la RAM de un volcado de la cámara por dirección **física**, sin cámara.

Los volcados de `analysis/camera-dumps/20261206-serie-color/datos/` vienen indexados desde una PA
(`ram_0x80000000.bin` = 1 GiB desde 0x80000000). Leer por PA es lo que hace falta para los datos que se
buscaron aquí: el `devinfo` vivo (PA **0x8cff9f40**, la copia que `lld.ko` hace de la SRAM del ARM7) y
cualquier zona que se localice por su contenido.

Lo que **no** se puede hacer con este fichero, y quedó medido (06-12-2026):

* Traducir VA→PA con las tablas de páginas: se buscaron en los primeros 512 MiB (descriptores cortos
  con secciones consecutivas y bloques LPAE) y no están.
* Localizar un módulo por el layout de sus secciones: en un `.ko` todas las `sh_addr` valen 0 y el
  cargador de Sony no las coloca como el genérico — la cadena de `upm` que aparece en PA 0x8d0d3588 no
  cuadra con ningún layout calculado. Desbloqueo: `cat /sys/module/{upm,lld,nand}/sections/*` en la
  cámara (ficha C-18 de `docs/emu/PENDIENTES-CAMARA.md`).
"""

from __future__ import annotations

import mmap
import struct
from pathlib import Path


class Volcado:
    """RAM de la cámara leída del fichero por dirección física (sin cargarlo en memoria)."""

    def __init__(self, imagen: Path, base: int = 0x80000000):
        self.ruta, self.base = Path(imagen), base
        self._f = self.ruta.open("rb")
        self.ram = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)

    def lee_pa(self, pa: int, n: int) -> bytes | None:
        off = pa - self.base
        if off < 0 or off + n > len(self.ram):
            return None
        return self.ram[off:off + n]

    def u32_pa(self, pa: int) -> int | None:
        d = self.lee_pa(pa, 4)
        return None if d is None else struct.unpack("<I", d)[0]

    def palabras_pa(self, pa: int, n: int, tam: int = 4) -> list[int] | None:
        """`n` enteros little-endian de `tam` bytes en `pa`."""
        d = self.lee_pa(pa, n * tam)
        if d is None:
            return None
        formato = {4: "I", 2: "H", 1: "B"}[tam]
        return list(struct.unpack("<" + formato * n, d))

    def busca(self, aguja: bytes, limite: int | None = None) -> list[int]:
        """Direcciones físicas donde aparece `aguja`."""
        fuera = []
        fin = limite if limite is not None else len(self.ram)
        i = self.ram.find(aguja, 0, fin)
        while i >= 0:
            fuera.append(self.base + i)
            i = self.ram.find(aguja, i + 1, fin)
        return fuera

    def cierra(self) -> None:
        self.ram.close()
        self._f.close()
