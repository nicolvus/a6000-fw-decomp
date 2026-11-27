"""Run the 3.21 Loader3 WBI reader against a local partition image in Unicorn."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import struct
import sys
from pathlib import Path

from unicorn import (
    UC_ARCH_ARM,
    UC_HOOK_CODE,
    UC_HOOK_MEM_INVALID,
    UC_MODE_THUMB,
    Uc,
    UcError,
)
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R5,
    UC_ARM_REG_SP,
    UC_CPU_ARM_CORTEX_A9,
)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "references/fwtool"))
from fwtool.lz77 import inflateLz77  # type: ignore[import-not-found]

LOADER = 0xC01F0000
LOADER_SIZE = 0x15800
STOP = LOADER
DEVICE = 0xC0120000
STACK = 0xC02F0000
TABLE = 0xC0100000
VECTOR = 0xC00E0000
DEVICE_GLOBAL = 0xC00E03DC
DRAM = 0x80000000
DRAM_END = 0x97000000
PARTITION_SIZE = 0x3C00000
SECTOR = 512
PAGE = 4096
MAX_LZ77_BLOCK = PAGE + PAGE // 8 + 4
MAX_RESUME_STEPS = 100_000
DUMP_SHA256 = "eb420385120f2cd7c9b071f67ce5808721b7de44fb78e2884a856e3c438a327f"


def extract_loader(dump: bytes) -> bytes:
    if hashlib.sha256(dump).hexdigest() != DUMP_SHA256:
        raise ValueError("volcado de Loader3 3.21 desconocido")
    return dump[0x22800:0x22800 + LOADER_SIZE]


class _Loader:
    def __init__(self, code: bytes, image: bytes, resume_steps: int) -> None:
        if len(image) > PARTITION_SIZE:
            raise ValueError("imagen mayor que nflasha5")
        if len(code) != LOADER_SIZE:
            raise ValueError("prefijo de Loader3 incompleto")
        self.image = image
        self.reads: list[tuple[int, int]] = []
        self.ranges: list[tuple[int, int]] = []
        self.restored = 0
        self.digest = hashlib.sha256()
        self.handoff: int | None = None
        self.resume_instruction: str | None = None
        self.resume_steps = resume_steps
        self.resume_count = 0
        self.resume_stop: str | None = None
        self.resume_fault: dict[str, int] | None = None
        self.unaligned = False
        self.null_vector = False
        self.error: str | None = None
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        if resume_steps:
            self.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
            self.uc.hook_add(UC_HOOK_MEM_INVALID, self.memory_fault)
        self.uc.mem_map(0xC0000000, 0x300000)
        self.uc.mem_map(DRAM, DRAM_END - DRAM)
        self.uc.mem_write(LOADER, code)
        self.uc.mem_write(DEVICE_GLOBAL + 8, struct.pack("<I", DEVICE))
        self.uc.mem_write(DEVICE + 0x2C, struct.pack("<I", 0x40000))
        self.uc.mem_write(DEVICE + 0x690 + 5 * 12, struct.pack("<I", 2))
        self.stubs = {
            0xC01F3670: lambda: 0,  # registro de arranque
            0xC01F5078: lambda: 0,  # preparación de hardware antes del salto
            0xC01F9D10: self.allocate,
            0xC01F9D36: lambda: 0,  # libera la tabla temporal
            0xC01FBC02: lambda: 0,  # cierre del dispositivo de descompresión
            0xC01FBC46: lambda: 0,  # inicialización del dispositivo de descompresión
            0xC01FBD78: self.decompress,
            0xC01FBEA4: self.read_sectors,
            0xC020BD24: lambda: 0,  # printf fuera del prefijo
            0xC020C224: self.compare,
            0xC020C3A4: self.copy,
        }
        self.uc.hook_add(UC_HOOK_CODE, self.hook)

    def r(self, index: int) -> int:
        return self.uc.reg_read(UC_ARM_REG_R0 + index)

    def allocate(self) -> int:
        return TABLE if 0 < self.r(0) <= DEVICE - TABLE else 0

    def compare(self) -> int:
        left = self.uc.mem_read(self.r(0), self.r(2))
        right = self.uc.mem_read(self.r(1), self.r(2))
        return int(left != right)

    def copy(self) -> int:
        self.uc.mem_write(self.r(0), bytes(self.uc.mem_read(self.r(1), self.r(2))))
        return self.r(0)

    def read_sectors(self) -> int:
        sector, dest, count = self.r(1), self.r(2), self.r(3)
        offset, size = sector * SECTOR, count * SECTOR
        if offset + size > PARTITION_SIZE:
            return -1
        self.reads.append((sector, count))
        self.uc.mem_write(dest, self.image[offset:offset + size].ljust(size, b"\xff"))
        return 0

    def decompress(self) -> int:
        offset, size, dest = self.r(1) * SECTOR, self.r(2) * SECTOR, self.r(3)
        expected, = struct.unpack("<I", self.uc.mem_read(self.uc.reg_read(UC_ARM_REG_SP), 4))
        if offset + size > len(self.image) or not DRAM <= dest < dest + expected <= DRAM_END:
            self.error = "lectura LDEC o destino de RAM fuera de rango"
            return -1
        end = offset + size
        restored = bytearray()
        try:
            while len(restored) < expected:
                if offset >= end or self.image[offset] not in (0x0F, 0xF0):
                    raise ValueError("cabecera de bloque LZ77 inválida")
                compressed = io.BytesIO(self.image[offset:min(offset + MAX_LZ77_BLOCK, end)])
                block = inflateLz77(compressed)
                if len(block) != min(PAGE, expected - len(restored)):
                    raise ValueError("longitud descomprimida del bloque inesperada")
                restored.extend(block)
                offset += compressed.tell()
        except (TypeError, ValueError, ZeroDivisionError) as exc:
            self.error = f"descompresión LZ77: {exc}"
            return -1
        self.uc.mem_write(dest, bytes(restored))
        self.digest.update(restored)
        self.restored += len(restored)
        self.ranges.append((dest, dest + expected))
        return 0

    def memory_fault(self, _uc: Uc, access: int, address: int, size: int, value: int, _data: object) -> bool:
        self.resume_fault = {"access": access, "address": address, "size": size, "value": value}
        return False

    def hook(self, uc: Uc, address: int, size: int, _data: object) -> None:
        if self.handoff is not None and address == self.handoff and self.resume_instruction is None:
            self.resume_instruction = bytes(uc.mem_read(address, 4)).hex()
        if self.resume_instruction is not None:
            if self.resume_count == self.resume_steps:
                self.resume_stop = "instruction_limit"
                uc.emu_stop()
            elif not any(start <= address <= end - size for start, end in self.ranges):
                self.resume_stop = "instruction_outside_restored_ram"
                uc.emu_stop()
            else:
                self.resume_count += 1
            return
        if address == 0xC01F056C:
            self.unaligned = True
        if address == 0xC01F057A:
            self.handoff = self.r(0)
            if self.handoff & 3 or not any(start <= self.handoff <= end - 4 for start, end in self.ranges):
                uc.emu_stop()
            return
        if address == 0xC01F0582:
            self.null_vector = True
            uc.emu_stop()
            return
        stub = self.stubs.get(address)
        if stub is not None:
            uc.reg_write(UC_ARM_REG_R0, stub() & 0xFFFFFFFF)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif not LOADER <= address < LOADER + LOADER_SIZE:
            raise RuntimeError(f"ejecución fuera del código conocido de Loader3 en {address:#x}")

    def call(self, entry: int, arg: int = 0) -> int:
        self.uc.reg_write(UC_ARM_REG_R0, arg)
        self.uc.reg_write(UC_ARM_REG_SP, STACK)
        self.uc.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.uc.emu_start(entry | 1, STOP, count=3_000_000)
        if not (self.handoff is not None or self.null_vector) and self.uc.reg_read(UC_ARM_REG_PC) != STOP:
            raise RuntimeError(f"Loader3 no completó la llamada {entry:#x}")
        return struct.unpack("<i", struct.pack("<I", self.r(0)))[0]


def probe(loader: bytes, image: bytes, *, resume_steps: int = 0) -> dict[str, object]:
    if not 0 <= resume_steps <= MAX_RESUME_STEPS:
        raise ValueError(f"límite de reanudación fuera de rango (0–{MAX_RESUME_STEPS})")
    emu = _Loader(loader, image, resume_steps)
    candidate = emu.call(0xC01F2BC6) != 0 or emu.call(0xC01F2BE6) != 0
    rc = None
    decision = "cold_candidate"
    if candidate:
        rc = emu.call(0xC01F2C06, VECTOR)
        decision = "load_rejected"
        if rc == 0:
            emu.uc.reg_write(UC_ARM_REG_R5, VECTOR)
            try:
                emu.call(0xC01F0564)
            except UcError as exc:
                if not resume_steps or emu.resume_instruction is None:
                    raise
                emu.resume_stop = str(exc)
            decision = "null_vector" if emu.null_vector else "handoff_attempted"
    result: dict[str, object] = {
        "decision": decision,
        "loader_rc": rc,
        "handoff_vector": emu.handoff,
        "handoff_entered": emu.handoff if emu.resume_instruction is not None else None,
        "resume_instruction_bytes": emu.resume_instruction,
        "unaligned_vector": emu.unaligned,
        "sections_restored": len(emu.ranges),
        "restored_bytes": emu.restored,
        "restored_sha256": emu.digest.hexdigest(),
        "sector_reads": emu.reads,
        "software_ldec_error": emu.error,
    }
    if resume_steps:
        result["resume_probe"] = {
            "instructions_reached": emu.resume_count,
            "next_pc": emu.uc.reg_read(UC_ARM_REG_PC) if emu.resume_instruction is not None else None,
            "stop_reason": emu.resume_stop or "handoff_not_entered",
            "memory_fault": emu.resume_fault,
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bootloader", type=Path)
    parser.add_argument("nflasha5", type=Path)
    parser.add_argument("--resume-steps", type=int, default=0)
    args = parser.parse_args()
    loader = extract_loader(args.bootloader.read_bytes())
    print(json.dumps(probe(loader, args.nflasha5.read_bytes(), resume_steps=args.resume_steps), indent=2))


if __name__ == "__main__":
    main()
