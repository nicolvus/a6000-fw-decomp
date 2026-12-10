"""El descompresor `ldec` del modelo, contra el decodificador de Sony del repo (prueba de oro).

El `ldec` del modelo (`lz77_chunk` en `cxd90014_nand.c`) descomprime las particiones TPZL, que es de
donde el kernel saca `/system`. Esta prueba saca esa función **tal cual** del árbol de QEMU montado, la
compila en un arnés y descomprime bloques reales de `nflasha3`; el resultado tiene que ser **byte a byte**
el de `scripts/e25_27/tpzl.py` (el decodificador que reconstruye las particiones del paquete oficial).

Necesita `A6000_COMPLETO` (árbol de QEMU montado), `gcc` y el `nflasha3` del paquete oficial:
si falta cualquiera, se salta. Medido el 05-12-2026: bloques 0, 1, 2 y 5 → 65 536/65 536 B idénticos.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

NFLASHA3 = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha3")
C_MODELO = "hw/block/cxd90014_nand.c"


def _fuente() -> Path:
    completo = os.environ.get("A6000_COMPLETO")
    if not completo:
        pytest.skip("sin A6000_COMPLETO: hace falta el árbol de QEMU montado")
    ruta = Path(completo).expanduser() / "a6000-qemu/qemu" / C_MODELO
    if not ruta.is_file():
        pytest.skip(f"no está {ruta}")
    return ruta


def _arnes(tmp_path: Path) -> Path:
    """Compila `lz77_chunk` copiada del modelo, sin tocar QEMU."""
    t = _fuente().read_text()
    i = t.index("static size_t lz77_chunk(")
    j = t.index("\n}\n", i) + 3
    fuente = tmp_path / "ldec.c"
    fuente.write_text(
        "#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n"
        "#define MIN(a, b) ((a) < (b) ? (a) : (b))\n\n" + t[i:j] + """
int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb");
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    uint8_t *in = malloc(n); if (fread(in, 1, n, f) != (size_t)n) return 1; fclose(f);
    size_t dlen = strtoul(argv[3], NULL, 0), op = 0, ip = 0;
    uint8_t *out = calloc(1, dlen);
    while (op < dlen && ip < (size_t)n) {
        size_t before = op;
        op = lz77_chunk(in, n, &ip, out, dlen, op);
        if (op == before) break;
    }
    if (op < dlen) memset(out + op, 0, dlen - op);
    FILE *g = fopen(argv[2], "wb"); fwrite(out, 1, dlen, g); fclose(g);
    return 0;
}
""")
    exe = tmp_path / "ldec"
    subprocess.run(["gcc", "-O2", "-o", str(exe), str(fuente)], check=True)
    return exe


def test_el_ldec_del_modelo_descomprime_como_sony(tmp_path):
    if not NFLASHA3.is_file():
        pytest.skip(f"falta el nflasha3 del paquete oficial: {NFLASHA3}")
    if not shutil.which("gcc"):
        pytest.skip("sin gcc")
    from e25_27 import tpzl

    imagen = tpzl.TpzlImage.parse(NFLASHA3.read_bytes())
    exe = _arnes(tmp_path)
    for bloque in (0, 1, 2, 5):
        comp = imagen.block(bloque)
        referencia = tpzl.decode_block(comp, imagen.target_size(bloque))
        entrada, salida = tmp_path / "blk.bin", tmp_path / "out.bin"
        entrada.write_bytes(comp)
        subprocess.run([str(exe), str(entrada), str(salida), str(imagen.target_size(bloque))], check=True)
        assert salida.read_bytes() == referencia, f"bloque {bloque}: el ldec del modelo no es el de Sony"
