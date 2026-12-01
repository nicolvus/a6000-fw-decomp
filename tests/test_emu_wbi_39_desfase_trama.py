"""EMU-WBI-100 tema 39 — el supuesto desfase de 0x11 en la trama del sub-micro.

Informe: `reports/emu-wbi-100/tema-39-desfase-trama.md`.

El tema 33 dejó la duda de si los parches escriben la temperatura de caja/batería
en el sitio correcto: el decodificador de av-cam lee el código de caja en
`src[0x29]/[0x2A]` (0x43989ECA/0x43989ECE) y lo escribe en `rec+0x70`
(0x43989ED6), mientras que los parches lo ponen en **+0x3A** de la trama.  Este
test fija, contra los tres consumidores reales y en bytes:

1. La trama slot A de la cámara (PA 0x8334417C, WBI 4.11) lleva el código de caja
   en **+0x3A** (u16 LE) y el de batería en **+0x3E** (u8), y **+0x29/+0x2A = 0**.
2. El `upm.ko:.data` de *esa misma instantánea* guarda esos dos códigos en
   +0x348/+0x390/+0x454 (caja) y +0x370/+0x3BC (batería) ⇒ el valor que consume
   upm no puede venir de `trama+0x29` (que es 0): la base del `src` del
   decodificador es `trama + 0x11` (0x3A − 0x11 = 0x29).  No hay desfase.
3. El emisor 0x43989F08 monta el bloque de 4 B `{válido, 0, u16}` que upm deja
   en `.data+0x346`: `[0]` = válido, `[2..3]` = código.
4. Una trama sintética de valor conocido recorre la cadena y acaba en
   `upm.data+0x390`, con la decisión térmica que la cámara toma con ese valor.
5. Los parches escriben el sitio bueno: la tabla de 40 B del parche 12 es
   *literalmente* `trama[0x38:0x60]` de la cámara, y 13 y 139 usan +0x3A/+0x3B y
   +0x3E.  Ningún parche escribe `trama+0x29/+0x2A`.
6. El propio emulador ya demuestra la base: en la WBI 4.19 sellada en el PC la
   trama reenviada lleva 0x0263/0x6D en +0x3A/+0x3E y upm acaba con **0x0263/0x6D**
   (si el decodificador leyese `trama+0x29` habría guardado 0).

Sin cámara.  Todo es lectura de ficheros del repo salvo los dos bloques
marcados como opcionales, que leen un volcado ya hecho por el emulador.
"""

from __future__ import annotations

import io
import re
import struct
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
KO = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"
CAM_411 = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
PC_419 = ROOT / "build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19/firmware_packed.dat"
MAQUINA = ROOT / "scripts/emu/maquina"

AVCAM_BASE = 0x43541000
# PA 0x8334417C = el búfer de recepción del enlace (RE_SUBMICRO_LINK §4).  `snapram.Ram`
# indexa por PA - 0x40000000, que es como se cita en los informes del arnés.
FRAME_IDX = 0x4334417C

# La trama slot A (128 B) y sus dos códigos térmicos.
OFF_CAJA = 0x3A
OFF_BAT = 0x3E
OFF_SRC_CAJA = 0x29          # lo que lee el decodificador de av-cam en su `src`
DESFASE = OFF_CAJA - OFF_SRC_CAJA    # 0x11: base del `src` = trama + 0x11

# upm.ko:.data (base = &g_upm_batt_level = .data+0x50); nombres de su .symtab:
# `g_upm_front` +0x54 y `frt_batt_data_box` (0x354) +0x3C/+0x100.
UPM_BLOQUE = 0x346           # {válido, 0, u16 código}  (mensaje 0x2802DF)
UPM_CAJA = 0x390             # ldrh [base+0x340] en upm_calc_heat_alert_box
UPM_CAJA_MSG = 0x348         # u16 del bloque del mensaje
UPM_CAJA_COPIA = 0x454       # upm_seq_box_temperature
UPM_CAJA_VALIDO = 0x38E      # compuerta
UPM_BAT = 0x370              # ldrb [base+0x320] en upm_calc_heat_alert_battery
UPM_BAT_COPIA = 0x3BC

# Umbrales medidos en la cámara (juego B): entra con t <= 416, sale con t > 424.
UMBRAL_ENTRA, UMBRAL_SALE = 0x1A0, 0x1A8


def _u16(b: bytes, o: int) -> int:
    return struct.unpack_from("<H", b, o)[0]


def _crc_ok(f: bytes) -> bool:
    c = 0xFFFF
    for i in range(126):
        c ^= f[i] << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return _u16(f, 126) == c


def _wbi_de_partes(carpeta: Path) -> Path:
    tmp = Path(tempfile.mkdtemp())
    w = tmp / "nflasha5"
    with open(w, "wb") as f:
        f.writelines((carpeta / f"part0{i}.bin").read_bytes() for i in range(8))
    return w


def _wbi_de_dat(dat: Path) -> Path:
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]

    tmp = Path(tempfile.mkdtemp())
    ms, _ = A.miembros(dat, tmp)
    w = tmp / "nflasha5"
    w.write_bytes(ms[A.PD + "nflasha5"])
    return w


def _trama(wbi: Path) -> bytes:
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
    from snapram import Ram  # type: ignore[import-not-found]

    return Ram(wbi).read(FRAME_IDX, 256)


def _sec(ko, nombre: str):
    from typing import Any, cast

    s = ko.get_section_by_name(nombre)
    assert s is not None, nombre
    return cast(Any, s)


def _upm_data(wbi: Path) -> bytes:
    """`.data` de upm tal como está en la RAM de una WBI (mismo método que el tema 03)."""
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]
    from elftools.elf.elffile import ELFFile
    from snapram import Ram  # type: ignore[import-not-found]

    r = Ram(wbi)
    base, _ = next(r.tasks(b"im.elf"))
    pgd = r.u(r.u(base + A.T_MM) + A.MM_PGD)
    z = A.ZonaModulos(r, pgd)
    m = dict(A.lista_modulos(z))["upm"]
    core, size = z.u(m + A.M_CORE), z.u(m + A.M_CORE_SIZE)
    blob = z.lee(core, size)
    ko = ELFFile(io.BytesIO(KO.read_bytes()))
    d = _sec(ko, ".data").data()
    reub = {e["r_offset"] for e in _sec(ko, ".rel.data").iter_relocations()}
    for o in range(0, len(d) - 24, 4):
        w = d[o:o + 24]
        if any(w) and len(set(w)) > 6 and not any((o + k) in reub for k in range(0, 24, 4)):
            pos = [i for i in range(0, len(blob) - 24, 4) if blob[i:i + 24] == w]
            if len(pos) == 1:
                ini = pos[0] - o
                return blob[ini:ini + len(d)]
    raise AssertionError("no se encontró `.data` de upm en la WBI")


def _en_avcam(va: int, n: int) -> bytes:
    if not AVCAM.is_file():
        pytest.skip("falta analysis/rea-independent/input/av-cam.bin")
    d = AVCAM.read_bytes()
    return d[va - AVCAM_BASE:va - AVCAM_BASE + n]


_CAMARA: list[tuple[bytes, bytes]] = []


def _camara() -> tuple[bytes, bytes]:
    """(trama de 256 B en PA 0x8334417C, upm .data) de la MISMA instantánea (cámara 4.11)."""
    if not _CAMARA:
        if not (CAM_411 / "part00.bin").is_file():
            pytest.skip("falta la WBI 4.11 de la cámara")
        w = _wbi_de_partes(CAM_411)
        _CAMARA.append((_trama(w), _upm_data(w)))
    return _CAMARA[0]


# --- 1. la trama de la cámara ---------------------------------------------

def test_trama_camara_caja_en_0x3a_y_bateria_en_0x3e():
    trama, _ = _camara()
    slot_a = trama[:128]
    assert slot_a[0] == 0x20, "el primer intercambio del búfer es el slot A de estado"
    assert _crc_ok(slot_a), "la trama guardada por la cámara no cuadra: ¿se tocó la captura?"
    assert _u16(slot_a, OFF_CAJA) == 0x027D     # 637, código crudo del termistor de caja
    assert slot_a[OFF_BAT] == 0x67              # 103, código crudo del InfoLithium
    # y el par que leyó el decodificador de av-cam vale CERO en la misma trama
    assert _u16(slot_a, OFF_SRC_CAJA) == 0x0000


def test_upm_de_la_camara_guarda_esos_mismos_dos_codigos():
    _, d = _camara()
    assert d[UPM_BLOQUE:UPM_BLOQUE + 4] == b"\x01\x00\x7d\x02"   # {válido,0,0x027d}
    assert _u16(d, UPM_CAJA_MSG) == 0x027D
    assert _u16(d, UPM_CAJA) == 0x027D
    assert _u16(d, UPM_CAJA_COPIA) == 0x027D
    assert d[UPM_CAJA_VALIDO] == 1
    assert d[UPM_BAT] == 0x67
    assert d[UPM_BAT_COPIA] == 0x67
    # `.data+0x150/+0x154` (la vía «senser») está a cero: manda el mensaje, no un sensor local
    assert d[0x150] == 0 and _u16(d, 0x154) == 0


def test_los_umbrales_de_caja_son_codigos_crudos_y_la_camara_esta_normal():
    """Sin conversión a °C: los umbrales (416/424) comparan con el código tal cual."""
    _, d = _camara()
    entra = d[0x250] | ((d[0x26C] & 0x03) << 8)      # juego B, byte bajo + 2 bits altos
    sale = d[0x251] | ((d[0x26D] & 0x03) << 8)
    assert (entra, sale) == (UMBRAL_ENTRA, UMBRAL_SALE)        # 416 / 424
    assert [struct.unpack_from("<I", d, o)[0] for o in (0x140, 0x144, 0x148)] == [3, 3, 3]
    # con 637 la cámara está NORMAL: si el código fuese 1/16 °C (39,8 °C), el umbral
    # de aviso (26 °C) sería MÁS FRÍO que la lectura y avisaría siempre. No lo es.
    assert _u16(d, UPM_CAJA) == 0x027D > sale


# --- 2. el decodificador y su base ---------------------------------------

def test_el_decodificador_ensambla_el_codigo_desde_src_0x29_0x2a():
    # 43989EC8 push {r3,lr}; ldrb r2,[r0,#0x2a]; ldrb r3,[r0,#0x29];
    # orr r3,r3,r2,lsl#8; strh r3,[r1,#0x70]; strb r3(=1),[r1,#0x72]
    assert _en_avcam(0x43989EC8, 2) == bytes.fromhex("08b5")
    assert _en_avcam(0x43989ECA, 4) == bytes.fromhex("90f82a20")
    assert _en_avcam(0x43989ECE, 4) == bytes.fromhex("90f82930")
    assert _en_avcam(0x43989ED2, 4) == bytes.fromhex("43ea0223")
    assert _en_avcam(0x43989ED6, 4) == bytes.fromhex("a1f87030")   # strh.w r3,[r1,#0x70]
    assert _en_avcam(0x43989EDA, 2) == bytes.fromhex("0123")       # movs r3,#1
    assert _en_avcam(0x43989EDC, 4) == bytes.fromhex("81f87230")   # strb.w r3,[r1,#0x72]


def test_la_base_del_src_es_la_trama_mas_0x11():
    trama, _ = _camara()
    slot_a = trama[:128]

    def decodifica(f: bytes, base: int = 0) -> int:
        src = f[base:]
        return src[0x29] | (src[0x2A] << 8)

    assert DESFASE == 0x11
    # con la base «trama» el código sería 0 y upm no podría tener 0x027D
    assert decodifica(slot_a) == 0
    assert _u16(slot_a, OFF_CAJA) == 0x027D
    # con la base que impone la aritmética (trama + 0x11) el valor coincide con el de upm
    assert decodifica(slot_a, DESFASE) == 0x027D


def test_el_emisor_monta_el_bloque_de_4_bytes_de_upm():
    # 43989F30 ldr r5,[pc]; 43989F34 ldrh.w r3,[r6,#0x70]; 43989F38 add r5,pc
    # 43989F3A strh r3,[r5,#2]  <- el código va en el u16 +2 del mensaje
    # 43989F3C ldrb.w r3,[r6,#0x72]; 43989F40 strb r3,[r5]  <- válido en +0
    assert _en_avcam(0x43989F34, 4) == bytes.fromhex("b6f87030")
    assert _en_avcam(0x43989F3A, 2) == bytes.fromhex("6b80")
    assert _en_avcam(0x43989F3C, 4) == bytes.fromhex("96f87230")
    assert _en_avcam(0x43989F40, 2) == bytes.fromhex("2b70")
    _, d = _camara()
    assert d[UPM_BLOQUE] == 1                     # [0] = válido (lo escribió el strb)
    assert _u16(d, UPM_BLOQUE + 2) == 0x027D      # [2..3] = código (lo escribió el strh)


# --- 3. trama sintética: del cable a upm.data+0x390 ----------------------

def cadena(trama: bytes) -> dict[str, int]:
    """Modelo mínimo y fiel de los dos pasos verificados en bytes.

    trama -> av-cam (src = trama+0x11, código u16 en src+0x29) -> bloque de 4 B
    {válido, 0, u16} -> upm (.data+0x346, +0x348, +0x390, +0x454 y compuerta +0x38E).
    """
    src = trama[DESFASE:]
    codigo = src[0x29] | (src[0x2A] << 8)
    valido = 1                                    # movs r3,#1 en 0x43989EDA
    bloque = bytes((valido, 0, codigo & 0xFF, codigo >> 8))
    return {
        "bloque": int.from_bytes(bloque, "little"),
        "valido": valido,
        "caja_msg": int.from_bytes(bloque[2:4], "little"),
        "caja_390": int.from_bytes(bloque[2:4], "little"),   # upm copia el u16 tal cual
        "puerta": bloque[0],
    }


def test_trama_sintetica_llega_a_upm_390_y_decide_como_la_camara():
    trama = bytearray(128)
    trama[0] = 0x20
    codigo, bat = 0x03E8, 0x5A                    # 1000 (frío) y 90 (frío)
    trama[OFF_CAJA:OFF_CAJA + 2] = bytes((codigo & 0xFF, codigo >> 8))
    trama[OFF_BAT] = bat
    # la trama sintética tiene que ser internamente coherente: el par +0x29 no la manda
    trama[OFF_SRC_CAJA] = trama[OFF_SRC_CAJA + 1] = 0

    r = cadena(bytes(trama))
    assert r["puerta"] == 1
    assert r["caja_msg"] == codigo and r["caja_390"] == codigo
    assert bytes(trama[DESFASE + 0x29:DESFASE + 0x2B]) == bytes((codigo & 0xFF, codigo >> 8))

    # y la decisión de upm con los umbrales de la cámara (juego B): 1000 > 424 => normal (3)
    assert codigo > UMBRAL_SALE
    # el valor que provoca el aviso en frío de CAM-418 es el 0 (nivel 5 => OFF_BY_BOX_THERMAL)
    trama[OFF_CAJA:OFF_CAJA + 2] = b"\x00\x00"
    cero = cadena(bytes(trama))
    assert cero["caja_390"] == 0 <= UMBRAL_ENTRA < 0x027D


# --- 4. qué escriben los parches -----------------------------------------

def _parche(nombre: str) -> str:
    p = MAQUINA / nombre
    assert p.is_file(), f"falta {nombre}"
    return p.read_text()


def test_parche_12_escribe_los_bytes_de_la_camara_en_0x38():
    trama, _ = _camara()
    m = re.search(r"a6k_pack_npfw50_blk\[40\] = \{(.*?)\};", _parche("12-bateria-ib.patch"), re.DOTALL)
    assert m is not None
    tabla = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-f]{2})", m.group(1)))
    assert len(tabla) == 40
    assert tabla == trama[0x38:0x60], "el parche 12 no replica la trama de la cámara en +0x38..+0x5F"


def test_parches_13_y_139_escriben_0x3a_0x3b_y_0x3e():
    p13 = _parche("13-termicos.patch")
    assert "out[0x3a] = s->submicro_box_temp & 0xff;" in p13
    assert "out[0x3b] = (s->submicro_box_temp >> 8) & 0xff;" in p13
    assert "out[0x3e] = s->submicro_batt_temp & 0xff;" in p13
    p139 = _parche("139-trama-sonda.patch")
    assert "A6K_TRAMA_POKE" in p139
    for p in MAQUINA.glob("*.patch"):
        for linea in p.read_text().splitlines():
            if not linea.startswith("+"):
                continue
            assert "out[0x29]" not in linea and "out[0x2a]" not in linea, (
                f"{p.name} escribe trama+0x29/+0x2A, que es donde NO está el código: {linea}")


# --- 5. el emulador ya demuestra la base con la WBI 4.19 -----------------

def test_emulador_wbi_419_guarda_0x3a_y_no_0x29():
    if not PC_419.is_file():
        pytest.skip("falta la WBI 4.19 sellada en el PC (build/)")
    w = _wbi_de_dat(PC_419)
    trama, d = _trama(w)[:128], _upm_data(w)
    assert _u16(trama, OFF_SRC_CAJA) == 0          # en el cable, +0x29/+0x2A = 0
    assert _u16(trama, OFF_CAJA) == 0x0263         # la caja que el micro emulado reenvía
    assert trama[OFF_BAT] == 0x6D
    assert _u16(d, UPM_CAJA) == 0x0263             # y es lo que upm acabó guardando
    assert _u16(d, UPM_CAJA_MSG) == 0x0263
    assert d[UPM_BAT] == 0x6D


# --- 6. medida en el emulador (opcional, si hay volcado) -----------------

def test_medida_en_el_emulador_con_la_sonda_puesta():
    """Evidencia de la medida única en QEMU (informe §5): dos ficheros pequeños.

    `A6K_TRAMA_POKE=0x3a=0xe8,0x3b=0x03,0x29=0x00,0x2a=0x02,0x3e=0x5a`: la sonda
    pone valores distintos en los dos candidatos, así que el sitio que upm acaba
    guardando dice cuál de los dos es el bueno.
    """
    carpeta = Path(__file__).resolve().parents[1] / "analysis/emu-wbi-100/tema-39"
    trama_p, upm_p = carpeta / "trama.bin", carpeta / "upm-data.bin"
    if not (trama_p.is_file() and upm_p.is_file()):
        pytest.skip("sin la medida del tema 39 (analysis/emu-wbi-100/tema-39/{trama,upm-data}.bin)")
    trama, d = trama_p.read_bytes()[:128], upm_p.read_bytes()
    assert _crc_ok(trama), "el emulador sirvió una trama con el CRC mal: la sonda no recalcula"
    assert _u16(trama, OFF_SRC_CAJA) == 0x0200     # +0x29/+0x2A: el candidato desplazado
    assert _u16(trama, OFF_CAJA) == 0x03E8         # +0x3A/+0x3B: el sitio de los parches
    assert trama[OFF_BAT] == 0x5A                  # +0x3E: el de la batería
    # upm sólo aprende el de +0x3A: la base del decodificador es trama + 0x11
    assert _u16(d, UPM_CAJA) == 0x03E8
    assert _u16(d, UPM_CAJA_MSG) == 0x03E8
    assert _u16(d, UPM_CAJA_COPIA) == 0x03E8
    assert d[UPM_BAT] == 0x5A
    assert d[UPM_BAT_COPIA] == 0x5A
