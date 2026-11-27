"""Selector nativo de vista: adaptador del shim y callback real 3.21, sin QEMU."""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHIM = ROOT / "scripts/gui/harness/shim/sonyshim.c"
FIRMWARE = ROOT / (
    "firmware/extracted/fw321/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha15_unpacked_unpacked/lib/viewUnified2.so"
)


@pytest.fixture
def openhot_probe(tmp_path):
    cc = shutil.which("cc")
    if not cc:
        pytest.skip("falta compilador C del anfitrión")
    src = SHIM.read_text()
    start = src.index("static void *openhot(")
    end = src.index("\n}", start) + 2
    wrapper = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void *lobj_h = (void *)1;
static int calls;
#define LOG(...) ((void)0)
static unsigned long hexv(const char *s, char **e) { return strtoul(s, e, 16); }
static int modo_caliente(const char *s) { return !strcmp(s, "view/STLREC") ? 8 : 0; }
static int vista_nativa_del_dial(const char **s, int *m) {
    calls++;
    if (getenv("SELECTOR_FAIL")) return 0;
    *s = "view/PANORAMA_STL"; *m = 0x15; return 1;
}
static int actual_open(const char *s, int m) { printf("%s %x\n", s, m); return 1; }
static void *dlsym(void *h, const char *s) { (void)h; (void)s; return actual_open; }
"""
    wrapper += src[start:end]
    wrapper += '\nint main(int argc, char **argv) { openhot(strdup(argv[1])); printf("calls=%d\\n", calls); return 0; }\n'
    c = tmp_path / "openhot.c"
    c.write_text(wrapper)
    exe = tmp_path / "openhot"
    subprocess.run(
        [cc, "-std=gnu99", str(c), "-o", str(exe)], check=True, capture_output=True
    )
    return exe


@pytest.mark.parametrize(
    ("spec", "enabled", "failure", "expected"),
    [
        ("view/STLREC", "1", False, "view/PANORAMA_STL 15\ncalls=1\n"),
        ("view/STLREC", None, False, "view/STLREC 8\ncalls=0\n"),
        ("view/STLREC", "0", False, "view/STLREC 8\ncalls=0\n"),
        ("view/STLREC 10", "1", False, "view/STLREC 10\ncalls=0\n"),
        ("@V00E", "1", False, "@V00E 0\ncalls=0\n"),
        ("view/STLREC", "1", True, "view/STLREC 8\ncalls=1\n"),
    ],
)
def test_openhot_usa_el_par_nativo_solo_si_se_pide(
    openhot_probe, spec, enabled, failure, expected
):
    env = os.environ.copy()
    env.pop("OPENVIEWNATIVE", None)
    env.pop("SELECTOR_FAIL", None)
    if enabled is not None:
        env["OPENVIEWNATIVE"] = enabled
    if failure:
        env["SELECTOR_FAIL"] = "1"
    out = subprocess.check_output([str(openhot_probe), spec], env=env, text=True)
    assert out == expected


@pytest.mark.skipif(not FIRMWARE.exists(), reason="falta viewUnified2.so 3.21")
@pytest.mark.parametrize(
    ("rec_view", "backup", "expected"),
    [
        (1, {}, ("view/STLREC", 1)),
        (3, {}, ("view/STLREC", 3)),
        (4, {}, ("view/STLREC", 5)),
        (5, {}, ("view/STLREC", 4)),
        (8, {}, ("view/PANORAMA_STL", 0x15)),
        (8, {0x107010B: 1}, ("view/PANORAMA_STL", 0x16)),
        (9, {}, ("view/PANORAMA_STL", 0x16)),
        (16, {}, ("view/STLREC", 0xF)),
        (16, {0x107096B: 1, 0x107099A: 0x2B}, ("view/STLREC", 0xB)),
        (16, {0x107096B: 1, 0x107099A: 0x30}, ("view/STLREC", 0xF)),
        (16, {0x107096B: 1, 0x107099A: 0x31}, ("view/STLREC", 0x10)),
    ],
)
def test_selector_ejecuta_los_bytes_reales_sin_objeto_de_vista(
    rec_view, backup, expected
):
    u = pytest.importorskip("unicorn")
    from unicorn.arm_const import (
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_SP,
    )

    blob = FIRMWARE.read_bytes()
    assert blob[0x1732EC:0x1732F4] == bytes.fromhex("f0b585b000af0646")
    assert blob[0x1C1018:0x1C101E] == bytes.fromhex("80b500af80bd")
    base, data, stack, stop = 0x100000, 0x70000000, 0x80000000, 0x90000000
    vm = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB)
    vm.mem_map(base, (len(blob) + 0xFFF) & ~0xFFF)
    vm.mem_write(base, blob)
    vm.mem_map(data, 0x1000)
    vm.mem_map(stack, 0x10000)
    vm.mem_map(stop, 0x1000)
    vm.mem_write(data, bytes(32))
    writes = {}

    def imported(uc, pc, _size, _context):
        if pc == stop:
            uc.emu_stop()
            return
        off = pc - base
        if off == 0xE6ACC:  # CmnViewBigModelUtil::getInstance
            result = data + 0x100
        elif (
            off == 0xE5A6C
        ):  # getRecViewFromDial: valor del productor, no posición supuesta
            result = rec_view
        elif off == 0xE8D3C:  # Backup::GetValue, byte
            uc.mem_write(
                uc.reg_read(UC_ARM_REG_R1),
                bytes([backup.get(uc.reg_read(UC_ARM_REG_R0), 0)]),
            )
            result = 1
        elif off == 0xE9540:  # Backup::SetValue, byte
            writes[uc.reg_read(UC_ARM_REG_R0)] = bytes(
                uc.mem_read(uc.reg_read(UC_ARM_REG_R1), 1)
            )[0]
            result = 1
        else:
            return
        uc.reg_write(UC_ARM_REG_R0, result)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    vm.hook_add(u.UC_HOOK_CODE, imported)
    vm.reg_write(UC_ARM_REG_R0, data)
    vm.reg_write(UC_ARM_REG_R1, data + 0x10)
    vm.reg_write(UC_ARM_REG_SP, stack + 0xFFF0)
    vm.reg_write(UC_ARM_REG_LR, stop | 1)
    vm.emu_start(base + 0x1732ED, stop + 2, count=1000)
    assert vm.reg_read(UC_ARM_REG_PC) == stop
    ptr, arg = struct.unpack("<II", bytes(vm.mem_read(data + 0x10, 8)))
    name = bytes(vm.mem_read(ptr, 64)).split(b"\0", 1)[0].decode()
    assert (name, arg) == expected
    assert 0x10708BF in writes
