"""Exercise the Sony 3.21 kernel WBI writer against a virtual nflasha5."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_SP,
)

from . import wbi_loader3

KERNEL_SHA256 = "1ad249a2f231785e8d036fb8be2bbb90ca7bcbb00fd24f4a87647a92acd55053"
KERNEL_BASE = 0x40038000
PM_STATE = 0x4037947C
SSBOOT_STATE = 0x400523A0
HEADER = 0x403794F8
WARM = 0x403937A4
TASK = 0x40393AA8
DEVICE = 0x40601000
WORK = 0x40640000
TABLE = 0x40602000
STACK = 0x40700000
STOP = 0x40600000
WRITE_SECTOR = STOP + 4
READ_SECTOR = STOP + 8
NOOP = STOP + 12
BLOCK = 0x40000
SECTOR = wbi_loader3.SECTOR
PAGE = wbi_loader3.PAGE
PARTITION_SIZE = wbi_loader3.PARTITION_SIZE
CHECKSUM_SEED = 0x0F0F0F0F


def validate_kernel(kernel: bytes) -> None:
    if hashlib.sha256(kernel).hexdigest() != KERNEL_SHA256:
        raise ValueError("vmlinux.bin 3.21 desconocido")


@dataclass(frozen=True)
class SectorWrite:
    sector: int
    count: int
    magic: str | None


@dataclass(frozen=True)
class WriteResult:
    image: bytes
    rc: int | None
    writes: tuple[SectorWrite, ...]
    interrupted: bool
    reboot: bool


class _Writer:
    def __init__(
        self, kernel: bytes, pages: Mapping[int, bytes], image: bytes, state: int, cut_after: int | None,
    ) -> None:
        validate_kernel(kernel)
        if len(image) > PARTITION_SIZE:
            raise ValueError("imagen mayor que nflasha5")
        if cut_after is not None and cut_after < 0:
            raise ValueError("cantidad negativa de escrituras")
        # shortcut: una tanda de páginas cabe en un bloque del buffer; ampliar para el planificador real.
        if len(pages) * (PAGE + 4 + 32 + SECTOR) >= BLOCK:
            raise ValueError("las secciones de la prueba superan un bloque del buffer")
        self.pages = tuple(sorted(pages.items()))
        for addr, page in self.pages:
            physical = addr + 0x40000000
            if (addr % PAGE or len(page) != PAGE
                    or not wbi_loader3.DRAM <= physical <= wbi_loader3.DRAM_END - PAGE):
                raise ValueError("la prueba requiere páginas completas y alineadas en DRAM")
        self.kernel_end = KERNEL_BASE + len(kernel)
        self.nand = bytearray(image)
        self.cut_after = cut_after
        self.writes: list[SectorWrite] = []
        self.interrupted = False
        self.reboot = False
        self.cycles = 0

        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.mem_map(0x40000000, 0x800000)
        self.uc.mem_write(KERNEL_BASE, kernel)
        self.word(PM_STATE, 4)  # PM_SUSPEND_DISK
        self.word(SSBOOT_STATE, state)
        self.word(WARM, 1)  # image_mode
        self.word(WARM + 4, DEVICE)
        self.word(WARM + 0x0C, WORK)  # sectorbuf usado por la limpieza
        self.word(WARM + 0x18, len(self.pages))
        self.word(WARM + 0x1C, len(self.pages))
        self.word(WARM + 0x24, TABLE)
        self.word(DEVICE + 0x0C, PARTITION_SIZE)
        self.word(DEVICE + 0x24, WRITE_SECTOR)
        self.word(DEVICE + 0x28, READ_SECTOR)
        self.word(0x4036AF88, NOOP)  # flush_cache_all
        self.word(0x4036AFE4, 0)  # outer_clean_all_unlocked
        for offset, value in ((0xA8, WORK), (0xAC, BLOCK), (0xB8, BLOCK), (0xC0, BLOCK), (0xC4, BLOCK // SECTOR)):
            self.word(TASK + offset, value)
        self.stubs = {
            NOOP: lambda: 0,
            WRITE_SECTOR: self.write,
            READ_SECTOR: self.read,
            0x4004B3FC: self.count_pages,
            0x4004BB08: lambda: 0,  # vb_printk
            0x4004BD60: lambda: 0,  # comprobación de cancelación externa
            0x4004C4C8: lambda: 0,  # periféricos de pm_finish
            0x4004CA30: lambda: 0,  # despertar la tarea cooperativa
            0x4004D168: self.run_tasks,
            0x4004E4D4: lambda: 0,  # estadísticas de compresión
            0x4004EC7C: self.tick,
            0x4004F3AC: lambda: 0,  # watchdog
            0x400522CC: self.hardware_reboot,
            0x401FB95C: lambda: 0,  # periféricos de pm_finish
            0x40287850: lambda: 0,  # printk
        }
        self.uc.hook_add(UC_HOOK_CODE, self.hook)

    def word(self, addr: int, value: int) -> None:
        self.uc.mem_write(addr, struct.pack("<I", value))

    def u32(self, addr: int) -> int:
        return struct.unpack("<I", self.uc.mem_read(addr, 4))[0]

    def r(self, index: int) -> int:
        return self.uc.reg_read(UC_ARM_REG_R0 + index)

    def count_pages(self) -> int:
        if self.r(1) != HEADER:
            raise RuntimeError("argumento desconocido de count_pages")
        vector = self.u32(HEADER + 12)
        header = struct.pack(
            "<4s10I", b"", len(self.pages), 9, vector, 0x20060224, SECTOR,
            0, 0, 0, CHECKSUM_SEED, len(self.pages) * PAGE,
        )
        self.uc.mem_write(HEADER, header)
        return 0

    def enqueue(self, data: bytes) -> None:
        put, count = self.u32(TASK + 0xB0), self.u32(TASK + 0xBC)
        if put + len(data) >= BLOCK:
            raise RuntimeError("la tarea excedió el buffer modelado")
        self.uc.mem_write(WORK + put, data)
        self.word(TASK + 0xB0, put + len(data))
        self.word(TASK + 0xBC, count + len(data))

    def run_tasks(self) -> int:
        size = self.u32(TASK + 0x20)
        if size:  # tarea SEND: cabecera inicial o descriptores de sección
            addr = self.u32(TASK + 0x1C)
            self.enqueue(bytes(self.uc.mem_read(addr, size)))
            self.word(TASK + 0x20, 0)
            return 0

        table = self.u32(TASK + 0x38)
        count = self.u32(TASK + 0x3C)
        if table != TABLE or count != len(self.pages):
            raise RuntimeError("petición inesperada a las tareas de compresión")
        total = 0
        for i, (virtual, page) in enumerate(self.pages):
            # Marco LZ77 literal de Sony, alineado a sector como en el medio de fábrica.
            data = b"\x0f\x00" + struct.pack("<H", len(page)) + page
            data = data.ljust((len(data) + SECTOR - 1) // SECTOR * SECTOR, b"\0")
            self.enqueue(data)
            total += len(data)
            fields = (virtual + 0x40000000, len(data), CHECKSUM_SEED, 0, len(page), virtual, 0)
            checksum = CHECKSUM_SEED
            for value in fields:
                checksum ^= value
            self.uc.mem_write(table + i * 32, struct.pack("<8I", *fields, checksum))
        self.word(HEADER + 0x18, total)
        self.word(TASK + 0x34, table + count * 32)
        self.word(TASK + 0x3C, 0)
        return 0

    def tick(self) -> int:
        self.cycles += 1
        return self.cycles

    def hardware_reboot(self) -> int:
        self.reboot = True
        return 0

    def write(self) -> int:
        if len(self.writes) == self.cut_after:
            self.interrupted = True
            self.uc.emu_stop()
            return 0
        sector, count = self.r(2), self.r(3)
        offset, size = sector * SECTOR, count * SECTOR
        if offset + size > PARTITION_SIZE:
            return -28
        data = bytes(self.uc.mem_read(self.r(1), size))
        end = offset + size
        if len(self.nand) < end:
            self.nand.extend(b"\xff" * (end - len(self.nand)))
        self.nand[offset:end] = data
        magic = data[:4].decode("ascii") if sector == 0 else None
        self.writes.append(SectorWrite(sector, count, magic))
        return 0

    def read(self) -> int:
        offset, size = self.r(2) * SECTOR, self.r(3) * SECTOR
        if offset + size > PARTITION_SIZE:
            return -28
        self.uc.mem_write(self.r(1), bytes(self.nand[offset:offset + size]).ljust(size, b"\xff"))
        return 0

    def hook(self, uc: Uc, address: int, _size: int, _data: object) -> None:
        stub = self.stubs.get(address)
        if stub is not None:
            value = stub()
            if not self.interrupted:
                uc.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)
                uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif not KERNEL_BASE <= address < self.kernel_end:
            raise RuntimeError(f"ejecución fuera del kernel conocido en {address:#x}")

    def call(self, entry: int) -> WriteResult:
        self.uc.reg_write(UC_ARM_REG_SP, STACK)
        self.uc.reg_write(UC_ARM_REG_LR, STOP)
        self.uc.emu_start(entry, STOP, count=3_000_000)
        if not self.interrupted and self.uc.reg_read(UC_ARM_REG_PC) != STOP:
            raise RuntimeError(f"el escritor WBI no completó la llamada {entry:#x}")
        rc = None if self.interrupted else struct.unpack("<i", struct.pack("<I", self.r(0)))[0]
        return WriteResult(bytes(self.nand), rc, tuple(self.writes), self.interrupted, self.reboot)


def probe_pages(kernel: bytes) -> dict[int, bytes]:
    # Páginas originales de la entrada y funciones tempranas de reanudación, más un testigo de memoria.
    addresses = (0x40047000, 0x40048000, 0x40049000, 0x4004A000, 0x4004E000, 0x4004F000, 0x40052000, 0x40053000)
    pages = {addr: kernel[addr - KERNEL_BASE:addr - KERNEL_BASE + PAGE] for addr in addresses}
    pages[0x40800000] = bytes(range(256)) * 16
    return pages


def create_image(
    kernel: bytes, pages: Mapping[int, bytes], state: int, *, prior: bytes = b"", cut_after: int | None = None,
) -> WriteResult:
    if not pages or state not in (0, 2, 4):
        raise ValueError("se requiere una fase de escritura (0, 2 o 4) y al menos una página")
    return _Writer(kernel, pages, prior, state, cut_after).call(0x400522EC)


def finalize_image(kernel: bytes, image: bytes) -> WriteResult:
    if len(image) < SECTOR or image[:4] != b"WBI0":
        raise ValueError("se requiere una imagen WBI0 para pm_finish")
    return _Writer(kernel, {}, image, 3, None).call(0x40051EE8)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bootloader", type=Path)
    parser.add_argument("kernel", type=Path)
    parser.add_argument("--state", type=int, choices=(0, 2, 4), default=2)
    parser.add_argument("--prior", type=Path, help="imagen previa de la partición virtual")
    parser.add_argument("--cut-after", type=int, metavar="N")
    wbi_loader3.add_resume_arguments(parser)
    args = parser.parse_args()
    loader = wbi_loader3.extract_loader(args.bootloader.read_bytes())
    kernel = args.kernel.read_bytes()
    prior = args.prior.read_bytes() if args.prior is not None else b""
    created = create_image(kernel, probe_pages(kernel), args.state, prior=prior, cut_after=args.cut_after)
    stages = {"create": created}
    if created.image[:4] == b"WBI0":
        stages["pm_finish"] = finalize_image(kernel, created.image)
    for name, result in stages.items():
        print(json.dumps({
            "stage": name, "writer_rc": result.rc, "interrupted": result.interrupted, "reboot": result.reboot,
            "writes": [asdict(write) for write in result.writes],
            "nflasha5_sha256": hashlib.sha256(result.image).hexdigest(),
            "loader": wbi_loader3.probe(loader, result.image, **wbi_loader3.resume_options(args)),
        }))


if __name__ == "__main__":
    main()
