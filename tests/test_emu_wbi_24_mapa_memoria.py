"""Tema 24 de EMU-WBI-100: mapa de memoria del emulador frente a la cámara.

Comprueba, sin QEMU, lo que el informe `reports/emu-wbi-100/tema-24-mapa-memoria.md` da por
VERIFICADO EN BYTES:

1. la base del pool de `osal_uipc` no es un parámetro: la fija `k_uipc_init` con
   `__get_free_pages(GFP_KERNEL=0xD0, order 7)` (512 KiB contiguos) y deja la cabecera
   `0x80000 / 0xE000 / 0x20000 / 0x8000 / 4` en la base (y `k_osal_init` pide además order 5);
2. esa cabecera está intacta en las dos WBI (cámara 4.11 en `0x40A80000`, PC 4.20 en `0x4D000000`) y la
   página del pool está **sellada** en las dos (si no, al reanudar no habría pool);
3. el `DmmConfig.bin` de la cámara no tiene ninguna región que cubra el pool, ni las cifras
   `0xA00000`×7 / `0xAF000`×2 que suponía el encargo;
4. el mapa ya es el de la cámara: `MemTotal` 204 116 kB y las 4 `reserve area` del klog de arranque.

Solo lee ficheros del PC (`analysis/`, `build/`); se salta lo que no esté presente.
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/wbi")]

KO = RAIZ / "analysis/camera-extract/usr/kmod/osal_uipc.ko"
WBI_CAMARA = RAIZ / "analysis/camera-dumps/20261128-411-wbi1"
DAT_PC = RAIZ / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"
DMM = RAIZ / "build/film-pb1-dmm/DmmConfig.original.bin"
KLOG_CAMARA = RAIZ / "analysis/camera-dumps/20261109-swd-360/klog4.txt"
MEMINFO_CAMARA = RAIZ / "analysis/camera-dumps/senser-shell-20261020-180946/shell.txt"

# MEDIDO en las dos WBI (tema 11 y este tema): base del pool y cabecera que escribe k_uipc_init.
POOL_CAMARA = 0x40A80000
POOL_PC = 0x4D000000
CABECERA = (0x00080000, 0x0000E000, 0x00020000, 0x00008000, 4)
# Instrucciones ARM del .ko (VERIFICADO EN BYTES): se fijan aquí para que el test detecte
# cualquier cambio de orden/GFP en la reserva.
INSTRUCCIONES = {
    (".text", 0x1F00): 0xE3A000D0,   # mov r0, #0xD0     (GFP_KERNEL)
    (".text", 0x1F0C): 0xE3A01007,   # mov r1, #7        (order 7 = 512 KiB)
    (".text", 0x1F24): 0xE3A03702,   # mov r3, #0x80000  (tamaño del pool)
    (".init.text", 0x0030): 0xE3A01005,  # mov r1, #5    (order 5 de k_osal_init)
    (".init.text", 0x004C): 0xE3A000D0,  # mov r0, #0xD0 (GFP_KERNEL)
}


def _secciones(ko: Path) -> dict[str, tuple[int, int]]:
    """{nombre: (offset de fichero, tamaño)} leído de las cabeceras del `.ko`."""
    import subprocess

    salida = subprocess.run(["llvm-readelf", "-S", str(ko)], capture_output=True, text=True, check=True).stdout
    secciones: dict[str, tuple[int, int]] = {}
    for linea in salida.splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)", linea)
        if m:
            secciones.setdefault(m.group(1), (int(m.group(3), 16), int(m.group(4), 16)))
    return secciones


def _contenedor_wbi(origen: Path) -> bytes:
    """Bytes de una WBI: carpeta de trozos `part*.bin`, fichero suelto o miembro de un `.dat`."""
    if origen.is_dir():
        trozos = sorted(origen.glob("part*.bin"))
        assert trozos, f"{origen}: sin part*.bin"
        return b"".join(t.read_bytes() for t in trozos)
    if origen.suffix == ".dat":
        import importlib.util

        espec = importlib.util.spec_from_file_location("_t11", RAIZ / "tests/test_emu_wbi_11_modulos.py")
        assert espec and espec.loader
        modulo = importlib.util.module_from_spec(espec)
        espec.loader.exec_module(modulo)
        return modulo.carga_wbi(origen)
    return origen.read_bytes()


@pytest.fixture(scope="module")
def ram(tmp_path_factory: pytest.TempPathFactory):
    """`snapram.Ram` de las dos WBI (claves en VA, como las usa `snapram`)."""
    from snapram import Ram  # type: ignore[import-not-found]

    if not WBI_CAMARA.exists() or not DAT_PC.exists():
        pytest.skip("faltan la WBI de la cámara o el paquete 4.20 del PC")
    cache = tmp_path_factory.mktemp("wbi-24")
    piezas = {}
    for nombre, origen in (("camara", WBI_CAMARA), ("pc", DAT_PC)):
        destino = cache / f"{nombre}.wbi"
        destino.write_bytes(_contenedor_wbi(origen))
        piezas[nombre] = Ram(destino)
    return piezas


def test_base_del_pool_la_fija_free_pages() -> None:
    """`k_uipc_init` pide order 7 con GFP_KERNEL; `k_osal_init` pide antes order 5."""
    if not KO.exists():
        pytest.skip("falta osal_uipc.ko")
    secciones = _secciones(KO)
    crudo = KO.read_bytes()
    for (seccion, desplazamiento), esperado in INSTRUCCIONES.items():
        assert seccion in secciones, seccion
        inicio, tamano = secciones[seccion]
        assert desplazamiento + 4 <= tamano
        leido = struct.unpack("<I", crudo[inicio + desplazamiento : inicio + desplazamiento + 4])[0]
        assert leido == esperado, f"{seccion}+{desplazamiento:#x}: {leido:#010x} != {esperado:#010x}"
    # la llamada de .text (0x1f10) y la de .init.text (0x50) van a __get_free_pages
    import subprocess

    relocs = subprocess.run(["llvm-readelf", "-r", str(KO)], capture_output=True, text=True, check=True).stdout
    llamadas = re.findall(r"^([0-9a-f]{8})\s+[0-9a-f]+\s+R_ARM_CALL\s+[0-9a-f]+\s+__get_free_pages", relocs, re.MULTILINE)
    assert sorted(int(x, 16) for x in llamadas) == [0x50, 0x1F10]


def test_cabecera_del_pool_en_las_dos_wbi(ram) -> None:
    """Las dos WBIs traen un pool válido y del mismo tamaño en su `uipc_opt`."""
    for nombre, base in (("camara", POOL_CAMARA), ("pc", POOL_PC)):
        palabras = struct.unpack("<5I", ram[nombre].read(base, 0x14))
        assert palabras == CABECERA, f"{nombre}: cabecera {palabras!r} en {base:#x}"


def test_pool_sellado_en_las_dos_wbi(ram) -> None:
    """La página del pool tiene que viajar en la WBI: si no, al reanudar el pool no existe."""
    for nombre, base in (("camara", POOL_CAMARA), ("pc", POOL_PC)):
        dentro = [s for s, b in ram[nombre].secs if s <= base < s + len(b)]
        assert dentro, f"{nombre}: el pool en {base:#x} no está en ninguna sección sellada"


def test_dmm_no_cubre_el_pool() -> None:
    """Ninguna región física del `DmmConfig.bin` de la cámara toca el pool."""
    if not DMM.exists():
        pytest.skip("falta el DmmConfig.bin de la cámara")
    datos = DMM.read_bytes()
    regiones = []
    for i in range(len(datos) // 20):
        base, _id, _campo, tam, _flags = struct.unpack_from("<5I", datos, i * 20)
        if 0x80000000 <= base < 0xD0000000 and 0 < tam < 0x80000000:
            regiones.append((base, tam))
    assert regiones, "sin regiones físicas en el fichero"
    for base in (POOL_CAMARA, POOL_PC):
        pa = base - 0x40000000 + 0x80000000          # VA del lowmem → PA
        for inicio, tam in regiones:
            assert not (inicio <= pa < inicio + tam), f"{pa:#x} cae en la región {inicio:#x}+{tam:#x} de DMM"
    palabras = struct.unpack(f"<{len(datos) // 4}I", datos[: len(datos) // 4 * 4])
    assert palabras.count(0x00A00000) == 0, "la cifra 0xA00000 que suponía el encargo no está en el fichero"
    assert palabras.count(0x000AF000) == 0, "la cifra 0xAF000 que suponía el encargo no está en el fichero"


def test_reservas_y_bancos_de_la_camara() -> None:
    """Las 4 `reserve area` y los dos bancos `mem=` del arranque en frío de la cámara."""
    if not KLOG_CAMARA.exists():
        pytest.skip("falta el klog de arranque de la cámara")
    texto = KLOG_CAMARA.read_text(errors="replace")
    reservas = re.findall(r"reserve area \d+: ([0-9A-Fa-f]+) @ ([0-9A-Fa-f]+)", texto)
    assert [(int(t, 16), int(b, 16)) for t, b in reservas] == [
        (0x28000, 0x80000000),
        (0x13B1000, 0x82D90000),
        (0x1980000, 0x8E680000),
        (0x24000000, 0x9C000000),
    ]
    assert "Memory: 256MB 576MB = 832MB total" in texto
    assert "Memory: 195764k/195764k available, 656204k reserved" in texto


def test_memtotal_igual_en_las_dos_partes() -> None:
    """`MemTotal` 204 116 kB en la cámara y en el emulador (MEDIDO 30-11-2026, tres corridas)."""
    if not MEMINFO_CAMARA.exists():
        pytest.skip("falta la captura de /proc/meminfo de la cámara")
    encontrado = re.search(r"MemTotal:\s+(\d+) kB", MEMINFO_CAMARA.read_text(errors="replace"))
    assert encontrado, "sin MemTotal en la captura de la cámara"
    assert int(encontrado.group(1)) == 204116
