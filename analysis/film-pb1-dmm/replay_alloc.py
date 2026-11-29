"""Replay isolated DMM allocations against the archived CFW 4.11 state."""

import argparse
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UC_MODE_ARM, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
)

from scripts.gui.patch_dmm_playback import patch
from scripts.wbi.audita_wbi import Ram, ZonaModulos, lista_modulos

PARENTS = {0x2AB, 0x3CA, 0x3CB, 0x3CC, 0x3CD, 0x3CE, 0x3D0}
REPLY, STACK, STOP = 0x10000000, 0x10008000, 0x10009000
SHORTAGE = 0xFFFFFEFF


def patch_table(zone: ZonaModulos, base: int, config: bytes) -> dict[int, int]:
    fixed = patch(config)
    old = struct.unpack(f"<{len(config) // 4}I", config)
    new = struct.unpack(f"<{len(fixed) // 4}I", fixed)
    changes = {(old[i - 1], a): b for i, (a, b) in enumerate(zip(old, new, strict=True)) if a != b}
    table = zone.u(zone.u(base + 0xF4B0) + 0xEAC)
    overlay = {}
    for i in range(550):
        rows, _, pool, _ = struct.unpack("<4I", zone.lee(table + 0x50 * i, 16))
        if pool not in PARENTS and pool != 0x14:
            continue
        for j in range(100):
            record = rows + 20 * j
            _, _, extent, size, _ = struct.unpack("<5I", zone.lee(record, 20))
            if extent == 0xFFFFFFFF:
                break
            if (pool in PARENTS and extent == 0x14) or (pool == 0x14 and extent == 0x10C):
                overlay[record + 12] = changes[extent, size]
    assert len(overlay) == 9
    return overlay


def replay(zone: ZonaModulos, base: int, text_size: int, overlay: dict[int, int]) -> None:
    vm = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    vm.mem_map(REPLY, 0x10000)
    mapped = set(range(REPLY, REPLY + 0x10000, 4096))
    extent_slot = 0

    def memword(address: int) -> int:
        return struct.unpack("<I", vm.mem_read(address, 4))[0]

    def branch(offset: int) -> int:
        imm = zone.u(base + offset) & 0xFFFFFF
        return base + offset + 8 + 4 * (imm - 0x1000000 if imm & 0x800000 else imm)

    memset, memzero = branch(0x97A8), branch(0xDF8C)

    def load_page(_uc: Uc, _access: int, address: int, _size: int, _value: int, _data: object) -> bool:
        page = address & ~4095
        content = bytearray(zone.lee(page, 4096))
        for at, size in overlay.items():
            if page <= at < page + 4096:
                struct.pack_into("<I", content, at - page, size)
        vm.mem_map(page, 4096)
        vm.mem_write(page, bytes(content))
        mapped.add(page)
        return True

    def code(_uc: Uc, address: int, _size: int, _data: object) -> None:
        nonlocal extent_slot
        if address == STOP:
            vm.emu_stop()
        elif address == base + 0xE1C8:  # dmm_ext_ctrl_AllocExtent
            extent_slot = memword(vm.reg_read(UC_ARM_REG_SP) + 8)
        elif address in (memset, memzero):
            # The two kernel calls only write memory. Execute the controller itself.
            dst = vm.reg_read(UC_ARM_REG_R0)
            size = vm.reg_read(UC_ARM_REG_R2 if address == memset else UC_ARM_REG_R1)
            value = vm.reg_read(UC_ARM_REG_R1) & 0xFF if address == memset else 0
            for page in range(dst & ~4095, (dst + size + 4095) & ~4095, 4096):
                if page in mapped:
                    continue
                if dst <= page and page + 4096 <= dst + size:
                    vm.mem_map(page, 4096)
                    mapped.add(page)
                else:
                    load_page(vm, 0, page, 4096, 0, None)
            vm.mem_write(dst, bytes([value]) * size)
            vm.reg_write(UC_ARM_REG_PC, vm.reg_read(UC_ARM_REG_LR))
        elif not base <= address < base + text_size:
            raise RuntimeError(f"Unexpected kernel call at {address:#x}")

    vm.hook_add(UC_HOOK_MEM_UNMAPPED, load_page)
    vm.hook_add(UC_HOOK_CODE, code)

    def call(offset: int, arg: int) -> int:
        for reg, value in (
            (UC_ARM_REG_R0, arg), (UC_ARM_REG_R1, 0), (UC_ARM_REG_R2, REPLY),
            (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, STOP),
        ):
            vm.reg_write(reg, value)
        vm.emu_start(base + offset, 0, count=1_000_000)
        assert vm.reg_read(UC_ARM_REG_PC) == STOP
        return vm.reg_read(UC_ARM_REG_R0)

    def alloc(unit: int, expected_size: int) -> int:
        assert call(0x9770, unit) == 0  # dmm_unit_ctrl_Alloc
        assert memword(memword(extent_slot) + 12) == expected_size
        return struct.unpack("<H", vm.mem_read(REPLY, 2))[0]

    def free(handle: int) -> None:
        assert call(0xA4A8, handle) == 0  # dmm_unit_ctrl_Free

    neighbors = [alloc(0x92043, 0x73F000), alloc(0x92044, 0x14FA000)]
    slot_size = 0xAF000 if overlay else 0x70800
    handles = [alloc(0x92045, slot_size), alloc(0x92045, slot_size)]
    assert handles[0] != handles[1]
    assert call(0x9770, 0x92045) == SHORTAGE
    for _ in range(3 if overlay else 0):
        for handle in handles:
            free(handle)
        handles = [alloc(0x92045, slot_size), alloc(0x92045, slot_size)]
    for handle in handles + neighbors:
        free(handle)
    label = "corregido" if overlay else "original"
    print(f"{label}: 2 × {slot_size:#x}, tercer intento ocupado = {SHORTAGE:#x}, controles 0x92043/44 OK")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("module", type=Path)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    ram = Ram(args.snapshot)
    _, mm = next(ram.tasks(b"im.elf"))
    zone = ZonaModulos(ram, ram.u(mm + 0x24))
    module = dict(lista_modulos(zone))["dmm"]
    base = zone.u(module + 0xC4)
    with args.module.open("rb") as file:
        text = ELFFile(file).get_section_by_name(".text")
        assert text is not None
        text_size = text.data_size
    replay(zone, base, text_size, {})
    replay(zone, base, text_size, patch_table(zone, base, args.config.read_bytes()))
    print("corregido: 4 ciclos de reserva doble y liberación")


if __name__ == "__main__":
    main()
