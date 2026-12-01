"""Tema 30 (EMU-WBI-100) — la decisión del factor 19 dentro de upm.

Qué fija este test (todo MEDIDO sobre ficheros del repo o leído en la traza):

1. La tabla de umbrales de caja y los desplazamientos que usa el parche de traza
   (`scripts/emu/maquina/130-termica-traza.patch`) son los del desensamblado de
   `upm_calc_heat_alert_box` (`upm.ko:.text+0x6968`); este test compara el C con
   el modelo sombra en Python para que no deriven.
2. Con los datos sellados —cámara 4.11 y 4.20 del PC— el modelo sombra
   reproduce exactamente los estados que upm tiene guardados (3/3/3) y da nivel
   2: **no** dispara el 19.  Es la casilla «no dispara» de la tabla del informe.
3. Dos temperaturas sobre el mismo `.data` sellado: 637 (frío, nivel 2, sin
   factor) y 0x0000 (caliente, nivel 5, factor 19).  Más los dos extremos que el
   código trata aparte: 0xffff = sin dato (nivel 1) y 401 = justo el umbral del
   tercer nivel.
4. La traza del emulador (si se deja en `A6000_EMU_TRAZAS`) dice lo mismo que el
   modelo: `nivel=2 factor19=no` con los códigos de la trama y `factor19=si`
   cuando se le piden 0x0000.

Informe: `reports/emu-wbi-100/tema-30-off19.md`.
"""
from __future__ import annotations

import io
import os
import re
import struct
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KO = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"
PARCHE = ROOT / "scripts/emu/maquina/130-termica-traza.patch"
ORDEN = ROOT / "scripts/emu/maquina/orden.txt"
CAM_411 = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
PC_420 = ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"
PC_419 = ROOT / "build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19/firmware_packed.dat"

# upm.ko:.data — desplazamientos absolutos (el código usa base = .data+0x50)
GATE_CAJA = 0x38E          # compuerta de upm_calc_heat_alert_box
TEMP_CAJA = 0x390          # ldrh [base+0x340]
TEMP_CAJA_MSG = 0x348      # respaldo: valor del mensaje 0x2802DF
TEMP_CAJA_COPIA = 0x454
ESTADOS_CAJA = (0x140, 0x144, 0x148)
ESTADOS_BAT = (0x130, 0x134, 0x138)
KIND = 0x120               # upm_copy_heat_alert_box pone 1 (caja)
LEVEL = 0x124
TABLA_SEL = 0xD0           # tabla de bytes con signo; índice .data+0x2b8/0x2ba
SEL = (0x2B8, 0x2B9, 0x2BA, 0x2BB)
GATES_CD = (0x3D4, 0x498, 0x356, 0x41A)   # fuerzan el grupo C/D

# Los cuatro juegos de umbrales: 5 x 10 bits = byte bajo + 2 bits altos en +0x1c..+0x20
JUEGOS = {
    "A": ((0x290, 0x291, 0x294, 0x295, 0x298), (0x2AC, 0x2AD, 0x2B0, 0x2B1, 0x2B4)),
    "B": ((0x250, 0x251, 0x254, 0x255, 0x258), (0x26C, 0x26D, 0x270, 0x271, 0x274)),
    "C": ((0x284, 0x285, 0x288, 0x289, 0x28C), (0x2A0, 0x2A1, 0x2A4, 0x2A5, 0x2A8)),
    "D": ((0x244, 0x245, 0x248, 0x249, 0x24C), (0x260, 0x261, 0x264, 0x265, 0x268)),
}


# --- utilidades de lectura ------------------------------------------------

def _sec(elf, nombre: str):
    from typing import Any, cast

    sec = elf.get_section_by_name(nombre)
    assert sec is not None, nombre
    return cast(Any, sec)


def _ko_data() -> bytes:
    from elftools.elf.elffile import ELFFile

    return _sec(ELFFile(io.BytesIO(KO.read_bytes())), ".data").data()


def _tmp() -> Path:
    """Carpeta de trabajo para las WBI (cientos de MB): fuera de /tmp si se puede."""
    base = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu")
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=base))


def _wbi_de_dat(dat: Path) -> Path:
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]

    tmp = _tmp()
    ms, _ = A.miembros(dat, tmp)
    w = tmp / "nflasha5"
    w.write_bytes(ms[A.PD + "nflasha5"])
    return w


def _wbi_de_partes(carpeta: Path) -> Path:
    tmp = _tmp()
    w = tmp / "nflasha5"
    with open(w, "wb") as f:
        f.writelines((carpeta / f"part0{i}.bin").read_bytes() for i in range(8))
    return w


def _upm_data(wbi: Path) -> bytes:
    """`.data` de upm tal como está en la RAM de una WBI (ventana única sin reubicar)."""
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
    d = _ko_data()
    reub = {e["r_offset"] for e in _sec(ELFFile(io.BytesIO(KO.read_bytes())), ".rel.data").iter_relocations()}
    for o in range(0, len(d) - 24, 4):
        w = d[o:o + 24]
        if any(w) and len(set(w)) > 6 and not any((o + k) in reub for k in range(0, 24, 4)):
            pos = [i for i in range(0, len(blob) - 24, 4) if blob[i:i + 24] == w]
            if len(pos) == 1:
                ini = pos[0] - o
                return blob[ini:ini + len(d)]
    raise AssertionError("no se encontró `.data` de upm en la WBI")


def _u32(b: bytes, o: int) -> int:
    return struct.unpack_from("<I", b, o)[0]


def _u16(b: bytes, o: int) -> int:
    return struct.unpack_from("<H", b, o)[0]


# --- modelo sombra (el mismo que el parche 130) ---------------------------

def umbrales(d: bytes, juego: str) -> tuple[int, ...]:
    lo, hi = JUEGOS[juego]
    return tuple(d[l] | ((d[h] << 8) & 0x300) for l, h in zip(lo, hi, strict=True))


def elige_juego(d: bytes) -> tuple[str, str]:
    """Devuelve (juego, grupo) como upm_calc_heat_alert_box (0x69ec-0x6b2c)."""
    grupo = "A/B"
    if not (_u16(d, GATES_CD[0]) == 0 and _u16(d, GATES_CD[1]) == 0
            and d[GATES_CD[2]] != 1 and d[GATES_CD[3]] != 1):
        grupo = "C/D"
    s = [d[o] for o in SEL]
    casa = bool(s[0]) and struct.unpack_from("<b", d, TABLA_SEL + s[0])[0] == s[1]
    if not casa:
        casa = bool(s[2]) and struct.unpack_from("<b", d, TABLA_SEL + s[2])[0] == s[3]
    if grupo == "C/D":
        return ("C" if casa else "D"), grupo
    return ("A" if casa else "B"), grupo


def sombra_caja(d: bytes) -> dict:
    """upm_calc_heat_alert_box + upm_copy_heat_alert_box sobre un `.data` dado."""
    if d[GATE_CAJA] != 1:
        return {"estados": (1, 1, 1), "nivel": 1, "juego": None, "umbrales": (), "motivo": "compuerta 0x38e!=1"}
    t = struct.unpack_from("<h", d, TEMP_CAJA)[0]
    if t == -1:
        return {"estados": (1, 1, 1), "nivel": 1, "juego": None, "umbrales": (), "motivo": "caja 0xffff (sin dato)"}
    juego, _grupo = elige_juego(d)
    um = umbrales(d, juego)
    est = [_u32(d, o) for o in ESTADOS_CAJA]
    if est[0] == 2:
        est[0] = 2 if t <= um[1] else 3
    elif est[0] == 3:
        est[0] = 2 if t <= um[0] else 3
    if est[1] == 2:
        est[1] = 2 if t <= um[3] else 3
    elif est[1] == 3:
        est[1] = 2 if t <= um[2] else 3
    est[2] = 2 if t <= um[4] else 3
    if est[2] == 2:
        nivel = 5
    elif est[1] == 2:
        nivel = 4
    elif est[0] == 2:
        nivel = 3
    elif est == [3, 3, 3]:
        nivel = 2
    else:
        nivel = 1
    motivo = "aviso" if nivel >= 3 else "normal" if nivel == 2 else "sin dato"
    return {"estados": tuple(est), "nivel": nivel, "juego": juego, "umbrales": um, "motivo": motivo}


def con_caja(d: bytes, codigo: int) -> bytes:
    """El mismo .data con el código de caja que se quiera (las tres copias)."""
    b = bytearray(d)
    for o in (TEMP_CAJA, TEMP_CAJA_MSG, TEMP_CAJA_COPIA):
        struct.pack_into("<H", b, o, codigo & 0xFFFF)
    return bytes(b)


def factor19(d: bytes) -> dict:
    r = sombra_caja(d)
    r["factor19"] = _u32(d, KIND) == 1 and r["nivel"] >= 3
    return r


# --- 1. el parche y el modelo no derivan ----------------------------------

def test_el_parche_esta_en_la_pila_y_declara_la_propiedad():
    assert PARCHE.is_file(), "falta scripts/emu/maquina/130-termica-traza.patch"
    if "130-termica-traza.patch" not in ORDEN.read_text().split():
        pytest.skip("falta en orden.txt: lo añade el orquestador al integrar la pila")
    texto = PARCHE.read_text()
    assert 'object_class_property_add_str(oc, "termica"' in texto
    assert "termica=si necesita trazas=FILE" in texto


def test_la_tabla_de_umbrales_del_parche_casa_con_el_modelo():
    texto = PARCHE.read_text()
    anadido = "\n".join(ln[1:] for ln in texto.splitlines() if ln.startswith("+"))

    def tabla(nombre: str) -> list[tuple[int, ...]]:
        m = re.search(nombre + r"\[4\]\[5\] = \{(.*?)\n\};", anadido, re.DOTALL)
        assert m, nombre
        filas = re.findall(r"\{([^}]*)\}", m.group(1))
        assert len(filas) == 4, nombre
        return [tuple(int(x, 16) for x in f.replace("0x", "").split(",")) for f in filas]

    lo, hi = tabla("a6k_termica_lo"), tabla("a6k_termica_hi")
    for i, juego in enumerate("ABCD"):
        assert lo[i] == JUEGOS[juego][0], (juego, lo[i])
        assert hi[i] == JUEGOS[juego][1], (juego, hi[i])
    # y las compuertas del grupo y la tabla de índices, citadas tal cual
    for off in (GATE_CAJA, TEMP_CAJA, TABLA_SEL):
        assert f"0x{off:x}" in texto, hex(off)
    assert "0x2b8 + i" in texto, "los selectores .data+0x2b8..0x2bb" 


# --- 2. con los datos sellados, upm no debe disparar 19 -------------------

@pytest.mark.parametrize("origen", ["camara411", "pc420", "pc419"])
def test_los_datos_sellados_no_disparan_el_19(origen: str):
    if origen == "camara411":
        if not (CAM_411 / "part00.bin").is_file():
            pytest.skip("falta la WBI 4.11 de la cámara")
        d = _upm_data(_wbi_de_partes(CAM_411))
    else:
        dat = PC_420 if origen == "pc420" else PC_419
        if not dat.is_file():
            pytest.skip(f"falta {dat.relative_to(ROOT)}")
        d = _upm_data(_wbi_de_dat(dat))
    r = factor19(d)
    # el modelo sombra reproduce los estados que upm tiene guardados...
    assert r["estados"] == tuple(_u32(d, o) for o in ESTADOS_CAJA), r
    # ...y con el código de caja de su sesión la decisión es NO disparar
    assert r["juego"] == "B"
    assert r["umbrales"] == (416, 424, 0, 0, 401), r["umbrales"]
    assert r["nivel"] == 2 and r["factor19"] is False, r
    assert r["nivel"] == _u32(d, LEVEL), "el nivel sombra debe coincidir con .data+0x124"
    assert _u32(d, KIND) == 1, "el informe es de caja (kind=1)"


# --- 3. dos temperaturas --------------------------------------------------

def test_dos_temperaturas_sobre_el_mismo_sellado():
    if not PC_420.is_file():
        pytest.skip("falta la 4.20 sellada en el PC")
    d = _upm_data(_wbi_de_dat(PC_420))
    frio = factor19(con_caja(d, 637))
    caliente = factor19(con_caja(d, 0x0000))
    assert frio["nivel"] == 2 and frio["factor19"] is False, frio
    assert caliente["nivel"] == 5 and caliente["factor19"] is True, caliente
    assert caliente["estados"] == (2, 2, 2), caliente
    # 0xffff sigue siendo «sin dato»: no dispara (el filtro `cmn r1,#1` de 0x699c)
    sin_dato = factor19(con_caja(d, 0xFFFF))
    assert sin_dato["nivel"] == 1 and sin_dato["factor19"] is False, sin_dato
    # justo el umbral del tercer nivel (401): entra en aviso
    borde = factor19(con_caja(d, 401))
    assert borde["nivel"] == 5 and borde["factor19"] is True, borde
    # un código por encima del de salida (424) se queda normal
    tibio = factor19(con_caja(d, 425))
    assert tibio["nivel"] == 2, tibio


def test_el_grupo_cd_se_elige_con_sus_compuertas():
    if not PC_420.is_file():
        pytest.skip("falta la 4.20 sellada en el PC")
    d = bytearray(_upm_data(_wbi_de_dat(PC_420)))
    assert elige_juego(bytes(d)) == ("B", "A/B")
    struct.pack_into("<H", d, GATES_CD[0], 1)
    juego, grupo = elige_juego(bytes(d))
    assert grupo == "C/D" and juego == "D", (juego, grupo)
    # el juego D, leído con sus desplazamientos escritos a mano (0x244.. y 0x260..)
    d = bytes(d)
    esperado = tuple(d[lo] | ((d[hi] << 8) & 0x300)
                     for lo, hi in zip((0x244, 0x245, 0x248, 0x249, 0x24C),
                                       (0x260, 0x261, 0x264, 0x265, 0x268), strict=True))
    assert umbrales(d, "D") == esperado


# --- 4. la traza medida en el emulador ------------------------------------

def test_la_traza_del_emulador_dice_lo_mismo():
    ruta = os.environ.get("A6000_EMU_TRAZAS")
    if not ruta:
        pytest.skip("sin A6000_EMU_TRAZAS (fichero trazas.txt de una sesión con termica=si)")
    lineas = [ln for ln in Path(ruta).read_text(errors="replace").splitlines() if "ev=termica" in ln]
    assert lineas, "la traza no tiene ninguna línea ev=termica*"
    assert any("ev=termica_base" in ln for ln in lineas), "la traza no localizó upm .data"
    frias = [ln for ln in lineas if "nivel=2" in ln and "factor19=no" in ln]
    assert frias, "ninguna medida con los códigos de la trama (nivel 2, sin factor)"
    calientes = [ln for ln in lineas if "factor19=si" in ln]
    if os.environ.get("A6000_EMU_TERMICA_CALIENTE"):
        assert calientes, "con thermal-codes=0x0000 la traza debía dar factor19=si"
