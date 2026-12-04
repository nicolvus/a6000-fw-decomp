"""G126 — de-squeeze en cámara: qué permite el firmware, fijado por bytes (sin cámara real).

Lo que se prueba con el `av-cam.bin` 3.21 de verdad (por bytes y con el desensamblador, sin emulador):

- el control del dataset de **RcResize** (`0x43948476`) exige que el alto del lienzo sea el del destino
  (`cmp sl, sb` con `sl = [cfg+0x26]`, `sb = [cfg+0x36]`) y que el desplazamiento vertical sea **cero**
  (`[cfg+0x2a]`); sus propios mensajes lo dicen: «canvas y != target» y «canvas x %d (64 pixels alignment)»;
- el control de configuración del **codificador** (`0x4391cf80`) *sí* admite lienzo mayor que la imagen
  (`canvas_w ≥ offset_x + picture_w`, `canvas_h ≥ offset_y + picture_h`) y exige ancho de lienzo múltiplo
  de 64 (o de 16 si el flag de `+0x84` es 0): el relleno por offsets es legal, pero es de alineación;
- los dos inicializadores de fábrica de esa configuración (`0x43920d70` y `0x4391df10`) ponen los
  desplazamientos a **cero**: ningún modo de fábrica localizado usa lienzo mayor que la imagen;
- no hay ningún raster **3:2** en la tabla de formatos (`0x43b96e30`) ni la configuración 1440×960 en el
  selector (`0x436124b8`): el 3:2 nativo sería código nuevo;
- la VUI del codificador no expone **aspecto** (`aspect_ratio`/`pixel_aspect`/`sar_`): no hay byte que
  declarar anamórfico.

No se añade ninguna fila de menú: el relleno de las barras no está probado en el camino de vídeo.
"""
import struct
from pathlib import Path

import pytest
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

ROOT = Path(__file__).resolve().parents[1]
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
BASE = 0x43541000
pytestmark = pytest.mark.skipif(not AVCAM.is_file(), reason="av-cam no disponible")

VALIDADOR_RASTER = 0x4391C540     # FUN_4391c540: acepta o rechaza el raster del codificador
CTRL_RCRESIZE = 0x43948476        # control del dataset de RcResize (mensajes [RC][ERROR] canvas/valid/target)
CTRL_ENCODER = 0x4391CF80         # control de la configuración mojito (canvas vs input picture)
INIT_A = 0x43920D70               # inicializador que pone a cero la config del codificador
INIT_B = 0x4391DF10               # segundo inicializador (valores por defecto del codificador)
COLOCA = 0x43B76EF0               # colocación del destino en el lienzo (centra y recorta)


@pytest.fixture(scope="module")
def d() -> bytes:
    return AVCAM.read_bytes()


def _u32(d: bytes, va: int) -> int:
    return struct.unpack_from("<I", d, va - BASE)[0]


def _ins(d: bytes, va: int, n: int = 12) -> list:
    return list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(d[va - BASE:va - BASE + 4 * n], va))


def _ops(d: bytes, va: int, n: int = 12) -> str:
    return " ; ".join(f"{i.mnemonic} {i.op_str}" for i in _ins(d, va, n))


def _cstr(d: bytes, va: int) -> str:
    o = va - BASE
    return d[o:d.find(b"\0", o)].decode("utf-8", "replace")


# ---------------------------------------------------------- el contrato de RcResize

def test_rcresize_exige_que_el_alto_del_lienzo_sea_el_del_destino(d):
    """`0x439484f0`/`0x43948556` cargan `[+0x36]` y `[+0x26]`; `0x43948656` los compara y sólo pasa si son iguales."""
    assert _ops(d, 0x439484F0, 1).startswith("ldrh.w sb, [r1, #0x36]")
    assert _ops(d, 0x43948556, 1).startswith("ldrh.w sl, [r4, #0x26]")
    assert _ops(d, 0x43948656, 2).startswith("cmp sl, sb ; beq #0x439486d8")
    assert "canvas y != target" in _cstr(d, 0x43CE1FC0)


def test_rcresize_exige_desplazamiento_vertical_cero(d):
    """`[cfg+0x2a]` tiene que ser 0 (`cbnz` a la rama de error) y el error imprime canvas/valid/target."""
    assert _ops(d, 0x43948652, 2).startswith("ldrh r7, [r4, #0x2a] ; cbnz r7, #0x4394865a")
    msg = _cstr(d, 0x43CE1EC1)
    assert "canvas(%d,%d)" in msg and "valid(%d,%d)" in msg and "target(%d,%d)" in msg
    assert "canvas x %d (64 pixels alignment)" in _cstr(d, 0x43CE200A)


def test_el_pillarbox_1620x1080_cumple_el_contrato_del_modulo(d):
    """Con lienzo 1920×1080 y destino 1620×1080 el alto coincide (1080) y el desplazamiento vertical es 0.

    Es aritmética sobre el contrato leído arriba; documenta que el parche propuesto *pasaría* la validación
    del módulo (lo que no está probado es el relleno negro de las barras laterales).
    """
    canvas_w, canvas_h, target_w, target_h, valid_y = 1920, 1080, 1620, 1080, 0
    assert canvas_h == target_h
    assert valid_y == 0
    assert canvas_w % 64 == 0                    # el ancho del lienzo también va alineado
    assert (canvas_w - target_w) // 2 == 150     # barras de 150 px a cada lado


# ---------------------------------------------------------- el contrato del codificador

def test_el_encoder_admite_lienzo_mayor_que_la_imagen(d):
    """`0x4391cfca`: `canvas_w [0x74] ≥ offset_x [0x6c] + picture_w [0x7c]`; y lo mismo en alto."""
    assert _ops(d, 0x4391CFCA, 5).startswith(
        "ldr r0, [r1, #0x6c] ; ldr r2, [r1, #0x7c] ; adds r2, r0, r2 ; "
        "ldr r0, [r1, #0x74] ; cmp r0, r2"
    )
    assert _ops(d, 0x4391CFDE, 5).startswith(
        "ldr r0, [r1, #0x70] ; ldr.w r2, [r1, #0x80] ; ldr r1, [r1, #0x78] ; "
        "adds r2, r0, r2 ; cmp r1, r2"
    )
    assert "CANVAS WIDTH MUST BE LARGER THAN VALID_HORIZONTAL_OFFSET + INPUT_PICTURE_WIDTH" in _cstr(d, 0x43CDA5EE)
    assert "CANVAS HEIGHT MUST BE LARGER THAN VALID_VERTICAL_OFFSET + INPUT_PICTURE_HEIGHT" in _cstr(d, 0x43CDA63D)


def test_el_encoder_exige_lienzo_alineado_a_64_o_a_16(d):
    """`0x4391cf8c` (flag `[+0x84]` ≠ 0 → 64) y `0x4391cfa6` (flag 0 → 16), con sus mensajes."""
    assert "ands r5, r5, #0x3f" in _ops(d, 0x4391CF8C, 1)
    assert "ands r5, r5, #0xf" in _ops(d, 0x4391CFA6, 1)
    assert "CANVAS WIDTH MUST BE MULTIPLE OF 64" in _cstr(d, 0x43CDA548)
    assert "CANVAS WIDTH MUST BE MULTIPLE OF 16" in _cstr(d, 0x43CDA59B)


def test_ningun_inicializador_de_fabrica_pone_desplazamiento(d):
    """Los dos inicializadores dejan `+0x6c`/`+0x70` (offsets) y los tamaños a cero: no hay caso de fábrica."""
    assert _ops(d, 0x43920D86, 1).startswith("movs r3, #0")
    ops = _ops(d, 0x43920DB8, 3)
    assert "[r4, #0x6c]" in ops and "[r4, #0x70]" in ops and "[r4, #0x74]" in ops
    assert _ops(d, 0x4391DF18, 1).startswith("movs r5, #0")
    ops_b = _ops(d, 0x4391DF32, 3)
    assert "[r0, #0x60]" in ops_b and "[r0, #0x6c]" in ops_b


# ---------------------------------------------------------- el relleno (RcFill): existe, pero no en vídeo

def test_el_relleno_de_foto_lleva_color_yuv_en_el_parametro(d):
    """`0x437854bc`…`0x437854d4`: los tres bytes del color (Y,Cb,Cr) van al parámetro en `+0x40..+0x42`.

    El parámetro empieza en `sp+0xdc`, así que `sp+0x11c/0x11d/0x11e` son `+0x40/+0x41/+0x42`; la llamada
    al relleno es `bl 0x439418c0` con ese parámetro (`0x43785622`).
    """
    ops = _ops(d, 0x437854BC, 9)
    assert "[sp, #0x11c]" in ops and "[sp, #0x11d]" in ops and "[sp, #0x11e]" in ops
    assert _ops(d, 0x43785622, 4).startswith(
        "ldr r0, [sp, #0x14] ; add r1, sp, #0xdc ; ldr r2, [sp, #0x24] ; bl #0x439418c0"
    )


def test_el_parametro_del_relleno_lleva_lienzo_valido_y_destino(d):
    """`0x43785498`…`0x437854d0` rellena, sobre `sp+0xdc`: +0x24/26 canvas, +0x28/2a valid,
    +0x2c/2e valid x/y, +0x30/32 target x/y y +0x34/36 target w/h."""
    ops = _ops(d, 0x43785498, 16)
    for off in (0x100, 0x102, 0x104, 0x106, 0x108, 0x10A, 0x10C, 0x10E, 0x110, 0x112):
        assert f"[sp, #0x{off:x}]" in ops, (hex(off), ops)


def test_los_otros_dos_llamantes_del_relleno_tambien_pasan_color(d):
    """`0x4369ad96` y `0x436b6c5e`: los dos escriben los bytes del color en `+0x41/+0x42` antes de llamar."""
    assert "[r1, #0x41]" in _ops(d, 0x4369AD96, 4) and "[r1, #0x42]" in _ops(d, 0x4369AD96, 4)
    assert "[r1, #1]" in _ops(d, 0x436B6C58, 2) and "[r1, #2]" in _ops(d, 0x436B6C5E, 2)


def test_el_serializador_de_video_no_tiene_campo_de_color(d):
    """`0x43b6ef74`…`0x43b6f0cc` (config por unidad del escalador de vídeo): destino y flags, **sin color**.

    Escribe +0x30…+0x36 (destino), +0x38/+0x39 (flags) y +0x3a, pero ningún `str` a +0x40/+0x41/+0x42:
    el relleno de foto no tiene equivalente en la configuración que usa el vídeo.
    """
    texto = _ops(d, 0x43B6EF74, 0x5C)
    assert "[r5, #0x30]" in texto and "[r5, #0x34]" in texto and "[r5, #0x36]" in texto
    assert "[r5, #0x38]" in texto and "[r5, #0x39]" in texto and "[r5, #0x3a]" in texto
    for off in ("#0x40", "#0x41", "#0x42"):
        assert f"[r5, {off}]" not in texto, (off, texto)


def test_el_relleno_existe_en_foto_vdf_y_jpeg(d):
    """Las cadenas del relleno: `rcct_Fill`/`rcrt_Fill` (`src/RcFill.cpp`), `SetFillColorYUV`,
    `ModuleFillBlackBand`, el fallo de foto `FillResizeHV_RC` y el de VDF."""
    for s in (b"rcct_Fill", b"rcrt_Fill", b"src/RcFill.cpp", b"SetFillColorYUV",
              b"ModuleFillBlackBand", b"FillResizeHV_RC Fill error", b"[VDF]rcct_Fill NG"):
        assert d.find(s) > 0, s


# ---------------------------------------------------------- lo que no existe (raster y aspecto)

def test_el_validador_solo_admite_cinco_anchos(d):
    """0x280/0x320/0x500/0x5a0/0x780: los cinco anchos de entrada que pasan; con 1920, alto 1080 (o 540)."""
    texto = _ops(d, 0x4391C556, 12)
    for ancho in ("0x280", "0x320", "0x500", "0x5a0", "0x780"):
        assert f"#{ancho}" in texto, (ancho, texto)
    assert "#0x21c" in _ops(d, 0x4391C5CE, 6)
    assert "#0x438" in _ops(d, 0x4391C5FC, 4)


def test_con_otro_ancho_entrada_igual_a_salida(d):
    """La rama «no full HD» compara ancho de salida con el de entrada y alto de salida con `[+0x70]`."""
    assert "r0, r3" in _ops(d, 0x4391C59C, 4)


def test_la_tabla_de_formatos_no_tiene_3_2(d):
    """`0x43b96e30`: descriptores (ancho, alto) empaquetados como alto<<16 | ancho; ninguno es 3:2 de HD."""
    pares = set()
    for k in range(0, 0xE0, 4):
        w = _u32(d, 0x43B96E30 + k)
        if 0 < (w & 0xFFFF) < 0x2000 and 0 < (w >> 16) < 0x2000:
            pares.add((w & 0xFFFF, w >> 16))
    assert (1920, 1080) in pares
    assert (1440, 1080) in pares
    assert not any(abs(a / b - 1.5) < 0.005 and a > 1000 for a, b in pares), sorted(pares)
    assert (1440, 960) not in pares and (1620, 1080) not in pares


def test_la_vui_no_tiene_campo_de_aspecto(d):
    """Las cadenas de configuración de la VUI no incluyen aspecto/SAR: no hay byte que declarar anamórfico."""
    for s in (b"aspect_ratio", b"pixel_aspect", b"sar_"):
        assert d.find(s) < 0, s
    for s in (b"vui_video_format", b"vui_num_units_in_tick", b"frame_cropping_bottom_offset"):
        assert d.find(s) > 0, s


def test_el_escalador_coloca_el_destino_en_el_lienzo(d):
    """`0x43b76ef0`: lienzo en `[obj+4]/[obj+6]`, destino `[obj+0x86]/[obj+0x88]`, rect fuente
    `[obj+0x1a8…0x1ae]`; escribe el destino x/y en `+0x1a0/+0x1a2` y el tamaño en `+0x1a4/+0x1a6`."""
    ops = _ops(d, 0x43B76F02, 16)
    assert "[r0, #0x1ac]" in ops and "[r0, #0x1a8]" in ops and "[r0, #0x86]" in ops and "[r0, #0x88]" in ops
    assert "ldrh r5, [r0, #4]" in ops
    tail = _ops(d, 0x43B76F40, 6)
    assert "cmp r6, r5" in tail and "rsbgt r1, r4, r5" in tail and "strh.w r1, [r0, #0x1a0]" in tail


# ---------------------------------------------------------- lo que se entrega (nada)

def test_no_se_anade_fila_de_menu_para_el_desqueeze():
    """La fila «OpenGate» sigue con Off/On: no se inventa un ajuste que no se ha podido medir."""
    import sys

    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
    import og_avcam_patch as P
    assert [t for t, _ in P.AJUSTE.opciones] == ["Off", "On"]
    assert P.ID_BACKUP == 0x107021B
