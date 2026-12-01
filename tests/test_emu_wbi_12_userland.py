"""Tema 12 (EMU-WBI-100): invariantes de userland medidas en reports/emu-wbi-100/tema-12-userland.md.

Solo se comprueban hechos verificados en bytes sobre ficheros del repositorio: la tabla de factores
`OFF_BY_*` de `libObj.so` (que corrige el 0x13 = IM_THERMAL, no BOX_THERMAL) y la forma del parche de
auditoría del bloque añadido.
"""
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIBOBJ = ROOT / "analysis" / "camera-extract" / "usr" / "lib" / "libObj.so"
PARCHE = ROOT / "scripts" / "emu" / "maquina" / "112-bloque-anadido-autorrelativo.patch"

TABLA = 0xFCC1A8  # .data.rel.ro; copia gemela en 0xFCC358 (col3 desfasada, no se comprueba)
FILAS, TAM = 36, 12


def _cadena(d: bytes, va: int) -> str:
    """Nombre en la VA indicada: el primer PT_LOAD tiene p_vaddr == p_offset; el RW va de 0xfd25a4 a 0xfca5a4."""
    if va < 0xFCA5A4:
        off = va
    elif 0xFD25A4 <= va < 0x10E2BD0:
        off = va - 0xFD25A4 + 0xFCA5A4
    else:
        return "?"
    return d[off:off + 48].split(b"\0")[0].decode("latin1")


@pytest.mark.skipif(not LIBOBJ.is_file(), reason="analysis/camera-extract no está en esta copia")
def test_tabla_de_factores_off_by() -> None:
    d = LIBOBJ.read_bytes()
    filas = [struct.unpack("<3I", d[TABLA + i * TAM:TABLA + (i + 1) * TAM]) for i in range(FILAS)]
    nombres = {_cadena(d, ptr): col2 for ptr, col2, _ in filas}
    # 3.21 de cámara == 4.11 == 4.20 (VERIFICADO EN BYTES en el informe); 0x13 es el térmico del imager
    assert nombres["OFF_BY_IM_THERMAL"] == 0x13
    assert nombres["OFF_BY_BOX_THERMAL"] == 0x14
    assert nombres["OFF_BY_CEC_STB"] == 0x1D  # el 0x1d que aparece en los bt.txt de la cámara
    assert nombres["OFF_BY_UNKNOWN"] == 0x06
    assert [col3 for _, _, col3 in filas] == [*range(1, 36), 0]  # ordinal, no id de upm


def test_el_parche_del_bloque_anadido_esta_bien_formado() -> None:
    texto = PARCHE.read_text()
    assert texto.startswith("--- a/scripts/wbi/audita_wbi.py\n+++ b/scripts/wbi/audita_wbi.py\n")
    assert texto.count("@@ -") == 2  # autorrel=0 y la rama del elif + cuenta
    assert "autorrel" in texto and "struct.unpack" in texto
