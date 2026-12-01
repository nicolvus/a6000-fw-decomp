"""EMU-WBI-100 tema 52 — ¿qué estado de la WBI decide despachar «Liro Start»?

Acompaña a `reports/emu-wbi-100/tema-52-despacho-liro.md`. Sin cámara y sin QEMU:

1. **El despacho está en `liro.ko`** (`tsk_thread_helper` 0x23d0): llama a la entrada de la fila
   (`ldr r3,[r4,#0x4c]` / `ldr r0,[r4,#0x48]` / `blx r3`, 0x247c) cuando `os_prepare_schedule` deja
   esa fila como corriente para su id; los tres campos que mira son `+0x00` (estado), `+0x08` (0x10
   al dormir) y `+0x8C` (activación pendiente).
2. **No hay palabra del sellado que lo habilite**: en las dos WBI las 113 filas de la tabla
   `0x43FD144C` están en el mismo estado (`+0x00`=2, `+0x08`=0x10, `+0x8C`=0) y sólo cambian las
   palabras que mueve el *allocator*.
3. **Lo único que separa un sellado del PC de uno de la cámara** son 16 celdas de sesión
   (`0x43FB0314 + 0x1020·i` y `0x4402E214 + 0x1020·i`): cero en la 4.11 de la cámara, ids
   `0x14…0x1B` con cuenta 1 en todos los sellados del PC (4.19, 4.20). Pero el emulador despacha
   igual con la WBI genuina de la cámara, así que esa palabra **no** es la que decide.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts" / "wbi")]

LIRO = RAIZ / "analysis/camera-extract/usr/kmod/liro.ko"
WBI_411 = RAIZ / "analysis/camera-dumps/20261128-411-wbi1"
WBI_420 = RAIZ / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"
PARCHE = RAIZ / "scripts/emu/maquina/experimental/152-avcam-despacho-sonda.patch"
BT_420 = RAIZ / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.txt"
BT_411 = RAIZ / "analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt"

TABLA, FILA, N_FILAS, LO = 0x43FD144C, 0x9C, 113, 0x43F430D9      # cp_backup arranca en 0x43F430D9
FILA_LIRO_START = TABLA + 55 * FILA                              # 0x43FD35D0, id 0x41
F_ESTADO, F_TST, F_ACT, F_ID = 0x00, 0x08, 0x8C, 0x18
CELDAS = [0x43FB0314 + 0x1020 * i for i in range(8)] + [0x4402E214 + 0x1020 * i for i in range(8)]
IDS_PC = (0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B)
NUCLEO_LIRO = 0x3F416000


def _faltan(*rutas: Path) -> None:
    for r in rutas:
        if not r.exists():
            pytest.skip(f"falta {r.relative_to(RAIZ)}")


# ---------------------------------------------------------------- 1. la puerta del despacho
def test_tsk_thread_helper_llama_a_la_entrada_de_la_fila():
    """La entrada de la fila se llama con `blx r3` y sus dos cargas son `+0x4c`/`+0x48`."""
    _faltan(LIRO)
    text = LIRO.read_bytes()[0x34:0x34 + 0x8160]          # .text del .ko (offset y tamaño del ELF)
    assert struct.unpack_from("<I", text, 0x247C)[0] == 0xE594304C     # ldr r3,[r4,#0x4c]
    assert struct.unpack_from("<I", text, 0x2480)[0] == 0xE5940048     # ldr r0,[r4,#0x48]
    assert struct.unpack_from("<I", text, 0x2484)[0] == 0xE12FFF33     # blx r3
    assert struct.unpack_from("<I", text, 0x24EC)[0] == 0xE594608C     # ldr r6,[r4,#0x8c]
    assert struct.unpack_from("<I", text, 0x24E0)[0] == 0xE3A03010     # mov r3,#16 (dormida)
    assert struct.unpack_from("<I", text, 0x24E4)[0] == 0xE5843008     # str r3,[r4,#0x8] (16)


# ---------------------------------------------------------------- 2. las dos WBI, en bytes
@pytest.fixture(scope="module")
def wbis(tmp_path_factory):
    """Por WBI: (fila de «Liro Start», las 16 celdas). Se carga `cp_backup` con sus tablas."""
    _faltan(WBI_411, WBI_420)
    import audita_wbi as A  # type: ignore[import-not-found]
    import diff_ram as D  # type: ignore[import-not-found]

    tmp = tmp_path_factory.mktemp("t52")
    out = {}
    for spec, nombre in ((WBI_411, "411"), (WBI_420, "420")):
        sub = tmp / nombre
        sub.mkdir()
        datos, etiqueta = D.carga(spec, sub)
        im = D.Imagen(datos, etiqueta, sub)
        cp = A.liro(im.r, im.z)["cp_backup"]["_datos"]
        del datos, im
        o = FILA_LIRO_START - LO
        out[nombre] = {
            "id": struct.unpack_from("<I", cp, o + F_ID)[0],
            "fila": tuple(struct.unpack_from("<I", cp, o + f)[0] for f in (F_ESTADO, F_TST, F_ACT)),
            "celdas": [struct.unpack_from("<I", cp, c - LO)[0] for c in CELDAS],
            "filas": [tuple(struct.unpack_from("<I", cp, TABLA + i * FILA - LO + f)[0]
                            for f in (F_ESTADO, F_TST, F_ACT)) for i in range(N_FILAS)],
        }
    return out


def test_la_fila_de_liro_start_esta_igual_en_las_dos_wbi(wbis):
    a, b = wbis["411"], wbis["420"]
    assert a["id"] == b["id"] == 0x41
    assert a["fila"] == b["fila"] == (2, 0x10, 0)          # dormida, sin activación pendiente
    assert a["filas"] == b["filas"]
    assert len(a["filas"]) == N_FILAS and set(a["filas"]) == {(2, 0x10, 0)}


def test_las_16_celdas_de_sesion_solo_estan_en_los_sellados_del_pc(wbis):
    assert wbis["411"]["celdas"] == [0] * 16
    # dos copias de la misma lista de ids de tarea (el orden lo fija el sellado, no se impone)
    assert tuple(sorted(wbis["420"]["celdas"][:8])) == IDS_PC
    assert wbis["420"]["celdas"][:8] == wbis["420"]["celdas"][8:]
    assert all(wbis["420"]["celdas"])


# ---------------------------------------------------------------- 3. las capturas de la cámara
def test_la_camara_4_11_no_despacha_el_lc_y_la_4_20_si():
    _faltan(BT_411, BT_420)
    assert b"LC start." not in BT_411.read_bytes()        # 4.11: 0 marcas en su anillo
    assert b"LC start." in BT_420.read_bytes()            # 4.20: lo imprime al activar la app


def test_el_parche_152_es_solo_lectura_y_opt_in():
    _faltan(PARCHE)
    texto = PARCHE.read_text()
    assert 'getenv("A6K_AVCAM_INST")' in texto
    assert "address_space_write" not in texto and "ldl_le_phys" in texto
    assert NUCLEO_LIRO and "0x83FD35D0" in texto          # la fila 0x41, por su PA
