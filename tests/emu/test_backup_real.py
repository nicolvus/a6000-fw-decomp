"""Valores del Backup REAL de la cámara, leídos de los volcados de NAND (sin cámara). Cierran lo que `pedido-datos-camara` §3 y §7 daban por no disponible."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu_pruebas")]
import backup_real as B

DUMPS = Path.home() / "Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps"
VOLCADOS = [d for d in (DUMPS / "nand-20261020", DUMPS / "nand-20261105-total") if (d / "dev_nflasha2.bin").is_file()]
pytestmark = pytest.mark.skipif(not VOLCADOS, reason="requiere los volcados reales de NAND (no versionados)")


@pytest.mark.parametrize("volcado", VOLCADOS, ids=lambda d: d.name)
def test_el_backup_real_tiene_el_formato_y_los_ajustes_pedidos(volcado):
    bk = B.backup_real(volcado)
    assert bk.get(0x0107010E) == b"\x02"             # modo del autodisparador guardado: 02 = sin autodisparador (pedido §7)
    assert bk.get(0x01070900) == b"\x00"             # repetición
    assert bk.get(0x00920020) == b"\x00"             # `k_upm_Backup_read_off_factor` (pedido §3)
    fam = bk.get(0x00280000)
    assert fam is not None and len(fam) == 20 and fam.hex() == "01000101f4071d07030000000000000000000000"
    assert len(bk.get(0x010708FF)) == 4              # periodo del tick: 4 B (el valor varía entre volcados)


@pytest.mark.parametrize("volcado", VOLCADOS, ids=lambda d: d.name)
def test_los_ajustes_del_cfw_estan_a_cero_en_una_camara_de_fabrica(volcado):
    bk = B.backup_real(volcado)
    assert bk.get(0x01070205) == b"\x00"             # Vel. mín. A (Min.SS del CFW)
    assert bk.get(0x0107020E) == b"\x00" and bk.get(0x0107020F) == b"\x00"     # Focus Bracket
