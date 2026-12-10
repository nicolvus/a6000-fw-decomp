"""G22-DIAL-MRPAN — contrato estático de MR y panorámica (sin QEMU, sin cámara).

Comprueba contra los bytes de `viewUnified2.so` 3.21 lo que `dial_contract.py` afirma:
las ramas de MR (1) y panorámica (0x10) de `WrapperSettingUtil::getExposureMode`
(`+0x18e454`), sus consultas hijas y las vistas de disparo que el firmware tiene por modo.
Y fija el hueco medido: el arnés abre siempre `view/STLREC`, así que hoy las dos
posiciones se pintan igual. Informe: `docs/gui/g22-dial-mr-panoramica-contrato.md`.
"""
import hashlib
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts" / "gui" / "harness"))
import dial_contract as dc
import live

BINARIO = RAIZ / dc.RUTA_BINARIO
sin_binario = pytest.mark.skipif(not BINARIO.exists(), reason="viewUnified2.so del fw 3.21 no disponible")


def test_iconos_de_mr_y_panoramica_no_se_confunden():
    """getExposureMode da conjuntos de iconos distintos: 0/1 (MR) frente a 0x10/0x12/0x14 (panorámica)."""
    ejes_mr = {dc.icono_mr(h) for h in (None, 0, 7, 8, 0x30)}
    ejes_pan = {dc.icono_panoramica(h) for h in (None, 0, 0x2B, 0x30, 0x31)}
    assert ejes_mr == {1, 0}
    assert ejes_pan == {0x10, 0x12, 0x14}
    assert not ejes_mr & ejes_pan
    # las condiciones, en números: MR sólo se anula con 7/8 y la panorámica 2D/3D es 0x12/0x14
    assert (dc.icono_mr(7), dc.icono_mr(8), dc.icono_mr(0x2B)) == (0, 0, 1)
    assert (dc.icono_panoramica(0x30), dc.icono_panoramica(0x31), dc.icono_panoramica(0x2B)) == (0x12, 0x14, 0x10)


def test_el_contrato_declara_su_estado_y_no_afirma_la_vista_de_mr():
    """Las posiciones inyectadas no identifican la vista física de la cámara sin medir el productor y el selector."""
    assert set(dc.CONTRATO) == {"MR", "Panorámica"}
    for nombre, c in dc.CONTRATO.items():
        assert c["estado_vista"] in dc.ESTADOS, nombre
        assert c["vista_en_el_arnes"] == dc.VISTA_DEL_ARNES
    assert dc.CONTRATO["MR"]["estado_vista"] == "NO_VERIFICADO"
    assert dc.CONTRATO["MR"]["vista_en_la_camara"] is None
    assert dc.CONTRATO["Panorámica"]["estado_vista"] == "NO_VERIFICADO"
    assert dc.CONTRATO["Panorámica"]["vista_en_la_camara"] is None


@sin_binario
def test_bytes_del_despachador_y_de_los_iconos():
    """`cmp r4,#1` / `cmp r4,#0x10`, los `movs r4,#icono` y los literales de las consultas hijas."""
    b = BINARIO.read_bytes()
    assert b[:4] == b"\x7fELF" and len(b) > 0x400000
    md5 = hashlib.md5(b).hexdigest()  # identifica el build, no protege nada
    if md5 != dc.MD5:
        pytest.skip(f"viewUnified2.so distinto del medido ({md5})")
    for va, esperado, que in dc.BYTES:
        trozo = b[va:va + len(esperado) // 2].hex()
        assert trozo == esperado, f"{va:#x}: {que} (leído {trozo})"


@sin_binario
def test_vistas_de_disparo_del_firmware():
    """`view/STLREC` y las vistas por modo existen en .rodata; panorámica tiene vistas propias y el arnés no las abre."""
    b = BINARIO.read_bytes()
    for nombre, va in dc.VISTAS.items():
        assert b[va:va + len(nombre)] == nombre.encode(), f"{nombre} en {va:#x}"
    fuente = (RAIZ / "scripts" / "gui" / "harness" / "live.py").read_text(encoding="utf-8")
    assert f"OPENVIEW=view/ROOT,{dc.VISTA_DEL_ARNES}" in fuente
    for nombre in (*dc.VISTAS_PANORAMICA, "view/STL_REC_SCN"):
        assert nombre not in fuente, f"el arnés no elige vista por modo: {nombre}"


def test_las_dos_posiciones_siguen_fuera_de_posiciones_modo():
    """Guardia: quitar el NO_VERIFICADO exige cambiar este contrato con la medida en la mano (fila 3 de G22)."""
    estados = [e for _n, e in live.POSICIONES_MODO]
    for pos in (dc.MR, dc.PANORAMICA):
        assert pos not in estados, hex(pos)
    assert dc.MR != dc.PANORAMICA and dc.icono_mr(None) != dc.icono_panoramica(None)
