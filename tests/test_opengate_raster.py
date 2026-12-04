"""G127 — el raster 3:2 (1440×960) del codificador, medido con Unicorn sobre el `av-cam.bin` 3.21 de verdad.

Lo que fija esta prueba, sin cámara ni emulador de máquina completa:

- los **tres** bytes del parche (`og_raster_patch`) son idempotentes, caben en `ZONA_G18` y no tocan nada más;
- el **validador** `FUN_4391c540` ya acepta 1440×960 → 1440×960 (rama «no 1920»: salida == entrada) y sigue
  rechazando 1440×960 si la entrada no es 1440 (es decir: el raster nuevo sólo es válido si el escalador entrega ese
  tamaño, y eso es lo que pide R1);
- el **control de la config del codificador** `0x4391cf80` acepta 1440 de lienzo **con alineación de 16** (flag
  `[+0x84]` = 0, la que usa AVCHD 1440×1080) y la rechaza si el flag pide 64: no hay que tocar el validador;
- el **selector de perfil** `FUN_436124b8` devuelve el perfil **1** para 1440×960 y conserva 1440×1080 (AVCHD),
  1920×1080, 1280×720 y 640×480, y sigue dando error en los tamaños que no existen;
- el **pedido** de formato sólo se reescribe a 1440×960 con el ajuste en **On**; con Off, o si el pedido no es
  1920×1080, el bloque queda byte a byte como lo dejó el llamante y r0–r3 se devuelven intactos;
- el **ctor del perfil 1** pone el alto del descriptor a 960 **sólo** si la petición es de 960 (AVCHD 1080 intacto).
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_SP,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
import cfw_ajustes as cfw
import og_raster_patch as P

AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
pytestmark = pytest.mark.skipif(not AVCAM.is_file(), reason="av-cam no disponible")

FIN = 0x10000000                  # dirección de parada (fuera de la imagen)
VALIDADOR = 0x4391C540            # FUN_4391c540: acepta/rechaza el raster
CTRL_CODIFICADOR = 0x4391CF80     # canvas/picture/offsets del codificador
SELECTOR = 0x436124B8             # FUN_436124b8: índice de perfil
LOG_ERROR = 0x435AB880            # log de "formato no soportado" del selector
CTOR_PERFIL1 = 0x43A7BF56         # descriptor del perfil 1 (1440×1080 de fábrica)
CTOR_TRAS_ALTO = 0x43A7BFE4       # ya escritos ancho y alto del descriptor


@pytest.fixture(scope="module")
def img():
    d = AVCAM.read_bytes()
    return d, P.apply_bytes(d)


def _mu(data: bytes) -> Uc:
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(P.BASE, (len(data) + 0x1FFFFF) & ~0xFFFFF)
    mu.mem_write(P.BASE, data)
    mu.mem_map(0x20000000, 0x4000)          # objetos falsos, pila y FIN
    return mu


def _pila(mu: Uc) -> None:
    mu.reg_write(UC_ARM_REG_SP, 0x20002000)
    mu.reg_write(UC_ARM_REG_LR, FIN | 1)


def _stub_backup(mu: Uc, valor: int, visto: list | None = None) -> None:
    """`Backup_read(id, búfer)`: apunta el id y deja el byte de la opción."""
    def code(uc, addr, size, _):
        if addr == cfw.BACKUP_READ:
            if visto is not None:
                visto.append(uc.reg_read(UC_ARM_REG_R0))
            uc.mem_write(uc.reg_read(UC_ARM_REG_R1), bytes([valor]))
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, code, begin=cfw.BACKUP_READ, end=cfw.BACKUP_READ)


def _stub_log(mu: Uc, visto: list) -> None:
    """Cualquier log de error del firmware: se apunta y se salta (no hay consola)."""
    for va in (0x4391C37C, LOG_ERROR):
        def code(uc, addr, size, _, va=va):
            if addr == va:
                visto.append(addr)
                uc.reg_write(UC_ARM_REG_R0, 0)
                uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        mu.hook_add(UC_HOOK_CODE, code, begin=va, end=va)


# ---------------------------------------------------------------- los bytes
def test_bytes_idempotentes_y_de_fabrica(img):
    orig, nuevo = img
    assert P.fabrica(orig) and not P.aplicado(orig)
    assert P.aplicado(nuevo) and not P.fabrica(nuevo)
    assert P.apply_bytes(nuevo) == nuevo                  # idempotente
    assert P.aplicado(P.apply_bytes(orig))


def test_solo_cambia_los_tres_ganchos_y_las_tres_cuevas(img):
    orig, nuevo = img
    permitidos = set()
    for va, _o, _n in P.sitios():
        permitidos |= set(range(va, va + 4))
    for va, c in P.cuevas():
        permitidos |= set(range(va, va + len(c)))
    distintos = {P.BASE + i for i, (a, b) in enumerate(zip(orig, nuevo)) if a != b}
    assert distintos and distintos <= permitidos


def test_cuevas_caben_y_no_chocan_con_g113():
    for nombre, t in P.tamano_cuevas().items():
        assert t["cabe"], (nombre, t)
    assert P.solapes_con_g113() == []


# ---------------------------------------------------------------- el validador (de fábrica)
def _cfg_raster(base: int, *, salida: tuple[int, int], entrada: tuple[int, int],
                ritmo: int = 30, entrelazado: int = 0) -> bytes:
    b = bytearray(0x90)
    struct.pack_into("<I", b, 0x34, ritmo)
    struct.pack_into("<I", b, 0x3c, entrelazado)
    struct.pack_into("<I", b, 0x64, salida[0])
    struct.pack_into("<I", b, 0x68, salida[1])
    struct.pack_into("<I", b, 0x6c, entrada[0])
    struct.pack_into("<I", b, 0x70, entrada[1])
    return bytes(b)


def _valida(data: bytes, cfg: bytes) -> tuple[int, list]:
    mu, visto = _mu(data), []
    _stub_log(mu, visto)
    unidad = 0x20000000
    mu.mem_write(unidad, b"\0" * 0x200)
    mu.mem_write(unidad + 0x400, cfg)

    def code(uc, addr, size, _):
        if addr == 0x43B35654:                      # método de la unidad: se da por bueno (0)
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    mu.hook_add(UC_HOOK_CODE, code, begin=0x43B35654, end=0x43B35654)
    _pila(mu)
    mu.reg_write(UC_ARM_REG_R0, unidad)
    mu.reg_write(UC_ARM_REG_R1, unidad + 0x400)
    mu.emu_start(VALIDADOR | 1, FIN, count=4000)
    return mu.reg_read(UC_ARM_REG_R0), visto


def test_validador_acepta_1440x960_de_entrada_1440x960():
    data = AVCAM.read_bytes()
    r, visto = _valida(data, _cfg_raster(0, salida=(1440, 960), entrada=(1440, 960)))
    assert r == 1 and visto == []


def test_validador_acepta_1440x960_a_24_25_30():
    data = AVCAM.read_bytes()
    for ritmo in (24, 25, 30):
        r, _ = _valida(data, _cfg_raster(0, salida=(1440, 960), entrada=(1440, 960), ritmo=ritmo))
        assert r == 1, ritmo


def test_validador_rechaza_1440x960_si_la_entrada_no_es_1440():
    """La rama «no 1920» exige salida == entrada: con entrada 1920×1080 el raster 3:2 no pasa."""
    data = AVCAM.read_bytes()
    r, visto = _valida(data, _cfg_raster(0, salida=(1440, 960), entrada=(1920, 1080)))
    assert r == 0 and visto                                   # el firmware lo dice por el log


def test_validador_conserva_1920x1080_y_1440x1080():
    data = AVCAM.read_bytes()
    assert _valida(data, _cfg_raster(0, salida=(1920, 1080), entrada=(1920, 1080)))[0] == 1
    assert _valida(data, _cfg_raster(0, salida=(1440, 1080), entrada=(1440, 1080)))[0] == 1


# ---------------------------------------------------------------- la config del codificador (de fábrica)
def _cfg_codificador(canvas: tuple[int, int], picture: tuple[int, int], *, alinea64: int = 0,
                     offsets: tuple[int, int] = (0, 0)) -> bytes:
    b = bytearray(0x90)
    struct.pack_into("<I", b, 0x6C, offsets[0])
    struct.pack_into("<I", b, 0x70, offsets[1])
    struct.pack_into("<I", b, 0x74, canvas[0])
    struct.pack_into("<I", b, 0x78, canvas[1])
    struct.pack_into("<I", b, 0x7C, picture[0])
    struct.pack_into("<I", b, 0x80, picture[1])
    struct.pack_into("<I", b, 0x84, alinea64)
    return bytes(b)


def _config(data: bytes, cfg: bytes) -> tuple[int, list]:
    mu, visto = _mu(data), []
    _stub_log(mu, visto)
    mu.mem_write(0x20000000, cfg)
    _pila(mu)
    mu.reg_write(UC_ARM_REG_R0, 0x20001000)
    mu.reg_write(UC_ARM_REG_R1, 0x20000000)
    mu.emu_start(CTRL_CODIFICADOR | 1, FIN, count=4000)
    return mu.reg_read(UC_ARM_REG_R0), visto


def test_el_codificador_acepta_1440x960_con_alineacion_de_16():
    data = AVCAM.read_bytes()
    r, visto = _config(data, _cfg_codificador((1440, 960), (1440, 960)))
    assert r == 1 and visto == []


def test_el_codificador_acepta_lienzo_1472_con_imagen_1440():
    data = AVCAM.read_bytes()
    assert _config(data, _cfg_codificador((1472, 960), (1440, 960)))[0] == 1


def test_con_alineacion_de_64_el_1440_no_pasa():
    """Si el flag `[+0x84]` pidiera 64, 1440 no valdría: por eso el parche no lo toca (AVCHD 1440×1080 ya graba
    con la rama de 16, que es la que usa el perfil 1)."""
    data = AVCAM.read_bytes()
    r, visto = _config(data, _cfg_codificador((1440, 960), (1440, 960), alinea64=1))
    assert r == 0 and visto
    assert _config(data, _cfg_codificador((1920, 1080), (1920, 1080), alinea64=1))[0] == 1


# ---------------------------------------------------------------- el selector de perfil (parcheado)
def _perfil(data: bytes, ancho: int, alto: int, modo: int = 1) -> int:
    mu = _mu(data)
    req = 0x20000000
    b = bytearray(0x60)
    b[0x4E] = modo
    struct.pack_into("<H", b, 0x56, ancho)
    struct.pack_into("<H", b, 0x58, alto)
    mu.mem_write(req, bytes(b))
    mu.mem_write(0x20001000, struct.pack("<I", 0))      # codec 0
    _pila(mu)
    mu.reg_write(UC_ARM_REG_R0, 0x20000080)
    mu.reg_write(UC_ARM_REG_R1, req)
    mu.reg_write(UC_ARM_REG_R2, 4)
    mu.reg_write(UC_ARM_REG_R3, 0x20001000)

    def code(uc, addr, size, _):
        if addr in (FIN, LOG_ERROR):
            uc.emu_stop()
    mu.hook_add(UC_HOOK_CODE, code)
    mu.emu_start(SELECTOR | 1, FIN, count=8000)
    return 0 if mu.reg_read(UC_ARM_REG_PC) == LOG_ERROR else mu.reg_read(UC_ARM_REG_R0)


def test_selector_1440x960_es_el_perfil_1(img):
    """Antes del parche el 1440×960 es un error del selector (perfil 0); después, el perfil 1."""
    orig, nuevo = img
    assert _perfil(orig, 1440, 960) == 0
    assert _perfil(nuevo, 1440, 960) == 1


def test_selector_conserva_los_rasteres_de_fabrica(img):
    orig, nuevo = img
    for d in (orig, nuevo):
        assert _perfil(d, 1440, 1080) == 1        # AVCHD 1440×1080 (progresivo)
        assert _perfil(d, 1920, 1080) == 7        # 1080p
        assert _perfil(d, 1280, 720) == 5         # 720p
        assert _perfil(d, 640, 480) == 3          # 480p
        assert _perfil(d, 1440, 1080, modo=0) == 4  # 1440×1080i (camino entrelazado)
    assert _perfil(nuevo, 1440, 720) == 0         # 3:2 inventados siguen siendo error
    assert _perfil(nuevo, 1620, 1080) == 0


# ---------------------------------------------------------------- R1: el pedido de formato
def _pedido_cueva(data: bytes, *, ancho: int, alto: int, opcion: int) -> tuple[int, int, list]:
    """Ejecuta la cueva R1 con un objeto falso. Devuelve (ancho, alto) del bloque y los r0–r3 al llegar al callee."""
    mu, visto, regs = _mu(data), [], []
    _stub_backup(mu, opcion, visto)
    obj = 0x20000000
    mu.mem_write(obj, b"\0" * 0x500)
    mu.mem_write(obj + 0x45A, struct.pack("<HH", ancho, alto))

    def code(uc, addr, size, _):
        if addr == P.PEDIDO_LLAMADA:
            regs.extend(uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
            uc.emu_stop()
    mu.hook_add(UC_HOOK_CODE, code)
    mu.mem_write(0x20002010, struct.pack("<I", 0))      # el argumento de pila del `bl` de fábrica
    mu.reg_write(UC_ARM_REG_SP, 0x20002010)
    mu.reg_write(UC_ARM_REG_R0, 0x11111111)
    mu.reg_write(UC_ARM_REG_R1, 0x22222222)
    mu.reg_write(UC_ARM_REG_R2, 0x33333333)
    mu.reg_write(UC_ARM_REG_R3, 0x44444444)
    mu.reg_write(UC_ARM_REG_R4, obj)
    mu.emu_start(P.CUEVA_PEDIDO | 1, FIN, count=4000)
    ancho_final, alto_final = struct.unpack("<HH", mu.mem_read(obj + 0x45A, 4))
    assert regs == [0x11111111, 0x22222222, 0x33333333, 0x44444444], [hex(r) for r in regs]
    return ancho_final, alto_final, visto


def test_pedido_1080p_pasa_a_1440x960_con_el_ajuste_en_on(img):
    _orig, nuevo = img
    assert _pedido_cueva(nuevo, ancho=1920, alto=1080, opcion=1) == (1440, 960, [P.AJUSTE.backup])


def test_pedido_1080p_intacto_con_el_ajuste_en_off(img):
    _orig, nuevo = img
    ancho, alto, visto = _pedido_cueva(nuevo, ancho=1920, alto=1080, opcion=0)
    assert (ancho, alto) == (1920, 1080) and visto == [P.AJUSTE.backup]


def test_pedido_de_otros_formatos_no_se_toca(img):
    _orig, nuevo = img
    for ancho, alto in ((1280, 720), (640, 480), (1440, 1080), (1920, 540)):
        assert _pedido_cueva(nuevo, ancho=ancho, alto=alto, opcion=1) == (ancho, alto, [])


# ---------------------------------------------------------------- R3: el ctor del perfil 1
def _ctor(data: bytes, alto_peticion: int) -> tuple[int, int]:
    mu = _mu(data)
    req, desc = 0x20000000, 0x20000400
    b = bytearray(0x100)
    struct.pack_into("<H", b, 0x56, 1440)
    struct.pack_into("<H", b, 0x58, alto_peticion)
    mu.mem_write(req, bytes(b))
    mu.mem_write(desc, b"\0" * 0x40)

    def code(uc, addr, size, _):
        if addr == CTOR_TRAS_ALTO:
            uc.emu_stop()
    mu.hook_add(UC_HOOK_CODE, code)
    _pila(mu)
    mu.reg_write(UC_ARM_REG_R0, 0x20000800)
    mu.reg_write(UC_ARM_REG_R1, req)
    mu.reg_write(UC_ARM_REG_R2, desc)
    mu.emu_start(CTOR_PERFIL1 | 1, FIN, count=6000)
    alto, ancho = struct.unpack("<HH", mu.mem_read(desc + 0x10, 4))
    return ancho, alto


def test_ctor_1440x960_cuando_la_peticion_es_de_960(img):
    _orig, nuevo = img
    assert _ctor(nuevo, 960) == (1440, 960)


def test_ctor_conserva_avchd_1440x1080(img):
    orig, nuevo = img
    assert _ctor(nuevo, 1080) == (1440, 1080)
    assert _ctor(orig, 1080) == (1440, 1080)
    assert _ctor(orig, 960) == (1440, 1080)          # de fábrica el 3:2 no existe

# ---------------------------------------------------------------- la tabla de registros de formato (el muro que queda)
TABLA_FORMATOS = 0x43694EF4       # FUN_43694ef4(destino, ancho, alto): busca en 0x43b96e30 y copia el registro


def _registro(data: bytes, ancho: int, alto: int) -> tuple[int, ...]:
    """Ejecuta la búsqueda de la tabla de formatos y devuelve el registro de 20 B como 10 u16."""
    mu = _mu(data)
    dest = 0x20000000
    mu.mem_write(dest, b"\xaa" * 0x14)
    _pila(mu)
    mu.reg_write(UC_ARM_REG_R0, dest)
    mu.reg_write(UC_ARM_REG_R1, ancho)
    mu.reg_write(UC_ARM_REG_R2, alto)
    mu.emu_start(TABLA_FORMATOS | 1, FIN, count=20000)
    return struct.unpack("<10H", mu.mem_read(dest, 0x14))


def test_la_tabla_de_formatos_busca_por_ancho_y_el_3_2_cae_en_el_1440x1080():
    """`0x43694f1a` compara **sólo el ancho** (el alto sólo separa los SD 768/720): con (1440,960) devuelve el registro
    de 1440×1080 (lienzo 1472, imagen 1440×1080). Añadir una fila no arregla el 3:2: hay que cambiar la clave."""
    data = AVCAM.read_bytes()
    assert _registro(data, 1920, 1080)[:4] == (1920, 1080, 1920, 1080)
    r = _registro(data, 1440, 960)
    assert r[:4] == (1472, 1080, 1440, 1080), r          # ← el 3:2 no tiene fila propia
    assert _registro(data, 1440, 1080)[:4] == (1472, 1080, 1440, 1080)
    assert _registro(data, 1280, 720)[:4] == (1280, 720, 1280, 720)
    assert _registro(data, 768, 480)[:4] == (768, 480, 720, 480)     # SD: aquí sí entra el alto
    assert _registro(data, 960, 1440)[:4] == (0, 0, 0, 0)            # lo que no está, cae al registro por defecto
