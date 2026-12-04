"""F1 (SA-1) — el bloqueo de Film y PP: quién se pone en gris y por qué.

Síntoma en cámara (4.27 = contenido del 4.25, 03-12-2026): Film fijo en «1 Ektachrome»; al elegir Off o la opción 2 sale
«Función desactivada actualmente», y Picture Profile tampoco cambia. NR sí (es nativo y el parche lo fuerza).

Causa: `films_gris` (gancho de `CmnViewProcessDataMgr::isGrayedOut` en `viewUnified2.so`) decide el gris del bloque PP con
un **rango contiguo** de ProcessIds, `PID_PP_PRIMERO..PID_PP_ULTIMO`, que calculaba `build_cfw_film.pids_film` como
`min`/`max` de «todo lo que no es Film». Desde la 4.24 ese conjunto incluye la carpeta «CFW» (Focus Bracket), cuyos pids se
asignan **después** de las filas de Film: el rango pasó a abarcarlas y, con cualquier look activo, `isGrayedOut` devolvía 1
para ellas ⇒ Film no podía volver a Off y, sin poder apagar Film, PP quedaba en gris para siempre.

Regresiones:
1. `test_pids_pp_...`: los pids que la build declara como PP son exactamente los ajustes de PP (ni Film ni la carpeta CFW).
2. `test_films_gris_...`: `films_gris` compilado y ejecutado en Unicorn — una fila de Film con un look activo NO está en
   gris (antes sí, que es el bloqueo), la fila de un ajuste PP sí (con look, por diseño), y con Film en Off todo manda a la
   cadena original.

Uso: pytest tests/lut/test_film_gris_f1.py
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts/gui"), str(ROOT / "scripts")]

NPZ = ROOT / "analysis/lut/g97/looks.npz"
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"


@pytest.fixture(scope="module")
def build_pp_film_fb():
    """La spec de la build 4.28 (`menu_film` con PP, Film y Focus Bracket) y sus dos salidas de pids."""
    import build_cfw_film as F
    import build_pp_menu as B
    import cfw_ajustes as cfw
    import pp_menu_spec as M

    # `menu_film` escribe en el estado GLOBAL de la spec (SETTINGS/PIDS/TREE y las listas de `build_pp_menu`, además de
    # reubicar los ids de Focus Bracket en `cfw_ajustes.POR_ID`): se guarda y se devuelve al acabar la sesión, o las
    # pruebas que corren después en el mismo pytest ven la carpeta «Film» (p. ej. `test_cfw_ajustes` → KeyError: 'film1').
    antes = {
        "settings": dict(M.SETTINGS),
        "pids": list(M.PIDS),
        "tree": M.TREE,
        "extra": list(B.EXTRA_TREES),
        "fn": list(B.FN_TREES),
        "rueda": list(B.RUEDA),
        "ayuda": dict(B.FN_AYUDA),
        "por_id": dict(cfw.POR_ID),
    }
    try:
        B.EXTRA_TREES.clear(), B.FN_TREES.clear(), B.RUEDA.clear(), B.FN_AYUDA.clear()
        F.menu_film(True, 99, True, True)
        yield F, M, dict(zip(M.SETTINGS, M.PIDS))
    finally:
        M.SETTINGS.clear()
        M.SETTINGS.update(antes["settings"])
        M.PIDS[:] = antes["pids"]
        M.TREE = antes["tree"]
        B.EXTRA_TREES[:] = antes["extra"]
        B.FN_TREES[:] = antes["fn"]
        B.RUEDA[:] = antes["rueda"]
        B.FN_AYUDA.clear()
        B.FN_AYUDA.update(antes["ayuda"])
        cfw.POR_ID.clear()
        cfw.POR_ID.update(antes["por_id"])


def test_pids_pp_no_incluye_las_filas_de_film_ni_la_carpeta_cfw(build_pp_film_fb):
    """El bloque PP que usa el gris es SOLO Picture Profile: ni las filas de Film (que van en medio) ni la carpeta CFW."""
    F, M, pid = build_pp_film_fb
    import film_userland as FU
    assert set(pid) == set(M.SETTINGS)
    film = {a.id for a in (*FU.ajustes(), FU.ajuste_todas())}
    sel, pp = F.pids_film(True)[1]
    assert sel == pid["sel"]
    assert pp, "la build con --pp debe declarar pids de Picture Profile"
    dentro = {k for k, v in pid.items() if v in pp}
    assert not dentro & film, f"pids de Film declarados como PP: {sorted(dentro & film)}"
    assert not dentro & {k for k in pid if k.startswith("fb_")}, f"pids de la carpeta CFW declarados como PP: {sorted(dentro)}"
    assert dentro == {k for k in pid if k not in film and not k.startswith("fb_")}


def test_datos_h_emite_la_lista_explicita_de_pids(build_pp_film_fb):
    """La cabecera C lleva `PID_PP[]` + `NPP` (lista), no el rango `PID_PP_PRIMERO/ULTIMO` que se tragaba Film."""
    F, _M, _pid = build_pp_film_fb
    import film_userland as FU
    if not NPZ.exists():
        pytest.skip(f"falta {NPZ}")
    h = FU.datos_h(NPZ, F.pids_film(True)[0], F.pids_film(True)[1])
    assert "#define NPP " in h and "PID_PP[" in h
    assert "PID_PP_PRIMERO" not in h and "PID_PP_ULTIMO" not in h


def _gris(compilado, valores: dict[int, int], pid: int, exige: tuple = ()) -> int:
    """Ejecuta `films_gris(mgr, pid)` compilado, con `getValue` simulado: devuelve lo que decide (-1 = cadena original).

    `exige`: pids que la función DEBE consultar (si no los consulta, la prueba no está midiendo lo que cree)."""
    import film_userland as FU
    from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
    from unicorn.arm_const import (
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_SP,
    )

    blob, sim = compilado
    code = FU.BASE_COMPILADO        # el binario se enlaza en la VA real del segmento: las llamadas a vu2 son PC-relativas
    stub, stack, fin = 0x1B4000, 0x40000000, 0x50000000
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for a, s in ((code & ~0xFFF, ((len(blob) + 0x10000) + 0xFFF) & ~0xFFF), (stub, 0x1000), (stack, 0x20000), (fin, 0x1000)):
        mu.mem_map(a, s)
    mu.mem_write(code, blob)
    objetivo = FU.VU2["V_GETVALUE"] & ~1
    vistos = set()

    def hook(mu_, addr, size, _):
        if addr != objetivo:
            return
        p, out = mu_.reg_read(UC_ARM_REG_R1), mu_.reg_read(UC_ARM_REG_R2)
        vistos.add(p)
        mu_.mem_write(out, int(valores.get(p, 0)).to_bytes(4, "little", signed=True))
        mu_.reg_write(UC_ARM_REG_R0, 1 if p in valores else 0)      # 0 = la lectura falla (getValue → -1)
        mu_.reg_write(UC_ARM_REG_PC, mu_.reg_read(UC_ARM_REG_LR))   # retorno de la función simulada

    mu.hook_add(UC_HOOK_CODE, hook, begin=stub, end=stub + 0x1000)
    mu.reg_write(UC_ARM_REG_SP, stack + 0x10000)
    mu.reg_write(UC_ARM_REG_R0, 0x30000000)                          # mgr (no se toca: solo se usa como argumento)
    mu.reg_write(UC_ARM_REG_R1, pid)
    mu.reg_write(UC_ARM_REG_LR, fin)
    mu.emu_start((code + sim["films_gris"]) | 1, fin, count=200_000)
    assert set(exige) <= vistos, f"no consultó {sorted(set(exige) - vistos)}: la prueba no mide lo que cree"
    r = mu.reg_read(UC_ARM_REG_R0)
    return r - (1 << 32) if r & 0x80000000 else r


@pytest.fixture(scope="module")
def compilado(build_pp_film_fb):
    if not (NPZ.exists() and AVCAM.exists()):
        pytest.skip("falta looks.npz o av-cam.bin para compilar films.c")
    import film_userland as FU
    F = build_pp_film_fb[0]
    pids, pp = F.pids_film(True)
    return FU.compila(NPZ, pids=pids, pp_pids=pp)


def test_films_gris_no_bloquea_las_filas_de_film_con_un_look_activo(compilado, build_pp_film_fb):
    """EL BLOQUEO: con un look activo (`n > 0`) la fila de Film no puede salir en gris; si sale, no se puede volver a Off."""
    F, _M, pid = build_pp_film_fb
    import film_userland as FU
    todas = F.pids_film(True)[0]["film_todas"]
    for a in (*FU.ajustes(), FU.ajuste_todas()):
        # (el compilador puede saltarse la lectura del look cuando solo decide la rama de `fila`: no se exige consulta)
        r = _gris(compilado, {todas: 1, pid["sel"]: 0}, pid[a.id])   # look 1 activo, PP en Off
        assert r != 1, f"la fila «{a.id}» (pid {pid[a.id]:#x}) sale en gris con el look 1 activo: Film no puede volver a Off"


def test_films_gris_sigue_pidiendo_apagar_film_con_un_pp_elegido(compilado, build_pp_film_fb):
    """Con un PP elegido (índice > 0) la fila de Film sí va en gris: es la exclusión mutua de G111, y apagar Film la libera.

    La fila «Grano» no es un look (`look_de` la excluye) y no la toca esta regla: se puede cambiar con un look activo."""
    F, _M, pid = build_pp_film_fb
    import film_userland as FU
    todas = F.pids_film(True)[0]["film_todas"]
    assert _gris(compilado, {todas: 0, pid["sel"]: 3}, pid["film_grano"]) == -1
    for a in (*FU.ajustes(), FU.ajuste_todas()):
        if a.id == "film_grano":
            continue
        assert _gris(compilado, {todas: 0, pid["sel"]: 3}, pid[a.id]) == 1, a.id


def test_films_gris_deja_libre_el_bloque_pp_con_film_en_off(compilado, build_pp_film_fb):
    """Film en Off y PP en Off: PP no está en gris (se puede elegir PP libremente)."""
    F, _M, pid = build_pp_film_fb
    todas = F.pids_film(True)[0]["film_todas"]
    sel, pp = F.pids_film(True)[1]
    for p in pp:
        assert _gris(compilado, {todas: 0, pid["sel"]: 0}, p, exige=(todas,)) != 1, f"pid PP {p:#x} en gris con Film en Off"
    sel = pid["sel"]
    assert _gris(compilado, {todas: 0, pid["sel"]: 0}, sel, exige=(todas,)) != 1
    assert _gris(compilado, {todas: 5, pid["sel"]: 0}, sel, exige=(todas,)) == 1   # con look, PP en gris (diseño G111)


def test_films_gris_no_toca_la_carpeta_cfw_de_focus_bracket(compilado, build_pp_film_fb):
    """Los ajustes de la carpeta «CFW» (Focus Bracket) no son Picture Profile: un look activo no los pone en gris."""
    F, _M, pid = build_pp_film_fb
    todas = F.pids_film(True)[0]["film_todas"]
    for k in (k for k in pid if k.startswith("fb_")):
        # no entra en la decisión: ni lee el look (el `!film && !pp && !wb && !fila` sale antes)
        assert _gris(compilado, {todas: 1, pid["sel"]: 0}, pid[k]) != 1, k
