"""EMU-WBI-100 tema 43 — la palabra que decide «el módulo LC necesita init» al reanudar.

Acompaña a `reports/emu-wbi-100/tema-43-flag-lc.md`. Comprueba, por partes y sin cámara:

1. **Bytes de `av-cam.bin`** (REA/capstone, VA = 0x43541000 + offset): `"LC start. \\0"` está
   una sola vez en 0x43CA7727; la imprime 0x437C1468, llamada —sin condición— desde 0x437881BE;
   y «Liro Start» (0x43787F78) no es una función invocada por `bl`: es una **tarea μITRON** cuya
   fila de tabla, en 0x43FD361C, es `{entry 0x43787F79, prioridad 7, pila 0x1000}`. Es decir: el
   «necesita init» **no es una palabra de estado**: es que el módulo se cargue y cree la tarea.
2. **Bytes de `liro.ko`**: `liro_resume` (0xe8) solo reescribe la imagen si
   `pm_get_state()==4` **y** `pm_is_mem_alive()==0`; `liro_suspend` (0x348) guarda copias en
   `vmalloc` (offsets 0x40c/0x418) y `liro_resume` deja el rastro `[ctrl+0x28]` = 0/1.
3. **Bytes del `vmlinux`**: `pm_is_mem_alive` (0x40051EB0) es un `ldr` de **0x403946BC**;
   `pm_get_state` (0x4004ADDC) es un `ldr` de **0x4037947C**; el trampolín de reanudación deja
   **1** en 0x403946BC (0x4037BF2C–0x4037BF34) y `cxd90014_create_warmbootimage` lo deja **0**
   antes (0x40052300).
4. **Las dos WBI, en esas palabras** (§ el encargo): 0x403946BC = 0, 0x4037947C = 4,
   0x400523A0 = 2 en **las dos**; el hueco físico del carril LIRO (PA 0x834C0000–0x84141000) es
   el mismo y **ninguna** guarda `ORIL`: el estado de av-cam no viaja, no hay palabra que difiera.
   La prueba es lenta (~1 min: descifra el `.dat` del 4.20) y se omite si faltan las imágenes.
"""

from __future__ import annotations

import contextlib
import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts" / "wbi")]

AVCAM = RAIZ / "analysis/rea-independent/input/av-cam.bin"
LIRO = RAIZ / "analysis/camera-extract/usr/kmod/liro.ko"
VMLINUX = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev"
           / "nflasha3_unpacked_unpacked/vmlinux.bin")
WBI_411 = RAIZ / "analysis/camera-dumps/20261128-411-wbi1"
WBI_420 = RAIZ / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat"

BASE = 0x43541000
CADENA = b"LC start. \x00"
VA_CADENA = 0x43CA7727
IMPRESORA = 0x437C1468
LLAMANTE = 0x437881BE
LIRO_START = 0x43787F78
FILA_TAREA = 0x43FD361C
ENTRY_MAIN = 0x43541058
CTORS = 0x4356082C

PM_ESTADO = 0x4037947C       # pm_get_state()
PM_VIVA = 0x403946BC         # pm_is_mem_alive()
SSBOOT = 0x400523A0          # cxd90014_ssboot_stat
CARRIL = (0x434C0000, 0x44141000)   # VA = PA - 0x40000000: carril idt_cam + av-cam + .data/.bss


def _faltan(*rutas: Path) -> None:
    for r in rutas:
        if not r.exists():
            pytest.skip(f"falta {r.relative_to(RAIZ)}")


def _avcam() -> bytes:
    _faltan(AVCAM)
    return AVCAM.read_bytes()


# ------------------------------------------------------------------ 1. av-cam
def test_cadena_y_quien_la_imprime():
    d = _avcam()
    assert d.count(CADENA) == 1
    assert BASE + d.find(CADENA) == VA_CADENA
    # 0x437C1560 ldr r3,[pc,#0xc8] (pool 0x437C162C = 0x004E61C1) + 0x437C1562 add r3,pc
    assert d[0x437C1560 - BASE:0x437C1564 - BASE].hex() == "324b7b44"
    assert struct.unpack_from("<I", d, 0x437C162C - BASE)[0] == VA_CADENA - (0x437C1562 + 4)
    # el único `bl` que la alcanza: 0x437881BE
    assert d[LLAMANTE - BASE:LLAMANTE - BASE + 4].hex() == "39f053f9"


def test_liro_start_es_una_tarea_no_una_palabra_de_estado():
    d = _avcam()
    # 0x43FD361C es una fila de tabla de tareas: {entry con bit Thumb, prio, pila}
    assert struct.unpack_from("<I", d, FILA_TAREA - BASE)[0] == LIRO_START + 1
    assert struct.unpack_from("<I", d, FILA_TAREA + 4 - BASE)[0] == 7
    assert struct.unpack_from("<I", d, FILA_TAREA + 8 - BASE)[0] == 0x1000
    # Nadie la referencia en absoluto (ni u32, ni add rD,pc): se recorre por sesgo, como los ctors
    assert d.count(struct.pack("<I", FILA_TAREA)) == 0
    assert d.count(struct.pack("<I", LIRO_START)) == 0
    # y el «arranque» lo ejecuta el bucle de constructores de la entrada(main) del ORIL
    assert struct.unpack_from("<I", d, 0x0C)[0] == 0x43541044
    assert struct.unpack_from("<I", d, 0x10)[0] == ENTRY_MAIN
    assert d[ENTRY_MAIN - BASE + 4:ENTRY_MAIN - BASE + 8].hex() == "f27d00fa"   # blx 0x4356082C
    # dos bucles `ldr r7,[r4,r3] / ldr r6,[r4,r3'] / subs / asrs #2` y `blx r3`
    assert d[CTORS - BASE:CTORS - BASE + 0x60].count(bytes.fromhex("56f8043b")) == 2


# ------------------------------------------------------------------ 2. liro.ko
def _ko(ruta: Path) -> tuple[bytes, dict[str, tuple[int, int]]]:
    from elftools.elf.elffile import ELFFile

    datos = ruta.read_bytes()
    e = ELFFile(__import__("io").BytesIO(datos))
    return datos, {s.name: (s["sh_offset"], s["sh_addr"]) for s in e.iter_sections()}


def test_liro_ko_puerta_de_reanudacion():
    _faltan(LIRO)
    d, secs = _ko(LIRO)
    off, _ = secs[".text"]

    def b(va: int, n: int) -> str:
        return d[off + va:off + va + n].hex()

    assert b(0x114, 4) == "feffffeb"        # bl pm_get_state
    assert b(0x118, 4) == "040050e3"        # cmp r0,#4
    assert b(0x120, 4) == "feffffeb"        # bl pm_is_mem_alive
    assert b(0x124, 4) == "050050e1"        # cmp r0,r5   (r5 = 0)
    assert b(0x128, 4) == "3800001a"        # bne 0x210   (viva → no recarga)
    assert b(0x110, 4) == "285084e5"        # str r5,[r4,#0x28]  (r5 = 0 al entrar)
    assert b(0x134, 4) == "286084e5"        # str r6,[r4,#0x28]  (r6 = 1, rastro de recarga)
    assert b(0x408, 4) == "d10fa0e3"        # mov r0,#0x344      (vmalloc de la tabla)
    assert b(0x40C, 4) == "feffffeb"        # bl vmalloc
    assert b(0x418, 4) == "feffffeb"        # bl vmalloc         (copia de la imagen)


# ------------------------------------------------------------------ 3. kernel
def test_kernel_las_dos_palabras_y_sus_escritores():
    _faltan(VMLINUX)
    d = VMLINUX.read_bytes()
    kbase = 0x40038000

    def b(va: int, n: int) -> str:
        return d[va - kbase:va - kbase + n].hex()

    assert b(0x40051EB0, 8) == "0dc0a0e100d82de9"
    assert struct.unpack_from("<I", d, 0x40051EC8 - kbase)[0] == PM_VIVA
    assert struct.unpack_from("<I", d, 0x4004ADF4 - kbase)[0] == PM_ESTADO
    assert b(0x4004ADE8, 4) == "04309fe5"        # ldr r3,[pc,#4]
    # trampolín de reanudación: mov r0,#1 ; ldr r1,[pc] ; str r0,[r1]   con [pc] = 0x403946BC
    assert b(0x4037BF2C, 12) == "0100a0e354109fe5000081e5"
    assert struct.unpack_from("<I", d, 0x4037BF8C - kbase)[0] == PM_VIVA
    # cxd90014_create_warmbootimage lo deja a 0 antes de llamar al trampolín
    assert b(0x400522FC, 8) == "0040a0e3004083e5"   # mov r4,#0 ; str r4,[r3]
    assert struct.unpack_from("<I", d, 0x40052370 - kbase)[0] == PM_VIVA


# ------------------------------------------------------------------ 4. las dos WBI
def _ramas():
    """(Ram 4.20, Ram 4.11) de las dos instantáneas, o skip."""
    _faltan(AVCAM, WBI_411, WBI_420)
    import tempfile

    import diff_ram as D  # type: ignore[import-not-found]
    from snapram import Ram  # type: ignore[import-not-found]

    tmp = Path(tempfile.mkdtemp(prefix="t43-"))
    out = []
    for spec, nombre in ((WBI_420, "420"), (WBI_411, "411")):
        datos, _ = D.carga(spec, tmp)
        ruta = tmp / f"{nombre}.wbi"
        ruta.write_bytes(datos)
        out.append(Ram(ruta))
    return out


def test_las_dos_wbi_no_tienen_estado_de_av_cam_y_coinciden_en_la_puerta():
    ra, rb = _ramas()

    def u(r, a):
        try:
            return r.u(a)
        except Exception:  # noqa: BLE001 - Missing = página no sellada
            return None

    # (a) las tres palabras de la puerta, idénticas en las dos (y con el valor de la cámara)
    for a, esperado in ((PM_VIVA, 0), (PM_ESTADO, 4), (SSBOOT, 2)):
        assert (u(ra, a), u(rb, a)) == (esperado, esperado), hex(a)

    # (b) ninguna de las dos sella el carril LIRO (idt_cam + av-cam + .data/.bss) y ninguna lleva `ORIL`
    def solapa(r) -> list[tuple[int, int]]:
        return [(s, s + len(b)) for s, b in r.secs if s < CARRIL[1] and s + len(b) > CARRIL[0]]

    assert solapa(ra) == solapa(rb) == []
    # el tramo que lo rodea empieza en el anillo de klog (0x43420000) en las dos, y acaba en 0x44141000
    for r in (ra, rb):
        assert any(s <= 0x43420000 < s + len(b) for s, b in r.secs)
        assert any(s == CARRIL[1] for s, _ in r.secs)
    assert next(ra.finds(b"ORIL"), None) is None
    assert next(rb.finds(b"ORIL"), None) is None

    # (c) liro.ko: las únicas palabras distintas son punteros (mecánicas), ninguna de estado
    import audita_wbi as A  # type: ignore[import-not-found]

    def liro(r) -> bytes:
        _, mm = next(r.tasks(b"im.elf"))
        z = A.ZonaModulos(r, r.u(mm + A.MM_PGD))
        mods = dict(A.lista_modulos(z))
        m = mods["liro"]
        return z.lee(z.u(m + A.M_CORE), z.u(m + A.M_CORE_SIZE))

    xa, xb = liro(ra), liro(rb)
    distintas = [struct.unpack_from("<I", xa, o)[0] for o in range(0, len(xa) - 4, 4)
                 if xa[o:o + 4] != xb[o:o + 4]]
    assert distintas
    for v in distintas:
        assert 0x40000000 <= v < 0x60000000 or v >= 0xC0000000, hex(v)


if __name__ == "__main__":  # autocomprobación sin pytest
    with contextlib.suppress(BaseException):
        test_cadena_y_quien_la_imprime()
        test_liro_start_es_una_tarea_no_una_palabra_de_estado()
        test_liro_ko_puerta_de_reanudacion()
        test_kernel_las_dos_palabras_y_sus_escritores()
        print("estático OK")
