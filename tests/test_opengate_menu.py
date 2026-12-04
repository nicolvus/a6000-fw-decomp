"""G125 — OpenGate seleccionable: la vía medida C2 + A1 condicionada al byte del Backup (Unicorn sobre bytes reales).

Lo que se prueba, con el `av-cam.bin` 3.21 de verdad:

- con el ajuste en **Off** los dos ganchos se comportan **como de fábrica** (el despacho del aspecto va a los seis cuerpos
  originales y el byte de anulación de Sony se lee tal cual);
- con el ajuste en **On**, el aspecto 16:9 (índice 0) usa el cuerpo del **3:2** y el modo de sensor pasa a **3**;
- el id de Backup `0x107021B` existe con 1 B a 0 en el volcado, no es un literal de nadie y no es id de PP;
- las cuevas caben en `ZONA_G18` sin pisar Film, ISO, Focus Bracket ni la LUT.
"""
import sys
from pathlib import Path

import pytest
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R3,
    UC_ARM_REG_R5,
    UC_ARM_REG_SP,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import cfw_ajustes as cfw
import og_avcam_patch as P

AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
pytestmark = pytest.mark.skipif(not AVCAM.is_file(), reason="av-cam no disponible")
FIN = 0x10000000                     # dirección de parada (no pertenece a la imagen)


@pytest.fixture(scope="module")
def img():
    d = AVCAM.read_bytes()
    return d, P.apply_bytes(d)


def _mu(img: bytes) -> Uc:
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(P.BASE, (len(img) + 0x1FFFFF) & ~0xFFFFF)
    mu.mem_write(P.BASE, img)
    mu.mem_map(0x10000000, 0x3000)          # pila de la prueba y dirección de parada
    return mu


def _stub_backup(mu: Uc, valor: int, visto: list, byte: int = 0) -> None:
    """`Backup_read(id, búfer)`: comprueba el id del ajuste y deja el byte de la opción."""
    def code(uc, addr, size, _):
        if addr == cfw.BACKUP_READ:
            visto.append(uc.reg_read(UC_ARM_REG_R0))
            uc.mem_write(uc.reg_read(UC_ARM_REG_R1), bytes([valor]))
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, code, begin=cfw.BACKUP_READ, end=cfw.BACKUP_READ)


def _a1(img: bytes, opcion: int, indice: int) -> int:
    """Ejecuta el gancho del aspecto (`tbb` parcheado) con `r3 = índice` y devuelve el cuerpo al que salta."""
    mu, visto, cuerpo = _mu(img), [], []

    def code(uc, addr, size, _):
        if addr in P.A1_CUERPO.values():
            cuerpo.append(addr)
            uc.emu_stop()
    mu.hook_add(UC_HOOK_CODE, code)
    _stub_backup(mu, opcion, visto)
    mu.reg_write(UC_ARM_REG_SP, 0x10000100)
    mu.reg_write(UC_ARM_REG_R3, indice)
    mu.emu_start(P.HOOK_A1 | 1, FIN, count=2000)
    assert visto == [P.ID_BACKUP] if indice == 0 else True
    return cuerpo[0]


def _c2(img: bytes, opcion: int, byte: int) -> tuple[int, int]:
    """Ejecuta el gancho del modo de sensor. Devuelve (r3 que queda, byte de la celda que se leyó)."""
    mu, visto = _mu(img), []
    celda = 0x20000000                       # página de trabajo: r5 apunta aquí y +0xb3 es la celda de Sony
    mu.mem_map(celda, 0x2000)
    mu.mem_write(celda + 0xB3, bytes([byte]))
    fin = []

    def code(uc, addr, size, _):
        if addr == 0x437937C6:               # `cbz r3` justo después del gancho: ahí se mira el resultado
            fin.append(uc)
            uc.emu_stop()
    mu.hook_add(UC_HOOK_CODE, code)
    _stub_backup(mu, opcion, visto)
    mu.reg_write(UC_ARM_REG_SP, 0x10000100)
    mu.reg_write(UC_ARM_REG_R5, celda)
    mu.emu_start(P.HOOK_C2 | 1, FIN, count=2000)
    assert fin, "el gancho del modo no volvió a 0x437937c6"
    return fin[0].reg_read(UC_ARM_REG_R3), mu.mem_read(celda + 0xB3, 1)[0]


# ------------------------------------------------------------------ bytes del parche

def test_patch_idempotente_y_cambia_solo_los_dos_ganchos_y_las_cuevas(img):
    orig, nuevo = img
    assert P.apply_bytes(nuevo) == nuevo
    tocadas = {i for i in range(len(orig)) if orig[i] != nuevo[i]}
    esperadas = set()
    for va, _, _ in P.sitios():
        esperadas |= set(range(va - P.BASE, va - P.BASE + 4))
    for va, cueva in P.cuevas():
        esperadas |= set(range(va - P.BASE, va - P.BASE + len(cueva)))
    assert tocadas <= esperadas and len(tocadas) > 100


def test_sitios_son_los_bytes_de_fabrica_de_la_raiz():
    assert P.sitios() == [(P.HOOK_A1, bytes.fromhex("dfe803f0"), P.sitios()[0][2]),
                          (P.HOOK_C2, bytes.fromhex("95f8b330"), P.sitios()[1][2])]


def test_cuevas_en_zona_g18_sin_pisar_lo_demas():
    from avcam_dinamico import ZONA_G18
    for va, cueva in P.cuevas():
        assert ZONA_G18[0] <= va and va + len(cueva) <= ZONA_G18[1]
        # Film ≤ +0x29c, fb +0x2e0…+0x3c0, ISO +0x400/+0x420, LUT desde +0x980 (avcam_dinamico.ZONA_L18)
        assert va >= ZONA_G18[0] + 0x700 and va + len(cueva) <= ZONA_G18[0] + 0x980
    assert len({va for va, _ in P.cuevas()}) == 2


# ------------------------------------------------------------------ Off = fábrica

def test_off_despacha_a_los_seis_cuerpos_de_fabrica(img):
    _orig, nuevo = img
    for indice in range(6):
        assert _a1(nuevo, 0, indice) == P.A1_CUERPO[indice], f"índice {indice} con OpenGate Off"


def test_off_lee_el_byte_de_sony_tal_cual(img):
    _orig, nuevo = img
    assert _c2(nuevo, 0, 0) == (0, 0)
    assert _c2(nuevo, 0, 7) == (7, 7)        # Sony no lo usa (0 a fábrica), pero Off no lo cambia


# ------------------------------------------------------------------ On = 3:2

def test_on_el_aspecto_16_9_usa_el_cuerpo_3_2(img):
    _, nuevo = img
    assert _a1(nuevo, 1, 0) == P.A1_CUERPO[P.A1_3_2]
    assert [x for x in (P.A1_CUERPO[0], P.A1_CUERPO[P.A1_3_2])] == [0x4354AB4C, 0x4354AB40]
    for indice in (1, 2, 3, 4, 5):           # los demás aspectos no cambian
        assert _a1(nuevo, 1, indice) == P.A1_CUERPO[indice]


def test_on_el_modo_de_sensor_pasa_a_3(img):
    _, nuevo = img
    assert _c2(nuevo, 1, 0) == (P.MODO_SENSOR_OG, 0)      # la celda del firmware sigue valiendo 0: no se escribe nada
    assert _c2(nuevo, 1, 9) == (P.MODO_SENSOR_OG, 9)      # ni siquiera un valor raro la cambia


def test_fabrica_no_hace_nada(img):
    """La imagen sin parchear, con el mismo arranque del gancho, no da el comportamiento de OpenGate (regresión)."""
    orig, _ = img
    assert orig[P.HOOK_A1 - P.BASE:P.HOOK_A1 - P.BASE + 4] == P.A1_ORIG
    assert orig[P.HOOK_C2 - P.BASE:P.HOOK_C2 - P.BASE + 4] == P.C2_ORIG
    assert not any(orig[P.CUEVA_A1 - P.BASE:P.CUEVA_A1 - P.BASE + 64])       # la cueva no existe hasta parchear


# ------------------------------------------------------------------ id de Backup y menú

def test_id_de_backup_barrido_g56():
    """El id es el siguiente libre tras Grano y pasa el barrido: 1 B = 0 en el volcado, sin literales, fuera de PP."""
    import og_backup_id as B
    assert cfw.ID_OPEN_GATE == 0x107021B and cfw.ID_OPEN_GATE not in cfw.ID_LIBRES + cfw.ID_LIBRES_2 + cfw.ID_SONY
    vols, pp = B.volcados_validos(), B.ids_pp()
    if vols:                                  # sin volcados en el árbol el barrido no se puede afirmar
        ok, motivo = B.libre(cfw.ID_OPEN_GATE, vols, pp)
        assert ok, motivo
        for ident in range(cfw.ID_OPEN_GATE + 1, cfw.ID_OPEN_GATE + 6):      # y los siguientes NO están libres
            assert not B.libre(ident, vols, pp)[0], f"{ident:#x} debería estar ocupado"


def test_la_cueva_lee_ese_id(img):
    for _, cueva in P.cuevas():
        assert bytes.fromhex("40f21b20") in cueva          # movw r0, #0x21b
        assert bytes.fromhex("c0f20710") in cueva          # movt r0, #0x107
        assert b"\x1b\x02" not in cueva                    # no es el id empaquetado: van repartidos en la instrucción
    assert P.AJUSTE.backup == P.ID_BACKUP and [t for t, _ in P.AJUSTE.opciones] == ["Off", "On"]
    assert [v for _, v in P.AJUSTE.opciones] == [0, 1]


def test_fila_en_la_carpeta_cfw_solo_con_og():
    """`--funciones og` añade la fila al menú; sin `og` no aparece (no se inventa un menú que no hace nada)."""
    import build_cfw_film as F
    import pp_menu_spec as M
    B = F.build_pp_menu
    antes = (dict(M.SETTINGS), list(M.PIDS), M.TREE, list(B.EXTRA_TREES), list(B.FN_TREES), list(B.RUEDA))
    try:
        F.menu_film(pp=True, og=False)
        assert "opengate" not in M.SETTINGS
        assert not any(t[1] == cfw.CARPETA for t in B.EXTRA_TREES if t[0] == "folder") or \
            all("opengate" not in (t[2][0] if t[2] else []) for t in B.EXTRA_TREES if t[0] == "folder")
        F.menu_film(pp=True, og=True)
        assert "opengate" in M.SETTINGS
        carpetas = [t for t in B.EXTRA_TREES if t[0] == "folder" and t[1] == cfw.CARPETA]
        assert carpetas and any("opengate" in pagina for pagina in carpetas[0][2])
        fila = carpetas[0][2][0]
        assert M.SETTINGS["opengate"].label == "OpenGate" and M.SETTINGS["opengate"].backup == P.ID_BACKUP
        assert len(fila) >= 1
    finally:
        M.SETTINGS.clear(); M.SETTINGS.update(antes[0]); M.PIDS[:] = antes[1]; M.TREE = antes[2]
        B.EXTRA_TREES[:] = antes[3]; B.FN_TREES[:] = antes[4]; B.RUEDA[:] = antes[5]


def cfw_ajustes_carpeta() -> str:
    return cfw.CARPETA
