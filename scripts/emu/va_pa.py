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
    def _elf(self, ko: Path) -> list[tuple[str, int, int, int, int, int]]:
        """`(nombre, tipo, flags, tamaño, alineación, offset en el fichero)` de cada sección del `.ko`."""
        ko = Path(ko).read_bytes()
        e_shoff = struct.unpack_from("<I", ko, 0x20)[0]
        entsz, num, strndx = struct.unpack_from("<HHH", ko, 0x2E)
        secs = [struct.unpack_from("<IIIIIIIIII", ko, e_shoff + i * entsz) for i in range(num)]
        st = secs[strndx]

        def nombre(off: int) -> str:
            p = st[4] + off
            return ko[p:ko.index(b"\0", p)].decode()

        return [(nombre(w[0]), w[1], w[2], w[5], w[8], w[4]) for w in secs if w[0]]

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

    def layout(self, nombre: str, ko: Path, base_texto: int) -> dict[str, tuple[int, int, str]]:
        """VA, tamaño y **cómo se sabe** de cada sección del módulo cargado.

        Tres vías, de más a menos fuerte:

        * `base`: `.text` empieza en la dirección que da `/proc/modules` y sus primeros bytes son
          los del `.ko` (se comprueba);
        * `modulo`: `struct module` se localiza por su nombre y de ahí salen `.data` (justo antes) y
          `.bss` (justo después), con los tamaños del `.ko`;
        * `contenido`: las secciones de sólo lectura se buscan por sus primeros bytes dentro de la
          ventana del módulo.

        Lo que no se puede atar por ninguna de las tres sale como `no`. Para `upm` las tres cuadran
        y además la colocación en tres tandas del cargador (ejecutables, sólo lectura, escribibles)
        reproduce `this_module` exacto; en `lld` la tanda de sólo lectura **no** es contigua
        (`__ksymtab_strings` aparece lejos), así que el layout se da sección a sección, no por suma.
        """
        secs = self._elf(ko)
        datos = Path(ko).read_bytes()

        def tam(n: str) -> int:
            return next((s[3] for s in secs if s[0] == n), 0)

        out: dict[str, tuple[int, int, str]] = {}
        fin = base_texto + 0x20000
        for nombre_sec, _tipo, flags, size, _alin, off in secs:
            if not flags & 0x2 or not size or nombre_sec.startswith(".init"):
                continue
            firma = datos[off:off + 16]
            if nombre_sec == ".text":
                igual = self.lee(base_texto, len(firma)) == firma
                out[nombre_sec] = (base_texto, size, "base" if igual else "no")
                continue
            hallado = next((va for va in range(base_texto, fin, 4) if firma and self.lee(va, 16) == firma), None)
            if hallado is not None:
                out[nombre_sec] = (hallado, size, "contenido")
        tm = self.this_module(nombre)
        if tm is not None:
            out[".gnu.linkonce.this_module"] = (tm, tam(".gnu.linkonce.this_module"), "modulo")
            out[".data"] = (tm - tam(".data"), tam(".data"), "modulo")
            out[".bss"] = (tm + tam(".gnu.linkonce.this_module"), tam(".bss"), "modulo")
        return out

    def secciones(self, nombre: str, ko: Path, base_texto: int) -> dict[str, int]:
        """Las cuatro VA que se usan al leer: `.text` (base de `/proc/modules`), `.data`, `.bss`."""
        mapa = self.layout(nombre, ko, base_texto)
        return {"texto": base_texto,
                "this_module": mapa[".gnu.linkonce.this_module"][0],
                "data": mapa[".data"][0],
                "bss": mapa.get(".bss", (0, 0, "no"))[0]}


# Campos de `upm.data` con nombre. Medidos en el volcado de la cámara (fichas C-18 y C-02).
TERMICA = (
    (0x346, 4, "bloque de caja {validez, 00, código u16}"),
    (0x390, 2, "copia del código de caja"),
    (0x38E, 1, "compuerta del dato"),
    (0x120, 4, "kind"),
    (0x124, 4, "nivel de aviso"),
    (0x130, 4, "contador de batería 0"),
    (0x370, 1, "carga de batería"),
    (0x3BC, 1, "copia de la carga"),
    (0x454, 2, "copia de caja"),
)

# Los `.ko` de la cámara viven en dos carpetas del extracto: `usr/kmod` y `rootfs/kmod`.
KMOD = ("usr/kmod", "rootfs/kmod")
MODULOS = ("upm", "lld", "nand", "devno", "dmac", "ldec")


def bases(modules_txt: Path) -> dict[str, int]:
    """`nombre → VA de carga` desde el `/proc/modules` volcado de la cámara."""
    out = {}
    for linea in Path(modules_txt).read_text().splitlines():
        campo = linea.split()
        if "Live" in campo:
            out[campo[0]] = int(campo[campo.index("Live") + 1], 16)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("imagen", type=Path)
    ap.add_argument("va", nargs="?", type=lambda s: int(s, 0))
    ap.add_argument("n", nargs="?", type=lambda s: int(s, 0), default=16)
    ap.add_argument("--modules", type=Path, help="modules.txt de la cámara (nombre y dirección Live)")
    ap.add_argument("--kmod", type=Path, help="carpeta con los .ko (usr/kmod, rootfs/kmod)")
    ap.add_argument("--modulos", nargs="*", metavar="NOMBRE",
                    help="layout de secciones de estos módulos (por omisión, los de MODULOS)")
    ap.add_argument("--termica", action="store_true", help="campos de batería y térmico de upm.data")
    x = ap.parse_args()
    v = Volcado(x.imagen)
    if x.va is not None:
        b = v.lee(x.va, x.n)
        print(f"{x.va:#x} → PA {(v.traduce(x.va) or 0):#x}: {(b or b'').hex(' ')}")
        return 0 if b is not None else 1
    if x.termica and not x.modulos:
        # Sin base: `struct module` se busca por el nombre y `.data` cuelga de él. Vale igual para el
        # volcado de la cámara que para el `pmemsave` del emulador.
        tm = v.this_module("upm")
        if tm is None:
            print("upm: no encuentro su struct module")
            return 1
        tam_data = 2248       # tamaño de `.data` en upm.ko (6.0.0 del 4.27)
        if x.kmod and (Path(x.kmod) / "usr/kmod/upm.ko").is_file():
            tam_data = next(s[3] for s in v._elf(Path(x.kmod) / "usr/kmod/upm.ko") if s[0] == ".data")
        data = tm - tam_data
        print(f"upm: this_module {tm:#x} → .data {data:#x} (PA {v.traduce(data) or 0:#x})")
        for off, n, que in TERMICA:
            b = v.lee(data + off, n) or b""
            print(f"   .data+{off:#05x} {b.hex(' '):<12} {int.from_bytes(b, 'little'):<6} {que}")
        return 0
    if x.modulos is not None or x.termica:
        if not (x.modules and x.kmod):
            ap.error("--modulos pide --modules y --kmod")
        base = bases(x.modules)
        nombres = x.modulos or (["upm"] if x.termica else list(MODULOS))
        for nombre in nombres:
            rutas = [Path(x.kmod) / carpeta / f"{nombre}.ko" for carpeta in KMOD]
            ruta = next((r for r in rutas if r.is_file()), rutas[0])
            if nombre not in base or not ruta.is_file():
                print(f"{nombre}: sin base en modules.txt o sin {ruta.name}")
                continue
            mapa = v.layout(nombre, ruta, base[nombre])
            print(f"== {nombre} en {base[nombre]:#x} ({ruta.name})")
            for sec, (va, tam, via) in mapa.items():
                print(f"   {sec:<28} {va:#010x}  {tam:>7} B  {via:<9} PA {v.traduce(va) or 0:#010x}")
            if nombre == "upm":
                data = mapa[".data"][0]
                for off, n, que in TERMICA:
                    b = v.lee(data + off, n) or b""
                    print(f"   .data+{off:#05x} {b.hex(' '):<12} {int.from_bytes(b, 'little'):<6} {que}")
        return 0
    print(f"L1 en {v.l1:#x}; 0x3f339588 → {v.traduce(0x3f339588) or 0:#x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
