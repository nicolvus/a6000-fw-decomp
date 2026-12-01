"""EMU-WBI-100 tema 29 (encargo «TEMA 32») — la cadena «LC start.» de av-cam.

Comprueba, con bytes y capturas que ya están en el repositorio:

1. La cadena `"LC start. "` existe **una sola vez** en `av-cam.bin`, en el fichero
   0x766727 ⇒ VA 0x43CA3727 con el convenio del repo, y **no tiene ninguna
   referencia absoluta** en la imagen (ni `u32`, ni `movw/movt`, ni desplazamiento
   de 16 bits): el que la imprime llega por dirección calculada. Es el motivo de
   que no se pueda citar la función por xref estática.
2. Quién fabrica el mensaje que acaba en factor 19: el *getter* de av-cam
   `0x43B5CC3A` copia `registro[0x72]` al byte 0 y `u16 registro[0x70]` a los
   bytes 2..3 de la respuesta síncrona `0x2802DF`; el emisor asíncrono
   `0x43989F08` manda los mismos dos campos por `0x2802E0`; y el decodificador
   `0x43989EC8` llena ese registro con `(src[0x29] << 8) | src[0x2A]` y pone el
   byte de validez a 1.
3. El síntoma medido: la cámara imprime `LC start.` y 89 ms después
   `add_off_factor: 0x13`; el emulador imprime `LC start.` y **ningún**
   `add_off_factor`.
4. El parche `scripts/emu/maquina/132-lc-start.patch` (ventana de código previo
   del sub-micro) está en `orden.txt` y aplica.
"""

from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
PARCHE = RAIZ / "scripts/emu/maquina/132-lc-start.patch"
ORDEN = RAIZ / "scripts/emu/maquina/orden.txt"
INFORME = RAIZ / "reports/emu-wbi-100/tema-29-lc-start.md"
BT_CAMARA = RAIZ / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt"
BT_EMULADOR = RAIZ / "analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/bt.txt"

BASE = 0x43541000          # convenio del repo para av-cam.bin
CADENA = b"LC start. "
FICHERO = 0x766727
VA = BASE + FICHERO        # 0x43CA3727
GETTER = 0x43B5CC3A        # av-cam: rellena la respuesta 0x2802DF
EMISOR_ASYNC = 0x43989F08  # av-cam: emite 0x2802E0
DECODER = 0x43989EC8       # av-cam: registro[0x70]/[0x72] desde la trama
SYNC_HANDLER = 0x4398CA74  # av-cam: responde 0x2802DF
POOL_SYNC = 0x4398CA98     # .word 0x000280DF


def _avcam() -> bytes:
    if not AVCAM.is_file():
        pytest.skip("falta analysis/rea-independent/input/av-cam.bin")
    return AVCAM.read_bytes()


def _palabras(datos: bytes, va: int, n: int) -> list[int]:
    return list(struct.unpack_from("<%dI" % q, datos, va - BASE)) if (q := n // 4) else []


def test_cadena_unica_y_direccion() -> None:
    """VERIFICADO EN BYTES: una sola aparición, en 0x766727 ⇒ 0x43CA3727."""
    datos = _avcam()
    posiciones = []
    desde = 0
    while (j := datos.find(CADENA, desde)) >= 0:
        posiciones.append(j)
        desde = j + 1
    assert posiciones == [FICHERO], posiciones
    assert datos[FICHERO + len(CADENA)] == 0x00
    assert VA == 0x43CA3727


def test_sin_referencia_absoluta() -> None:
    """La cadena no se referencia por puntero: hay que buscarla en el código."""
    datos = _avcam()
    assert datos.find(struct.pack("<I", VA)) < 0
    assert datos.find(struct.pack("<H", VA & 0xFFFF)) < 0
    # ni un movw/movt con las dos mitades de la dirección
    for mitad in (0x43CA, 0x3727):
        i = (mitad >> 11) & 1
        imm4 = (mitad >> 12) & 0xF
        imm3 = (mitad >> 8) & 0x7
        imm8 = mitad & 0xFF
        for base_op in (0xF240, 0xF2C0):
            hw1 = base_op | (i << 10) | imm4
            for rd in range(16):
                hw2 = (imm3 << 12) | (rd << 8) | imm8
                assert datos.find(struct.pack("<HH", hw1, hw2)) < 0


def test_getter_respuesta_2802df() -> None:
    """VERIFICADO EN BYTES: `[0] = registro[0x72]`, `[2..3] = u16 registro[0x70]`."""
    datos = _avcam()
    # push ; mov r4,r0 ; bl 0x4398c950 ; ldrb.w r3,[r0,#0x72] ; strb r3,[r4] ;
    # ldrh.w r0,[r0,#0x70] ; strh r0,[r4,#2]
    esperado = bytes.fromhex("10b504462ff687fe90f872302370b0f870006080")
    assert datos[GETTER - BASE:GETTER - BASE + len(esperado)] == esperado


def test_emisor_asincrono_2802e0() -> None:
    """El emisor asíncrono publica los mismos dos campos por 0x2802E0."""
    datos = _avcam()
    assert struct.unpack_from("<I", datos, 0x43989FAC - BASE)[0] == 0x2802E0
    # strh r3,[r5,#2] y strb r3,[r5]  dentro de 0x43989F08..0x43989FAA
    trozo = datos[EMISOR_ASYNC - BASE:EMISOR_ASYNC - BASE + 0xA2]
    assert bytes.fromhex("2b80") in trozo       # strh r3,[r5,#2]
    assert bytes.fromhex("2b70") in trozo       # strb r3,[r5]


def test_decodificador_del_registro() -> None:
    """`registro[0x70] = (src[0x29] << 8) | src[0x2A]` y validez a 1."""
    datos = _avcam()
    # ldrb.w r2,[r0,#0x2a] ; ldrb.w r3,[r0,#0x29] ; orr.w r3,r3,r2,lsl #8 ;
    # strh.w r3,[r1,#0x70] ; movs r3,#1 ; strb.w r3,[r1,#0x72]
    esperado = bytes.fromhex("08b590f82a2090f8293043ea0223a1f87030012381f87230")
    assert datos[DECODER - BASE:DECODER - BASE + len(esperado)] == esperado


def test_manejador_sincrono_y_su_pool() -> None:
    """El manejador síncrono carga el id 0x2802DF del pool y llama al getter."""
    datos = _avcam()
    assert struct.unpack_from("<I", datos, POOL_SYNC - BASE)[0] == 0x2802DF
    # bl #GETTER dentro de SYNC_HANDLER..+0x24
    trozo = datos[SYNC_HANDLER - BASE:SYNC_HANDLER - BASE + 0x24]
    encontrado = False
    for off in range(0, len(trozo) - 1, 2):
        h1 = struct.unpack_from("<H", trozo, off)[0]
        if (h1 & 0xF800) == 0xF000:
            h2 = struct.unpack_from("<H", trozo, off + 2)[0]
            s = ((h1 & 0x7FF) << 12) | ((h2 & 0x7FF) << 1)
            if ((SYNC_HANDLER + off + 4 + s) & 0xFFFFFFFF) == GETTER:
                encontrado = True
    assert encontrado


def test_camara_y_emulador() -> None:
    """Síntoma: misma marca, distinto factor. La cámara lo escribe; el emulador no."""
    if not BT_CAMARA.is_file() or not BT_EMULADOR.is_file():
        pytest.skip("faltan los anillos de boottime")
    camara = BT_CAMARA.read_text(encoding="utf-8", errors="replace").splitlines()
    emulador = BT_EMULADOR.read_text(encoding="utf-8", errors="replace").splitlines()
    lineas_c = [i for i, t in enumerate(camara) if "LC start." in t]
    assert lineas_c and "act_cmp: 155" in camara[lineas_c[0] - 1]
    assert "add_off_factor: 0x13" in camara[lineas_c[0] + 1]
    assert any("LC start." in t for t in emulador)
    assert not [t for t in emulador if "add_off_factor" in t]


def test_parche_en_orden_y_aplica() -> None:
    """El parche está una vez en orden.txt y aplica sobre el árbol del arnés."""
    assert PARCHE.is_file()
    texto = PARCHE.read_text(encoding="utf-8")
    assert texto.count("A6K_LC_PRECODE") >= 2
    assert "out[0x3a] = s->lc_precode & 0xff" in texto
    assert "out[0x3b] = (s->lc_precode >> 8) & 0xff" in texto
    assert texto.count("lc_pre_left = s->lc_pre_n") >= 2
    assert re.search(r"^a6k_wbi_boot", texto) is None  # solo contexto, no cabecera
    nombres = [l.strip() for l in ORDEN.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    assert nombres.count(PARCHE.name) == 1
    assert nombres[-1] == PARCHE.name
    completo = os.environ.get("A6000_COMPLETO", "")
    fuente = Path(completo) / "a6000-qemu/qemu/hw/arm/sony_a6000.c" if completo else None
    if not fuente or not fuente.is_file():
        pytest.skip("sin A6000_COMPLETO: no se comprueba la aplicación real")
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / "ag29-patch-check"
    if tmp.exists():
        shutil.rmtree(tmp)
    (tmp / "qemu/hw/arm").mkdir(parents=True)
    shutil.copy(fuente, tmp / "qemu/hw/arm/sony_a6000.c")
    r = subprocess.run(["patch", "-p1", "--dry-run", "-s", "-i", str(PARCHE)], cwd=tmp, capture_output=True, text=True, check=False)
    shutil.rmtree(tmp, ignore_errors=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_informe() -> None:
    """El informe cita la cadena completa y separa causa de síntoma."""
    if not INFORME.is_file():
        pytest.fail("falta reports/emu-wbi-100/tema-29-lc-start.md")
    t = INFORME.read_text(encoding="utf-8")
    for trozo in ("0x766727", "0x43CA3727", "0x2802DF", "0x2802E0", "OFF_BY_BOX_THERMAL", "síntoma", "causa"):
        assert trozo in t, trozo
