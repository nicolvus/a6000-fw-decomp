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
import uxc_strings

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
def test_renombra_la_opcion_off_y_no_toca_nada_mas():
    orig = (DEV / "lib/CautionConfig.so").read_bytes()
    d = M.patch_caution(orig, DEV / "lib/CautionConfig.so", 0xF3DF)
    va = M._va(DEV / "lib/CautionConfig.so", M.LISTA)
    assert len(d) == len(orig)
    assert struct.unpack_from("<18I", d, va) == (
        0, 0, M.RES | 0xF3DF,
        6, 0, M.RES | 0xF00F,
        0xB, 1, 0,
        0xC, 1, 1,
        0xF, 1, 3,
        0x10, 1, 3)
    assert {i for i, (a, b) in enumerate(zip(orig, d)) if a != b} == {va + 8, va + 9}


@needs
def test_ranura_de_texto_libre_y_fuera_de_las_de_g09():
    ident = M.free_id(DEV)
    assert ident not in M.EXCLUIR and ident < 0xF745
    usados = set()
    for f in (DEV / "share/app").glob("string_*.uxc"):
        if f.name.endswith("_guide.uxc"):
            continue
        try:
            usados |= set(uxc_strings.parse(f.read_bytes())[2])
        except AssertionError:
            continue
    assert ident not in usados


@needs
def test_parche_avcam_valida_bytes_e_es_idempotente():
    d = AVCAM.read_bytes()
    out, cambiados = P.apply_bytes(d)
    assert len(out) == len(d) and cambiados
    assert P.apply_bytes(out) == (out, [])
    assert P.PUNTO_BYTES == d[P.PUNTO - P.BASE:P.PUNTO - P.BASE + 4] == bytes.fromhex("4d934ea8")   # str r3,[sp,#0x134] / add r0,sp,#0x138
    assert P.restore_bytes(out)[P.PUNTO - P.BASE:P.PUNTO - P.BASE + 4] == P.PUNTO_BYTES
    with pytest.raises(ValueError):
        P.apply_bytes(bytes(len(d)))


@needs
def test_cueva_dentro_del_hueco_g18_y_aislada_del_punto():
    assert P.CUEVA == P.D.ZONA_G18[0] + 0x500
    assert P.CUEVA + len(P._cueva()) <= P.D.ZONA_G18[1]
    assert P.allowed_addresses() == {P.PUNTO + i for i in range(4)} | {P.CUEVA + i for i in range(len(P._cueva()))}
    assert not any(AVCAM.read_bytes()[P.CUEVA - P.BASE:P.D.ZONA_G18[1] - P.BASE])


def _cueva_con_nr(valor: int | None, nivel: int = 2):
    """Ejecuta el gancho con `Backup_read(0x1070107)` simulado (None = la lectura no escribe nada) → (nivel escrito, r0, flujo devuelto)."""
    unicorn = pytest.importorskip("unicorn")
    from unicorn import arm_const
    mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
    mu.mem_map(P.BASE, 0x2000000)
    mu.mem_write(P.BASE, P.apply_bytes(AVCAM.read_bytes())[0])
    ids = []
    stub = P._asm("bx lr" if valor is None else f"movs r2, #{valor}\n strb r2, [r1]\n bx lr", P.cfw.BACKUP_READ)
    mu.mem_write(P.cfw.BACKUP_READ, stub)
    pila = 0x44000000
    mu.reg_write(arm_const.UC_ARM_REG_SP, pila)
    mu.reg_write(arm_const.UC_ARM_REG_R3, nivel)
    mu.reg_write(arm_const.UC_ARM_REG_LR, 0x43000001)
    visto = []

    def hook(uc, addr, size, _):
        if addr == P.cfw.BACKUP_READ:
            ids.append(uc.reg_read(arm_const.UC_ARM_REG_R0))
        if addr == P.SIGUE:
            visto.append(addr)
            uc.emu_stop()

    mu.hook_add(unicorn.UC_HOOK_CODE, hook)
    mu.emu_start(P.PUNTO | 1, 0, count=60)
    assert ids == [P.NR_ID] and visto == [P.SIGUE], "lee High ISO NR y devuelve el flujo a 0x438a1f12"
    assert mu.reg_read(arm_const.UC_ARM_REG_SP) == pila and mu.reg_read(arm_const.UC_ARM_REG_LR) == 0x43000001
    assert mu.reg_read(arm_const.UC_ARM_REG_R0) == pila + 0x138
    return struct.unpack("<I", bytes(mu.mem_read(pila + 0x134, 4)))[0], mu.reg_read(arm_const.UC_ARM_REG_R3)


@needs
def test_unicorn_off_total_fuerza_nivel_cero():
    assert _cueva_con_nr(0) == (0, 0)


@needs
@pytest.mark.parametrize("valor", [1, 2, 3, None])
def test_unicorn_normal_alto_bajo_o_lectura_fallida_conservan_el_nivel_de_iso(valor):
    for nivel in (0, 1, 2):
        assert _cueva_con_nr(valor, nivel) == (nivel, nivel)


@needs
def test_cueva_de_nr_no_pisa_el_codigo_de_film():
    sys.path.insert(0, str(ROOT / "scripts/lut"))
    import film_patch as FP
    film = (FP.CODIGO, FP.CODIGO + len(FP.codigo()[0]))
    assert P.CUEVA >= film[1] or P.CUEVA + len(P._cueva()) <= film[0]


def _corre(entrada: int, nivel: int) -> bytes:
    """Ejecuta una función de NR del binario original con `[ctx+0x84] = nivel` y devuelve lo que escribe en `out`."""
    unicorn = pytest.importorskip("unicorn")
    from unicorn import arm_const
    mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_ARM)
    mu.mem_map(P.BASE, 0x2000000)
    mu.mem_write(P.BASE, AVCAM.read_bytes())
    ctx, out, pila = 0x43000000, 0x43010000, 0x44000000
    mu.mem_map(ctx, 0x20000)
    mu.mem_write(ctx + 0x84, struct.pack("<I", nivel))
    mu.mem_write(ctx + 0x48, struct.pack("<I", 0))
    for k, v in ((0xB80, 0x55), (0xB88, 0x66), (0xB90, 0x77)):       # bloques de parámetros por nivel
        mu.mem_write(ctx + k, bytes([v]) * 0x10)
    mu.mem_write(out, b"\xaa" * 0x40)
    mu.reg_write(arm_const.UC_ARM_REG_SP, pila + 0x8000)
    mu.reg_write(arm_const.UC_ARM_REG_R0, out)
    mu.reg_write(arm_const.UC_ARM_REG_R1, ctx)
    mu.reg_write(arm_const.UC_ARM_REG_LR, 0xDEADBEE0)
    fin = []

    def hook(uc, addr, size, _):
        if addr == 0xDEADBEE0:
            fin.append(addr)
            uc.emu_stop()

    mu.hook_add(unicorn.UC_HOOK_CODE, hook)
    try:
        mu.emu_start(entrada | 1, 0, count=2000)
    except unicorn.UcError:
        pass                                   # las trazas tocan buffers de log: basta con lo escrito en `out`
    return bytes(mu.mem_read(out, 0x24))


@needs
def test_unicorn_nivel_cero_no_usa_ningun_bloque_de_parametros_de_nr():
    """Nivel 0 (lo que fuerza el parche): ni los bloques `+0xb88`/`+0xb90` ni valores de fábrica, solo ceros propios."""
    for nivel in (0, 3):
        c = _corre(0x4389F900, nivel)[:10]
        assert 0x66 not in set(c) and 0x77 not in set(c), nivel
    assert set(_corre(0x4389F900, 0)[:7]) == {0}


@needs
def test_unicorn_calcsk_con_nivel_cero_no_usa_parametros_de_nivel():
    escrito = set(_corre(0x438A0058, 0))
    assert 0x66 not in escrito and 0x77 not in escrito


@needs
def test_unicorn_los_offsets_del_sensor_no_dependen_del_nivel():
    """`FUN_4389f834` no mira el nivel: el parche no puede dejarlo a medias, pero tampoco lo empeora."""
    assert _corre(0x4389F834, 0) == _corre(0x4389F834, 2)


# ---- etapa de NR del ISP emulado (g117 §6) ----
def test_modelo_isp_nr_off_no_aplica_ningun_desenfocado():
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "scripts/gui/isp"))
    import modelo as M
    rng = np.random.default_rng(7)
    img = np.clip(0.5 + 0.25 * rng.standard_normal((48, 48, 3)), 0, 1)
    assert M.nr_aplica(img, 0) is img                       # «OFF (total)» = valor 0: ni se toca
    assert not np.allclose(M.nr_aplica(img, 2), img)        # «Normal» (2) sí suaviza


def test_modelo_isp_nr_por_niveles_es_monotono():
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "scripts/gui/isp"))
    import modelo as M
    rng = np.random.default_rng(11)
    img = np.clip(0.5 + 0.2 * rng.standard_normal((64, 64, 3)), 0, 1)
    std = [float(np.std(M.nr_aplica(img, n))) for n in (0, 1, 2, 3)]
    assert std == sorted(std, reverse=True), std             # OFF (0) conserva el ruido; Alto (3) lo quita más
    plano = np.full((16, 16, 3), 0.4)
    assert np.allclose(M.nr_aplica(plano, 3), plano)         # un plano se queda igual


def test_modelo_isp_lee_el_nivel_de_nr_de_la_nvram():
    pytest.importorskip("numpy")
    sys.path.insert(0, str(ROOT / "scripts/gui/isp"))
    import modelo as M
    nv = {M.NR_ID: b"\x00"}
    assert M.ajustes_desde_nvram(M.Tablas(), 0, nv)["nr"] == 0          # «OFF (total)» medido en el arnés
    nv[M.NR_ID] = b"\x03"
    assert M.ajustes_desde_nvram(M.Tablas(), 0, nv)["nr"] == 3
    assert "nr" not in M.ajustes_desde_nvram(M.Tablas(), 0, {})


def test_shader_aplica_el_mismo_nucleo_de_nr():
    """El shader usa el gaussiano separable 1-4-6-4-1 de `modelo.desenfoca` y lo pesa con `nrw` (sin Chromium: estática + glslang)."""
    import re
    import shutil
    import subprocess
    import tempfile
    sys.path.insert(0, str(ROOT / "scripts/gui/harness"))
    sys.path.insert(0, str(ROOT / "scripts/gui/isp"))
    import isp_web
    import modelo
    fs = re.search(r"const fs=`(.*?)`;", isp_web.JS, re.DOTALL).group(1).replace("\\n", "\n")
    assert "uniform float k,row,sat,ph,det,nrw;" in fs
    assert "float WK[5]=float[5](.0625,.25,.375,.25,.0625)" in fs, "kernel distinto de modelo.NR_KERNEL"
    assert [float(x) for x in [".0625", ".25", ".375", ".25", ".0625"]] == [float(x) for x in modelo.NR_KERNEL]
    assert "c=mix(c,m,nrw)" in fs and fs.index("c=mix(c,m,nrw)") < fs.index("if(det!=0.)")   # NR antes de Detail, como el modelo
    assert "gl.uniform1f(u('nrw'),NRP[p.nr|0]||0)" in isp_web.JS and "var NRP=[0,.15,.35,.65]" in isp_web.JS
    assert [0, .15, .35, .65] == [modelo.NR_PESO[n] for n in range(4)]
    v = shutil.which("glslangValidator")
    if not v:
        pytest.skip("sin glslangValidator")
    d = Path(tempfile.mkdtemp())
    (d / "f.frag").write_text(fs)
    (d / "v.vert").write_text(re.search(r"const vs=`(.*?)`;", isp_web.JS, re.DOTALL).group(1).replace("\\n", "\n"))
    for f in ("f.frag", "v.vert"):
        r = subprocess.run([v, str(d / f)], capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stdout + r.stderr


@needs
def test_el_avcam_parcheado_arranca_igual_en_la_liro_vm(tmp_path):
    """Con los 14 B del parche el núcleo arranca en el emulador igual que el de fábrica: 113 tareas, «Liro Start», CamMgr a la espera, sin errores."""
    unicorn = pytest.importorskip("unicorn")
    import importlib.util
    av = ROOT / "scripts/gui/avcam"
    sys.path.insert(0, str(av))
    spec = importlib.util.spec_from_file_location("liro_vm_nr", av / "liro_vm.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["liro_vm_nr"] = mod
    spec.loader.exec_module(mod)
    del unicorn
    if not mod.LIRO_KO.exists() or not mod.BK.exists():
        pytest.skip("faltan liro.ko o bk.tbl")
    parcheado = tmp_path / "av-cam.bin"
    parcheado.write_bytes(P.apply_bytes(AVCAM.read_bytes())[0])

    def arranca(ruta):
        vm = mod.carga(ruta, mod.BK)
        mod.crea_tarea(vm, 1, "entry_pre", 0x43541044, 0, 0).estado = "lista"
        mod.planifica(vm, 2_000_000)
        mod.crea_tarea(vm, 2, "entry_main", 0x43541058, 0, 0).estado = "lista"
        mod.planifica(vm, 200_000_000)
        return (vm.calls["CRE_TSK"], len(vm.qcb), any("[CAMERA_MAIN]: Liro Start" in x for x in vm.log),
                len([x for x in vm.log if "ERROR" in x]), any(x.estado == "espera" and x.espera[:2] == ("rcv", 0x30001) for x in vm.tasks.values()))

    assert arranca(parcheado) == arranca(mod.AVCAM) == (113, arranca(mod.AVCAM)[1], True, 0, True)


@needs
def test_film_y_nr_se_aplican_juntos_en_cualquier_orden_sin_pisarse():
    sys.path.insert(0, str(ROOT / "scripts/lut"))
    import film_patch as FP
    base = AVCAM.read_bytes()
    film_primero = P.apply_bytes(FP.apply_bytes(base))[0]
    nr_primero = FP.apply_bytes(P.apply_bytes(base)[0])
    assert film_primero == nr_primero
    c = FP.codigo()[0]
    assert film_primero[FP.CODIGO - P.BASE:FP.CODIGO - P.BASE + len(c)] == c
    assert film_primero[P.CUEVA - P.BASE:P.CUEVA - P.BASE + len(P._cueva())] == P._cueva()
