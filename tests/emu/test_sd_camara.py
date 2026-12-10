"""La tarjeta emulada parte de lo que la cámara deja al formatear (C-08, 06-12-2026).

Datos medidos en `analysis/camera-dumps/20261206-sd-formateada`: MBR con firma `55aa`, firma de disco 0,
una sola partición tipo `0x0C` (FAT32 LBA, no activa) en el sector **8192**, el resto del primer MiB a
cero y clúster de 32 KiB; el árbol lo forman AVF_INFO (INP/BNP de 32 MiB), PRIVATE/M4ROOT,
PRIVATE/AVCHD/BDMV, PRIVATE/SONY/SONYCARD.IND, DCIM/10040101 y MP_ROOT/100ANV01.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K

DUMP = RAIZ.parents[1] / "sony-a6000-electronic-shutter/analysis/camera-dumps/20261206-sd-formateada"


def _mbr(imagen: Path) -> dict:
    d = imagen.open("rb").read(512)
    tipo, lba, sectores = d[450], *struct.unpack_from("<II", d, 454)
    return {"firma": d[510:512], "tipo": tipo, "activa": d[446], "lba": lba, "sectores": sectores}


@pytest.mark.skipif(not (DUMP / "sd_primer_MiB.bin").is_file(), reason="falta el volcado de la SD de la cámara")
def test_el_mbr_del_modelo_es_el_de_la_camara():
    camara = _mbr(DUMP / "sd_primer_MiB.bin")
    assert camara["firma"] == b"\x55\xaa" and camara["tipo"] == 0x0C
    assert camara["activa"] == 0 and camara["lba"] == 8192
    assert camara["sectores"] == 62_740_480

    tmp = Path("/tmp/sd-c08.img")
    tmp.unlink(missing_ok=True)
    K.sd_crea(tmp, estado_camara=True)
    modelo = _mbr(tmp)
    for clave in ("firma", "tipo", "activa", "lba"):
        assert modelo[clave] == camara[clave], clave
    # el tamaño es **el de la tarjeta de la cámara**, no 4 GiB (D-04)
    assert modelo["sectores"] == camara["sectores"] == K.SD_CAMARA_PART_SECTORES
    assert tmp.stat().st_size == K.SD_CAMARA_SECTORES * 512
    # el resto del primer MiB, a cero salvo el MBR y el sector de arranque de la FAT (8192)
    primero = tmp.open("rb").read(1 << 20)
    assert primero[512:8192] == b"\x00" * (8192 - 512)
    assert primero[8192 + 512:1 << 20] == b"\x00" * ((1 << 20) - 8192 - 512)


@pytest.mark.skipif(not (DUMP / "contenido").is_dir(), reason="falta el árbol de la SD de la cámara")
def test_la_tarjeta_parte_del_arbol_de_la_camara(tmp_path):
    estado = K.sd_estado_camara()
    assert estado == DUMP / "contenido"
    sd = tmp_path / "sd.img"
    K.sd_crea(sd)
    import subprocess
    lista = subprocess.run(["mdir", "-i", f"{sd}@@{K.SD_OFFSET}", "-/", "-b", "::"],
                           capture_output=True, text=True, check=True).stdout
    for pieza in ("AVF_INFO/AVIN0001.INP", "AVF_INFO/AVIN0001.BNP", "PRIVATE/M4ROOT/MEDIAPRO.XML",
                  "PRIVATE/SONY/SONYCARD.IND", "MP_ROOT/100ANV01", "DCIM/10040101"):
        assert pieza in lista, pieza
    # los tamaños son los de la cámara: INP/BNP de 32 MiB y el PRV de 2 160 512 B
    for ruta, tam in (("AVF_INFO/AVIN0001.INP", 33_554_432), ("AVF_INFO/PRV00001.BIN", 2_160_512)):
        d = subprocess.run(["mtype", "-i", f"{sd}@@{K.SD_OFFSET}", f"::/{ruta}"],
                           capture_output=True, check=True).stdout
        assert len(d) == tam, ruta
    # clúster de 32 KiB: el primer directorio ocupa exactamente eso
    assert (DUMP / "arbol.txt").read_text().splitlines()[0].split()[:2] == ["d", "32768"]


def test_la_tarjeta_es_la_de_la_camara_y_es_dispera(tmp_path):
    """31 374 336 KiB de tarjeta y 31 370 240 de partición, como `/proc/partitions` de la cámara.

    Y el modelo la sirve como **SDHC** (`libInfraMediaCommon+0x10770` clasifica por capacidad: más de
    0x80000000 B → 0x8201, que `libInfraFsys+0x24d14` pasa a **0x8401**), no como SDXC: son 32 127 320 064 B,
    por debajo de 0x800000001. La imagen tiene que quedar dispersa (se borra al acabar cada corrida).
    """
    sd = tmp_path / "sd.img"
    K.sd_crea(sd, estado_camara=False)

    assert sd.stat().st_size == K.SD_CAMARA_SECTORES * 512 == 32_127_320_064
    assert K.SD_CAMARA_SECTORES // 2 == 31_374_336          # mmca10, en KiB
    assert K.SD_CAMARA_PART_SECTORES // 2 == 31_370_240     # mmca10p1, en KiB

    mbr = _mbr(sd)
    assert mbr["tipo"] == 0x0C and mbr["lba"] == 8192
    assert mbr["sectores"] == K.SD_CAMARA_PART_SECTORES

    bpbs = sd.open("rb").read(8192 * 512 + 512)[8192 * 512:]
    assert bpbs[82:90] == b"FAT32   "
    assert struct.unpack_from("<I", bpbs, 32)[0] == K.SD_CAMARA_PART_SECTORES

    # la clase que calcula el invitado con la capacidad medida
    capacidad = sd.stat().st_size
    assert capacidad > 0x8000_0000
    clase = 0x8401 if capacidad <= 0x8_0000_0000 else 0x8402
    assert clase == 0x8401

    # dispersa: solo cabeceras, FAT y (aquí) nada más
    import os
    assert os.stat(sd).st_blocks * 512 < 100 * 1024 * 1024


def test_la_tarjeta_no_trae_fotos_del_volcado_y_la_nueva_se_ve(tmp_path):
    """La tarjeta del modelo es la **recién formateada**: sin las fotos del volcado de C-08.

    El volcado de la cámara trae `DCIM/10040101/DSC04308.JPG` (una foto del usuario) y el invitado se
    pasaba ~64 s decodificándola para su índice (`zma0: job #N`), además de reutilizar su nombre. Una
    tarjeta formateada no tiene fotos: `sd_crea` deja el árbol y borra los JPEG del volcado.
    """
    import subprocess

    sd = tmp_path / "sd.img"
    K.sd_crea(sd)
    antes = K.sd_fotos(sd)
    assert antes == {}, antes                                   # sin fotos del volcado
    assert K.sd_nuevas(antes, K.sd_fotos(sd)) == []

    # la foto del invitado: nombre nuevo y contenido nuevo
    jpg = tmp_path / "nueva.jpg"
    jpg.write_bytes(b"\xff\xd8" + b"\x00" * 4094 + b"\xff\xd9")
    subprocess.run(["mcopy", "-o", "-i", f"{sd}@@{K.SD_OFFSET}", str(jpg),
                    "::/DCIM/10040101/DSC03046.JPG"], check=True)
    despues = K.sd_fotos(sd)
    assert K.sd_nuevas(antes, despues) == ["DCIM/10040101/DSC03046.JPG"]
    # y sobrescribir con el mismo nombre y tamaño también se ve (contenido distinto)
    jpg.write_bytes(b"\xff\xd8" + b"\x11" * 4094 + b"\xff\xd9")
    subprocess.run(["mcopy", "-o", "-i", f"{sd}@@{K.SD_OFFSET}", str(jpg),
                    "::/DCIM/10040101/DSC03046.JPG"], check=True)
    assert K.sd_nuevas(despues, K.sd_fotos(sd)) == ["DCIM/10040101/DSC03046.JPG"]


def test_una_foto_en_medio_segundo_no_cuenta():
    """El JPEG lo codifica el invitado: una foto en 0,51 s era el fichero que ya traía la tarjeta."""
    assert not K.foto_valida([], 30.0)
    assert not K.foto_valida(["DCIM/10040101/DSC04308.JPG"], 0.51)
    assert K.foto_valida(["DCIM/10040101/DSC03046.JPG"], 3.2)
    assert K.FOTO_MINIMO_S >= 1.0
