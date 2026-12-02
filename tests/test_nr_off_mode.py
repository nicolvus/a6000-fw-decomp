"""Modo «NR OFF (total)»: menú (CautionConfig/viewUnified2) y parche de av-cam (estático + Unicorn)."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/gui"))
import add_menu_entry as A
import build_nr_off_menu as M
import nr_avcam_patch as P

DEV = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
needs = pytest.mark.skipif(not (DEV / "lib/CautionConfig.so").is_file() or not AVCAM.is_file(),
                           reason="firmware de Sony ausente")


def _relocs(d: bytes, segs, dyn):
    tags = {t: v for t, v in dyn if t}
    rel = d[A._off(segs, tags[0x11]):A._off(segs, tags[0x11]) + tags[0x12]]
    st = A._off(segs, tags[6])
    symval = lambda i: struct.unpack_from("<I", d, st + 16 * i + 4)[0]
    out = {}
    for k in range(0, tags[0x12], 8):
        off, info = struct.unpack_from("<II", rel, k)
        if info & 0xFF == A.R_ARM_ABS32:
            out[off] = symval(info >> 8)
        elif info == 0x17:
            out[off] = struct.unpack_from("<I", d, A._off(segs, off))[0]
    return out, symval


@needs
def test_nodo_quinto_y_descriptor_de_cinco_opciones():
    d = M.patch_caution((DEV / "lib/CautionConfig.so").read_bytes(), DEV / "lib/CautionConfig.so", 0xF3DF)
    segs = A._segments(d)
    _, dyn = A._dynamic(d, segs)
    r, symval = _relocs(d, segs, dyn)
    idx = lambda n: A._symbol_index(d, segs, dyn, f"cmnViewSettingNode{n}".encode())
    arr = symval(A._symbol_index(d, segs, dyn, b"cmnViewSettingNodesStillHighISONRDefault"))
    assert [r[arr + 4 * i] for i in range(4)] == [symval(idx(n)) for n in M.HIJOS]
    nodo = struct.unpack_from("<10I", d, A._off(segs, r[arr + 16]))
    assert nodo[0] == symval(A._symbol_index(d, segs, dyn, b"_ZTV18CmnViewSettingNode")) + 8
    props_va, n = struct.unpack_from("<2I", d, A._off(segs, nodo[3]))
    props = struct.unpack_from(f"<{3 * n}I", d, A._off(segs, props_va))
    assert n == 6 and props[2] == M.RES | 0xF3DF and (props[14], props[17]) == (M.VALOR, M.VALOR)

    v = M.patch_vu2((DEV / "lib/viewUnified2.so").read_bytes())
    segs = A._segments(v)
    do = A._off(segs, struct.unpack_from("<I", v, A._off(segs, M.TABLA_D_VU2 + 4 * M.PID))[0])
    mo = A._off(segs, struct.unpack_from("<I", v, do + 24)[0])
    assert (v[do + 0x15], v[mo + 0x21]) == (5, 5)
    assert struct.unpack_from("<5I", v, A._off(segs, struct.unpack_from("<I", v, mo + 0x1C)[0])) == M.TABLA
    assert len(v) == len((DEV / "lib/viewUnified2.so").read_bytes())


@needs
def test_vista_solo_cambia_los_dos_contadores_y_la_tabla():
    orig = (DEV / "lib/viewUnified2.so").read_bytes()
    nuevo = M.patch_vu2(orig)
    segs = A._segments(orig)
    do = A._off(segs, struct.unpack_from("<I", orig, A._off(segs, M.TABLA_D_VU2 + 4 * M.PID))[0])
    mo = A._off(segs, struct.unpack_from("<I", orig, do + 24)[0])
    distintos = {i for i, (a, b) in enumerate(zip(orig, nuevo)) if a != b}
    tabla = A._off(segs, struct.unpack_from("<I", orig, mo + 0x1C)[0])
    assert distintos == {do + 0x15, mo + 0x21, tabla + 16, tabla + 17}, [hex(x) for x in distintos]
    assert len(nuevo) == len(orig)


@needs
def test_parche_avcam_valida_bytes_e_es_idempotente():
    d = AVCAM.read_bytes()
    out, cambiados = P.apply_bytes(d)
    assert len(out) == len(d) and cambiados
    assert P.apply_bytes(out) == (out, [])
    va, viejo, _ = P.ENTRADAS[0]
    assert P.restore_bytes(out)[va - P.BASE:va - P.BASE + 4] == viejo
    with pytest.raises(ValueError):
        P.apply_bytes(bytes(len(d)))


@needs
def test_cuevas_sin_solape_y_dentro_del_hueco():
    tramos = sorted((P.CUEVAS[va], P.CUEVAS[va] + len(P._cueva(va))) for va, _, _ in P.ENTRADAS)
    assert tramos[0][0] == P.CUEVA and tramos[-1][1] <= P.D.ZONA_G18[1]
    for (_, b), (c, _) in zip(tramos, tramos[1:]):
        assert b <= c, (hex(b), hex(c))
    assert not any(AVCAM.read_bytes()[P.CUEVA - P.BASE:P.D.ZONA_G18[1] - P.BASE])


@pytest.mark.parametrize("entrada,nivel", [(0x4389F834, 3), (0x4389F900, 3), (0x438A0058, 3),
                                           (0x4389F834, 1), (0x4389F900, 1), (0x438A0058, 1),
                                           (0x4389F834, 0), (0x4389F900, 2), (0x438A0058, 0)])
@needs
def test_unicorn_nivel_off_deja_ceros_y_el_resto_sigue_el_camino_de_fabrica(entrada, nivel):
    unicorn = pytest.importorskip("unicorn")
    from unicorn import arm_const
    mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
    mu.mem_map(P.BASE, 0x2000000)
    mu.mem_write(P.BASE, P.apply_bytes(AVCAM.read_bytes())[0])
    ctx, out, pila = 0x43000000, 0x43010000, 0x44000000
    mu.mem_map(ctx, 0x20000)
    mu.mem_write(ctx + 0x84, struct.pack("<I", nivel))
    mu.mem_write(ctx + 0x48, struct.pack("<I", 0))
    mu.mem_write(out, b"\xaa" * 0x40)
    mu.reg_write(arm_const.UC_ARM_REG_SP, pila + 0x8000)
    mu.reg_write(arm_const.UC_ARM_REG_R0, out)
    mu.reg_write(arm_const.UC_ARM_REG_R1, ctx)
    fabrica, visto = P.RESTAURA[entrada][1], []

    def hook(uc, addr, size, _):
        if addr == fabrica:
            visto.append(addr)
            uc.emu_stop()

    mu.hook_add(unicorn.UC_HOOK_CODE, hook)
    try:
        mu.emu_start(entrada | 1, 0, count=500)
    except unicorn.UcError:
        pass                                   # el cuerpo de fábrica lee globals que aquí no están: basta con haber llegado
    escrito = bytes(mu.mem_read(out, 0x24))
    if nivel >= P.NIVEL_OFF:
        assert not visto, "con NR off no se ejecuta el cuerpo de fábrica"
        assert escrito[:10] == b"\x00" * 10
        if entrada == 0x438A0058:
            assert escrito == b"\x00" * 0x24
    else:
        assert visto == [fabrica], "0/1/2 deben entrar en el cuerpo original"
        assert escrito == b"\xaa" * 0x24
