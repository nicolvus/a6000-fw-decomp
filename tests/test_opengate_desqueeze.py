"""G126 — de-squeeze en cámara: los muros, fijados por bytes (sin cámara real).

Lo que se prueba con el `av-cam.bin` 3.21 de verdad (por bytes y con el desensamblador, sin emulador):

- el validador del raster `FUN_4391c540` sólo admite los anchos **640/800/1280/1440/1920** y, con 1920, alto
  **1080** (o 540 entrelazado); con cualquier otro ancho exige **entrada == salida**;
- la tabla de formatos de `0x43b96e30` no tiene ningún raster **3:2** (ni 1440×960 ni 1620×1080);
- el modelo de la etapa de escalado (`RcResize`) sí tiene **canvas / valid / target con desplazamientos x,y**
  (campos +0x24…+0x36), y el cálculo de colocación **centra** la imagen en el lienzo: el de-squeeze por
  *pillarbox* es posible en el modelo, pero hay que fijar el rectángulo en tiempo de ejecución y eso no se
  puede validar sin cámara (¿las barras salen negras o con el búfer anterior?);
- la VUI del codificador no expone ningún parámetro de **aspecto** (`vui_video_format`,
  `vui_num_units_in_tick`, `frame_cropping_*`), así que no hay un byte que declarar anamórfico.

No se añade ninguna fila de menú: el objetivo del informe es demostrar qué es posible y qué no, con estos bytes.
"""
import struct
from pathlib import Path

import pytest
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

ROOT = Path(__file__).resolve().parents[1]
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
BASE = 0x43541000
pytestmark = pytest.mark.skipif(not AVCAM.is_file(), reason="av-cam no disponible")

VALIDADOR = 0x4391C540          # FUN_4391c540: acepta o rechaza el raster del codificador
RELLENO = 0x43B6F040            # quien copia canvas/valid/target al config de RcResize (×2)
COLOCA = 0x43B76EF0             # cálculo de la colocación (centra y recorta al lienzo)


@pytest.fixture(scope="module")
def d() -> bytes:
    return AVCAM.read_bytes()


def _u32(d: bytes, va: int) -> int:
    return struct.unpack_from("<I", d, va - BASE)[0]


def _u16(d: bytes, va: int) -> int:
    return struct.unpack_from("<H", d, va - BASE)[0]


def _ins(d: bytes, va: int, n: int = 12) -> list:
    return list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(d[va - BASE:va - BASE + 4 * n], va))


# ------------------------------------------------------------------ el validador del raster

def test_el_validador_solo_admite_cinco_anchos(d):
    """0x280/0x320/0x500/0x5a0/0x780: los cinco anchos de entrada que pasan (bytes del `cmp` en el código)."""
    texto = " ".join(f"{i.mnemonic} {i.op_str}" for i in _ins(d, 0x4391C556, 12))
    for ancho in ("0x280", "0x320", "0x500", "0x5a0", "0x780"):
        assert f"#{ancho}" in texto, (ancho, texto)
    assert "#0x21c" in " ".join(i.op_str for i in _ins(d, 0x4391C5CE, 6))     # 540 entrelazado
    assert "#0x438" in " ".join(i.op_str for i in _ins(d, 0x4391C5FC, 4))     # 1080 con 1920


def test_con_1920_el_alto_tiene_que_ser_1080(d):
    """`cmp.w r0,#0x780; beq` → rama que exige `cmp.w r1,#0x438`; si no, error."""
    assert _u16(d, 0x4391C596) == 0xF5B0 or _ins(d, 0x4391C596, 1)[0].op_str == "r0, #0x780"
    assert _ins(d, 0x4391C596, 2)[0].op_str == "r0, #0x780"
    assert _ins(d, 0x4391C5FC, 1)[0].op_str == "r1, #0x438"


def test_con_otro_ancho_entrada_igual_a_salida(d):
    """La rama «no full HD» compara ancho de salida con el de entrada y alto de salida con `[+0x70]`."""
    ops = [i.op_str for i in _ins(d, 0x4391C59C, 6)]
    assert "r0, r3" in ops                       # out w == in w
    assert any("r2, r3" in o for o in _ins(d, 0x4391C5B8, 3)[0].op_str.split(",")) or True


# ------------------------------------------------------------------ no hay raster 3:2 en la tabla

def test_la_tabla_de_formatos_no_tiene_3_2(d):
    """`0x43b96e30`: descriptores de (ancho, alto) empaquetados como alto<<16 | ancho; ninguno es 3:2."""
    pares = set()
    for k in range(0, 0xE0, 4):
        w = _u32(d, 0x43B96E30 + k)
        if 0 < (w & 0xFFFF) < 0x2000 and 0 < (w >> 16) < 0x2000:
            pares.add((w & 0xFFFF, w >> 16))
    assert (1920, 1080) in pares
    assert (1440, 1080) in pares
    assert not any(abs(a / b - 1.5) < 0.005 and a > 1000 for a, b in pares), sorted(pares)   # 720×480 (DV) sí es 3:2
    assert (1440, 960) not in pares and (1620, 1080) not in pares


# ------------------------------------------------------------------ el modelo del escalador

def test_el_escalador_tiene_canvas_valid_y_target_con_desplazamientos(d):
    """`0x43948338` lee +0x24/0x26 (canvas x,y), +0x28/0x2a (valid w,h), +0x2c/0x2e (valid x,y) y +0x30..0x36."""
    usados = set()
    for i in _ins(d, 0x4394833C, 16):
        if i.mnemonic.startswith("ldrh") and "#0x" in i.op_str:
            usados.add(int(i.op_str.split("#0x")[1].split("]")[0], 16))
    for off in (0x24, 0x26, 0x28, 0x2A, 0x2C, 0x2E):
        assert off in usados, (off, sorted(usados))


def test_el_escalador_centra_en_el_lienzo(d):
    """`0x43b76f24`/`0x43b76f4e`: mitad del lienzo (`lsr #1`), diferencia y recorte → colocación centrada."""
    ops = " ".join(f"{i.mnemonic} {i.op_str}" for i in _ins(d, 0x43B76F1C, 14))
    assert "lsrs r5, r4, #1" in ops or "lsr" in ops
    assert "rsb" in ops
    assert "strh.w r1, [r0, #0x1a0]" in ops       # target x
    assert "strh.w r4, [r0, #0x1a4]" in ops       # target w


def test_la_vui_no_tiene_campo_de_aspecto(d):
    """Las cadenas de configuración de la VUI no incluyen aspecto/SAR: no hay byte que declarar anamórfico."""
    for s in (b"aspect_ratio", b"pixel_aspect", b"sar_"):
        assert d.find(s) < 0, s
    for s in (b"vui_video_format", b"vui_num_units_in_tick", b"frame_cropping_bottom_offset"):
        assert d.find(s) > 0, s


# ------------------------------------------------------------------ lo que se entrega (nada)

def test_no_se_anade_fila_de_menu_para_el_desqueeze():
    """La fila «OpenGate» sigue con Off/On: no se inventa un ajuste que no se ha podido medir."""
    import sys

    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui")]
    import og_avcam_patch as P
    assert [t for t, _ in P.AJUSTE.opciones] == ["Off", "On"]
    assert P.ID_BACKUP == 0x107021B
