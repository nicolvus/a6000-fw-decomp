"""Run the native CPU suspend-frame, WBI write, load and return on local emulator state."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from dataclasses import asdict
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm_const import (
    UC_ARM_REG_CPSR,
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_SP,
    UC_CPU_ARM_CORTEX_A9,
)
from unicorn.unicorn_py3.arch.arm import UcAArch32
from unicorn.unicorn_py3.unicorn import Uc

from . import wbi_loader3, wbi_writer

FRAME_ENTRY = 0x4037BEA0
WRITER_CALL = 0x4037BF10
SAVED_SP = 0x8005249C
CALLER = 0x407D0000
STACK = 0x407EE000
TABLE = 0x807F0000
RAM = 0x80000000
RAM_SIZE = 0x800000
OFFSET = wbi_loader3.LINEAR_OFFSET
PAGE = wbi_loader3.PAGE


def capture_frame(kernel: bytes) -> tuple[dict[int, bytes], int]:
    wbi_writer.validate_kernel(kernel)
    uc = UcAArch32(UC_ARCH_ARM, UC_MODE_ARM)
    uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
    uc.mem_map(RAM, RAM_SIZE)
    uc.mem_write(wbi_writer.KERNEL_BASE + OFFSET, kernel)
    # Un mismo bloque de RAM admite la vista lineal del kernel y la identidad del salto MMU.
    for delta in range(0, RAM_SIZE, 1 << 20):
        physical = RAM + delta
        for alias in (physical - OFFSET, physical):
            uc.mem_write(TABLE + (alias >> 20) * 4, struct.pack("<I", physical | 0xC02))
    uc.mem_write(CALLER + OFFSET, struct.pack("<2I", 0xE3A05042, 0xEAFFFFFE))  # mov r5,#0x42; b .
    uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    uc.reg_write(UC_ARM_REG_R0, 0)  # PM_ENTER_NORMAL
    uc.reg_write(UC_ARM_REG_SP, STACK)
    uc.reg_write(UC_ARM_REG_LR, CALLER)
    uc.cpr_write(15, 0, 3, 0, 0, 0, False, 3)  # DACR, dominio de este banco
    uc.cpr_write(15, 0, 2, 0, 2, 0, False, 0)  # TTBCR, toda la VA usa TTBR0
    uc.cpr_write(15, 0, 2, 0, 0, 0, False, TABLE)
    sctlr = uc.cpr_read(15, 0, 1, 0, 0, 0, False)
    uc.cpr_write(15, 0, 1, 0, 0, 0, False, sctlr | 1)

    def at_writer(guest: Uc, _pc: int, _size: int, _data: object) -> None:
        guest.emu_stop()

    uc.hook_add(UC_HOOK_CODE, at_writer, begin=WRITER_CALL, end=WRITER_CALL)
    uc.emu_start(FRAME_ENTRY, 0, count=10_000)
    if uc.reg_read(UC_ARM_REG_PC) != WRITER_CALL:
        raise RuntimeError("el código de suspensión no llegó al escritor WBI")
    saved_sp, = struct.unpack("<I", uc.mem_read(SAVED_SP, 4))
    if saved_sp != uc.reg_read(UC_ARM_REG_SP) + OFFSET or not STACK - PAGE <= saved_sp - OFFSET < STACK:
        raise RuntimeError("marco de suspensión fuera de la pila del banco")

    pages = wbi_writer.probe_pages(kernel)
    addresses = (SAVED_SP & -PAGE, CALLER + OFFSET, saved_sp & -PAGE, *range(TABLE, TABLE + 0x4000, PAGE))
    for address in addresses:
        pages[address - OFFSET] = bytes(uc.mem_read(address, PAGE))
    return pages, saved_sp


def cycle(loader: bytes, kernel: bytes) -> dict[str, object]:
    pages, saved_sp = capture_frame(kernel)
    written = wbi_writer.create_image(kernel, pages, 2)
    restored = wbi_loader3.probe(loader, written.image, resume_steps=3500, soc_mmio=True)
    return {
        "writer_entry": WRITER_CALL,
        "saved_stack_physical": saved_sp,
        "writer_rc": written.rc,
        "captured_sha256": hashlib.sha256(b"".join(page for _, page in sorted(pages.items()))).hexdigest(),
        "writes": [asdict(write) for write in written.writes],
        "nflasha5_sha256": hashlib.sha256(written.image).hexdigest(),
        "loader": restored,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bootloader", type=Path)
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    print(json.dumps(cycle(wbi_loader3.extract_loader(args.bootloader.read_bytes()), args.kernel.read_bytes()), indent=2))


if __name__ == "__main__":
    main()
