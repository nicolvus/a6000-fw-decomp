"""Tema 03 (EMU-WBI-100) — térmicos: origen del dato y decisión del factor 19.

Qué fija este test (todo MEDIDO sobre ficheros del repo o ejecutado en el emulador):

1. La trama slot A del sub-micro (`data/submicro_frames.bin`) lleva los dos códigos
   térmicos en +0x3A (u16, caja) y +0x3E (u8, InfoLithium), y son *crudos*: código
   bajo = caliente en la caja (0xffff = sin dato) y 0xff = sin dato en la batería.
2. El emulador (WBI 4.19 sellada sin injertos) acaba con esos mismos dos valores en
   `upm.ko:.data` (+0x390/0x348/0x454 y +0x370/0x3bc), y la cámara (WBI 4.11) con
   los de su propia sesión: 637/103.  Es decir: el dato nace en la trama.
3. Los valores iniciales del módulo (`.ko:.data`) son 0x03ff y 0x00 y los estados
   térmicos 0: sin respuesta del sub-micro, upm se queda en «sin dato», no en caliente.
4. La tabla de libObj.so que da nombre a los factores: id 19 = OFF_BY_BOX_THERMAL
   (15 = BATT_THERMAL, 18 = IM_THERMAL, 29 = MEDIA_THERMAL).
5. upm compara contra las tablas de umbral por tipo de batería, que se reescriben en
   ejecución (los valores del `.ko` no son los de la cámara).
6. Diferencial de temperatura con el emulador (dos temperaturas, mismo paquete):
   requiere `A6000_EMU_TERMICOS=1`, el binario con `scripts/emu/maquina/13-termicos.patch`
   (o el `A6K_SMFRAMES` de la trama parcheada) y >= 2500 MB libres.

Informe: `reports/emu-wbi-100/tema-03-termicos.md`.
"""
from __future__ import annotations

import io
import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KO = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"
LIDBJ = ROOT / "analysis/camera-extract/usr/lib/libObj.so"
TRAMAS = ROOT / "references/external/bionz-x-research/emulators/a6000/data/submicro_frames.bin"
CAM_411 = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
PC_419 = ROOT / "build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19/firmware_packed.dat"
PC_420 = ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"

# upm.ko:.data — desplazamientos usados por el código (base = &g_upm_batt_level = .data+0x50)
OFF_ESTADOS_BAT = (0x130, 0x134, 0x138)     # upm_copy_heat_alert_battery
OFF_ESTADOS_CAJA = (0x140, 0x144, 0x148)    # upm_copy_heat_alert_box
OFF_TEMP_BAT = 0x370                        # ldrb [base+0x320]
OFF_TEMP_CAJA = 0x390                       # ldrh [base+0x340]
OFF_TEMP_CAJA_2 = 0x348                     # respaldo del mensaje 0x2802DF
OFF_TEMP_CAJA_3 = 0x454
OFF_UMBRAL_BAT = (0x238, 0x239)             # tipos 1 y 2
OFF_UMBRAL_CAJA = (0x250, 0x251)            # juego B: entra/desvía
OFF_CAJA_VALIDO = 0x38E                     # byte que habilita el cálculo de caja


def _sec(ko, nombre: str):
    """Sección del ELF con el tipo difuso de pyelftools (no publica prototipos)."""
    from typing import Any, cast

    sec = ko.get_section_by_name(nombre)
    assert sec is not None, nombre
    return cast(Any, sec)


def _ko_data() -> bytes:
    from elftools.elf.elffile import ELFFile

    ko = ELFFile(io.BytesIO(KO.read_bytes()))
    return _sec(ko, ".data").data()


def _upm_data(wbi: Path) -> bytes:
    """`.data` de upm tal como está en la RAM de una WBI (por ventana única sin reubicar)."""
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]
    from elftools.elf.elffile import ELFFile

    r = A.Ram(wbi)
    base, _ = next(r.tasks(b"im.elf"))
    pgd = r.u(r.u(base + A.T_MM) + A.MM_PGD)
    z = A.ZonaModulos(r, pgd)
    m = dict(A.lista_modulos(z))["upm"]
    core, size = z.u(m + A.M_CORE), z.u(m + A.M_CORE_SIZE)
    blob = z.lee(core, size)
    ko = ELFFile(io.BytesIO(KO.read_bytes()))
    d = _sec(ko, ".data").data()
    rel = _sec(ko, ".rel.data")
    reub = {e["r_offset"] for e in rel.iter_relocations()}
    for o in range(0, len(d) - 24, 4):
        w = d[o:o + 24]
        if any(w) and len(set(w)) > 6 and not any((o + k) in reub for k in range(0, 24, 4)):
            pos = [i for i in range(0, len(blob) - 24, 4) if blob[i:i + 24] == w]
            if len(pos) == 1:
                ini = pos[0] - o
                return blob[ini:ini + len(d)]
    raise AssertionError("no se encontró `.data` de upm en la WBI")


def _wbi_de_dat(dat: Path) -> Path:
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]

    tmp = Path(tempfile.mkdtemp())
    ms, _ = A.miembros(dat, tmp)
    w = tmp / "nflasha5"
    w.write_bytes(ms[A.PD + "nflasha5"])
    return w


def _wbi_de_partes(carpeta: Path) -> Path:
    tmp = Path(tempfile.mkdtemp())
    w = tmp / "nflasha5"
    with open(w, "wb") as f:
        f.writelines((carpeta / f"part0{i}.bin").read_bytes() for i in range(8))
    return w


def _u16(b: bytes, o: int) -> int:
    return struct.unpack_from("<H", b, o)[0]


# --- 1. la trama -----------------------------------------------------------

def test_trama_slot_a_lleva_los_dos_codigos_crudos():
    d = TRAMAS.read_bytes()
    caja, bat = _u16(d, 0x3A), d[0x3E]
    assert (caja, bat) == (0x0263, 0x6D), (hex(caja), hex(bat))
    # CRC-16/CCITT-FALSE sobre 0..125 en little-endian (RE_SUBMICRO_LINK §0)
    c = 0xFFFF
    for i in range(126):
        c ^= d[i] << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    assert _u16(d, 126) == c, "la trama del snapshot no cuadra: ¿se tocó el fichero?"


# --- 2. la cadena trama -> av-cam -> upm -----------------------------------

def test_el_emulador_recibe_en_upm_lo_que_dice_la_trama():
    if not PC_419.is_file():
        pytest.skip("falta la WBI 4.19 del PC (build/)")
    d = _upm_data(_wbi_de_dat(PC_419))
    assert _u16(d, OFF_TEMP_CAJA) == 0x0263
    assert _u16(d, OFF_TEMP_CAJA_2) == 0x0263
    assert _u16(d, OFF_TEMP_CAJA_3) == 0x0263
    assert d[OFF_TEMP_BAT] == 0x6D
    assert d[0x3BC] == 0x6D
    # y las tres primeras palabras del mensaje 0x2802DF: {01 00 <u16>}
    assert d[0x346:0x34A] == b"\x01\x00\x63\x02"


def test_la_camara_trae_los_de_su_sesion():
    if not (CAM_411 / "part00.bin").is_file():
        pytest.skip("falta la WBI 4.11 de la cámara")
    d = _upm_data(_wbi_de_partes(CAM_411))
    assert _u16(d, OFF_TEMP_CAJA) == 637
    assert d[OFF_TEMP_BAT] == 0x67
    assert [struct.unpack_from("<I", d, o)[0] for o in OFF_ESTADOS_BAT] == [3, 3, 3]


# --- 3. valores iniciales del módulo --------------------------------------

def test_sin_respuesta_del_submicro_upm_se_queda_frio():
    d = _ko_data()
    assert _u16(d, OFF_TEMP_CAJA) == 0x03FF
    assert d[OFF_TEMP_BAT] == 0x00
    # 1 = «sin dato»: es el valor que deja `upm_calc_heat_alert_*` cuando no hay
    # información válida de batería/caja (ldrb [base+0x31a] y [base+0x3de] != 1)
    assert [struct.unpack_from("<I", d, o)[0] for o in OFF_ESTADOS_BAT] == [1, 1, 1]
    assert [struct.unpack_from("<I", d, o)[0] for o in OFF_ESTADOS_CAJA] == [1, 1, 1]


def test_los_umbrales_se_reescriben_en_ejecucion():
    ko = _ko_data()
    assert (ko[OFF_UMBRAL_BAT[0]], ko[OFF_UMBRAL_BAT[1]]) == (0xA0, 0x96)
    if not (CAM_411 / "part00.bin").is_file():
        pytest.skip("falta la WBI 4.11 de la cámara")
    cam = _upm_data(_wbi_de_partes(CAM_411))
    assert (cam[OFF_UMBRAL_BAT[0]], cam[OFF_UMBRAL_BAT[1]]) == (0x9C, 0x9A)
    # juego B de caja: 0x1a0/0x1a8 (=416/424) con los bits altos en 0x26c/0x26d
    assert cam[OFF_UMBRAL_CAJA[0]] | ((cam[0x26C] & 0x3) << 8) == 0x1A0
    assert cam[OFF_UMBRAL_CAJA[1]] | ((cam[0x26D] & 0x3) << 8) == 0x1A8
    assert cam[OFF_CAJA_VALIDO] == 1


# --- 4. el factor 19 es la caja -------------------------------------------

def test_factor_19_es_box_thermal_en_libobj():
    d = LIDBJ.read_bytes()

    def nombre(va: int) -> str:
        return d[va:d.index(b"\0", va)].decode("latin-1")

    # tabla {id, code, char *name} de 12 B en .data.rel.ro (ancla 0xfcc1a0, verificada:
    # 0xfcc1e8 = id 19 -> 0xd40bc4 "[M_ROOT] testSetCautionOffFactor() OffFactor : OFF_BY_BOX_THERMAL")
    tabla = {}
    for o in range(0xFCC1A0, 0xFCC2B4, 12):
        fid, _code, name = struct.unpack_from("<III", d, o)
        if 0xBC0000 < name < 0xE91FB4:
            n = nombre(name)
            if n.startswith("OFF_BY_"):
                tabla[fid] = n
    assert tabla.get(19) == "OFF_BY_BOX_THERMAL"
    assert tabla.get(15) == "OFF_BY_BATT_THERMAL"
    assert tabla.get(18) == "OFF_BY_IM_THERMAL"
    assert tabla.get(29) == "OFF_BY_MEDIA_THERMAL"      # el 0x1d del boottime de la cámara


# --- 5. diferencial: mismo paquete, dos temperaturas ----------------------

def _mem_libre_mb() -> int:
    for ln in Path("/proc/meminfo").read_text().splitlines():
        if ln.startswith("MemAvailable:"):
            return int(ln.split()[1]) // 1024
    return 0


def _trama_con_temperatura(destino: Path, caja: int, bat: int) -> Path:
    d = bytearray(TRAMAS.read_bytes())
    struct.pack_into("<H", d, 0x3A, caja)
    d[0x3E] = bat
    destino.write_bytes(d)
    return destino


def _firma_upm() -> tuple[bytes, int]:
    """Ventana de 24 B de `.data` de upm que no se reubica, y su desplazamiento."""
    from elftools.elf.elffile import ELFFile

    d = _ko_data()
    ko = ELFFile(io.BytesIO(KO.read_bytes()))
    rel = {e["r_offset"] for e in _sec(ko, ".rel.data").iter_relocations()}
    for o in range(0, len(d) - 24, 4):
        w = d[o:o + 24]
        if any(w) and len(set(w)) > 6 and not any((o + k) in rel for k in range(0, 24, 4)):
            return w, o
    raise AssertionError("no hay ventana firma en upm.ko:.data")


def _upm_data_en_vivo(sesion, segundos: int = 300) -> bytes:
    """Espera a que upm esté cargado y devuelve su `.data` leído de la RAM del invitado."""
    import time

    patron, desfase = _firma_upm()
    n = len(_ko_data())
    fin = time.time() + segundos
    while time.time() < fin:
        for base in range(0x80000000, 0x80000000 + 0x20000000, 0x400000):
            trozo = sesion.memoria(base, 0x400000)
            i = trozo.find(patron)
            while i >= 0:
                ini = base + i - desfase
                if ini >= base:
                    return sesion.memoria(ini, n)
                i = trozo.find(patron, i + 1)
        time.sleep(10)
    raise AssertionError("no se encontró `.data` de upm en la RAM del emulador")


@pytest.mark.skipif(os.environ.get("A6000_EMU_TERMICOS") != "1",
                    reason="diferencial con QEMU: exporta A6000_EMU_TERMICOS=1")
def test_dos_temperaturas_mismo_paquete():
    if _mem_libre_mb() < 2500:
        pytest.skip("menos de 2500 MB libres: no se arranca QEMU")
    completo = Path(os.environ.get("A6000_COMPLETO") or
                    Path.home() / ".cache/a6000-emu/completo")
    nand = completo / "arnes/bt420/e.nand"
    if not nand.is_file():
        pytest.skip("falta la NAND sellada del 4.20 (arnes/bt420/e.nand)")
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
    import completa as C  # type: ignore[import-not-found]

    tmp = Path(tempfile.mkdtemp())
    casos = {"frio-trama": (0x0263, 0x6D), "caliente": (0x0000, 0xFF)}
    vistos = {}
    for nombre, (caja, bat) in casos.items():
        trama = _trama_con_temperatura(tmp / f"{nombre}.bin", caja, bat)
        carpeta = tmp / nombre
        carpeta.mkdir()
        os.environ["A6K_SMFRAMES"] = str(trama)
        s = C.Sesion(nand, carpeta)
        try:
            d = _upm_data_en_vivo(s)
        finally:
            s.para()
            shutil.rmtree(carpeta, ignore_errors=True)
        vistos[nombre] = (_u16(d, OFF_TEMP_CAJA), d[OFF_TEMP_BAT],
                          [struct.unpack_from("<I", d, o)[0] for o in OFF_ESTADOS_BAT],
                          [struct.unpack_from("<I", d, o)[0] for o in OFF_ESTADOS_CAJA])
    assert vistos["frio-trama"][:2] == (0x0263, 0x6D)
    assert vistos["caliente"][:2] == (0x0000, 0xFF)
    assert vistos["frio-trama"] != vistos["caliente"], (
        f"el emulador es ciego a la temperatura: {vistos!r}")
