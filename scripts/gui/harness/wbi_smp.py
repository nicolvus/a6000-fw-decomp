"""Execute the Cortex-A9 secondary-CPU handshake from the restored WBI RAM."""

from __future__ import annotations

import ctypes
import mmap
from collections.abc import Callable

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, UC_PROT_ALL
from unicorn.arm_const import (
    UC_ARM_REG_CPSR,
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_SPSR,
    UC_CPU_ARM_CORTEX_A9,
)
from unicorn.unicorn_py3.arch.arm import UcAArch32
from unicorn.unicorn_py3.unicorn import Uc

from .wbi_resume_soc import CPU1_RESCHEDULE_SGI, CPU1_WAKE_SGI, ResumeSoc

SGI_PC = 0x4004AC18
BOOT_SECONDARY_RETURN = 0x40283E78
PEN = 0x803798F4
ONLINE_MASK = 0x8036B02C
CPU1_ENTRY = 0x8004E6F8
CPU1_WFI = 0x8004E734
CPU1_ACK = 0x40283D60  # dmb after write_pen_release(-1)
CPU1_ONLINE = 0x402839CC  # return from set_cpu_online()
CPU1_IRQ_READY = 0x40283A08  # after local_irq_enable()
CPU1_TICK_READY = 0x40283A10  # after percpu_timer_setup()
LINEAR_OFFSET = 0x40000000
BOOT_SRAM = 0xC0005000


class SharedRam:
    def __init__(self, base: int, size: int) -> None:
        self.base = base
        self.size = size
        self.memory = mmap.mmap(-1, size)
        self.pointer = ctypes.addressof(ctypes.c_char.from_buffer(self.memory))

    def map(self, cpu: Uc) -> None:
        cpu.mem_map_ptr(self.base, self.size, UC_PROT_ALL, self.pointer)


class SecondaryCpu:
    def __init__(self, ram: SharedRam, restored_at: Callable[[int, int], bool]) -> None:
        self.ram = ram
        self.restored_at = restored_at
        self.target = CPU1_ACK
        self.vector_page: int | None = None
        self.cpu = UcAArch32(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        ram.map(self.cpu)
        self.cpu.mem_map(BOOT_SRAM, 4096)
        self.cpu.reg_write(UC_ARM_REG_CPSR, 0xD3)
        self.soc = ResumeSoc(self.cpu, cpu1=True)
        self.cpu.hook_add(UC_HOOK_CODE, self.instruction)
        for address, expected in ((CPU1_ENTRY, "b00f10ee"), (CPU1_WFI, "03f020e3")):
            if not restored_at(address, 4) or self.cpu.mem_read(address, 4).hex() != expected:
                raise RuntimeError(f"entrada SMP de Sony desconocida en {address:#x}")

    def instruction(self, cpu: Uc, pc: int, size: int, _data: object) -> None:
        if pc == self.target:
            cpu.emu_stop()
            return
        in_vector = self.vector_page is not None and self.vector_page <= pc <= self.vector_page + 4096 - size
        if not in_vector and not self.restored_at(pc, size) and not self.restored_at(pc + LINEAR_OFFSET, size):
            raise RuntimeError(f"CPU1 fuera del código WBI restaurado en {pc:#x}")
        if pc == CPU1_ENTRY + 4:
            # Unicorn mantiene MPIDR en CPU0. El kernel secundario lee la afinidad 1.
            cpu.reg_write(UC_ARM_REG_R0, (cpu.reg_read(UC_ARM_REG_R0) & ~0xF) | 1)
        elif pc == CPU1_WFI and self.soc.irq_ack is None:
            # La SGI está pendiente antes de entrar al holding pen.
            cpu.reg_write(UC_ARM_REG_PC, pc + 4)

    def run(self, entry: int, target: int) -> None:
        self.target = target
        self.cpu.emu_start(entry, 0, count=30_000)
        if self.cpu.reg_read(UC_ARM_REG_PC) != target:
            raise RuntimeError(f"CPU1 no alcanzó {target:#x}: MMIO {self.soc.unsupported}")

    def irq_vector_page(self, base: int) -> int:
        # El WBI Sony usa TTBR0 y un descriptor de página pequeña para los vectores.
        if base & 0xFFF or self.cpu.cpr_read(15, 0, 2, 0, 2, 0, False) != 0:
            raise RuntimeError("tablas MMU de vectores fuera del modelo")
        ttbr0 = self.cpu.cpr_read(15, 0, 2, 0, 0, 0, False) & ~0x3FFF
        l1 = ttbr0 + (base >> 20) * 4
        if not self.restored_at(l1, 4):
            raise RuntimeError("falta el descriptor L1 de los vectores")
        coarse = word(self.cpu, l1)
        if coarse & 3 != 1:
            raise RuntimeError("el descriptor L1 de los vectores no es una tabla coarse")
        l2 = (coarse & ~0x3FF) + ((base >> 12) & 0xFF) * 4
        if not self.restored_at(l2, 4):
            raise RuntimeError("falta el descriptor L2 de los vectores")
        page = word(self.cpu, l2)
        physical = page & ~0xFFF
        if page & 3 != 2 or not self.restored_at(physical, 4096):
            raise RuntimeError("la página ejecutable de vectores no está en el WBI")
        return physical

    def reschedule(self, primary: Uc, sgi: int) -> dict[str, int]:
        if sgi != CPU1_RESCHEDULE_SGI or primary.reg_read(UC_ARM_REG_PC) != SGI_PC:
            raise RuntimeError("la SGI de replanificación no procede del emisor conocido")
        if self.cpu.reg_read(UC_ARM_REG_PC) == CPU1_ONLINE:
            self.run(CPU1_ONLINE, CPU1_IRQ_READY)
        interrupted_pc = self.cpu.reg_read(UC_ARM_REG_PC)
        cpsr = self.cpu.reg_read(UC_ARM_REG_CPSR)
        sctlr = self.cpu.cpr_read(15, 0, 1, 0, 0, 0, False)
        if cpsr & 0xBF != 0x13 or not sctlr & 1 or sctlr & (1 << 30):
            raise RuntimeError("CPU1 no está en SVC ARM con IRQ habilitada y MMU activa")
        base = 0xFFFF0000 if sctlr & (1 << 13) else self.cpu.cpr_read(15, 0, 12, 0, 0, 0, False)
        physical = self.irq_vector_page(base)
        self.vector_page = base
        self.soc.queue_reschedule()
        # Entrada de excepción ARM. El prólogo, do_IPI y la restauración son del kernel.
        self.cpu.reg_write(UC_ARM_REG_CPSR, (cpsr & ~0x3F) | 0x92)
        self.cpu.reg_write(UC_ARM_REG_SPSR, cpsr)
        self.cpu.reg_write(UC_ARM_REG_LR, interrupted_pc + 4)
        vector = base + 0x18
        self.run(vector, interrupted_pc)
        self.vector_page = None
        if self.cpu.reg_read(UC_ARM_REG_CPSR) != cpsr or self.soc.irq_ack != 3 or self.soc.irq_eoi != 3:
            raise RuntimeError("CPU1 no restauró el contexto tras confirmar la SGI 3")
        return {
            "sgi": sgi, "vector": vector, "vector_page_physical": physical,
            "ack": self.soc.irq_ack, "eoi": self.soc.irq_eoi,
            "return_pc": interrupted_pc, "cpsr_restored": cpsr,
        }

    def setup_tick(self) -> None:
        self.run(CPU1_IRQ_READY, CPU1_TICK_READY)


def word(cpu: Uc, address: int, *, signed: bool = False) -> int:
    return int.from_bytes(cpu.mem_read(address, 4), "little", signed=signed)


def start_secondary(
    primary: Uc, ram: SharedRam, restored_at: Callable[[int, int], bool], primary_soc: ResumeSoc, sgi: int,
) -> tuple[SecondaryCpu, dict[str, object]]:
    if (sgi != CPU1_WAKE_SGI or primary.reg_read(UC_ARM_REG_PC) != SGI_PC
            or not restored_at(SGI_PC + LINEAR_OFFSET, 4)
            or primary.mem_read(SGI_PC + LINEAR_OFFSET, 4).hex() != "001f83e5"):
        raise RuntimeError("la SGI no procede de la instrucción de arranque conocida")
    before = word(primary, PEN, signed=True)
    if before != 1:
        raise RuntimeError(f"pen_release esperaba CPU1 y contiene {before}")

    secondary = SecondaryCpu(ram, restored_at)
    secondary.soc.timers = primary_soc.timers
    secondary.run(CPU1_ENTRY, CPU1_ACK)
    after = word(primary, PEN, signed=True)
    if after != -1 or secondary.soc.irq_ack != 1 or secondary.soc.irq_eoi != 1:
        raise RuntimeError("CPU1 no confirmó la SGI en la RAM compartida")

    # La escritura MMIO quedó registrada. CPU0 retorna del envío y observa el acuse.
    primary.emu_start(SGI_PC + 4, BOOT_SECONDARY_RETURN, count=3000)
    rc = primary.reg_read(UC_ARM_REG_R0)
    if primary.reg_read(UC_ARM_REG_PC) != BOOT_SECONDARY_RETURN or rc != 0:
        raise RuntimeError("el boot_secondary nativo no regresó con rc=0")

    # boot_secondary ya soltó boot_lock, así que CPU1 puede publicar su bit online.
    secondary.run(CPU1_ACK, CPU1_ONLINE)
    mask = word(primary, ONLINE_MASK)
    if mask & 3 != 3:
        raise RuntimeError(f"CPU1 no quedó en cpu_online_mask: {mask:#x}")
    return secondary, {
        "sgi": sgi,
        "pen_release_before": before,
        "irq_ack": secondary.soc.irq_ack,
        "irq_eoi": secondary.soc.irq_eoi,
        "pen_release_after": after,
        "cpu1_ack_pc": CPU1_ACK,
        "primary_boot_secondary_pc": BOOT_SECONDARY_RETURN,
        "primary_boot_secondary_rc": rc,
        "cpu1_online_pc": CPU1_ONLINE,
        "cpu_online_mask": mask,
    }
