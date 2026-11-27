"""Run the 3.21 Loader3 WBI reader against a local partition image in Unicorn."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import struct
import sys
from pathlib import Path
from typing import TypedDict

from unicorn import (
    UC_ARCH_ARM,
    UC_ERR_EXCEPTION,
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
    UC_ARM_REG_R1,
    UC_ARM_REG_R5,
    UC_ARM_REG_SP,
    UC_CPU_ARM_CORTEX_A9,
)
from unicorn.unicorn_py3.arch.arm import UcAArch32

ROOT = Path(__file__).resolve().parents[3]
if not __package__:
    sys.path.insert(0, str(ROOT))
from scripts.gui.harness.wbi_resume_soc import ResumeSoc
from scripts.gui.harness.wbi_smp import SharedRam, start_secondary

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
MAX_RESUME_STEPS = 1_000_000
LINEAR_OFFSET = 0x40000000
MMU_SWITCH = 0x80052484
AFTER_MMU = 0x400524A0
CPU0_WFI = 0x40049E98
WFI_CODE = bytes.fromhex("03f020e3")
MMU_PREFETCH = bytes.fromhex("00f020e301f0a0e1")  # nop; mov pc, r1
AFTER_MMU_CODE = bytes.fromhex("0000a0e3f09fbde8")  # mov r0, #0; pop {r4-r12, pc}
DUMP_SHA256 = "eb420385120f2cd7c9b071f67ce5808721b7de44fb78e2884a856e3c438a327f"


def extract_loader(dump: bytes) -> bytes:
    if hashlib.sha256(dump).hexdigest() != DUMP_SHA256:
        raise ValueError("volcado de Loader3 3.21 desconocido")
    return dump[0x22800:0x22800 + LOADER_SIZE]


class _Loader:
    def __init__(self, code: bytes, image: bytes, resume_steps: int, soc_mmio: bool, smp_resume: bool) -> None:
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
        self.mmu_bridge: dict[str, int] | None = None
        self.kernel_resume: dict[str, int | None] | None = None
        self.unaligned = False
        self.null_vector = False
        self.error: str | None = None
        self.uc = UcAArch32(UC_ARCH_ARM, UC_MODE_THUMB)
        if resume_steps:
            self.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
            self.uc.hook_add(UC_HOOK_MEM_INVALID, self.memory_fault)
        self.uc.mem_map(0xC0000000, 0x300000)
        self.shared_ram = SharedRam(DRAM, DRAM_END - DRAM) if smp_resume else None
        if self.shared_ram is None:
            self.uc.mem_map(DRAM, DRAM_END - DRAM)
        else:
            self.shared_ram.map(self.uc)
        self.soc = ResumeSoc(self.uc, allow_cpu1=smp_resume) if soc_mmio else None
        self.smp: dict[str, object] | None = None
        self.smp_error: str | None = None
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

    def restored_at(self, address: int, size: int) -> bool:
        return DRAM <= address <= DRAM_END - size and any(
            start <= address <= end - size for start, end in self.ranges
        )

    def bridge_mmu(self, exc: UcError) -> bool:
        if exc.errno != UC_ERR_EXCEPTION or self.uc.reg_read(UC_ARM_REG_PC) != MMU_SWITCH:
            return False
        destination = self.uc.reg_read(UC_ARM_REG_R1)
        sctlr = self.uc.cpr_read(15, 0, 1, 0, 0, 0, False)
        ttbcr = self.uc.cpr_read(15, 0, 2, 0, 2, 0, False)
        if destination != AFTER_MMU or not sctlr & 1 or ttbcr & 7:
            return False
        if (not self.restored_at(MMU_SWITCH, 8)
                or bytes(self.uc.mem_read(MMU_SWITCH, 8)) != MMU_PREFETCH):
            return False
        ttbr0 = self.uc.cpr_read(15, 0, 2, 0, 0, 0, False) & ~0x3FFF
        entry_address = ttbr0 + 4 * (MMU_SWITCH >> 20)
        if not self.restored_at(entry_address, 4) or self.saved_kernel_return() is None:
            return False
        entry, = struct.unpack("<I", self.uc.mem_read(entry_address, 4))
        if entry & 0xFFF40013 != ((MMU_SWITCH & 0xFFF00000) | 0x12):
            return False  # sección identidad marcada XN, sin supersección
        self.mmu_bridge = {"identity_descriptor": entry, "from_pc": MMU_SWITCH, "to_pc": destination}
        self.uc.emu_start(destination, STOP, count=MAX_RESUME_STEPS + 1)
        return True

    def saved_kernel_return(self) -> int | None:
        stack_return = self.uc.reg_read(UC_ARM_REG_SP) + LINEAR_OFFSET + 36
        if not self.restored_at(stack_return, 4):
            return None
        target, = struct.unpack("<I", self.uc.mem_read(stack_return, 4))
        return target if self.restored_at(target + LINEAR_OFFSET, 4) else None

    def observe_virtual_resume(self, address: int) -> None:
        if self.kernel_resume is None and address == AFTER_MMU:
            physical = address + LINEAR_OFFSET
            if (self.restored_at(physical, len(AFTER_MMU_CODE))
                    and self.uc.cpr_read(15, 0, 1, 0, 0, 0, False) & 1
                    and bytes(self.uc.mem_read(physical, len(AFTER_MMU_CODE))) == AFTER_MMU_CODE):
                self.kernel_resume = {
                    "virtual_entry": address, "expected_return": self.saved_kernel_return(),
                    "return_pc": None, "return_r0": None,
                }
        elif self.kernel_resume is not None and address == self.kernel_resume["expected_return"]:
            self.kernel_resume["return_pc"] = address
            self.kernel_resume["return_r0"] = self.r(0)

    def memory_fault(self, _uc: Uc, access: int, address: int, size: int, value: int, _data: object) -> bool:
        self.resume_fault = {"access": access, "address": address, "size": size, "value": value}
        return False

    def hook(self, uc: Uc, address: int, size: int, _data: object) -> None:
        if self.handoff is not None and address == self.handoff and self.resume_instruction is None:
            self.resume_instruction = bytes(uc.mem_read(address, 4)).hex()
        if self.resume_instruction is not None:
            self.observe_virtual_resume(address)
            if self.resume_count == self.resume_steps:
                self.resume_stop = "instruction_limit"
                uc.emu_stop()
            elif not self.restored_at(address, size) and not (
                self.kernel_resume is not None and self.restored_at(address + LINEAR_OFFSET, size)
            ):
                self.resume_stop = "instruction_outside_restored_ram"
                uc.emu_stop()
            else:
                self.resume_count += 1
            return
        if address == 0xC01F056C:
            self.unaligned = True
        if address == 0xC01F057A:
            self.handoff = self.r(0)
            if self.handoff & 3 or not self.restored_at(self.handoff, 4):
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

    def continue_primary(self, *, skip_sgi: bool = False) -> None:
        assert self.soc is not None
        pc = self.uc.reg_read(UC_ARM_REG_PC) + (4 if skip_sgi else 0)
        try:
            self.uc.emu_start(pc, STOP)
        except UcError as exc:
            self.resume_stop = str(exc)
            return
        if (self.resume_stop is None and self.soc.reschedule_sgi is None and self.soc.unsupported is None
                and self.uc.reg_read(UC_ARM_REG_PC) == CPU0_WFI + 4
                and self.restored_at(CPU0_WFI + LINEAR_OFFSET, 4)
                and self.uc.mem_read(CPU0_WFI + LINEAR_OFFSET, 4) == WFI_CODE):
            self.resume_stop = "cpu0_wait_for_interrupt"

    def resume_smp(self) -> None:
        if self.shared_ram is None or self.soc is None or self.soc.cpu1_sgi is None:
            return
        try:
            secondary, self.smp = start_secondary(
                self.uc, self.shared_ram, self.restored_at, self.soc, self.soc.cpu1_sgi,
            )
        except (RuntimeError, UcError) as exc:
            self.smp_error = str(exc)
            self.resume_stop = "secondary_startup_failed"
            return
        self.continue_primary()
        if self.soc.reschedule_sgi is None:
            return
        try:
            self.smp["reschedule_irq"] = secondary.reschedule(self.uc, self.soc.reschedule_sgi)
            secondary.setup_tick()
            self.smp["cpu1_timer_control"] = secondary.soc.snapshot()["timer_control"]
            self.smp["cpu1_timer_compare"] = secondary.soc.snapshot()["timer_compare"]
            self.soc.reschedule_sgi = None
            self.continue_primary(skip_sgi=True)
            if self.soc.reschedule_sgi is not None:
                self.smp["reschedule_irq_after_tick"] = secondary.reschedule(self.uc, self.soc.reschedule_sgi)
                self.soc.reschedule_sgi = None
                self.continue_primary(skip_sgi=True)
                if self.soc.reschedule_sgi is not None:
                    self.resume_stop = "additional_reschedule_sgi"
        except (RuntimeError, UcError) as exc:
            self.smp_error = str(exc)
            self.resume_stop = "secondary_irq_failed"


def probe(
    loader: bytes, image: bytes, *, resume_steps: int = 0, soc_mmio: bool = False,
    mmu_bridge: bool = False, smp_resume: bool = False,
) -> dict[str, object]:
    if not 0 <= resume_steps <= MAX_RESUME_STEPS:
        raise ValueError(f"límite de reanudación fuera de rango (0–{MAX_RESUME_STEPS})")
    if (soc_mmio and not resume_steps) or (mmu_bridge and not soc_mmio):
        raise ValueError("la prueba MMIO requiere pasos y el puente MMU requiere MMIO")
    if smp_resume and not soc_mmio:
        raise ValueError("la reanudación SMP requiere el modelo MMIO")
    emu = _Loader(loader, image, resume_steps, soc_mmio, smp_resume)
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
                try:
                    if not (mmu_bridge and emu.bridge_mmu(exc)):
                        emu.resume_stop = str(exc)
                except UcError as after_mmu:
                    emu.resume_stop = str(after_mmu)
            emu.resume_smp()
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
        stop = emu.resume_stop or ("emulation_returned" if emu.resume_instruction else "handoff_not_entered")
        if emu.soc is not None and emu.soc.unsupported is not None:
            stop = "unsupported_soc_register"
        result["resume_probe"] = {
            "instructions_reached": emu.resume_count,
            "next_pc": emu.uc.reg_read(UC_ARM_REG_PC) if emu.resume_instruction is not None else None,
            "stop_reason": stop,
            "soc_accesses": emu.soc.accesses if emu.soc is not None else [],
            "soc_state": emu.soc.snapshot() if emu.soc is not None else None,
            "unsupported_soc_access": emu.soc.unsupported if emu.soc is not None else None,
            "mmu_bridge": emu.mmu_bridge,
            "kernel_resume": emu.kernel_resume,
            "smp": emu.smp,
            "smp_error": emu.smp_error,
            "memory_fault": emu.resume_fault,
        }
    return result


def add_resume_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--resume-steps", type=int, default=0)
    parser.add_argument("--soc-mmio", action="store_true", help="modelar los registros del SoC usados en la reanudación")
    parser.add_argument("--smp-resume", action="store_true", help="ejecutar el arranque de CPU1 con RAM compartida")
    parser.add_argument("--mmu-bridge", action="store_true", help="probar el salto precargado después de activar la MMU")


class ResumeOptions(TypedDict):
    resume_steps: int
    soc_mmio: bool
    mmu_bridge: bool
    smp_resume: bool


def resume_options(args: argparse.Namespace) -> ResumeOptions:
    return {
        "resume_steps": args.resume_steps, "soc_mmio": args.soc_mmio,
        "mmu_bridge": args.mmu_bridge, "smp_resume": args.smp_resume,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bootloader", type=Path)
    parser.add_argument("nflasha5", type=Path)
    add_resume_arguments(parser)
    args = parser.parse_args()
    loader = extract_loader(args.bootloader.read_bytes())
    print(json.dumps(probe(loader, args.nflasha5.read_bytes(), **resume_options(args)), indent=2))


if __name__ == "__main__":
    main()
