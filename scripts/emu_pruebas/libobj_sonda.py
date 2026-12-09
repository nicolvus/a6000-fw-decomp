#!/usr/bin/env python3
"""Sonda de `libObj.so` en la RAM del invitado: dónde está y a qué VA caen los sitios que importan.

**Por qué existe** (medido el 09-12-2026 en `build/emu434/fb432b`): `libObj` **sí** está mapeado en el
emulador, pero **no** en la base que daba el informe del 4.32 (`0x5A84000` de `im.elf`) ni de forma
lineal: en el mismo espacio de direcciones conviven dos regiones de la imagen con bases distintas —

| copia | firma (fichero) | PA medida | VA medida (`PA - 0x4000_0000`) | base = VA − desplazamiento |
|---|---|---|---|---|
| texto del invitado A | `0x67DBF0` (32 B del portón) | `0x8844_8BF0` | `0x4844_8BF0` | `0x47DC_B000` |
| texto del invitado B | `0x264ED8` (cueva del CFW) | `0x8962_FED8` | `0x4962_FED8` | `0x493C_B000` |

Las dos VAs se comprobaron leyéndolas con el gdbstub **en la misma parada** y comparándolas con los
bytes del fichero (`build/emu434/fb432b/herramientas/{fb1,fb6,fb7}.gdb`): la imagen no es lineal, así que
el desplazamiento del fichero no sirve para pasar de una región a otra. Consecuencia práctica: hay que
derivar la base de **cada** región con su firma, y una rama relativa del parche que cruce de región
(`bl` de los sitios de disparo a la cueva) cae fuera de la cueva (D-43v).

El módulo es puro (sin QEMU): se le da la RAM (fichero o `bytes`) y devuelve direcciones. El barrido de
la sesión se hace con `pmemsave` del monitor, como en `fb_gate.json` de esa sesión.

Uso:
    python3 libobj_sonda.py RAM.bin PA_INICIAL [--base-fichero RUTA]
"""

from __future__ import annotations

from pathlib import Path

# Desplazamientos en `libObj.so` (VA == desplazamiento de fichero: el primer PT_LOAD tiene
# `p_offset = p_vaddr = 0`, `readelf -lW` del libObj de fábrica y del parcheado).
GATE = 0x67DBF0        # `pvt_ActionExeCaptureStart` (literal PC-relativo en 0x67DBF4)
CUEVA = 0x264ED8       # `bl 0x264ed8` en 0x67DD50/0x67DD58 del libObj parcheado (cueva de la serie)
EMISOR = 0x67B4B0      # emisor de la orden `0x3100:0x750a`

# Sitios del portón, relativos a GATE, medidos con Capstone sobre libObj.so de fábrica:
LEE_109 = GATE + 0x46   # 0x67DC36: justo tras `bl 0x42ac00(lista, 0x109, &v)`; v = [r7+0x3c]
LEE_265 = GATE + 0xB2   # 0x67DCA2: justo tras `bl 0x42ac00(lista, 0x265, &v)`; v = [r7+0x40]
DISPARO_A = GATE + 0x160  # 0x67DD50: `bl 0x67b4b0` (disparo inmediato, 0x265 == 2)
DISPARO_B = GATE + 0x168  # 0x67DD58: `bl 0x67b4b0` (resto de casos)

# VA = PA − 0x4000_0000 para las secciones de 1 MiB del userland (medido: 0x437B061C ↔ 0x837B061C y
# las dos copias de arriba). Es un **candidato**: se verifica leyendo la VA con el gdbstub.
DELTA = 0x4000_0000

TAM_GATE = 32
TAM_CUEVA = 16


def firma_gate(libobj: Path, tam: int = TAM_GATE) -> bytes:
    """32 B de `pvt_ActionExeCaptureStart` en `libObj.so` de fábrica (VA 0x67DBF0)."""
    datos = Path(libobj).read_bytes()
    return datos[GATE:GATE + tam]


def firma_cueva(libobj_parcheado: Path, tam: int = TAM_CUEVA) -> bytes:
    """16 B de la cueva de la serie en el `libObj.so` parcheado (VA 0x264ED8)."""
    datos = Path(libobj_parcheado).read_bytes()
    return datos[CUEVA:CUEVA + tam]


def busca(imagen: bytes, firma: bytes, pa_inicial: int = 0) -> list[int]:
    """Todas las apariciones de `firma` en `imagen`, devueltas como PA (`pa_inicial + offset`)."""
    if not firma:
        raise ValueError("firma vacía")
    fuera: list[int] = []
    i = imagen.find(firma)
    while i >= 0:
        fuera.append(pa_inicial + i)
        i = imagen.find(firma, i + 1)
    return fuera


def base_de(pa: int, desplazamiento: int, delta: int = DELTA) -> int:
    """Base del mapeo (VA del desplazamiento 0) a partir del PA de un hit y de su desplazamiento."""
    return pa - delta - desplazamiento


def sitios(base: int) -> dict[str, int]:
    """VAs de los sitios que se miran con el gdbstub para esta base de `libObj`."""
    return {
        "entrada": base + GATE,
        "lee_109": base + LEE_109,
        "lee_265": base + LEE_265,
        "disparo_a": base + DISPARO_A,
        "disparo_b": base + DISPARO_B,
        "emisor": base + EMISOR,
        "cueva": base + CUEVA,
    }


def bases_medidas(pa_gate: int, pa_cueva: int, delta: int = DELTA) -> dict[str, int]:
    """Las dos bases que salen de las dos firmas (la de la cueva sólo existe en el libObj parcheado)."""
    return {"texto_gate": base_de(pa_gate, GATE, delta),
            "texto_cueva": base_de(pa_cueva, CUEVA, delta)}


def main() -> int:
    import argparse
    import mmap

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ram", type=Path, help="volcado de RAM que empieza en PA `--pa`")
    ap.add_argument("--pa", type=lambda s: int(s, 0), default=0x80000000)
    ap.add_argument("--libobj", type=Path, default=None, help="libObj.so de fábrica (firma del portón)")
    ap.add_argument("--parcheado", type=Path, default=None, help="libObj.so con la cueva de la serie")
    a = ap.parse_args()
    with a.ram.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
        if a.libobj:
            hit = busca(ram, firma_gate(a.libobj), a.pa)
            print("portón:", [hex(x) for x in hit],
                  "bases:", [hex(base_de(x, GATE)) for x in hit])
        if a.parcheado:
            hit = busca(ram, firma_cueva(a.parcheado), a.pa)
            print("cueva:", [hex(x) for x in hit],
                  "bases:", [hex(base_de(x, CUEVA)) for x in hit])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
