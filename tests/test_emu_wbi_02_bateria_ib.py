"""Tema 2 (EMU-WBI-100): la batería inteligente (IB) del NP-FW50 y su efecto real en `upm`.

Todo sale de capturas reales, nada está escrito a mano en el test:

* la WBI genuina de la cámara (4.11, `analysis/camera-dumps/20261128-411-wbi1`) y las
  selladas en el PC (`build/wbi_propio/cfw-4{19,20}-sellada-pc-a5/package-4.*`), de donde
  se extrae `.data` de `upm.ko` con las mismas tablas de páginas que usa `audita_wbi`;
* `upm.ko` (`analysis/camera-extract/usr/kmod/upm.ko`), de donde salen los nombres de
  cada palabra (`.symtab`) y el mapa de los campos que lee `upm_senser_ib_*`;
* el marco del sub-micro (0x20/0x30, CRC-16/CCITT-FALSE) que la cámara guarda en su
  propia WBI y el del actualizador (`data/submicro_frames.bin` del árbol de QEMU).

Qué fija cada bloque:

* `test_marco_bateria_*` — tras el injerto de `scripts/wbi/injerta_bateria.py` (4.20) las
  palabras de batería de `upm.data` son **idénticas** a las de la cámara, y las únicas
  que siguen distintas (sin contar punteros) son cuatro que **no** son de batería.
* `test_fuente_del_marco` — el marco del sub-micro es la fuente de esas palabras: las dos
  palabras que cambian entre el marco de fábrica y el de la cámara (0x0263/0x027d y
  0x006d/0x0067) aparecen tal cual en `upm.data`, y son las que difieren entre el 4.19 y
  la cámara.
* `test_parche_*` — el parche de máquina `12-bateria-ib.patch` repite los 40 bytes que
  entregó la cámara (no valores inventados), aplica limpio y coincide con el modelo de
  frente del tema 1 (`11-submicro-vivo.patch`), que ocupa el mismo sitio.
"""
from __future__ import annotations

import binascii
import functools
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
VOLCADOS = RAIZ / "analysis/camera-dumps"
CAMARA_411 = VOLCADOS / "20261128-411-wbi1"
PAQUETE_420 = RAIZ / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20"
PAQUETE_419 = RAIZ / "build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19"
UPM_KO = RAIZ / "analysis/camera-extract/usr/kmod/upm.ko"
PARCHE = RAIZ / "scripts/emu/maquina/12-bateria-ib.patch"
PARCHE_T1 = RAIZ / "scripts/emu/maquina/11-submicro-vivo.patch"
MAQ = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")

# Campos de batería de `upm.ko:.data` que `injerta_bateria.py` copia de la WBI de la cámara.
CAMPOS_BATERIA = (0x088, 0x0CC, 0x0E0, 0x0FC, 0x130, 0x134, 0x138,
                  0x348, 0x350, 0x370, 0x390, 0x3BC, 0x454)
# El injerto mete también +0x2EC, que no es batería: es `bkid_ldr_boot_mode` (modo de arranque).
NO_BATERIA = 0x2EC
# Lo que sigue distinto entre el 4.20 y la cámara, descontando punteros (VA de módulos/kmalloc).
RESTOS = {0x5F0, 0x5FC, 0x668, 0x68C}
# `upm` declara el tipo de alimentación en g_ps+8 (k_upm_apicb_power_status, 0x10ff4, imprime
# `type: %d(%s)`): 1 = PS_TYPE_ACV, 2 = PS_TYPE_BATTERY, otro = UNKNOWN.
TIPO_ALIMENTACION = 0x668


def _salta_sin(*rutas: Path):
    falta = [str(r.relative_to(RAIZ)) for r in rutas if not r.exists()]
    return pytest.mark.skipif(bool(falta), reason="faltan " + ", ".join(falta))


sin_camara = _salta_sin(CAMARA_411 / "part00.bin")
sin_pc = _salta_sin(PAQUETE_420 / "firmware_packed.dat", PAQUETE_419 / "firmware_packed.dat")
sin_ko = _salta_sin(UPM_KO)


@functools.lru_cache(maxsize=1)
def _ko():
    """(.data, offsets reubicados, símbolos de .data) de `upm.ko`."""
    from elftools.elf.elffile import ELFFile

    ko = ELFFile(io.BytesIO(UPM_KO.read_bytes()))
    datos = ko.get_section_by_name(".data").data()
    reub = {e["r_offset"] for e in ko.get_section_by_name(".rel.data").iter_relocations()}
    idx = ko.get_section_index(".data")
    syms = [(x["st_value"], x["st_size"], x.name)
            for x in ko.get_section_by_name(".symtab").iter_symbols()
            if x["st_shndx"] == idx and x.name]
    return datos, reub, tuple(syms)


def _simbolo(off: int) -> str:
    best = None
    for v, n, nombre in _ko()[2]:
        if v <= off and (n == 0 or off < v + n):
            best = (nombre, off - v)
    return f"{best[0]}+{best[1]:#x}" if best else f"?.data+{off:#x}"


def _datos_upm(wbi: bytes) -> bytes:
    """Los 0x8c8 B de `.data` de `upm` dentro de la RAM de una WBI (ventana única sin reubicar)."""
    sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]

    datos, reub, _ = _ko()
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "wbi.bin"
        p.write_bytes(wbi)
        r = A.Ram(p)
        base, _ = next(r.tasks(b"im.elf"))
        pgd = r.u(r.u(base + A.T_MM) + A.MM_PGD)
        z = A.ZonaModulos(r, pgd)
        m = dict(A.lista_modulos(z))["upm"]
        core, size = z.u(m + A.M_CORE), z.u(m + A.M_CORE_SIZE)
        blob = z.lee(core, size)
        for o in range(0, len(datos) - 24, 4):
            ventana = datos[o:o + 24]
            if any(ventana) and len(set(ventana)) > 6 and \
                    not any((o + k) in reub for k in range(0, 24, 4)):
                hits = [i for i in range(0, len(blob) - 24, 4) if blob[i:i + 24] == ventana]
                if len(hits) == 1:
                    va = core + hits[0] - o
                    return blob[va - core:va - core + len(datos)]
    raise AssertionError("`.data` de upm no está en la RAM de esa WBI")


@functools.lru_cache(maxsize=1)
def _wbi_camara() -> bytes:
    return b"".join((CAMARA_411 / f"part0{i}.bin").read_bytes() for i in range(8))


def _wbi_paquete(paquete: Path) -> bytes:
    sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]

    with tempfile.TemporaryDirectory() as t:
        miembros, _ = A.miembros(paquete / "firmware_packed.dat", Path(t))
    return miembros[A.PD + "nflasha5"]


@functools.lru_cache(maxsize=1)
def _upm_camara() -> bytes:
    return _datos_upm(_wbi_camara())


@functools.lru_cache(maxsize=2)
def _upm_pc(etiqueta: str) -> bytes:
    return _datos_upm(_wbi_paquete(PAQUETE_420 if etiqueta == "420" else PAQUETE_419))


def _palabra(datos: bytes, off: int) -> int:
    return struct.unpack_from("<I", datos, off)[0]


def _es_puntero(v: int) -> bool:
    """VA del espacio de módulos o del montón del núcleo: cambia con la colocación, no con el estado."""
    return 0x3F000000 <= v < 0x50000000


def _crc(f: bytes) -> int:
    return binascii.crc_hqx(f[:126], 0xFFFF)


def _marco_camara() -> bytes:
    """El único par de marcos 0x20/0x30 con CRC válido en las secciones de la WBI de la cámara (256 B)."""
    sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/wbi"), str(RAIZ / "references/fwtool")]
    from snapram import Ram  # type: ignore[import-not-found]

    raw = _wbi_camara()
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "cam.wbi"
        p.write_bytes(raw)
        r = Ram(p)
    for base, trozo in r.secs:
        i = 0
        while i < len(trozo) - 256:
            if trozo[i] == 0x20 and trozo[i + 128] == 0x30 and \
                    _crc(trozo[i:i + 128]) == int.from_bytes(trozo[i + 126:i + 128], "little") and \
                    _crc(trozo[i + 128:i + 256]) == int.from_bytes(trozo[i + 254:i + 256], "little"):
                return bytes(trozo[i:i + 256])
            i += 4
    raise AssertionError("la WBI de la cámara no guarda el marco 0x20/0x30")


def _marco_fabrica() -> bytes:
    f = MAQ / "a6000-qemu/data/submicro_frames.bin"
    if not f.exists():
        pytest.skip("falta data/submicro_frames.bin en el árbol de QEMU")
    return f.read_bytes()


def _tabla_del_parche(texto: str, nombre: str) -> bytes:
    """Los bytes de una tabla `static const uint8_t <nombre>[N] = { ... };` de un parche en C."""
    m = re.search(nombre + r"\[[^\]]+\]\s*=\s*\{(.*?)\};", texto, re.DOTALL)
    assert m, f"{nombre} no está en el parche"
    cuerpo = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.DOTALL)   # los comentarios traen hex
    return bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", cuerpo))


@sin_ko
@sin_camara
@sin_pc
def test_marco_bateria_del_420_es_el_de_la_camara() -> None:
    """El injerto deja las palabras de batería iguales a las de la cámara; el resto no es batería."""
    cam, pc = _upm_camara(), _upm_pc("420")
    distintos = [i for i in range(0, len(cam), 4) if cam[i:i + 4] != pc[i:i + 4]]
    for off in CAMPOS_BATERIA:
        if off == NO_BATERIA:
            continue
        assert cam[off:off + 4] == pc[off:off + 4], (
            f"batería {_simbolo(off)}: cámara {cam[off:off + 4].hex()} frente a PC {pc[off:off + 4].hex()}")
    restos = {i for i in distintos if not _es_puntero(_palabra(pc, i))}
    assert restos == RESTOS, ("las palabras que siguen distintas son otras: "
                             + ", ".join(f"{o:#x} {_simbolo(o)} cam={_palabra(cam, o):#x} pc={_palabra(pc, o):#x}"
                                         for o in sorted(restos)))


@sin_ko
@sin_camara
@sin_pc
def test_el_injerto_mete_una_palabra_que_no_es_bateria() -> None:
    """+0x2EC es `bkid_ldr_boot_mode`: el injerto lo reescribe sin ser estado del pack (defecto a corregir)."""
    assert _simbolo(NO_BATERIA).startswith("bkid_ldr_boot_mode"), _simbolo(NO_BATERIA)
    cam, pc19 = _upm_camara(), _upm_pc("419")
    assert cam[NO_BATERIA:NO_BATERIA + 4] != pc19[NO_BATERIA:NO_BATERIA + 4]


@sin_ko
@sin_camara
@sin_pc
def test_la_fuente_de_alimentacion_sigue_distinta_y_no_es_el_pack() -> None:
    """g_ps+8 (tipo de alimentación) no está en el grupo: cámara 2 = PS_TYPE_BATTERY, PC 1 = PS_TYPE_ACV."""
    cam, pc420 = _upm_camara(), _upm_pc("420")
    assert _simbolo(TIPO_ALIMENTACION) == "g_ps+0x8"
    assert _palabra(cam, TIPO_ALIMENTACION) == 2
    assert _palabra(pc420, TIPO_ALIMENTACION) == 1


@sin_ko
@sin_camara
@sin_pc
def test_fuente_del_marco_del_submicro() -> None:
    """Las palabras que separan el 4.19 de la cámara son las mismas del marco del sub-micro."""
    cam, pc19 = _upm_camara(), _upm_pc("419")
    marco_cam, marco_fab = _marco_camara(), _marco_fabrica()
    # palabras de 16 bits del bloque 0x38..0x5F: 0x027d/0x0067 (cámara) frente a 0x0263/0x006d (fábrica)
    assert struct.unpack_from("<H", marco_cam, 0x3A)[0] == 0x027D
    assert struct.unpack_from("<H", marco_cam, 0x3E)[0] == 0x0067
    assert struct.unpack_from("<H", marco_fab, 0x3A)[0] == 0x0263
    assert struct.unpack_from("<H", marco_fab, 0x3E)[0] == 0x006D
    # y en upm.data: la cámara lleva el valor del marco del sub-micro y el 4.19 el de fábrica
    for off in (0x348, 0x390, 0x454):
        assert _palabra(cam, off) & 0xFFFF == 0x027D
        assert _palabra(pc19, off) & 0xFFFF == 0x0263
    for off in (0x370, 0x3BC):
        assert _palabra(cam, off) == 0x0067
        assert _palabra(pc19, off) == 0x006D


@sin_camara
def test_el_parche_repite_los_bytes_de_la_camara() -> None:
    """`12-bateria-ib.patch` lleva el bloque 0x38..0x5F de la cámara, byte a byte."""
    if not PARCHE.exists():
        pytest.skip("falta scripts/emu/maquina/12-bateria-ib.patch")
    tabla = _tabla_del_parche(PARCHE.read_text(), "a6k_pack_npfw50_blk")
    assert tabla == _marco_camara()[0x38:0x60]


@sin_camara
def test_los_dos_parches_dicen_lo_mismo_sobre_el_pack() -> None:
    """El tema 1 ocupa el mismo sitio (bloque 0x38..0x5F); si divergen, uno miente."""
    if not (PARCHE.exists() and PARCHE_T1.exists()):
        pytest.skip("falta alguno de los dos parches")
    try:
        t1 = _tabla_del_parche(PARCHE_T1.read_text(), "a6k_sm_front_camara")
    except AssertionError:
        pytest.skip("el tema 01 ya no modela el bloque de frente (parche reescrito)")
    assert t1 == _marco_camara()[0x38:0x60]


def test_el_parche_aplica_limpio() -> None:
    """`patch -p1 --dry-run` sobre una copia de los dos ficheros que toca (qemu/ y qemu-overlay/)."""
    if not PARCHE.exists():
        pytest.skip("falta scripts/emu/maquina/12-bateria-ib.patch")
    objetivo = MAQ / "a6000-qemu"
    if not (objetivo / "qemu/hw/arm/sony_a6000.c").exists():
        pytest.skip("no está el árbol de QEMU en $A6000_COMPLETO")
    with tempfile.TemporaryDirectory() as t:
        for rel in ("qemu/hw/arm/sony_a6000.c", "qemu-overlay/hw/arm/sony_a6000.c"):
            if not (objetivo / rel).exists():
                continue
            destino = Path(t) / rel
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(objetivo / rel, destino)
        r = subprocess.run(["patch", "-p1", "--dry-run", "-i", str(PARCHE)], cwd=t,
                           capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stdout + r.stderr


# --- opcional y lento: la medida en el emulador (30-11-2026, informe §6.4) --------------------------
# Arranca `arnes/bt420/e.nand` 60 s reanudando la WBI1, lee `.data` de upm de la RAM del invitado,
# escribe el bloque del pack de la cámara en el marco slot-A con `qom-set /machine submicro-poke`
# (la misma escritura que hace `a6k_submicro_pack_npfw50`: byte + CRC) y vuelve a leer a los 10 s.
# Se salta salvo `A6000_EMU_02=1` (necesita ~1,5 GB de RAM libre y el árbol de QEMU montado).
@pytest.mark.skipif(os.environ.get("A6000_EMU_02") != "1",
                    reason="lento: pone A6000_EMU_02=1 y necesita ~1,5 GB libres")
def test_medido_en_emulador_el_pack_llega_al_nucleo() -> None:
    sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/wbi"), str(RAIZ / "scripts/emu"), str(RAIZ)]
    from completa import Sesion  # type: ignore[import-not-found]

    nand = MAQ / "arnes/bt420/e.nand"
    if not (nand.exists() and (MAQ / "a6000-qemu/qemu/build/qemu-system-arm").exists()):
        pytest.skip("faltan la NAND del 4.20 o el QEMU montado en $A6000_COMPLETO")
    datos, _, _ = _ko()
    off, ventana = 0x16C, datos[0x16C:0x184]

    def upm_data(s) -> bytes:
        for base in range(0x80000000, 0x80000000 + 1024 * 0x100000, 0x2000000):
            trozo = s.memoria(base, 0x2000000)
            i = trozo.find(ventana)
            while i >= 0:
                cand = trozo[max(0, i - off):i - off + len(datos)]
                if _palabra(cand, 0x348) in (0x00010263, 0x0001027D):
                    return cand
                i = trozo.find(ventana, i + 1)
        raise AssertionError("no se identifica `.data` de upm en la RAM del invitado")

    with tempfile.TemporaryDirectory() as t:
        s = Sesion(nand, Path(t))
        try:
            time.sleep(60)
            antes = upm_data(s)
            assert _palabra(antes, 0x348) == 0x00010263        # bloque del actualizador
            assert _palabra(antes, 0x668) == 1                 # PS_TYPE_ACV
            for i, b in enumerate(_marco_camara()[0x38:0x60]):
                s.hmp(f"qom-set /machine submicro-poke {0x38 + i}={b:#x}")
            despues = None
            for _ in range(9):
                time.sleep(10)
                despues = upm_data(s)
                if _palabra(despues, 0x348) == 0x0001027D:
                    break
            assert despues is not None
            assert _palabra(despues, 0x348) == 0x0001027D        # caja, como la cámara
            assert _palabra(despues, 0x370) == 0x67              # temperatura del pack
            assert _palabra(despues, 0x3BC) == 0x67
            assert _palabra(despues, 0x668) == 2                 # PS_TYPE_BATTERY
            assert _palabra(despues, 0x130) == 3
        finally:
            s.para()
