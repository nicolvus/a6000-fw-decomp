"""Tema 27 de EMU-WBI-100: cerrar los huecos de NAND que dejó el tema 14.

Todo sale de bytes que están en disco, ninguna prueba toca la cámara:

* bloques malos de fábrica: `analysis/camera-dumps/20261103-swd-nflasha0-clave/
  sram_c0000000_64k.bin` y `20261108-swd-344a/esram-0xc0000000.bin` (+0xC00), y la
  SRAM del ARM7 `regiones-20261020/arm7sram_0x0_0x4000.bin` (+0x3F0C),
* `nflasha23` de la cámara: `nand-20261020/dev_nflasha23.bin` (contenedor PMHOME),
* tabla de particiones y `/setting`: `nand-20261020/dev_nflasha.bin` y `dev_nflasha2.bin`,
* `nand.ko` de la cámara (`muminblk_request`, el BUG de la línea 185).

La prueba que arranca QEMU solo corre con `A6000_EMU_RUN=1`.
"""

from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SYS = str(ROOT / "scripts/emu/maquina")
if SYS not in sys.path:
    sys.path.insert(0, SYS)

import mknand_synth as M  # type: ignore[import-not-found]

DUMP = ROOT / "analysis/camera-dumps/nand-20261020"
CAM_NAND = DUMP / "dev_nflasha.bin"
CAM_SETTING = DUMP / "dev_nflasha2.bin"
CAM_PMBP = DUMP / "dev_nflasha23.bin"
ESRAM = ROOT / "analysis/camera-dumps/20261108-swd-344a/esram-0xc0000000.bin"
ESRAM_03 = ROOT / "analysis/camera-dumps/20261103-swd-nflasha0-clave/sram_c0000000_64k.bin"
ARM7 = ROOT / "analysis/camera-dumps/regiones-20261020/arm7sram_0x0_0x4000.bin"
NAND_KO = ROOT / "analysis/camera-extract/rootfs/kmod/nand.ko"
FW = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked"   # raíz del actualizador
PARPATCH = ROOT / "scripts/emu/maquina/127-nand-huecos.patch"

falta = [p for p in (CAM_NAND, CAM_SETTING, CAM_PMBP, ESRAM, ESRAM_03, ARM7, NAND_KO)
         if not p.exists()]
sin_firmware = not (FW / M.PMBP_TREE).is_dir()


# ------------------------------------------------------- bloques malos (IBB)

def test_bloques_malos_de_fabrica_estan_en_la_esram_de_la_camara() -> None:
    """La lista real de bloques malos, en las dos lecturas SWD de la eSRAM."""
    if falta:
        pytest.skip(f"faltan volcados: {falta}")
    esperado = bytes([0, 0, 1, 0, 2, 0, 3, 0, 4, 0, 5, 0, 0xFF, 0xFF])
    for dump in (ESRAM, ESRAM_03):
        leido = dump.read_bytes()[0xC00:0xC0E]
        assert leido == esperado, f"{dump.name}: {leido.hex()}"


def test_el_arm7_cuenta_seis_bloques_malos() -> None:
    """SRAM del ARM7 +0x3F00: {0, 0xC0000C00, 6, 1, ...}, el 6 es el número de entradas."""
    if falta:
        pytest.skip("faltan volcados")
    cabecera = ARM7.read_bytes()[0x3F00:0x3F10]
    assert cabecera[0x04:0x08] == struct.pack("<I", 0xC0000C00)     # puntero a la lista
    assert struct.unpack_from("<I", cabecera, 0x08)[0] == 6          # entradas
    lista = ESRAM.read_bytes()[0xC00:0xC00 + 2 * 7]
    assert struct.unpack("<7H", lista) == (0, 1, 2, 3, 4, 5, 0xFFFF)


def test_mknand_synth_y_el_parche_127_usan_esa_lista() -> None:
    """El generador y el modelo llevan los mismos seis bloques que la cámara."""
    if falta:
        pytest.skip("faltan volcados")
    assert M.BAD_BLOCKS == (0, 1, 2, 3, 4, 5)
    texto = PARPATCH.read_text()
    encontrado = re.search(r"bad_pblks_fabrica\[\]\s*=\s*\{([^}]*)\}", texto)
    assert encontrado, "el parche 127 no declara bad_pblks_fabrica"
    lista = tuple(int(v, 0) for v in encontrado.group(1).split(","))
    assert lista == M.BAD_BLOCKS


# --------------------------------------------------- nflasha23: contenedor PMHOME

def test_cabecera_y_geometria_del_contenedor_son_las_de_la_camara() -> None:
    """Cabecera de 512 B, VBR interior y etiqueta, byte a byte contra el volcado."""
    if falta:
        pytest.skip("faltan volcados")
    cam = CAM_PMBP.read_bytes()
    assert M.pmbp_header() == cam[0:512]
    assert M.pmbp_header()[0x1C0:0x1CC] == bytes.fromhex("02000120200001000000ff07")
    assert M.pmbp_bpb(2047) == cam[0x200:0x400]
    assert cam[0x200:0x203] == b"\xe9\x00\x00"          # salto, sin nombre OEM
    assert struct.unpack_from("<I", cam, 0x200 + 39)[0] == 0   # serial 0
    assert cam[0x1000:0x100B] == M.PMBP_LABEL


def test_pmbp_reproduce_el_contenedor_de_la_camara() -> None:
    """Solo difieren los restos que quedan dentro del último cluster (historia)."""
    if falta or sin_firmware:
        pytest.skip("faltan volcados o el actualizador")
    cam = CAM_PMBP.read_bytes()
    imagen, notas = M.pmbp_partition(FW, 0x100000, CAM_PMBP)
    assert notas == ["INFO/REGISTER.URL"]
    distintos = [i for i in range(len(cam)) if imagen[i] != cam[i]]
    # tres regiones, todas dentro del último cluster de un fichero
    assert len(distintos) == 883
    assert distintos[0] == 0x503B and distintos[-1] == 0xB51FF
    tramos = [(0x503B, 0x51FF), (0xB13C7, 0xB13FF), (0xB508B, 0xB51FF)]
    assert all(any(a <= i <= b for a, b in tramos) for i in distintos)


def test_pmbp_sin_los_ficheros_por_unidad_no_los_inventa() -> None:
    """Sin --pmbp-dump el contenedor es el del actualizador: INFO/ vacío."""
    if falta or sin_firmware:
        pytest.skip("faltan volcados o el actualizador")
    imagen, notas = M.pmbp_partition(FW, 0x100000)
    assert notas == []
    ficheros = M.fat_files(imagen, M.PMBP_SECTOR)
    assert "INFO/REGISTER.URL" not in ficheros
    assert len(ficheros) == 22                      # FOR_MAC, FOR_WIN y 20 licencias
    assert M.fat_files(CAM_PMBP.read_bytes(), M.PMBP_SECTOR).keys() - ficheros.keys() == {
        "INFO/REGISTER.URL"}


# ------------------------------------------------------- tabla de particiones

def test_tabla_de_particiones_identica_a_la_camara() -> None:
    if not CAM_NAND.exists() or sin_firmware:
        pytest.skip("faltan volcados o el actualizador")
    filas = M.partitions(FW)
    assert len(filas) == 30
    assert M.table_sector(filas) == CAM_NAND.read_bytes()[:512]


# ------------------------------------------------------------- /setting entero

def _wbi() -> M.Wbi:
    for base in (os.environ.get("A6000_COMPLETO"), ""):
        for ruta in ([Path(base) / "a6000-qemu"] if base else []) + [
                Path.home() / ".cache/a6000-emu/completo/a6000-qemu"]:
            if (ruta / "data/wbi/ram.bin").is_file():
                return M.Wbi(ruta / "data/wbi")
    pytest.skip("hace falta el árbol del emulador (data/wbi de tools/mkdata.py)")


def test_setting_dump_de_punta_a_punta() -> None:
    """/setting con el volcado de la cámara: los ficheros por unidad y su hueco."""
    if falta or sin_firmware:
        pytest.skip("faltan volcados o el actualizador")
    imagen, notas = M.setting_partition(FW, 0x00D00000, "CX77500_UC2", _wbi(),
                                        CAM_SETTING)
    assert M.setting_usage(imagen) == (830, 497, 333)
    ficheros = M.fat_files(imagen)
    for esperado in ("updater/dat4", "psd.bin", "facerec7.bin", ".etools", ".hasp"):
        assert esperado in ficheros, f"falta {esperado}"
    assert ficheros["updater/dat4"] == b"\x21\x03"          # 0x0321 = 3.21 instalada
    cam = M.fat_files(CAM_SETTING.read_bytes())
    # la cámara borró first_ssboot después de instalar: eso es el cluster de diferencia
    assert set(ficheros) - set(cam) == {"first_ssboot"}
    assert set(cam) - set(ficheros) == set()
    assert M.setting_usage(CAM_SETTING.read_bytes()) == (830, 496, 334)
    assert notas


# --------------------------------------------------------------- -65537 (MuMin)

def test_65537_es_el_fallo_de_dispositivo_en_muminblk_request() -> None:
    """`mvn r3, #0x10000` = 0xFFFEFFFF comparado con el retorno, y BUG si coincide."""
    if not NAND_KO.exists():
        pytest.skip("falta nand.ko")
    from elftools.elf.elffile import ELFFile
    from elftools.elf.sections import SymbolTableSection

    with NAND_KO.open("rb") as f:
        elf = ELFFile(f)
        symtab = elf.get_section_by_name(".symtab")
        texto_sec = elf.get_section_by_name(".text")
        assert isinstance(symtab, SymbolTableSection) and texto_sec is not None
        sym = next(s for s in symtab.iter_symbols() if s.name == "muminblk_request")
        base, size = sym["st_value"], sym["st_size"]
        todo = texto_sec.data()
        texto = todo[base:base + size]
    assert texto[0x214:0x218] == bytes.fromhex("0138e0e3")   # mvn r3, #0x10000
    assert texto[0x218:0x21C] == bytes.fromhex("030055e1")   # cmp r5, r3
    assert texto[0x21C:0x220] == bytes.fromhex("0200001a")   # bne (fuera de -65537)
    assert texto[0x224:0x228] == bytes.fromhex("b910a0e3")   # mov r1, #0xb9 (185)
    assert texto[0x228:0x22C] == bytes.fromhex("feffffeb")   # bl __bug
    # y el mismo módulo lleva la familia de códigos de MuMin 0xFFFE...
    for codigo in (0xFFFEFFFB, 0xFFFEFFFC, 0xFFFEFFFD, 0xFFFEFFFE):
        assert struct.pack("<I", codigo) in todo, f"falta {codigo:#010x}"


@pytest.mark.skipif(os.environ.get("A6000_EMU_RUN") != "1",
                    reason="arranca QEMU: A6000_EMU_RUN=1")
def test_65537_reproducido_en_el_emulador(tmp_path: Path) -> None:
    """Con el ARM7 devolviendo 31 en una escritura tras el montaje: -65537 y BUG."""
    base = Path(os.environ.get("A6000_COMPLETO",
                               Path.home() / ".cache/a6000-emu/completo")) / "a6000-qemu"
    qemu = base / "qemu/build/qemu-system-arm"
    kernel = (base / "firmware/unpacked/firmware.tar_unpacked/0700_part_image/dev/"
                     "nflasha3_unpacked_unpacked/vmlinux.bin")
    if not (qemu.is_file() and kernel.is_file() and (base / "provision/prov.cpio").is_file()):
        pytest.skip("hace falta el árbol del emulador montado y compilado")
    imagen = tmp_path / "imagen.bin"
    imagen.write_bytes(bytes(8 << 20))            # > bloque 0x19 del área de usuario
    log = tmp_path / "uart.log"
    maquina = f"sony-a6000,debug-console=on,audiodev=snd0,nand={tmp_path / 'x.nand'}"
    maquina += f",provision={imagen}"
    subprocess.run([str(qemu), "-M", maquina,
                    "-global", "cxd90014-nand.fallos=write:0x19:*:31",
                    "-audiodev", "none,id=snd0", "-m", "1G", "-kernel", str(kernel),
                    "-initrd", str(base / "provision/prov.cpio"), "-display", "none",
                    "-serial", "null", "-serial", "null", "-serial", f"file:{log}",
                    "-monitor", "none"], check=False, timeout=90)
    texto = log.read_text(errors="replace")
    assert "muminblk_transfer() failed : err = -65537" in texto
    assert "kernel BUG at " in texto and "muminblk.c:185" in texto
    assert "(muminblk_request+0x22c" in texto
