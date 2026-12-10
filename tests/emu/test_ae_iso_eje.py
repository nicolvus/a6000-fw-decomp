"""El eje ISO por índice (210): el `Sv` de la AE sale del código de la tabla `0x43BC48E0`.

Lo que se vigila, y por qué (medido el 12-13-12-2026 en bytes, sin cámara):

  * el ISO de `av-cam` no es un Backup: es un **código** 0…0x2C en la tabla `0x43BC48E0`
    (45 `u32`, `0x0B` = 100, `0x23` = 25 600) y sólo la indexa el escritor de EXIF
    (`0x437B4048 ldr.w r6,[r3,r0,lsl #2]`, base `0x437B404A + 0x410896`);
  * el paso código→`Sv` es `0x43B074E4`: `Sv = ((0x3B − código) << 8) / 3` con
    `0x1000` = ISO 100, o sea que **el Sv baja al subir el ISO**;
  * la decisión `0x437B061C` publica `[0x43EA5B4C+0x74]` = Tv, `[+0xEC]` = `0x1000 − Sv`
    (ganancia; 0 = ISO 100) y `[+0xDE]` = `Sv`; `[+0x76]` es `out[1]` y lo escribe
    **siempre 0** — leerlo como `Sv` fue el «el modelo deja Sv = 0» del 09-12;
  * la palanca del modelo (`cxd90014-opd.iso-codigo`) va **apagada por omisión** y sólo
    toca tres sitios: el global del código (`0x44000418`), la rama «ISO fijo» de la
    decisión (`[0x43EA6AD4+0x31]`/`[+0x0C]`) y el presupuesto servido.

Si alguien vuelve a leer `+0x76`, a cambiar la fórmula o a encender la palanca por
omisión, esto falla.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu_pruebas/parches/210-iso-codigo-indice.patch"
PARCHE_AUDIT = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/maquina"
                    "/210-iso-codigo-indice.patch")
MOTOR = Path.home() / ".cache/a6000-emu/emu-fidelidad/a6000-qemu/qemu"
FUENTE = MOTOR / "hw/misc/cxd90014_opd.c"
SERIE = RAIZ / "scripts/emu_pruebas/ae_serie_arranques.py"
AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
BASE = 0x43541000


def _texto() -> str:
    return PARCHE.read_text()


def _anadidas(texto: str) -> str:
    """Sólo las líneas que el parche añade (`+`, sin la cabecera `+++`)."""
    return "\n".join(l for l in texto.splitlines()
                     if l.startswith("+") and not l.startswith("+++"))


def _bytes(va: int, n: int) -> bytes:
    datos = AVCAM.read_bytes()
    return datos[va - BASE:va - BASE + n]


# --------------------------------------------------------------------------- el parche


def test_el_parche_esta_en_los_dos_repos() -> None:
    assert PARCHE.is_file()
    if PARCHE_AUDIT.parent.is_dir():
        assert PARCHE_AUDIT.read_text() == PARCHE.read_text(), \
            "la copia del motor y la del repo de pruebas tienen que ser la misma"


def test_el_arbol_del_motor_tiene_el_210_aplicado() -> None:
    if not FUENTE.is_file():
        pytest.skip("el árbol del motor no está en esta máquina")
    fuente = FUENTE.read_text()
    for linea in _anadidas(_texto()).splitlines():
        limpio = linea[1:]
        if not limpio.strip() or limpio.lstrip().startswith(("*", "/*", "//")):
            continue
        assert limpio in fuente, f"el motor no tiene la línea del 210: {limpio!r}"


def test_la_palanca_del_iso_viene_apagada_por_omision() -> None:
    nuevo = _anadidas(_texto())
    assert 'DEFINE_PROP_UINT32("iso-codigo", CxdOpdState, iso_codigo, 0xFFFFFFFF)' in nuevo, \
        "0xFFFFFFFF = A + ISO AUTO, lo de fábrica"
    assert "if (codigo == 0xFFFFFFFFu)" in nuevo, "con la palanca apagada no se toca nada"
    assert "s->iso_ganancia = 0x1000 - sv;" in nuevo


def test_la_aritmetica_del_codigo_a_sv_es_la_del_firmware() -> None:
    nuevo = _anadidas(_texto())
    assert "sv = ((0x3B - codigo) << 8) / 3;" in nuevo, \
        "0x43B074FC rsb.w r0,r0,#0x3b + 0x43B07502 lsls r0,r0,#8 + 0x4355FD68 (div/3)"
    assert "if (codigo > 0x2C)" in nuevo and "if (!codigo)" in nuevo, \
        "las dos reglas de 0x43B074F2 (tope 0x2c) y 0x43B074FA (0 -> 1)"


def test_el_modelo_solo_escribe_los_tres_sitios_del_eje_iso() -> None:
    nuevo = _anadidas(_texto())
    assert "opd_poke_u8(s, OPD_ISO_CODIGO_VA" in nuevo
    assert "opd_poke_u8(s, fp + 0x31, 1)" in nuevo
    assert "opd_poke_u16(s, fp + 0x0c, (uint16_t)sv)" in nuevo
    assert "0x43EA5B4C" not in nuevo.split("#define OPD_ISO_FP_DEF")[1].split("static void")[0], \
        "el objeto del par (0x43EA5B4C) no se escribe: sólo se lee para comprobar"


# --------------------------------------------------------------------------- los bytes


def test_la_tabla_del_iso_y_su_unico_indexador() -> None:
    if not AVCAM.is_file():
        pytest.skip("falta av-cam.bin")
    import struct

    tabla = struct.unpack_from("<45I", AVCAM.read_bytes(), 0x43BC48E0 - BASE)
    assert tabla[0x0B] == 100 and tabla[0x23] == 25600
    assert _bytes(0x43BC496C, 4) == bytes.fromhex("00640000")
    # el indexador: `ldr.w r6,[r3,r0,lsl #2]` y la base por literal + `add r3,pc`
    assert _bytes(0x437B4048, 4) == bytes.fromhex("53f82060")
    assert _bytes(0x437B4046, 2) == bytes.fromhex("7b44")
    literal = struct.unpack_from("<I", AVCAM.read_bytes(), 0x437B4124 - BASE)[0]
    assert 0x437B4046 + 4 + literal == 0x43BC48E0, "la base de la tabla es el literal 0x437B4124"


def test_el_par_publicado_y_el_campo_que_no_es_sv() -> None:
    if not AVCAM.is_file():
        pytest.skip("falta av-cam.bin")
    # out[0]=Tv, out[1]=0 (¡no es Sv!), out[2]=0x1000-Sv, out[3]=Sv
    assert _bytes(0x437B07E2, 2) == bytes.fromhex("0780"), "strh r7,[r0]"
    assert _bytes(0x437B07E4, 2) == bytes.fromhex("4280"), "strh r2,[r0,#2] (el 0 constante)"
    assert _bytes(0x437B07E6, 2) == bytes.fromhex("8380"), "strh r3,[r0,#4] (0x1000-Sv)"
    assert _bytes(0x437B07E8, 4) == bytes.fromhex("a0f80680"), "strh.w r8,[r0,#6] (Sv)"
    # y el llamador los deja en el objeto del par
    assert _bytes(0x4383FFB6, 4) == bytes.fromhex("a6f87430"), "strh.w r3,[r6,#0x74]"
    assert _bytes(0x4383FFBA, 4) == bytes.fromhex("a6f8ec00"), "strh.w r0,[r6,#0xec]"
    assert _bytes(0x4383FFC0, 4) == bytes.fromhex("a6f8de20"), "strh.w r2,[r6,#0xde]"


def test_la_rama_iso_fijo_de_la_decision() -> None:
    if not AVCAM.is_file():
        pytest.skip("falta av-cam.bin")
    assert _bytes(0x437B074A, 4) == bytes.fromhex("9bf83130"), "ldrb.w r3,[fp,#0x31]"
    assert _bytes(0x437B074E, 4) == bytes.fromhex("0bb1bbf8"), "cbz r3 / ldrh.w r2,[fp,#0x0c]"


def test_el_codigo_vivo_arranca_en_iso_100() -> None:
    if not AVCAM.is_file():
        pytest.skip("falta av-cam.bin")
    import struct

    literal = struct.unpack_from("<I", AVCAM.read_bytes(), 0x4382FD54 - BASE)[0]
    va = 0x4382FD48 + 6 + literal          # `add r0,pc` en 0x4382FD4A, PC = +4
    assert va == 0x44000418, f"el global del código ISO es {va:#x}"
    assert _bytes(va, 4) == bytes.fromhex("0b000000"), "0x0B = ISO 100 en la imagen"


# --------------------------------------------------------------------------- el arnés


def test_el_arnes_lee_el_par_de_verdad() -> None:
    texto = SERIE.read_text()
    assert '"pl_ec": u16(nombre, PL_OBJ + 0xEC)' in texto
    assert '"pl_de": u16(nombre, PL_OBJ + 0xDE)' in texto
    assert 'ev100(par["pl_74"], par["pl_ec"]' in texto, \
        "el Ev100 sale de la ganancia de ISO (+0xEC), no del 0 constante de +0x76"
    assert 'fila["iso"] = round(100.0 * 2.0 ** (par["pl_ec"] / 256.0), 1)' in texto
    assert '-global cxd90014-opd.iso-codigo=' in texto


def test_el_arnes_no_confunde_el_cero_constante_con_el_sv() -> None:
    texto = SERIE.read_text()
    assert 'ev100(par["pl_74"], par["pl_76"]' not in texto, \
        "+0x76 es out[1]: la decisión lo escribe siempre 0"
    coincidencias = re.findall(r'"pl_76": u16\(nombre, PL_OBJ \+ 0x76\)', texto)
    assert len(coincidencias) == 1, "se sigue leyendo +0x76, pero sólo como lo que es (0)"
