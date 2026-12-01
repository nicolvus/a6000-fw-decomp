"""EMU-WBI-100 tema 4 — factores de apagado: tabla completa y quién los emite.

Comprueba, sin arrancar QEMU y sin tocar la cámara:

1. **La tabla real de `libObj.so`** (dos copias en `.data.rel.ro`, 36 entradas de 12 B) coincide con
   `analysis/emu-wbi-100/factores_apagado.json`: mismos ids, mismos nombres y mismos desplazamientos.
2. **19 = `OFF_BY_BOX_THERMAL` y 29 = `OFF_BY_MEDIA_THERMAL`** están leídos de bytes (dejan de ser
   inferencia por orden); el id 14 no existe en la tabla.
3. **La marca de aviso de la interfaz** (`Not Set OffFactor` frente a `OffFactor` en los literales de
   `testSetCautionOffFactor`) coincide con el campo `caution_ui` del JSON: 19 pinta aviso, 29 no.
4. **Ningún emisor de `upm.ko` pide el factor 29**: se recorren los sitios que construyen
   `UPM_CMD_OFF_FACTOR` (0x920141) y los ids que escriben son {8, 15, 16, 17, 19, 23, 32} (más el id
   del llamante en las dos API públicas), nunca 0x1d.
5. **`SUS_ERROR` sólo con tipo 28**: los cuatro sitios que llaman a `k_upm_set_sus_error` van
   precedidos de la comparación del tipo de apagado (`g_upm+0x1c == 0x1c`).

Evidencia en disco (solo lectura):
  analysis/camera-extract/usr/lib/libObj.so          tabla de nombres (sha256 en el JSON)
  analysis/camera-extract/usr/kmod/upm.ko            emisores y máquina de estados
  analysis/emu-wbi-100/factores_apagado.json         tabla derivada que usan emulador y auditoría
  reports/emu-wbi-100/tema-04-factores.md            informe del tema
"""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIBOBJ = ROOT / "analysis/camera-extract/usr/lib/libObj.so"
UPM = ROOT / "analysis/camera-extract/usr/kmod/upm.ko"
JSON = ROOT / "analysis/emu-wbi-100/factores_apagado.json"

# Copias de la tabla en `.data.rel.ro` de libObj.so (VA == offset en el primer LOAD).
COPIAS = (0xFCC1A0, 0xFCC350)
ENTRADAS = 36
BYTES_ENTRADA = 12

SHA_LIBOBJ = "8e8a937aed23c2783e7bbee8a4afa2fb4bcd897606f190b17dccadd207d05b6a"
SHA_UPM = "6072d9e516bfb4c9a726d7d2111ecb1d2bb6eeca5b26fe44f3a1f864e1ceca6b"

# `upm.ko`: .text en el fichero, .rel.text, .symtab/.strtab (offsets del ELF de la captura).
UPM_TEXT_OFF = 0x34
UPM_TEXT_SIZE = 0x130E8
UPM_RELTEXT = (0x191E0, 0x51F8)
UPM_SYMTAB = (0x15D20, 0x1750 // 16)
UPM_STRTAB = 0x17470
MSG_OFF_FACTOR = 0x00920141
SITIOS_SUS_ERROR = ("k_upm_off_factor_handler_inactive", "k_upm_off_factor_handler_inacting_im",
                    "k_upm_off_factor_handler_inacting_app2", "k_upm_off_factor_handler_inacting_app")


def _leer(p: Path) -> bytes:
    if not p.exists():
        pytest.skip(f"falta {p}")
    return p.read_bytes()


def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _cstr(datos: bytes, off: int) -> str:
    fin = datos.find(b"\0", off)
    return datos[off:fin].decode("latin1")


def tabla_libobj(datos: bytes) -> list[dict]:
    """Lee las dos copias de la tabla {u32 id, u32 índice, char* nombre} y exige que coincidan."""
    copias = []
    for base in COPIAS:
        entradas = []
        for i in range(ENTRADAS):
            off = base + i * BYTES_ENTRADA
            ident, indice, ptr = struct.unpack_from("<III", datos, off)
            entradas.append({"id": ident, "indice": indice, "offset_nombre": ptr,
                             "nombre": _cstr(datos, ptr), "offset_entrada": off})
        copias.append(entradas)
    for a, b in zip(copias[0], copias[1]):
        assert (a["id"], a["indice"], a["nombre"]) == (b["id"], b["indice"], b["nombre"]), \
            "las dos copias de la tabla no dicen lo mismo"
    return copias[0]


def simbolos_upm(datos: bytes) -> list[tuple[str, int, int, int]]:
    symtab_off, nsym = UPM_SYMTAB
    out = []
    for k in range(nsym):
        base = symtab_off + k * 16
        nom, valor, tam, info, _otro, _shndx = struct.unpack_from("<IIIBBH", datos, base)
        out.append((_cstr(datos, UPM_STRTAB + nom) if nom else "", valor, tam, info))
    return out


def reloc_text_upm(datos: bytes) -> list[tuple[int, str, int]]:
    """(offset de la relocación, símbolo, tipo) de .rel.text."""
    syms = simbolos_upm(datos)
    off, tam = UPM_RELTEXT
    out = []
    for i in range(off, off + tam, 8):
        r_off, r_info = struct.unpack_from("<II", datos, i)
        idx, tipo = r_info >> 8, r_info & 0xFF
        out.append((r_off, syms[idx][0] if idx < len(syms) else "?", tipo))
    return out


# --- 1 y 2: la tabla --------------------------------------------------------

def test_tabla_libobj_coincide_con_json() -> None:
    datos = _leer(LIBOBJ)
    assert _sha(datos) == SHA_LIBOBJ, "libObj.so distinto del analizado: la tabla puede haber cambiado"
    tabla = tabla_libobj(datos)
    assert len(tabla) == ENTRADAS
    ids = [e["id"] for e in tabla]
    assert ids == sorted(ids) or set(ids) == set(range(5, 42)) - {14}
    assert set(ids) == set(range(5, 42)) - {14}, "los ids son 5..41 salvo el 14"
    assert [e["indice"] for e in tabla] == list(range(ENTRADAS)), "el segundo campo numera 0..35"

    doc = json.loads(_leer(JSON))
    por_id = {f["id"]: f for f in doc["factores"]}
    assert set(por_id) == set(ids), "el JSON y el binario no tienen los mismos ids"
    for e in tabla:
        f = por_id[e["id"]]
        assert f["nombre"] == e["nombre"]
        assert f["indice_tabla"] == e["indice"]
        assert int(f["offset_nombre"], 16) == e["offset_nombre"]
        assert f["id_hex"] == f"0x{e['id']:02x}"
        assert int(doc["generado_de"]["libObj.so"]["tabla_copias"]["copia_1"], 16) == COPIAS[0]
        assert int(doc["generado_de"]["libObj.so"]["tabla_copias"]["copia_2"], 16) == COPIAS[1]


def test_19_y_29_leidos_de_bytes() -> None:
    datos = _leer(LIBOBJ)
    tabla = {e["id"]: e["nombre"] for e in tabla_libobj(datos)}
    assert tabla[0x13] == "OFF_BY_BOX_THERMAL"
    assert tabla[0x1D] == "OFF_BY_MEDIA_THERMAL"
    assert 14 not in tabla, "el id 14 no tiene nombre en la tabla"
    # los siete nombres del informe §6c, ya verificados
    assert (tabla[13], tabla[15], tabla[16], tabla[20]) == (
        "OFF_BY_UPDATE", "OFF_BY_BATT_THERMAL", "OFF_BY_BATT_INVALID", "OFF_BY_SALVAGE")


def test_aviso_de_interfaz_segun_el_literal() -> None:
    datos = _leer(LIBOBJ)
    doc = json.loads(_leer(JSON))
    por_id = {f["id"]: f for f in doc["factores"]}
    vistos = 0
    for e in tabla_libobj(datos):
        ini = datos.rfind(b"\0", 0, e["offset_nombre"]) + 1
        literal = _cstr(datos, ini)
        if not literal.startswith("[M_ROOT] testSetCautionOffFactor"):
            assert por_id[e["id"]]["caution_ui"] is None, f"id {e['id']} sin literal de test"
            continue
        vistos += 1
        esperado = "no" if "Not Set OffFactor" in literal else "si"
        assert por_id[e["id"]]["caution_ui"] == esperado, f"id {e['id']}: {literal}"
    assert vistos == 25, "25 ids tienen literal propio en testSetCautionOffFactor"
    assert por_id[19]["caution_ui"] == "si", "BOX_THERMAL sí pinta aviso"
    assert por_id[29]["caution_ui"] == "no", "MEDIA_THERMAL no pinta aviso"


# --- 3 y 4: emisores y SUS_ERROR en upm.ko ---------------------------------

def _ids_off_factor(datos: bytes) -> dict[int, list[int]]:
    """Para cada construcción de UPM_CMD_OFF_FACTOR en .text, el id que acaba en [msg+4].

    El código carga el id del mensaje (0x920141) de un literal pool con `ldr rA, [pc, #imm]`; a
    continuación escribe `mov rX, #id` y `str rX, [rM, #4]` (o `stm rM, {rA, rX}`). Se recorre .text
    una vez, se guardan las instrucciones y se aplica esa regla en la ventana siguiente.
    """
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    md.skipdata = True  # .text lleva literales intercalados: sin esto el barrido se corta
    text = datos[UPM_TEXT_OFF:UPM_TEXT_OFF + UPM_TEXT_SIZE]
    base = UPM_TEXT_OFF
    patron = struct.pack("<I", MSG_OFF_FACTOR)
    slots = {i for i in range(0, len(text) - 4, 4) if text[i:i + 4] == patron}
    ins_list = [(i.address, i.mnemonic, i.op_str.replace(" ", "")) for i in md.disasm(text, 0)
                if not i.mnemonic.startswith(".")]
    out: dict[int, list[int]] = {}
    for k, (addr, mn, op) in enumerate(ins_list):
        if mn != "ldr" or "[pc," not in op:
            continue
        try:
            imm = int(op.split("[pc,")[1].rstrip("]").lstrip("#"), 0)
        except ValueError:
            continue
        if (addr + 8 + imm) not in slots:
            continue
        ultimo: dict[str, int] = {}
        ids: list[int] = []
        for addr2, mn2, op2 in ins_list[max(0, k - 8):k + 40]:
            if mn2 in ("mov", "movw") and ",#" in op2:
                reg, _, val = op2.partition(",#")
                try:
                    ultimo[reg] = int(val, 0)
                except ValueError:
                    pass
            elif mn2 in ("str", "str.w") and ",#" in op2 and op2.endswith("]"):
                reg, _, resto = op2.partition(",[")
                if resto.split(",")[-1] == "#4]" and reg in ultimo:
                    ids.append(ultimo[reg])
            elif mn2.startswith("stm") and op2.startswith("r") and "{" in op2:
                regs = op2.split("{")[1].rstrip("}").split(",")
                if len(regs) >= 2 and regs[1] in ultimo:
                    ids.append(ultimo[regs[1]])
        out[base + addr] = ids
    return out


def test_upm_no_emite_el_factor_29() -> None:
    """El barrido es deliberadamente *laxo* (ventana de ±40 instrucciones alrededor de cada carga de
    0x920141): si el 29 apareciera en cualquier `mov`+`str [msg+4]` de la zona, saldría. No sale.
    A cambio admite ruido (ids vecinos), por eso se comprueba contención y no igualdad."""
    datos = _leer(UPM)
    assert _sha(datos) == SHA_UPM, "upm.ko distinto del analizado"
    sitios = _ids_off_factor(datos)
    assert len(sitios) >= 11, f"se esperaban los 11 sitios emisores, hay {len(sitios)}"
    emitidos = {i for ids in sitios.values() for i in ids}
    assert {8, 15, 16, 17, 19, 23, 32} <= emitidos, sorted(emitidos)
    assert 0x1D not in emitidos, \
        "ningún sitio interno de upm.ko pide OFF_BY_MEDIA_THERMAL: lo pide un módulo externo"


def test_sus_error_solo_con_tipo_28() -> None:
    datos = _leer(UPM)
    relocs = reloc_text_upm(datos)
    llamadas = [r for r in relocs if r[1] == "k_upm_set_sus_error"]
    assert len(llamadas) == 4, f"se esperaban 4 llamadas a k_upm_set_sus_error, hay {len(llamadas)}"
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    text = datos[UPM_TEXT_OFF:UPM_TEXT_OFF + UPM_TEXT_SIZE]
    for r_off, _sim, _tipo in llamadas:
        ventana = text[max(0, r_off - 0x18):r_off + 4]
        lineas = [f"{i.mnemonic} {i.op_str}" for i in md.disasm(ventana, 0)]
        assert any(l.startswith("cmp r3, #0x1c") for l in lineas), lineas
        assert any(l.startswith("ldr r3, [r5, #0x1c]") for l in lineas), lineas


def test_firmas_de_los_handlers() -> None:
    """Los símbolos que sostienen la tabla existen y no cambian de sitio (contrato del informe)."""
    datos = _leer(UPM)
    syms = {n: (v, t) for n, v, t, _i in simbolos_upm(datos) if n}
    esperado = {
        "add_off_factor": 0xE930,
        "a_is_stronger_off_factor": 0xE784,
        "get_max_off_factor": 0xE7A0,
        "k_upm_set_sus_error": 0xF390,
        "is_APO_off_factor": 0xF3E0,
        "k_upm_off_factor_handler_res": 0xF560,
        "k_upm_off_factor_handler_active": 0xEFB4,
        "k_upm_apicb_heat_alert_self_get": 0x520,
        "k_upm_mss_apo_cb": None,
        "upm_calc_over_current": None,
        "upm_calc_acv_alert": None,
    }
    for nombre, addr in esperado.items():
        assert nombre in syms, f"falta {nombre}"
        if addr is not None:
            assert syms[nombre][0] == addr, f"{nombre} está en {syms[nombre][0]:#x}"
