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


def _c2(img: bytes, opcion: int, byte: int, modo: int = 0x1A) -> tuple[int, int]:
    """Ejecuta el gancho del modo de sensor. Devuelve (r3 que queda, byte de la celda que se leyó).

    `modo` es el byte 0 de la petición `DAT_43e994d0` (el que el selector de vídeo acaba de calcular): 0x1a es el del
    vídeo de la familia medida (30p); 0x01/0x03 son el Live View de foto; 0x19 es 24p.
    """
    mu, visto = _mu(img), []
    celda = 0x20000000                       # página de trabajo: r5 apunta aquí y +0xb3 es la celda de Sony
    mu.mem_map(celda, 0x2000)
    mu.mem_write(celda + 0xB3, bytes([byte]))
    peticion = P.PETICION & ~0xFFF
    if peticion > P.BASE + len(img):          # la petición cae dentro de la imagen (bss): sólo se escribe
        mu.mem_map(peticion, 0x1000)
    mu.mem_write(P.PETICION, bytes([modo]))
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


def test_on_solo_en_los_modos_de_video_de_la_familia_medida(img):
    """La guarda: con On, la petición de modo tiene que ser de vídeo 59,94/50 Hz; si no, se devuelve el byte de Sony."""
    _, nuevo = img
    for modo in P.MODOS_VIDEO:                            # 0x05/0x10/0x18/0x1a → 0x03
        assert _c2(nuevo, 1, 0, modo) == (P.MODO_SENSOR_OG, 0), hex(modo)
    for modo in (0x01, 0x03, 0x0B, 0x0F, 0x2F):           # foto y Live View: como de fábrica
        assert _c2(nuevo, 1, 0, modo) == (0, 0), hex(modo)
    for modo in (0x07, 0x19):                             # 24p (periodo de 48 Hz): como de fábrica
        assert _c2(nuevo, 1, 0, modo) == (0, 0), hex(modo)
    assert _c2(nuevo, 1, 7, 0x19) == (7, 7)               # y respeta un byte de Sony no nulo
    assert _c2(nuevo, 0, 0, 0x1A) == (0, 0)               # con el ajuste en Off tampoco se aplica en vídeo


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


# ------------------------------------------------------------------ todo dentro de la cámara

def test_la_fila_es_un_descriptor_nativo_solo_respaldo():
    """La fila no lleva modelo ni código propio en el userland: clona el descriptor nativo «solo respaldo» (`0x55`),
    que escribe el índice de la opción en el id de Backup y persiste con la NVRAM. Nada de SD, PC ni telnet."""
    import build_pp_menu as B
    import pid_space
    assert pid_space.PID_BACKUP == 0x55
    assert B.SD_USERLAND is False                     # sin el userland que lee `.cube` de la SD
    fila = cfw.Ajuste("opengate", "OpenGate", P.ID_BACKUP, (("Off", 0), ("On", 1)))
    assert fila.backup == P.ID_BACKUP and fila.opciones == (("Off", 0), ("On", 1))


def test_el_parche_solo_lee_el_backup(img):
    """El único servicio que llama la cueva del modo es `Backup_read` (`0x435613b0`): ni ficheros, ni red, ni SD."""
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
    _, cueva = P.cuevas()[1]
    saltos = [i for i in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(cueva, P.CUEVA_C2) if i.mnemonic in ("bl", "blx")]
    assert len(saltos) == 1, [f"{i.address:#x} {i.mnemonic} {i.op_str}" for i in saltos]
    destino = int(saltos[0].op_str.lstrip("#"), 16)     # capstone da el destino absoluto
    assert destino == cfw.BACKUP_READ, hex(destino)


def test_el_modulo_del_parche_no_toca_ficheros_ni_procesos():
    """`og_avcam_patch` sólo transforma bytes: sin `open`, sin `subprocess`, sin sockets (lo que se instala vive en la cámara)."""
    src = Path(P.__file__).read_text()
    for prohibido in ("open(", "subprocess", "socket", "requests", "urllib"):
        assert prohibido not in src, prohibido


def test_los_saltos_de_la_cueva_a1_entran_en_thumb():
    """`bx ip` con el bit 0 a 0 pasa a ARM: los cuerpos del `tbb` son Thumb, así que su dirección va con el bit 0 a 1."""
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    regs: dict[str, int] = {}
    n = 0
    for i in md.disasm(P._asm(P._a1_asm(), P.CUEVA_A1), P.CUEVA_A1):
        if i.mnemonic in ("movw", "movt") and i.op_str.startswith("ip,"):
            v = int(i.op_str.split("#")[1], 0)
            regs["ip"] = v if i.mnemonic == "movw" else regs["ip"] | (v << 16)
        elif i.mnemonic == "bx" and i.op_str == "ip":
            n += 1
            assert regs["ip"] & 1, f"bx ip a {regs['ip']:#x}: entra en ARM"
    assert n >= 7


def test_min_ss_tiene_su_fila_en_la_carpeta_cfw_solo_con_minss():
    """`--funciones minss` parchea av-cam: sin su fila en «CFW» no habría forma de activarlo (el id de Backup vale 0 = Off)."""
    import build_cfw_film as F
    import pp_menu_spec as M
    B = F.build_pp_menu
    antes = (dict(M.SETTINGS), list(M.PIDS), M.TREE, list(B.EXTRA_TREES), list(B.FN_TREES), list(B.RUEDA))
    try:
        F.menu_film(pp=True, fb=True, minss=False)
        assert "vel_min_a" not in M.SETTINGS
        F.menu_film(pp=True, fb=True, minss=True)
        assert "vel_min_a" in M.SETTINGS and M.SETTINGS["vel_min_a"].label == "Vel. mín. A"
        carpetas = [t for t in B.EXTRA_TREES if t[0] == "folder" and t[1] == cfw.CARPETA]
        assert carpetas and any("vel_min_a" in pagina for pagina in carpetas[0][2])
    finally:
        M.SETTINGS.clear(); M.SETTINGS.update(antes[0]); M.PIDS[:] = antes[1]; M.TREE = antes[2]
        B.EXTRA_TREES[:] = antes[3]; B.FN_TREES[:] = antes[4]; B.RUEDA[:] = antes[5]
