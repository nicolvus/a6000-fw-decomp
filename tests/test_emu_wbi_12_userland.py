"""Tema 12 (EMU-WBI-100): invariantes de userland medidas en reports/emu-wbi-100/tema-12-userland.md.

Solo se comprueban hechos verificados en bytes sobre ficheros del repositorio: la tabla de factores
`OFF_BY_*` de `libObj.so` con el mapa verificado en bytes por el orquestador
(reports/emu-wbi-100/correcciones.md: 19 = BOX_THERMAL, 29 = MEDIA_THERMAL).
"""
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIBOBJ = ROOT / "analysis" / "camera-extract" / "usr" / "lib" / "libObj.so"

TABLA = 0xFCC1A0  # .data.rel.ro; copia gemela en 0xFCC350 (idéntica)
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
    # col0 = id que imprime upm; col1 = indice; col2 = puntero al nombre
    por_nombre = {_cadena(d, ptr): id_ for id_, _idx, ptr in filas}
    assert por_nombre["OFF_BY_BOX_THERMAL"] == 19    # el 0x13 de CAM-418
    assert por_nombre["OFF_BY_MEDIA_THERMAL"] == 29  # el 0x1d
    assert por_nombre["OFF_BY_CEC_STB"] == 10
    assert por_nombre["OFF_BY_IM_THERMAL"] == 18
    assert por_nombre["OFF_BY_UNKNOWN"] == 5
    # orden de la tabla tal cual (VERIFICADO EN BYTES): no está ordenada por id
    assert [f[0] for f in filas] == [5, 6, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 12, 7, 11, 13,
                                    8, 9, 10, 29, 30, 31, 32, 33, 34, 26, 27, 28, 35, 36, 37, 38, 39, 40, 41]



def test_el_bloque_anadido_ya_esta_en_audita_wbi() -> None:
    """El parche 112 se retiró: su cambio (palabras autorrelativas) vive en audita_wbi.py."""
    fuente = (ROOT / "scripts" / "wbi" / "audita_wbi.py").read_text()
    assert "autorrel" in fuente
