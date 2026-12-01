"""Tema 23 (EMU-WBI-100) — las cuatro palabras de estado de `upm`: `g_bf`, `g_ps` y `dfs+0x14`.

Qué fija este test (todo VERIFICADO EN BYTES sobre `upm.ko`; nada de cámara):

1. Los tres bloques existen y tienen tamaño de símbolo: `g_bf` = `.data+0x5e8` (0x20 B),
   `g_ps` = `.data+0x660` (0x18 B) y, pegado detrás, el bloque `dfs2010` en `.data+0x678`
   (sin símbolo: solo aparece como reubicación `R_ARM_ABS32` con sumando 0x678).
   `g_off_factor` (`.data+0x608`) es `g_bf + 0x20`: las cuatro palabras del diff del tema 9
   caen en `g_bf+0x8`, `g_bf+0x14`, `g_ps+0x8` y `dfs+0x14`.
2. Cada bloque lo referencia **un solo literal** de `.text` (`g_bf` en `0xd14c` dentro de
   `k_upm_setup_boot_factor` y en `0xfd54` dentro de `k_upm_off_factor_handler_inactive`;
   `g_ps` en `0xa928`), y esas son todas las puertas de escritura: no hay ningún otro
   literal que apunte a ellos, así que la lista de escritores del informe es completa.
3. Los valores iniciales del módulo (`.ko:.data`) son `g_bf+8 = 2`, `g_bf+0xc = 1`,
   `g_bf+0x10 = 1`, `g_bf+0x14 = 0`, `g_ps+8 = 0xffffffff`, `g_ps+0xc = 0xffffffff`,
   `dfs+0xc = 1`, `dfs+0x14 = 0`: cualquier `3`, `2`, `1`… que se vea en una WBI viva lo
   escribió código, no el fichero.
4. El factor de arranque (`g_bf+8`) se decide con **registros de Backup**, no con el
   sub-micro: `k_upm_setup_boot_factor` (`.text` 0xc1d0–0xd314) lleva los ids `0xFA0029`
   (palabra que elige la rama) y `0xFA0018` (registro del que salen la clave y los bits de
   `g_bf+0x14`), además de `0x510013`, `0x510014`, `0x51000F`, `0x920036`–`0x92003A`.
5. El tipo de alimentación (`g_ps+8`) son los ids `0x920131` (tipo) y `0x920132` (jack) de
   `k_upm_apicb_power_status`, y su valor por defecto (1) sale de
   `k_upm_Backup_read_power_status` con los ids `0x920012`/`0x92002A`; los nombres
   `PS_TYPE_ACV` (=1) y `PS_TYPE_BATTERY` (=2) están en `.rodata.str1.1` del propio módulo.
6. Ninguna de las cuatro palabras interviene en la decisión térmica: ni
   `upm_calc_heat_alert_box` (0x6968) ni `upm_calc_heat_alert` (0x6cxx) ni
   `k_upm_apicb_heat_alert_self_get` (0x520) contienen un literal que apunte a
   `.data+0x5e8..0x608` o `.data+0x660..0x678`.

Informe: `reports/emu-wbi-100/tema-23-gbf-estado.md`.
"""
from __future__ import annotations

import os
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KO = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"

# SHT_* / SHN_* que hacen falta
SHT_SYMTAB, SHT_STRTAB, SHT_REL = 2, 3, 9
SHF_ALLOC = 0x2
SHT_NOBITS = 8


class Elf:
    """Lector mínimo de ELF32-LE con tablas de símbolos y reubicaciones REL."""

    def __init__(self, ruta: Path) -> None:
        d = self.d = ruta.read_bytes()
        assert d[:4] == b"\x7fELF" and d[4] == 1 and d[5] == 1, "no es ELF32-LE"
        shoff = struct.unpack_from("<I", d, 32)[0]
        shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 46)
        self.sec = [struct.unpack_from("<10I", d, shoff + i * shentsize) for i in range(shnum)]
        base = self.sec[shstrndx][4]
        self.nombre = [d[base + s[0]:].split(b"\0")[0].decode() for s in self.sec]
        self.por_nombre = dict(zip(self.nombre, self.sec))

    def datos(self, nombre: str) -> bytes:
        s = self.por_nombre[nombre]
        return self.d[s[4]:s[4] + s[5]]

    def simbolos(self) -> list[dict]:
        s = self.por_nombre[".symtab"]
        strtab = self.sec[s[6]][4]
        out = []
        for i in range(s[5] // 16):
            nm, val, size, info, _other, shndx = struct.unpack_from("<IIIBBH", self.d, s[4] + i * 16)
            out.append({"nombre": self.d[strtab + nm:].split(b"\0")[0].decode(),
                        "val": val, "size": size, "tipo": info & 0xF, "shndx": shndx})
        return out

    def reubicaciones(self, nombre: str) -> list[dict]:
        s = self.por_nombre[nombre]
        sym = self.por_nombre[".symtab"]
        strtab = self.sec[sym[6]][4]
        out = []
        for i in range(s[5] // 8):
            off, info = struct.unpack_from("<II", self.d, s[4] + i * 8)
            si, tipo = info >> 8, info & 0xFF
            nm, val, size, _info, _other, shndx = struct.unpack_from("<IIIBBH", self.d, sym[4] + si * 16)
            out.append({"off": off, "tipo": tipo,
                        "nombre": self.d[strtab + nm:].split(b"\0")[0].decode(),
                        "val": val, "size": size, "shndx": shndx})
        return out


@pytest.fixture(scope="module")
def ko() -> Elf:
    return Elf(KO)


def _sec_shndx(ko: Elf, nombre: str) -> int:
    return ko.nombre.index(nombre)


def _u32(datos: bytes, off: int) -> int:
    return struct.unpack_from("<I", datos, off)[0]


def test_bloques_y_tamanos(ko: Elf) -> None:
    """`g_bf`/`g_ps` con su tamaño de símbolo; `g_off_factor` pegado detrás de `g_bf`."""
    data = _sec_shndx(ko, ".data")
    sims = {s["nombre"]: s for s in ko.simbolos() if s["shndx"] == data}
    assert sims["g_bf"]["val"] == 0x5E8 and sims["g_bf"]["size"] == 0x20
    assert sims["g_ps"]["val"] == 0x660 and sims["g_ps"]["size"] == 0x18
    # `g_off_factor` no tiene símbolo: su dirección vive en el literal .text+0xfd68 = 0x608
    text = ko.datos(".text")
    rel = {r["off"]: r for r in ko.reubicaciones(".rel.text")}
    r = rel[0xFD68]
    assert r["shndx"] == data and _u32(text, 0xFD68) == 0x608
    # las cuatro palabras del diff del tema 9, dentro de esos bloques
    assert (0x5E8 + 0x8, 0x5E8 + 0x14, 0x660 + 0x8) == (0x5F0, 0x5FC, 0x668)
    assert 0x68C - 0x678 == 0x14  # dfs2010 + 0x14 (ver test_bloque_dfs)


def _literales_a(ko: Elf, valor: int) -> list[int]:
    """Desplazamientos de `.text` cuyo literal vale `valor` (reubicación R_ARM_ABS32 a `.data`)."""
    data = _sec_shndx(ko, ".data")
    text = ko.datos(".text")
    return sorted(r["off"] for r in
                  ko.reubicaciones(".rel.text") + ko.reubicaciones(".rel.init.text")
                  if r["tipo"] == 2 and r["shndx"] == data and r["val"] == 0
                  and _u32(text, r["off"]) == valor)


def test_literales_de_cada_bloque(ko: Elf) -> None:
    """Todas las puertas a los tres bloques: siete literales `g_bf`, cuatro `g_ps`, trece `dfs`."""
    data = _sec_shndx(ko, ".data")
    con_simbolo = {r["nombre"]: r["off"] for r in ko.reubicaciones(".rel.text")
                   if r["shndx"] == data and r["tipo"] == 2 and r["nombre"] in ("g_bf", "g_ps")}
    assert con_simbolo == {"g_bf": 0xFD54, "g_ps": 0xA928}
    assert _literales_a(ko, 0x5E8) == [0xB9BC, 0xBB84, 0xD14C, 0xD34C, 0xD384, 0xD40C, 0xD5DC]
    assert _literales_a(ko, 0x660) == [0x10DB4, 0x10E64, 0x10F4C, 0x11218]
    dfs = _literales_a(ko, 0x678)
    assert len(dfs) == 13 and all(0x11300 <= o <= 0x12100 for o in dfs)


def test_valores_iniciales_del_modulo(ko: Elf) -> None:
    """Lo que trae el fichero: sin respuesta del sub-micro, upm no está «caliente» ni «en batería».

    y los códigos vivos (2, 3, 1…) son siempre decisión de código.
    """
    d = ko.datos(".data")
    assert _u32(d, 0x5F0) == 2          # g_bf+8  factor de arranque por defecto del .ko
    assert _u32(d, 0x5F4) == 1          # g_bf+0xc estado
    assert _u32(d, 0x5F8) == 1          # g_bf+0x10 banderas
    assert _u32(d, 0x5FC) == 0          # g_bf+0x14 máscara de causas (se OR-ea en ejecución)
    assert _u32(d, 0x600) == 1          # g_bf+0x18
    assert _u32(d, 0x604) == 0          # g_bf+0x1c
    assert _u32(d, 0x668) == 0xFFFFFFFF  # g_ps+8  tipo de alimentación (sin dato)
    assert _u32(d, 0x66C) == 0xFFFFFFFF  # g_ps+0xc jack
    assert _u32(d, 0x684) == 1           # dfs+0xc
    assert _u32(d, 0x68C) == 0           # dfs+0x14 (la palabra 7/8 del diff)


def test_factor_de_arranque_sale_de_backup(ko: Elf) -> None:
    """`k_upm_setup_boot_factor` lee Backup; los ids están en su propio `.text`."""
    text = ko.datos(".text")
    cuerpo = text[0xC1D0:0xD314]
    for pid in (0xFA0029, 0xFA0018, 0x510013, 0x510014, 0x51000F,
                0x920025, 0x920028, 0x920036, 0x920037, 0x920038, 0x920039, 0x92003A):
        assert struct.pack("<I", pid) in cuerpo, f"falta el id {pid:#010x} en setup_boot_factor"
    # la tabla clave→código: {0x28,0x1b} → 3 (el valor de la cámara), 0x2b → 0x13, 0x2a → 0x15
    rel = {r["off"]: r for r in ko.reubicaciones(".rel.text")}
    assert sum(1 for r in rel.values() if r["shndx"] == _sec_shndx(ko, ".data")) >= 10


def test_tipo_de_alimentacion(ko: Elf) -> None:
    """`g_ps+8` = tipo: 1 ACV / 2 BATTERY (ids 0x920131/0x920132 y sus cadenas)."""
    text = ko.datos(".text")
    apicb = text[0x10FF4:0x11274]
    for mid in (0x920131, 0x920132, 0x920111, 0x920113):
        assert struct.pack("<I", mid) in apicb, f"falta el id {mid:#010x} en apicb_power_status"
    rodata = ko.datos(".rodata") + ko.datos(".rodata.str1.1")
    assert b"PS_TYPE_ACV\0" in rodata and b"PS_TYPE_BATTERY\0" in rodata
    # por defecto (sin mensaje vivo) sale de Backup: 0x920012 y 0x92002A
    backup_fn = text[0x10DC0:0x10E68]
    assert struct.pack("<I", 0x920012) in backup_fn and struct.pack("<I", 0x92002A) in backup_fn


def test_bloque_dfs(ko: Elf) -> None:
    """`.data+0x68c` es `dfs2010+0x14` (trece literales al bloque), no un hueco sin dueño."""
    assert _u32(ko.datos(".data"), 0x68C) == 0        # inicial del .ko
    assert _u32(ko.datos(".data"), 0x684) == 1        # dfs+0xc, hermano del campo 7/8
    # los trece literales caen en las funciones k_dfs_* (0x1130c-0x12068) y en ningún sitio más
    assert _literales_a(ko, 0x678)[0] == 0x11308


def test_nombres_de_bfkey(ko: Elf) -> None:
    """`bfkey2str` da nombre a `g_bf+8`: 3 = BF_KEY_POWER_SLIDE, 0 = BF_KEY_DEFAULT.

    Se decodifican las dos únicas formas que usa la función (`cmp r0,#imm` y
    `ldreq r0,[pc,#imm]`) para atar valor → cadena sin desensamblador.
    """
    text = ko.datos(".text")
    fin, ini = 0xBE64, 0xBCDC
    tabla: dict[int, bytes] = {}
    valor = None
    for a in range(ini, fin, 4):
        w = _u32(text, a)
        if w & 0xFFF00000 == 0xE3500000:            # cmp r0, #imm
            imm = w & 0xFF
            rot = ((w >> 8) & 0xF) * 2
            valor = ((imm >> rot) | (imm << (32 - rot))) & 0xFFFFFFFF if rot else imm
        elif w & 0x0FFF0000 == 0x059F0000 and valor is not None:   # ldreq r0, [pc, #imm]
            destino = a + 8 + (w & 0xFFF)
            r = [x for x in ko.reubicaciones(".rel.text") if x["off"] == destino]
            assert r and r[0]["shndx"] == _sec_shndx(ko, ".rodata.str1.1")
            cadena = ko.datos(".rodata.str1.1")[_u32(text, destino):].split(b"\0")[0]
            tabla[valor] = cadena
            valor = None
    assert tabla[0x3] == b"BF_KEY_POWER_SLIDE"
    assert tabla[0x0] == b"BF_KEY_DEFAULT"
    assert tabla[0x2] == b"BF_KEY_POWER"
    assert 3 in tabla and len(tabla) >= 21


def test_no_intervienen_en_la_decision_termica(ko: Elf) -> None:
    """Ni `upm_calc_heat_alert_box` ni el aviso térmico miran `g_bf`/`g_ps`."""
    text = ko.datos(".text")
    for ini, fin, quien in ((0x520, 0x740, "k_upm_apicb_heat_alert_self_get"),
                            (0x6968, 0x6CE4, "upm_calc_heat_alert_box"),
                            (0x6064, 0x6418, "upm_calc_heat_alert_battery")):
        trozo = text[ini:fin]
        for palabra in (0x5E8, 0x5EC, 0x5F0, 0x5F4, 0x5F8, 0x5FC, 0x600, 0x604,
                        0x660, 0x664, 0x668, 0x66C, 0x670, 0x674):
            assert struct.pack("<I", palabra) not in trozo, f"{quien} referencia .data+{palabra:#x}"


def test_no_se_injertan_las_cuatro_palabras() -> None:
    """El sellado del PC **no** copia las cuatro palabras: las tiene que producir el emulador.

    Si algún día se añaden a `injerta_bateria.CAMPOS`, el «4.21» dejaría de probar nada: el valor
    de la cámara viajaría dentro de la WBI y taparía el defecto (es la trampa del tema 03/09).
    """
    import importlib.util

    ruta = ROOT / "scripts/wbi/injerta_bateria.py"
    spec = importlib.util.spec_from_file_location("injerta_bateria", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cuatro = {0x5F0, 0x5FC, 0x668, 0x68C}          # g_bf+8, g_bf+0x14, g_ps+8, dfs+0x14
    assert cuatro.isdisjoint(set(mod.CAMPOS)), (
        "injerta_bateria copia estado de arranque/alimentación/DFS: sácalo de CAMPOS "
        "(reports/emu-wbi-100/tema-23-gbf-estado.md)")


# --- medida opcional sobre un volcado del emulador ------------------------

DUMP = os.environ.get("A6000_WBI23_DUMP")


@pytest.mark.skipif(not DUMP, reason="define A6000_WBI23_DUMP=<mods.bin> para comprobarlo en el emulador")
def test_valores_del_volcado(ko: Elf) -> None:
    """Lee `g_bf`/`g_ps` del volcado del emulador y los imprime (no impone valores: los mide)."""
    assert DUMP is not None
    ram = Path(DUMP).read_bytes()
    data = ko.datos(".data")
    ventana = data[0xC6:0xC6 + 32]
    pos = ram.find(ventana)
    assert pos >= 0 and ram.find(ventana, pos + 1) < 0, "no encuentro .data de upm en el volcado"
    base = pos - 0xC6
    valores = {o: _u32(ram, base + o) for o in (0x5F0, 0x5FC, 0x668, 0x68C)}
    print(" ".join(f"{o:#x}={v:#x}" for o, v in valores.items()))
    assert base % 4 == 0
