"""EMU-WBI-100 tema 7 — Loader3/Loader2 fieles: lo que escriben y sus códigos de LED.

Comprueba contra los bytes de la cámara (volcados del repo, solo lectura) que el sustituto del arnés
(`scripts/emu/maquina/17-loader3-fiel.patch`) escribe lo mismo que el Loader3 real y falla con el mismo
código LED.

Evidencia usada aquí:
  analysis/camera-dumps/updater-20261020-175427/bootloader.bin   Loader2 (0xc0030000) y Loader3 (0xc01f0000)
  analysis/camera-dumps/updater-20261020-175427/backup.bin       propiedades que lee Loader3
  analysis/camera-dumps/20261128-411-bis/bt-encendio.bin         anillo boottime 0x834C0000 tal cual lo deja
  analysis/camera-dumps/20261128-paso1-captura/c1-bt-0.bin       arranque en frío
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/17-loader3-fiel.patch"
BACKUP = ROOT / "analysis/camera-dumps/updater-20261020-175427/backup.bin"
BOOTLOADER = ROOT / "analysis/camera-dumps/updater-20261020-175427/bootloader.bin"
BT_WBI = ROOT / "analysis/camera-dumps/20261128-411-bis/bt-encendio.bin"
BT_FRIO = ROOT / "analysis/camera-dumps/20261128-paso1-captura/c1-bt-0.bin"

# --- aritmética de los tres cargadores (r13 §2, r24 §3-4, r12) --------------


def patron_led(codigo: int, etapa: str) -> tuple[int, int, int]:
    """(LDR2, LNG, SHT) de `led_error_blink` para un código de error negativo."""
    if etapa == "bootrom":                      # FUN_ffff0d62, código positivo 0x1xxx
        n = codigo if codigo > 0 else -codigo
        return (n >> 12) - 1, 0, n & 0xFFF
    n = -codigo + (1000 if etapa == "loader2" else 0)   # c00303e4 sub.w r0,r4,#0x3e8
    n = max(n, 0)
    return n // 1000, (n % 1000) // 100, n % 100


def test_patron_led_del_4_18_en_camara():
    """La cámara dio «1 largo + 2 medios + 1 corto» tras instalar el 4.18: es Loader2 con -201."""
    assert patron_led(-201, "loader2") == (1, 2, 1)
    # el mismo código por Loader3 no lleva el pulso lentísimo: 2 medios y 1 corto
    assert patron_led(-201, "loader3") == (0, 2, 1)


def test_patron_led_de_los_codigos_documentados():
    assert patron_led(-302, "loader3") == (0, 3, 2)     # 3 lentos + 2 rápidos, E26-R13 §4
    assert patron_led(-306, "loader3") == (0, 3, 6)     # NOTREACHED, R13 §3 / R24 §3
    assert patron_led(-306, "loader2") == (1, 3, 6)     # LDR_E:NOTREACHED + 1000, R24 §3
    assert patron_led(-305, "loader3") == (0, 3, 5)     # fin de cadena de clústeres, R13 P6
    assert patron_led(0x1001, "bootrom") == (0, 0, 1)   # (code>>12)-1 largos, code&0xfff cortos


def test_los_productores_de_minus_302_estan_en_los_bytes():
    """−302 (0xfffffed2) y −306 (0xfffffece) existen en Loader3 donde dice E26-R13."""
    datos = BOOTLOADER.read_bytes()
    assert struct.pack("<I", 0xFFFFFED2) in datos
    assert struct.pack("<I", 0xFFFFFECE) in datos
    # c01f04b2: ldr r0,=0xfffffece, el valor por defecto del despachador (r13 §3);
    # el literal se localiza por la instrucción, no por suponer dónde está el pool
    off = 0xC01F04B2 - 0xC01F0000 + 0x22800
    assert datos[off : off + 2] == bytes.fromhex("d1 48")      # ldr r0,[pc,#0x344] (Thumb)
    pool = ((0xC01F04B2 + 4) & ~3) + 0x344
    assert struct.unpack_from("<I", datos, pool - 0xC01F0000 + 0x22800)[0] == 0xFFFFFECE


# --- propiedades del Backup que Loader3 lee y escribe ------------------------


def _props(ruta: Path, ids: dict[int, str]) -> dict[int, bytes]:
    p = ruta.read_bytes()
    ns, _np, doff, dsz = struct.unpack_from("<4I", p, 0x10)
    es = 6 if p[0xE] == ord("4") else 5
    ptab = 0x100 + 6 * ns
    total = doff + dsz
    out = {}
    for ident in ids:
        sub, idx = ident >> 16, ident & 0xFFFF
        cnt = struct.unpack_from("<H", p, 0x100 + 6 * sub)[0]
        first = struct.unpack_from("<I", p, 0x100 + 6 * sub + 2)[0]
        if idx >= cnt:
            continue
        ptr = struct.unpack_from("<I", p, ptab + es * (first + idx) + es - 4)[0]
        off, size = ptr & 0xFFFFFF, ptr >> 24
        if 0 < size != 0xFF and off + size <= total:
            out[ident] = p[off : off + size]
    return out


IDS = {
    0x0051000F: "modo",
    0x0051001F: "selfref",
    0x00510020: "NR_RES",
    0x00510026: "flag26",
    0x00510027: "BIS",
    0x00FA000B: "base boottime",
    0x00FA0040: "longitud boottime",
}


def test_el_backup_de_la_camara_tiene_lo_que_el_sustituto_modela():
    v = _props(BACKUP, IDS)
    assert struct.unpack("<I", v[0x00FA000B])[0] == 0x834C0000     # anillo boottime
    assert struct.unpack("<I", v[0x00FA0040])[0] == 0x20000        # y su longitud
    assert struct.unpack("<I", v[0x00510020])[0] == 3               # NR_RES de ese arranque
    assert v[0x00510027] == b"\x01"                                 # BIS activo
    assert v[0x0051001F] == b"\x03\x00\x00\x00"                     # Set SELFREF/DPD


def test_el_sustituto_lee_y_escribe_las_mismas_propiedades():
    texto = PARCHE.read_text()
    for ident in ("0x00FA000Bu", "0x00FA0040u", "0x0051000Fu", "0x00510020u"):
        assert ident in texto, f"el parche no usa {ident}"


# --- anillo de boottime (c01fc314 / c01fc2b8) -------------------------------


def _anillo(datos: bytes) -> tuple[list[int], list[tuple[int, str]]]:
    hdr = list(struct.unpack_from("<6I", datos, 0))
    assert hdr[0] == 0x4E554357, "cabecera WCUN"
    largo = 0x20000
    fin = 0x18 + 0x48 * ((largo - 0x18) // 0x48)
    assert hdr[1] == 0x18 and hdr[3] == fin and hdr[4] == 0x40
    registros, off = [], hdr[1]
    for _ in range(hdr[5]):
        t = struct.unpack_from("<Q", datos, off)[0]
        txt = datos[off + 8 : off + 8 + 0x40].split(b"\0")[0].decode("latin1")
        registros.append((t, txt))
        off += 0x48
        if off + 8 > fin:
            off = 0x18
    return hdr, registros


def test_el_arranque_de_la_camara_lleva_las_lineas_del_loader3():
    """Los siete registros del Loader3 van delante, en el orden del código, en un arranque MODE#11."""
    hdr, regs = _anillo(BT_WBI.read_bytes())
    l = [t for _, t in regs if t.startswith("L: ")]
    assert l[:7] == [
        "L: BOOT (VER 01.90)",
        "L: load image",
        "L: normal load config",
        "L: check POWER[KEY_E#0 KEY_L#21 RMEM#27 HIC#0 R_REQ#1 H/C#0]",
        "L: check POWER[IC#7 VER.B#00.46 C#00.78]",
        "L: check BACKUP[FILE#1 RST#0 ERR#0-0] DATE[2] DDR[0]",
        "L: Kernel Jump[MODE#11 NR_RES#0]",
    ]
    # el Loader3 dejó el cursor justo detrás de sus registros y el kernel siguió escribiendo ahí
    assert hdr[8 - 8] == 0x4E554357 and regs[7][1].startswith("0: ")


def test_date_1_solo_con_MODE_12_en_todas_las_capturas():
    """DATE[1] ⇔ MODE#12 y DATE[2] ⇔ MODE#1/#2/#11 en todas las capturas del repo."""
    pares = set()
    for ruta in ROOT.glob("analysis/camera-dumps/**/*.txt"):
        try:
            texto = ruta.read_text(errors="replace")
        except OSError:
            continue
        for m in re.finditer(
            r"FILE#1 RST#\d ERR#\d+-\d+\] DATE\[(\d+)\] DDR\[\d\].*?"
            r"L: Kernel Jump\[MODE#(\d+)", texto, re.DOTALL
        ):
            pares.add((int(m.group(2)), int(m.group(1))))
    assert pares
    for modo, date in pares:
        assert date == (1 if modo == 12 else 2), (modo, date)


def test_el_sustituto_escribe_el_anillo_con_la_misma_forma():
    texto = PARCHE.read_text()
    for trozo in (
        '#define A6K_BT_PA_DEFAULT   0x834C0000u',
        "#define A6K_BT_MAGIC        0x4e554357u",
        "#define A6K_BT_HDR          0x18u",
        "#define A6K_BT_TEXT         0x40u",
        "#define A6K_BT_REC          (8u + A6K_BT_TEXT)",
        "A6K_LD3_BOOT", "A6K_LD3_ESCAPE", "A6K_LD3_LOADIMAGE", "A6K_LD3_NORMAL", "A6K_LD3_KJUMP",
    ):
        assert trozo in texto, f"falta {trozo!r} en el sustituto"


# --- Kernel Jump: regla de NR_RES (c01f04b6) -------------------------------


def nr_res(modo: int, contador: int) -> int:
    return contador + 1 if modo in (2, 10) else 0


def test_nr_res_suma_en_modo_2_y_10_y_se_limpia_en_el_resto():
    # la cámara muestra Kernel Jump[MODE#2 NR_RES#1], #2 y el Backup con 3
    c = 0
    c = nr_res(2, c)
    assert c == 1
    c = nr_res(2, c)
    assert c == 2
    c = nr_res(2, c)
    assert c == 3
    assert nr_res(11, c) == 0 and nr_res(1, c) == 0 and nr_res(12, c) == 0


def test_las_lineas_medidas_de_kernel_jump_casan_con_la_regla():
    vistos = set()
    for ruta in ROOT.glob("analysis/camera-dumps/**/*.txt"):
        try:
            texto = ruta.read_text(errors="replace")
        except OSError:
            continue
        for m in re.finditer(r"L: Kernel Jump\[MODE#(\d+) NR_RES#(\d+)\]", texto):
            vistos.add((int(m.group(1)), int(m.group(2))))
    assert vistos, "sin capturas de Kernel Jump"
    for modo, res in vistos:
        if modo in (2, 10):
            assert res >= 1
        else:
            assert res == 0


# --- integración (opcional): arrancar el emulador y leer el anillo ----------


@pytest.mark.skipif(
    not (Path.home() / ".cache/a6000-emu/completo/a6000-qemu/qemu/build/qemu-system-arm").exists()
    and not __import__("os").environ.get("A6000_COMPLETO"),
    reason="sin árbol de compilación del arnés (A6000_COMPLETO / ~/.cache/a6000-emu/completo)",
)
def test_el_emulador_escribe_las_lineas_del_loader3(tmp_path):
    """Arranca la máquina con una NAND del arnés y compara el anillo con el de la cámara.

    Requiere A6K_TEST_NAND (una NAND del arnés, p. ej. arnes/bt419/e.nand) y el binario compilado; sin
    ellos se salta: es la comprobación de integración, no la unitaria.
    """
    import os
    import shutil
    import socket
    import subprocess
    import time

    nand = os.environ.get("A6K_TEST_NAND")
    raiz = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")
    binario = raiz / "a6000-qemu/qemu/build/qemu-system-arm"
    if not nand or not Path(nand).is_file() or not binario.exists():
        pytest.skip("sin A6K_TEST_NAND o sin binario del arnés")
    copia = tmp_path / "e.nand"
    with open(nand, "rb") as f, open(copia, "wb") as g:
        shutil.copyfileobj(f, g)
    mon = tmp_path / "mon.sock"
    entorno = os.environ | {"A6K_NAND": str(copia), "A6K_AUDIO": "none", "A6000_COMPLETO": str(raiz)}
    p = subprocess.Popen(
        [str(raiz / "a6000-qemu/run.sh"), "-display", "none",
         "-monitor", f"unix:{mon},server,nowait"],
        cwd=raiz / "a6000-qemu", env=entorno,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
    )
    try:
        volcado = tmp_path / "bt.bin"
        for _ in range(40):
            time.sleep(2)
            if mon.exists():
                try:
                    s = socket.socket(socket.AF_UNIX)
                    s.settimeout(5)
                    s.connect(str(mon))
                    s.recv(4096)
                    s.sendall(f"pmemsave 0x834C0000 0x20000 {volcado}\n".encode())
                    time.sleep(2)
                    s.sendall(b"quit\n")
                    s.close()
                    break
                except OSError:
                    continue
        texto = [t for _, t in _anillo(volcado.read_bytes())[1]]
        assert texto[0] == "L: BOOT (VER 01.90)"
        assert any(t.startswith("L: Kernel Jump[MODE#") for t in texto[:8])
        assert any("check POWER[IC#7 VER.B#00.46 C#00.78]" in t for t in texto[:8])
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
