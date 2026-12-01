"""EMU-WBI-100 tema 37 — el bloque inyectado (`ANADE-LZ`) de `libObj`/`CautionConfig` no toca el factor 19.

Comprueba, sin QEMU y sin cámara, contra los bytes de los dos paquetes:

1. **Inventario del bloque**: segmentos `PT_LOAD` sin sección en los `.so` del 4.20 sellado y ausentes en el
   4.11 genuino; `libObj` mueve su tabla de reubicaciones al bloque (0 reubicaciones nuevas) y
   `CautionConfig`/`viewUnified2` añaden 4 100 / 551 reubicaciones **todas** dentro del bloque.
2. **Nada del camino del factor**: emisor `libObj@0x802f84` (`bl` único desde `0x80362c`), petición
   `0x41acd4`/`0x41b330` (pool `0x41b3a0` = `0x920141`), segundo emisor `0x7e7a80` (pool `0x7e7b28`) y la
   tabla `OFF_BY_*` de `0xfd41a0` (36×12 B) son **idénticos** en 4.11 y 4.20; y `.text` de `libObj` solo
   cambia en 434 B de 11 ventanas de menú.
3. **Cautions**: `.data.rel.ro` de `CautionConfig` (donde viven `m_cautionTbl_5WayME` 0x181ccc/0xd510,
   `m_cautionGrpTbl_5WayME` 0x180970/0x135c, `m_modeTbl_5WayME` 0x18f1dc/0x64 y los `IdMax` 3409/1239/25)
   es **idéntico**; la API de factores (`getFactorTable`/`getFactorIdMax`/`getExtFactorIdMax`) devuelve 0,
   así que `CautionConfig` no mapea ninguna caution a `OFF_BY_BOX_THERMAL`.

Evidencia en disco (solo lectura): paquetes `cfw-420-sellada-pc-a5/package-4.20` y
`candidato-bis-411/package-4.11`; informe `reports/emu-wbi-100/tema-37-bloque-libobj.md`.
"""

from __future__ import annotations

import hashlib
import io
import struct
import sys
from pathlib import Path
from typing import Any, cast

import pytest

RAIZ = Path(__file__).resolve().parents[1]
PKG420 = (
    RAIZ / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"
)
PKG411 = RAIZ / "build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat"
SO = ("libObj.so", "CautionConfig.so", "viewUnified2.so")
# zonas del camino del factor 19 en libObj (VA == desplazamiento de fichero en el 1er PT_LOAD)
EMISOR = (0x802F7C, 0x802FE0)
PETICION = (0x41AC00, 0x41B420)
EMISOR2 = (0x7E7A80, 0x7E7BC0)
TABLA = (0xFD41A0, 0xFD41A0 + 36 * 12)
TABLA2 = (0xFD4350, 0xFD4350 + 36 * 12)
SITIOS_TEXT = (
    (0x4A784C, 0x4A7860),
    (0x4B4184, 0x4B4184),
    (0x4B42FA, 0x4B4339),
    (0x4B4390, 0x4B4393),
    (0x4B471C, 0x4B475D),
    (0x4B4774, 0x4B47C3),
    (0x4B73DE, 0x4B73DE),
    (0x4C0AE2, 0x4C0B0A),
    (0x4C0BE2, 0x4C0EA9),
    (0x4DB4B6, 0x4DB4DE),
    (0x9B325E, 0x9B3743),
)


@pytest.fixture(scope="module")
def dos(tmp_path_factory):
    if not (PKG420.is_file() and PKG411.is_file()):
        pytest.skip("faltan los paquetes 4.11/4.20")
    sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/wbi")]
    import audita_wbi as A  # type: ignore[import-not-found]

    tmp = tmp_path_factory.mktemp("t37")
    salida = {}
    for etiqueta, pkg in (("A", PKG420), ("B", PKG411)):
        (tmp / etiqueta).mkdir(parents=True, exist_ok=True)
        ms, _ = A.miembros(pkg, tmp / etiqueta)
        f = A.Ficheros(ms, tmp / etiqueta)
        salida[etiqueta] = {n: f.lee("/usr/lib/" + n) for n in SO}
        for n, d in salida[etiqueta].items():
            assert d, f"{etiqueta}: falta {n}"
    return salida


def _elf(datos: bytes):
    from elftools.elf.elffile import ELFFile

    return ELFFile(io.BytesIO(datos))


def _va2off(datos: bytes, va: int) -> int:
    e = _elf(datos)
    for s in e.iter_segments():
        if (
            s["p_type"] == "PT_LOAD"
            and s["p_vaddr"] <= va < s["p_vaddr"] + s["p_filesz"]
        ):
            return s["p_offset"] + (va - s["p_vaddr"])
    raise ValueError(f"{va:#x} fuera")


def _seccion(datos: bytes, nombre: str) -> tuple[int, bytes]:
    s = _elf(datos).get_section_by_name(nombre)
    assert s is not None, nombre
    return int(s["sh_addr"]), datos[s["sh_offset"] : s["sh_offset"] + s["sh_size"]]


def _anadidos(datos: bytes) -> list[tuple[int, int, int]]:
    """(va, filesz, flags) de los PT_LOAD que ninguna sección cubre."""
    e = _elf(datos)
    secs = [
        (s["sh_addr"], s["sh_addr"] + s["sh_size"])
        for s in e.iter_sections()
        if s["sh_size"]
    ]
    fuera = []
    for s in e.iter_segments():
        if s["p_type"] == "PT_LOAD" and not any(
            a >= s["p_vaddr"] and b <= s["p_vaddr"] + s["p_filesz"] for a, b in secs
        ):
            fuera.append((s["p_vaddr"], s["p_filesz"], s["p_flags"]))
    return fuera


def _relocs(datos: bytes) -> list[tuple[int, int]]:
    e = _elf(datos)
    dyn: dict[str, int] = {}
    for s in e.iter_segments():
        if s["p_type"] == "PT_DYNAMIC":
            for tag in cast(Any, s).iter_tags():
                dyn.setdefault(tag.entry.d_tag, tag.entry.d_val)
    o = _va2off(datos, dyn["DT_REL"])
    return [
        struct.unpack_from("<II", datos, o + 8 * i) for i in range(dyn["DT_RELSZ"] // 8)
    ]


def test_identidad_de_ficheros(dos):
    h = {
        ("A", "libObj.so"): "f5d90277",
        ("B", "libObj.so"): "de94ffcd",
        ("A", "CautionConfig.so"): "8bac5bb3",
        ("B", "CautionConfig.so"): "4fbb210a",
        ("A", "viewUnified2.so"): "78669e63",
        ("B", "viewUnified2.so"): "ffcd0360",
    }
    for (lado, nombre), pref in h.items():
        assert hashlib.sha256(dos[lado][nombre]).hexdigest().startswith(pref), (
            lado,
            nombre,
        )


def test_bloque_solo_en_el_420(dos):
    for nombre in SO:
        assert _anadidos(dos["A"][nombre]), nombre
    # el 4.11 candidato no tiene bloque en libObj ni en CautionConfig (sí una pasada suya en viewUnified2)
    for nombre in ("libObj.so", "CautionConfig.so"):
        assert all(not (fl & 3) for _, _, fl in _anadidos(dos["B"][nombre])), (
            nombre
        )  # ni W ni X
    assert _anadidos(dos["B"]["libObj.so"]) == []


def test_reubicaciones_nuevas_solo_dentro_del_bloque(dos):
    nuevas = {}
    for nombre in SO:
        a = {o for o, _ in _relocs(dos["A"][nombre])}
        b = {o for o, _ in _relocs(dos["B"][nombre])}
        if (
            nombre != "viewUnified2.so"
        ):  # el paquete 4.11 ya traía una pasada suya en viewUnified2
            assert not (b - a), f"{nombre}: el 4.20 pierde reubicaciones"
        nuevas[nombre] = sorted(a - b)
    assert nuevas["libObj.so"] == []  # la tabla se muda, no crece
    assert len(nuevas["CautionConfig.so"]) == 4100
    assert len(nuevas["viewUnified2.so"]) == 551
    for nombre, offs in nuevas.items():
        bloques = [(v, v + z) for v, z, _ in _anadidos(dos["A"][nombre])]
        for o in offs:
            assert any(v <= o < f for v, f in bloques), (
                f"{nombre}: reubicación {o:#x} fuera del bloque"
            )


def test_camino_del_factor_identico(dos):
    A, B = dos["A"]["libObj.so"], dos["B"]["libObj.so"]
    for z0, z1 in (EMISOR, PETICION, EMISOR2, TABLA, TABLA2):
        o = _va2off(A, z0)
        assert A[o : o + (z1 - z0)] == B[o : o + (z1 - z0)], f"zona {z0:#x} cambia"
    _, rodata = _seccion(A, ".rodata")
    assert rodata == _seccion(B, ".rodata")[1]
    for nombre in (".data", ".got", ".dynsym", ".dynstr", ".rel.dyn", ".rel.plt"):
        assert _seccion(A, nombre)[1] == _seccion(B, nombre)[1], nombre


def test_text_de_libobj_solo_cambia_en_menus(dos):
    va, ta = _seccion(dos["A"]["libObj.so"], ".text")
    tb = _seccion(dos["B"]["libObj.so"], ".text")[1]
    dif = [i for i in range(len(ta)) if ta[i] != tb[i]]
    assert len(dif) == 434
    for i in dif:
        assert any(a <= va + i <= b for a, b in SITIOS_TEXT), (
            f"{va + i:#x} fuera de los sitios de menú"
        )


def test_emisor_bl_unico(dos):
    """Un solo `bl` a `0x802f84` en los dos ficheros: 0x80362c (el emisor no gana llamantes)."""
    for lado in ("A", "B"):
        d = dos[lado]["libObj.so"]
        va, t = _seccion(d, ".text")
        destinos = []
        for i in range(0, len(t) - 4, 2):
            h1, h2 = struct.unpack_from("<HH", t, i)
            if (h1 & 0xF800) != 0xF000 or (h2 & 0xC000) != 0xC000:
                continue
            s, i10, j1, j2, i11 = (
                (h1 >> 10) & 1,
                h1 & 0x3FF,
                (h2 >> 13) & 1,
                (h2 >> 11) & 1,
                h2 & 0x7FF,
            )
            imm = (
                (s << 24)
                | ((~(j1 ^ s) & 1) << 23)
                | ((~(j2 ^ s) & 1) << 22)
                | (i10 << 12)
                | (i11 << 1)
            )
            destinos.append((va + i, va + i + 4 + (imm - (1 << 25) if s else imm)))
        assert [a for a, b in destinos if b == 0x802F84] == [0x80362C], lado


def test_cautions_identicas_y_sin_mapa_de_factores(dos):
    A, B = dos["A"]["CautionConfig.so"], dos["B"]["CautionConfig.so"]
    assert _seccion(A, ".data.rel.ro")[1] == _seccion(B, ".data.rel.ro")[1]
    assert _seccion(A, ".rodata")[1] == _seccion(B, ".rodata")[1]
    sym = _elf(A).get_section_by_name(".dynsym")
    assert sym is not None
    esperado = {
        "m_cautionTbl_5WayME": (0x181CCC, 0xD510),
        "m_cautionGrpTbl_5WayME": (0x180970, 0x135C),
        "m_modeTbl_5WayME": (0x18F1DC, 0x64),
    }
    for nombre, (va, tam) in esperado.items():
        s = next(x for x in sym.iter_symbols() if x.name.endswith(nombre))
        assert (s["st_value"], s["st_size"]) == (va, tam), nombre
        o = _va2off(A, va)
        assert A[o : o + tam] == B[o : o + tam], nombre
    for nombre, valor in (
        ("m_cautionIdMax_5WayME", 3409),
        ("m_cautionGrpIdMax_5WayME", 1239),
        ("m_modeIdMax_5WayME", 25),
    ):
        s = next(x for x in sym.iter_symbols() if x.name.endswith(nombre))
        assert struct.unpack_from("<I", A, _va2off(A, s["st_value"]))[0] == valor, (
            nombre
        )
    # la API de factores está sin tabla: devuelve 0 (movs r0,#0; pop {r7,pc})
    for va in (0x102894, 0x10289C, 0x1028A4):
        o = _va2off(A, va)
        assert A[o + 2 : o + 7] == b"\x00\x20\x00\xaf\x80", hex(
            va
        )  # movs r0,#0; add r7,sp,#0; pop {r7,pc}
