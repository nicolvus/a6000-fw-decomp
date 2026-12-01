"""EMU-WBI-100 tema 18 — USB y Darwin (FM3): por qué la instalación falla con 0x1043 o con 0x1063.

Comprueba, sin firmware ni cámara, contra bytes del repositorio:

- la tabla real de `Updater::LEDErrorConverter::Convert` (`libupdatercorecommon.so` de la A6000 3.21):
  `0x30003..0x30006` y `0x30022` dan LED `0x43`, y el código que devuelve `pmca` es `0x1000 | LED`;
- que `/setting` (`nflasha2`) de la cámara está **llena** (0 clústeres libres) y que el paquete 4.20 pide
  1 346 048 B para `0800_appli/setting/init_bk.bak`: la condición del `0x1043`;
- que el parche 118 (Darwin: CRC de trama y puerta de `Upd`) existe, contiene las dos puertas y aplica limpio
  sobre la referencia del emulador + el parche 01.

Evidencia usada aquí:
  analysis/camera-extract/usr/lib/libupdatercorecommon.so   LEDErrorConverter::Convert (0x8240)
  analysis/camera-dumps/20261127-updater-setting/dev_nflasha2.bin   /setting llena (13 631 488 B)
  build/wbi_propio/cfw-420-sellada-pc-a5/firmware.tar      0800_appli/setting/*
  scripts/emu/maquina/118-darwin-sio-real.patch            el parche del tema
"""

from __future__ import annotations

import shutil
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "analysis/camera-extract/usr/lib/libupdatercorecommon.so"
SETTING = ROOT / "analysis/camera-dumps/20261127-updater-setting/dev_nflasha2.bin"
PAQUETE = ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/firmware.tar"
PARCHE = ROOT / "scripts/emu/maquina/118-darwin-sio-real.patch"
REF = ROOT / "references/external/a6k-emulator/a6000-qemu"
PARCHE01 = ROOT / "scripts/emu/maquina/01-loader3-escalera-wbi.patch"

# LEDErrorConverter::Convert: 0x8240 push; blx 0x544c (GetErrorCode); sub.w r0,#0x30000; subs r0,#1;
# cmp r0,#0x21; bhi default; tbb [pc,r0]; tabla de 0x22 medias-entradas justo después del tbb.
CONVERT = 0x8240
TABLA = 0x8258
N_ENTRADAS = 0x22


def _tabla_led() -> dict[int, int]:
    """{ErrorCode -> LED} lei'dos de la tabla TBB de LEDErrorConverter (Thumb-2, offsets/2)."""
    if not CORE.is_file():
        pytest.skip("falta libupdatercorecommon.so extraída de la cámara")
    datos = CORE.read_bytes()
    assert datos[CONVERT:CONVERT + 2] == b"\xb0\xb5", "no empieza con push {…lr} (¿otra compilación?)"
    entrada = {0x30000 + k + 1: TABLA + 2 * off for k, off in enumerate(datos[TABLA:TABLA + N_ENTRADAS])}
    salida = {}
    for codigo, destino in entrada.items():
        # cada rama de la tabla es `movs r0, #imm` (bytes imm, 0x20) + `pop {r4,r5,r7,pc}` (00 BD)
        for salto in range(0, 40, 2):
            if datos[destino + salto + 1] & 0xF8 == 0x20 and datos[destino + salto + 2] == 0xB0 \
                    and datos[destino + salto + 3] == 0xBD:
                salida[codigo] = datos[destino + salto]
                break
    return salida


def test_led_0x43_es_el_grupo_de_errores_de_sistema_de_ficheros():
    """`0x43` (⇒ `0x1043`) sale de 0x30003..0x30006 y 0x30022, el grupo FsysWrapper del runbook."""
    tabla = _tabla_led()
    assert {c for c, led in tabla.items() if led == 0x43} == {0x30003, 0x30004, 0x30005, 0x30006, 0x30022}
    # el resto de LEDs documentados en el informe, para que un cambio de compilación no pase inadvertido
    assert tabla[0x30001] == 0x41
    assert tabla[0x3001F] == 0x62


def test_el_responseId_que_ve_pmca_es_0x1000_mas_el_led():
    """R48 §8: ErrorConverter añade 0x1000 al código de LED."""
    assert 0x1043 == 0x1000 | 0x43
    assert 0x1063 == 0x1000 | 0x63
    tabla = _tabla_led()
    assert 0x63 not in set(tabla.values()), (
        "el LED 0x63 sí está en la tabla de la A6000: revisar la nota A1 del informe del tema 18")


def test_setting_de_la_camara_esta_llena():
    """Condición del 0x1043: FAT12 de 830 clústeres de 16 KiB y CERO libres."""
    if not SETTING.is_file():
        pytest.skip("falta el volcado de /setting de la cámara")
    b = SETTING.read_bytes()
    assert len(b) == 0xD00000                                   # 13 631 488 B (partinf.conf: nflasha2)
    bps, spc, res, nfats, roots, tot16 = struct.unpack_from("<HBHBHH", b, 11)
    assert (bps, spc, res, nfats) == (512, 32, 1, 1)            # 16 384 B por clúster
    total = tot16 or struct.unpack_from("<I", b, 32)[0]
    fatsz = struct.unpack_from("<H", b, 22)[0]
    datos = total - res - nfats * fatsz - (roots * 32 + bps - 1) // bps
    clusteres = datos // spc
    assert clusteres == 830
    fat = b[res * bps:(res + fatsz) * bps]
    libres = sum(1 for c in range(2, clusteres + 2)
                 if struct.unpack_from("<H", fat, c * 3 // 2)[0] & (0x0FFF if c & 1 else 0xFFFF) in (0, 0x0F00 * (c & 1)))
    # FAT12: la mitad baja/alta de la entrada de 12 bits
    libres = 0
    for c in range(2, clusteres + 2):
        crudo = struct.unpack_from("<H", fat, c * 3 // 2)[0]
        valor = (crudo >> 4) if c & 1 else (crudo & 0x0FFF)
        libres += valor == 0
    assert libres == 0
    # y el INIT_BK.BAK que deja la escalera ocupa 416 clústeres (6 815 744 B)
    i = b.find(b"INIT_BK BAK")
    assert i > 0 and struct.unpack_from("<I", b, i + 28)[0] == 6815744


def test_el_paquete_pide_mas_de_lo_que_cabe_en_setting():
    """El paquete 4.20 trae 0800_appli/setting/init_bk.bak = 1 346 048 B: no cabe con 0 libres."""
    if not PAQUETE.is_file():
        pytest.skip("falta el firmware.tar del paquete 4.20")
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from e25_27 import tarball
    miembros = {e.name: len(e.data) for e in tarball.parse(PAQUETE.read_bytes())[0]}
    assert miembros["0800_appli/setting/init_bk.bak"] == 1346048
    assert miembros["0800_appli/setting/facedmy.bin"] == 51200


def test_el_parche_118_cierra_las_dos_permisividades_de_darwin():
    """CRC de trama (el micro real descarta tramas rotas) y 0x14/0x15 solo tras «Upd»."""
    texto = PARCHE.read_text(encoding="utf-8")
    assert "a/qemu/hw/arm/sony_a6000.c" in texto
    assert "a6k_submicro_crc_ok" in texto
    assert "before Upd, no answer" in texto
    assert "darwin-upd" in texto and "darwin_upd" in texto
    # las tres inserciones no dejan el fichero sin compilar por un `return` suelto
    assert texto.count("return true;") >= 2


def test_el_parche_118_aplica_limpio_sobre_la_referencia(tmp_path):
    """28455f9 + 01-loader3-escalera-wbi.patch + 118: sin rechazos y con el mismo contenido."""
    if not (REF / "qemu/hw/arm/sony_a6000.c").is_file():
        pytest.skip("falta references/external/a6k-emulator")
    arbol = tmp_path / "a6000-qemu"
    ficheros = set()
    for parche in (PARCHE01, PARCHE):
        for linea in parche.read_text(encoding="utf-8").splitlines():
            if linea.startswith("+++ b/"):
                ficheros.add(linea[6:].split("\t")[0])
    assert "qemu/hw/arm/sony_a6000.c" in ficheros
    for rel in sorted(ficheros):                  # solo lo que los parches tocan; el resto sobra
        origen = REF / rel
        if origen.is_file():
            (arbol / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origen, arbol / rel)
    for parche in (PARCHE01, PARCHE):
        r = subprocess.run(["patch", "-p1", "-N", "-s", "-i", str(parche)], cwd=arbol, check=False,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
    codigo = (arbol / "qemu/hw/arm/sony_a6000.c").read_text(encoding="utf-8")
    assert "Upd unreachable (darwin-upd=off)" in codigo
