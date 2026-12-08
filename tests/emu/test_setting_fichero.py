"""`/setting` por fichero: por qué el 0x640000 no está en la NAND del modelo, y cómo se lee (D-25).

La cámara monta `nflasha2` (13 MiB, FAT12) y la tabla BOS la pone en `0x00640000`
(`partinf.conf:16-17`, `0x00640000,0x00D00000`). En la NAND del **modelo** no está ahí: el fichero es
el chip (`184`), `DATA(512 MiB) + XTRA(2 MiB) + BMAP(32 KiB)`, página en `(blk·64 + pg)·2048` y bloque
físico `2·par + plano`, y el reparto lógico→físico es la lista de tuplas del invitado. Medido en
`runs/esc184/escalera.nand`, el sector de arranque de `nflasha2` de la cámara (los mismos 64 B) está
en `0x14440000` = bloque 2594, y de los 26 624 sectores del volumen solo 10 007 caen en el mismo
desplazamiento: el volumen está repartido. Por eso `mcopy` de la FAT cruda da un `Backup.bin` del
tamaño correcto **sin** `BK4`.

Se prueba aquí lo que no necesita QEMU (la constante contra la tabla de la cámara, mtools sobre un
volumen extraído y que el camino del invitado es el que se usa). La corrida real va opt-in porque
arranca QEMU: `A6K_SETTING=1 pytest tests/emu/test_setting_fichero.py`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K

PARTINF = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0300_partconf/partinf.conf")


def test_el_tamano_es_el_de_la_particion_de_la_camara():
    """13 MiB: lo dice la tabla de particiones de la cámara, no el arnés."""
    assert K.SETTING_BYTES == 0x00D00000
    if not PARTINF.exists():
        pytest.skip("falta partinf.conf del 3.21 (firmware no versionado)")
    texto = PARTINF.read_text(errors="replace")
    filas = [ln.strip() for ln in texto.splitlines() if ln.strip().startswith("0x00640000")]
    assert filas, "la tabla de la cámara ya no pone nflasha2 en 0x00640000"
    inicio, tam = [int(x, 16) for x in filas[0].split(",")[:2]]
    assert inicio == 0x00640000 and tam == K.SETTING_BYTES


def test_el_fichero_del_modelo_es_el_chip_no_el_volcado_logico():
    """El desplazamiento sale del reparto del chip: página `(blk·64+pg)·2048`, bloque `2·par+plano`."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    assert "0x14440000" in fuente and "0x12D00000" in fuente
    assert "mumin_map_tulist" in fuente
    assert K.SETTING_BYTES % 512 == 0 and (K.SETTING_BYTES // 2048) % 64 == 0


def test_se_lee_y_escribe_por_el_invitado(tmp_path):
    """El anfitrión no puede recorrer la FAT: saca el volumen y lo vuelve a meter con `a6kcopy`."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    for nombre in ("def setting_volumen(", "def setting_lee(", "def setting_escribe("):
        assert nombre in fuente
    assert "a6kcopy -f2p /dev/nflasha2" in fuente        # leer
    assert "a6kcopy 0x40000000 auto /dev/nflasha2" in fuente   # escribir (ventana provision=)
    assert 'cp", "--reflink=auto"' in fuente             # nunca sobre la NAND que se le pasa


def test_mtools_lee_un_volumen_extraido(tmp_path):
    """`mcopy`/`mdir` sobre el volumen tal cual (es una FAT12 normal una vez extraído)."""
    if not (shutil.which("mformat") and shutil.which("mcopy")):
        pytest.skip("faltan mtools")
    img = tmp_path / "vol.img"
    img.write_bytes(b"\0" * (1024 * 1024))
    subprocess.run(["mformat", "-i", str(img), "-T", "2048", "::"], check=True, capture_output=True)
    f = tmp_path / "Backup.bin"
    f.write_bytes(b"BK4" + bytes(100))
    K._mtools(img, "mcopy", str(f), "::/Backup.bin")
    out = tmp_path / "leido.bin"
    K._mtools(img, "mcopy", "::/Backup.bin", str(out))
    assert out.read_bytes() == f.read_bytes()
    assert "BACKUP   BIN" in K._mtools(img, "mdir", "::/")


@pytest.mark.skipif(os.environ.get("A6K_SETTING") != "1",
                    reason="arranca QEMU (~1 min por operación): A6K_SETTING=1")
def test_lee_y_reescribe_el_backup_de_una_copia():
    """Ida y vuelta real sobre una copia de la maestra: se lee `Backup.bin` y se vuelve a dejar.

    La copia (539 MB) va a una carpeta temporal **dentro de `$A6000_COMPLETO`**: ahí el `reflink` no
    ocupa nada; en `/tmp` (tmpfs de 7,7 GiB) la corrida anterior llenó el disco.
    """
    tmp_path = Path(tempfile.mkdtemp(dir=K.MAQ, prefix="d25-"))
    nand = tmp_path / "copia.nand"
    subprocess.run(["cp", "--reflink=auto", str(K.nand_sellada()), str(nand)], check=True)
    datos = K.setting_lee(nand, "Backup.bin")
    assert len(datos) > 0x1000
    assert b"BK4" in datos[:0x100], "el Backup no es la imagen BK4: no se lee el volumen de verdad"
    r = K.setting_escribe(nand, datos, "Backup.bin", salida=tmp_path / "escrito.nand")
    assert r["igual"] is True, r
    # y un cambio se ve al releer
    cambiado = bytearray(datos)
    cambiado[0x30] ^= 0xFF
    r2 = K.setting_escribe(nand, bytes(cambiado), "Backup.bin", salida=tmp_path / "cambiado.nand")
    otro = K.setting_lee(tmp_path / "cambiado.nand", "Backup.bin")
    assert otro[0x30] != datos[0x30] and len(otro) == len(datos)
    assert r2["igual"] is True
    shutil.rmtree(tmp_path, ignore_errors=True)
