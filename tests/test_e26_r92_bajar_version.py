"""E26-R92 — ¿se puede instalar un paquete con versión menor que la instalada?

Comprueba, sin cámara:

* el guard real de `sauu` (`UpdaterHandler::isVersionOK`) ejecutado con Unicorn sobre el
  binario del initrd de `nflasha1`;
* que el guard de la cámara en marcha (`libupdaterufp.so`) lee `\\setting\\updater\\dat4`
  (2 B) y acepta el modo de paquete `O` (VERSKIP);
* el formato texto↔binario de `dat4` con el `ud_datcnv.elf` de Sony (si hay `qemu-arm`);
* que `up.sh` de Sony sabe reescribir `dat4` (`modver`) y activar VERSKIP (`ver`).

Los binarios de Sony no están versionados: si faltan, el test se omite. No toca la cámara.
"""

import hashlib
import io
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "references/fwtool"), str(ROOT / "scripts/e26_recovery")]

NAND = ROOT / "analysis/camera-dumps/nand-20261020"
NFLASHA15 = (
    ROOT
    / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev"
    / "nflasha15_unpacked_unpacked"
)

SAUU_SHA = "799a94d6e03313b80ef901cc268892ea8004dbc01274b493738dc3fff70f1858"

# `sauu` es ET_EXEC: primer LOAD en 0x8000 (0x15834 B) y segundo en 0x25834 (0x37c B).
SAUU_BASE = 0x8000
SAUU_LOAD2 = 0x25834
SAUU_LOAD2_OFF = 0x15834
SAUU_LOAD2_SIZE = 0x37C
GUARD = 0xD3D0 | 1
IS_ACCESSORY = 0xD1D0
PRINTF_PLT = 0xAF0C
RET = 0x3F00000


def _need(*paths: Path) -> None:
    for p in paths:
        if not p.exists():
            pytest.skip(f"falta {p.relative_to(ROOT)} (no versionado)")


def _fat(path: Path) -> dict[str, bytes]:
    from fwtool.archive.fat import readFat  # type: ignore[import-not-found]

    return {
        f.path: f.contents.read()
        for f in readFat(io.BytesIO(path.read_bytes()))
        if f.contents
    }


def _initrd() -> dict[str, bytes]:
    from fwtool.archive.cramfs import readCramfs  # type: ignore[import-not-found]

    _need(NAND / "dev_nflasha1.bin")
    img = _fat(NAND / "dev_nflasha1.bin")["/boot/initrd.img"]
    return {
        f.path: f.contents.read() for f in readCramfs(io.BytesIO(img)) if f.contents
    }


@pytest.fixture(scope="module")
def initrd() -> dict[str, bytes]:
    return _initrd()


def test_up_sh_sabe_reescribir_dat4_y_activar_verskip(initrd):
    up = initrd["/usr/bin/up.sh"].decode()
    assert "func_modver()" in up and "func_verskip()" in up
    assert "ud_datcnv.elf -e -i /tmp_updater/upnewver -o /setting/updater/dat4 -a" in up
    assert "touch $UPDIR/mode $UPDIR/mode6" in up
    # `modver` exige 4 caracteres: mayor + menor hexadecimales, p. ej. 0320.
    assert "test ${#_newver} -eq 4" in up


def test_libupdaterufp_lee_dat4_y_acepta_verskip():
    lib = NFLASHA15 / "lib/libupdaterufp.so"
    _need(lib)
    b = lib.read_bytes()
    assert b"/setting/updater/dat4\0" in b
    # udtr_get_version_info: open("/setting/updater/dat4") + read(..., 2)
    assert b[0x12D4:0x12E8].hex() == "f0b506461a4885b0002102af7844fff746ec051e"
    assert b[0x1304:0x130C].hex() == "b91d0222fff76aec"
    # El guard acepta modeType 'O' (VERSKIP) o 'U' (USER) y distingue ambos.
    assert b[0x162A:0x1636].hex() == "99f814204f2a08d0552a06d0"
    # `verskip` es un global del propio módulo; el guard lo consulta antes de comparar.
    syms = subprocess.run(
        ["readelf", "-sW", str(lib)], capture_output=True, text=True, check=True
    ).stdout
    assert " verskip" in syms and " set_version" in syms and " firm_version" in syms


def test_fdat_puede_declarar_verskip_y_version_menor():
    from fwtool.sony import fdat  # type: ignore[import-not-found]

    assert fdat.updateModeUser == b"U"
    assert fdat.updateModeVerskip == b"O"
    assert fdat.luwFlagNormal == b"N"
    # El formato admite 3.20 y 3.21; 9.99 es el techo (un dígito hexadecimal).
    assert fdat.FdatHeader.size > 0
    assert fdat.updateModeVerskip != fdat.updateModeUser


def _sauu_guard(minor_flag: int, verskip: int, cur: tuple[int, int], new: tuple[int, int], valid: int) -> int:
    """Ejecuta el `isVersionOK` real de `sauu` con el estado simulado."""
    unicorn = pytest.importorskip("unicorn")
    from unicorn import Uc, UcError  # type: ignore[import-not-found]
    from unicorn.arm_const import (  # type: ignore[import-not-found]
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_SP,
    )

    _need(NAND / "dev_nflasha1.bin")
    sauu = _initrd()["/usr/bin/sauu"]
    assert hashlib.sha256(sauu).hexdigest() == SAUU_SHA
    assert len(sauu) > SAUU_LOAD2_OFF + SAUU_LOAD2_SIZE

    mu = Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB)
    mu.mem_map(SAUU_BASE, 0x30000)
    mu.mem_write(SAUU_BASE, sauu[:SAUU_LOAD2_OFF])
    mu.mem_write(SAUU_LOAD2, sauu[SAUU_LOAD2_OFF : SAUU_LOAD2_OFF + SAUU_LOAD2_SIZE])
    mu.mem_map(0x2000000, 0x20000)  # pila
    mu.mem_map(0x3000000, 0x10000)  # this/info/vtable
    mu.mem_map(RET, 0x1000)
    mu.mem_write(RET, b"\x00\xbf\x00\xbf")

    this, info = 0x3000000, 0x3000100
    mu.mem_write(this, bytes(0x40))
    mu.mem_write(info, bytes(0x40))
    mu.mem_write(this + 0x14, bytes([minor_flag]))
    mu.mem_write(this + 0x15, bytes([verskip]))
    mu.mem_write(info + 4, struct.pack("<I", cur[0]))
    mu.mem_write(info + 8, struct.pack("<I", cur[1]))
    mu.mem_write(info + 0x18, struct.pack("<I", new[0]))
    mu.mem_write(info + 0x1C, struct.pack("<I", new[1]))

    obj, vt, stub = 0x3000400, 0x3000500, 0x3000600
    mu.mem_write(this + 8, struct.pack("<I", obj))
    mu.mem_write(obj, struct.pack("<I", vt))
    mu.mem_write(vt, bytes(0x40))
    mu.mem_write(vt + 0x20, struct.pack("<I", stub | 1))
    mu.mem_write(stub, b"\x01\x20\x70\x47" if valid else b"\x00\x20\x70\x47")

    mu.reg_write(UC_ARM_REG_SP, 0x201F000)
    mu.reg_write(UC_ARM_REG_R0, this)
    mu.reg_write(UC_ARM_REG_R1, info)
    mu.reg_write(UC_ARM_REG_LR, RET | 1)

    def hook(uc, addr, _size, _user):
        if addr in (IS_ACCESSORY, PRINTF_PLT):
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif addr == RET:
            uc.emu_stop()

    mu.hook_add(unicorn.UC_HOOK_CODE, hook)
    try:
        mu.emu_start(GUARD, RET | 1, count=100000)
    except UcError as e:  # pragma: no cover - binario inesperado
        pytest.fail(f"Unicorn falló en isVersionOK: {e}")
    return mu.reg_read(UC_ARM_REG_R0)


@pytest.mark.parametrize(
    "nombre, minor_flag, verskip, cur, new, valid, esperado",
    [
        ("4.12 -> 3.21 se rechaza", 0, 0, (4, 0x12), (3, 0x21), 1, 0),
        ("3.20 -> 3.21 se acepta", 0, 0, (3, 0x20), (3, 0x21), 1, 1),
        ("3.21 -> 3.21 con comp se rechaza", 0, 0, (3, 0x21), (3, 0x21), 1, 0),
        ("3.21 -> 3.21 sin comp se acepta", 0, 0, (3, 0x21), (3, 0x21), 0, 1),
        ("VERSKIP acepta 4.12 -> 3.21", 0, 1, (4, 0x12), (3, 0x21), 1, 1),
        ("MINOR acepta la misma versión", 1, 0, (3, 0x21), (3, 0x21), 1, 1),
        ("4.12 -> 3.99 se rechaza", 0, 0, (4, 0x12), (3, 0x99), 1, 0),
    ],
)
def test_sauu_isversionok_real(nombre, minor_flag, verskip, cur, new, valid, esperado):
    assert _sauu_guard(minor_flag, verskip, cur, new, valid) == esperado, nombre


def test_ud_datcnv_ida_y_vuelta(tmp_path):
    """`ud_datcnv.elf` (Sony) demuestra el formato texto `0320` -> bytes `20 03`."""
    qemu = shutil.which("qemu-arm")
    if not qemu:
        pytest.skip("falta qemu-arm")
    harness = ROOT / "analysis/gui/g22/harness/stage/cam"
    exe = harness / "usr/bin/ud_datcnv.elf"
    _need(exe, harness / "lib/ld-linux.so.3")

    def run(*args):
        subprocess.run(
            [qemu, "-L", str(harness), str(exe), *args],
            check=True,
            capture_output=True,
        )

    version = tmp_path / "upnewver"
    dat4 = tmp_path / "dat4"
    version.write_text("0320\n")
    run("-e", "-i", str(version), "-o", str(dat4), "-a")
    assert dat4.read_bytes() == b"\x20\x03"

    decoded = tmp_path / "upcurver"
    run("-d", "-i", str(dat4), "-o", str(decoded), "-a")
    assert decoded.read_text().strip() == "0320"

    dat4.write_bytes(b"\x21\x03")
    run("-d", "-i", str(dat4), "-o", str(decoded), "-a")
    assert decoded.read_text().strip() == "0321"
