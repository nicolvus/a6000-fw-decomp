"""G22/G85 filas 6 y 7: contrato del eslabón CAM_INFO (Informations, tipo 1) del enlace BL.

Comprueba `scripts/gui/harness/captura_contract.py` contra `av-cam.bin` 3.21 (no versionado) y
contra las tramas de régimen que hoy reproduce el objetivo emulado. Es offline: no arranca la
VM, no ejecuta firmware y no mide captura.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/gui/harness"))
import captura_contract as C

# `AVCAM_BIN` permite apuntar a la copia local del binario (no versionado) sin duplicarlo.
AVCAM = Path(os.environ.get("AVCAM_BIN", ROOT / "analysis/rea-independent/input/av-cam.bin"))
REGIMEN = ROOT / "scripts/gui/avcam/objetivo_16-50.json"
necesita_firmware = pytest.mark.skipif(not AVCAM.is_file(), reason="falta av-cam.bin (no versionado)")


def _firmware() -> bytes:
    return AVCAM.read_bytes()


@necesita_firmware
def test_los_bytes_y_la_tabla_del_contrato_siguen_en_su_sitio() -> None:
    assert C.verifica(_firmware()) == []


@necesita_firmware
def test_la_tabla_de_descriptores_separa_informacion_del_cuerpo_y_del_objetivo() -> None:
    img = _firmware()
    tabla = img[C.TABLA_DESCRIPTORES - C.BASE : C.TABLA_DESCRIPTORES - C.BASE + C.ENTRADA * C.CLAVES_TABLA]
    e = C.entradas(tabla)
    assert len(e) == C.CLAVES_TABLA - 1
    assert (e[3], e[4]) == ((21, 0), (14, 0))       # el cuerpo manda; el objetivo no contesta
    assert (e[5], e[6]) == ((0, 255), (0, 255))     # el objetivo manda longitud variable
    assert all(e[i][1] for i in C.IDS_OBJETIVO)     # sin `extra` el analizador descarta el ID
    assert all(e[i][1] == 0 for i in C.IDS_CUERPO)      # el objetivo no contesta a la información del cuerpo


def test_la_trama_ida_y_vuelta_cumple_cabecera_longitud_checksum_y_pie() -> None:
    f = C.construye(5, bytes(range(16)), tipo=1, param=0)
    assert len(f) == 16 + C.SOBRECARGA and f[0] == 0xF0 and f[-1] == 0x55
    assert f[1:3] == len(f).to_bytes(2, "little") and f[3] == 1 and f[5] == 5
    assert int.from_bytes(f[-3:-1], "little") == sum(f[1:-3]) & 0xFFFF
    assert C.lee_trama(f) == {"tipo": 1, "param": 0, "ident": 5, "datos": bytes(range(16))}


@pytest.mark.parametrize(
    "rota, motivo",
    [("cabecera", "HEADER_NG"), ("pie", "FOOTER_NG"), ("checksum", "CHECKSUM_NG"), ("longitud", "DATASIZE_NG"), ("tipo", "COMMTYPE_NG")],
)
def test_el_analizador_rechaza_lo_que_no_cumple(rota: str, motivo: str) -> None:
    f = bytearray(C.construye(5, b"\x01\x02\x03", tipo=1))
    if rota == "cabecera":
        f[0] = 0x00
    elif rota == "pie":
        f[-1] = 0x00
    elif rota == "checksum":
        f[-3] ^= 0xFF
    elif rota == "longitud":
        f[1] = (len(f) - 1) & 0xFF
    else:
        f = bytearray(C.construye(5, b"\x01\x02\x03", tipo=0))
    with pytest.raises(C.TramaInvalida, match=motivo):
        C.lee_trama(bytes(f))


def test_un_byte_movido_rompe_el_contrato() -> None:
    img = bytearray(_firmware()) if AVCAM.is_file() else None
    if img is None:
        pytest.skip("falta av-cam.bin (no versionado)")
    direccion = C.PINES[6][0]  # entrada de la espera de CAM_INFO2
    img[direccion - C.BASE] ^= 0xFF
    assert C.verifica(bytes(img)) != []


def test_las_informations_que_reproduce_el_objetivo_emulado_cumplen_el_contrato() -> None:
    if not AVCAM.is_file():
        pytest.skip("falta av-cam.bin (no versionado)")
    tabla = _firmware()[C.TABLA_DESCRIPTORES - C.BASE : C.TABLA_DESCRIPTORES - C.BASE + C.ENTRADA * C.CLAVES_TABLA]
    e = C.entradas(tabla)
    regimen = json.loads(REGIMEN.read_text())["regimen"]
    assert set(map(int, regimen)) == set(C.IDS_OBJETIVO)
    for ident, hexa in regimen.items():
        datos = bytes.fromhex(hexa)
        f = C.construye(int(ident), datos, tipo=C.TIPO_INFORMACION)
        leida = C.lee_trama(f)
        assert leida["ident"] == int(ident) and leida["tipo"] == C.TIPO_INFORMACION and leida["datos"] == datos
        assert len(datos) + 1 <= e[int(ident)][1] <= C.MAX_DATOS  # `extra` = respuesta con ID
