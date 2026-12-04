"""F4/ICON-1: anatomía de image_cmn_169.uxc (A6000 3.21) y comparación de flujos LZPT con Sony.

Uso: python analiza_uxc.py RUTA_UXC
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))


def main(path: Path) -> None:
    d = path.read_bytes()
    print("fichero", path.name, "tamaño", len(d))
    print("cabecera", d[:4].hex(), "magic", d[:4])
    print("u16@0x08", struct.unpack_from("<H", d, 8)[0], "u16@0x0a", hex(struct.unpack_from("<H", d, 10)[0]))
    palabra = struct.unpack_from("<I", d, 12)[0]
    n = palabra & 0x1FFF
    print("u32@0x0c", hex(palabra), "cuenta", n)
    base_sin = 0x10 + 2 * n
    base_al4 = (base_sin + 3) & ~3
    print("base sin alinear", hex(base_sin), "base align4", hex(base_al4))
    for b in (base_sin, base_al4):
        print(f"  @{b:#x}: u16 id={struct.unpack_from('<H', d, b)[0]:#x} sello={struct.unpack_from('<H', d, b + 2)[0]:#x} "
              f"fmt={struct.unpack_from('<I', d, b + 4)[0]:#x}")
    tab_sin = list(struct.unpack_from(f"<{n}H", d, 0x10))
    print("tabla: min", min(tab_sin), "max", hex(max(t for t in tab_sin if t != 0xFFFF)), "vacías", tab_sin.count(0xFFFF))
    # con la base alineada, ¿el registro 0 sigue cuadrando?
    for etiqueta, base in (("sin_alinear", base_sin), ("align4", base_al4)):
        ok = 0
        ids = []
        for i, t in enumerate(tab_sin):
            if t == 0xFFFF:
                continue
            rid, sello, fmt, w, h, ln, off = struct.unpack_from("<HHIHHII", d, base + 4 * t)
            if sello == 0x1A05:
                ok += 1
            ids.append(rid)
        print(f"  base {etiqueta}: registros con sello 0x1a05 = {ok}; ids monótonos = {ids == sorted(ids)}; "
              f"primero {ids[0]:#x} último {ids[-1]:#x}; huecos = {sum(1 for a, b in zip(ids, ids[1:]) if b != a + 1)}")
    # distribución de formatos y tamaños
    base = base_al4 if struct.unpack_from("<H", d, base_al4 + 2)[0] == 0x1A05 else base_sin
    fmt = {}
    tam = {}
    nueve = 0
    for t in tab_sin:
        if t == 0xFFFF:
            continue
        rid, sello, f, w, h, ln, off = struct.unpack_from("<HHIHHII", d, base + 4 * t)
        fmt[hex(f)] = fmt.get(hex(f), 0) + 1
        tam[(w, h)] = tam.get((w, h), 0) + 1
        if f & 0x08000000:
            nueve += 1
    print("formatos", fmt, "nine-patch", nueve)
    print("tamaños más comunes", sorted(tam.items(), key=lambda kv: -kv[1])[:10])
    print("tamaño 70x60:", tam.get((70, 60), 0))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
