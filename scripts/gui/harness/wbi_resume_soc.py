"""Register model for the CXD90014 CPU and syscore resume paths."""

from __future__ import annotations

from unicorn.unicorn_py3.unicorn import Uc

PL310 = 0xF8002000
PL310_AUX = 0x104
PL310_INV_WAY = 0x77C
PL310_CLEAN_LINE_PA = 0x7B0
PL310_WRITABLE = frozenset((0x100, PL310_AUX, 0x108, 0x10C, 0x220, 0x730, PL310_INV_WAY, PL310_CLEAN_LINE_PA))
SCU = 0xF8000000
SCU_CTRL = 0x00
SCU_INVALIDATE = 0x0C

GIC_CPU_CTRL = 0x100
GIC_CPU_PRIMASK = 0x104
GIC_CPU_INTACK = 0x10C
GIC_CPU_EOI = 0x110
GIC_DIST = 0xF8001000
GIC_SOFTINT = 0xF00
CPU1_WAKE_SGI = 0x00020001
CPU1_RESCHEDULE_SGI = 0x00020003
GIC_BANK0_DISABLE = 0x180
GIC_BANK0_PRI = frozenset(range(0x400, 0x420, 4))
GIC_ENABLE = frozenset(range(0x100, 0x120, 4))  # NR_IRQS=256
TWD_DISABLE = 0x634
TWD_MAGIC_FIRST = 0x12345678
TWD_MAGIC_SECOND = 0x87654321
TWD_REGISTERS = frozenset((0x620, 0x624, 0x628, 0x630))
TIMER_BANK = 0xF2403000
TIMER_CTL, TIMER_CLR, TIMER_CMP, TIMER_READ = 0x00, 0x04, 0x08, 0x0C
TIMER_START = 0x1000
TIMER_CLEAR_COUNT = 0x10
EXT_WATCHDOG = 0xF2402000
MISC = 0xF2915000
RSTREQ_SET, RSTREQ_CLR, RSTREQ_ENABLE = 0x44, 0x48, 0x10
CLOCK3 = 0xF2900000
AVB_CLOCK = 0xF2800000



class ResumeSoc:
    def __init__(self, uc: Uc, *, allow_cpu1: bool = False, cpu1: bool = False) -> None:
        self.uc = uc
        self.allow_cpu1 = allow_cpu1
        self.cpu1 = cpu1
        self.cpu1_sgi: int | None = None
        self.reschedule_sgi: int | None = None
        self.pending_irq: int | None = 1 if cpu1 else None
        self.irq_ack: int | None = None
        self.irq_eoi: int | None = None
        self.pl310 = {PL310_AUX: 0, PL310_INV_WAY: 0}
        self.scu_control = 0
        self.twd_key_armed = False
        self.private_regs = dict.fromkeys((GIC_CPU_CTRL, GIC_CPU_PRIMASK, *TWD_REGISTERS), 0)
        self.gic = dict.fromkeys((0, *GIC_ENABLE), 0)
        # El contador de perfil arranca habilitado. El invitado configura su divisor.
        self.timers = [{TIMER_CTL: 0, TIMER_CMP: 0, TIMER_READ: 0},
                       {TIMER_CTL: 0x1030, TIMER_CMP: 0, TIMER_READ: 0}]
        if allow_cpu1 or cpu1:
            self.timers.append({TIMER_CTL: 0, TIMER_CMP: 0, TIMER_READ: 0})
        self.watchdog = {TIMER_CTL: 0, TIMER_CMP: 0}
        self.reset_request_enabled = False
        self.pcie_clock_disabled = {0x28: 0, 0x38: 0}
        self.avb = {0: 1, 4: 1}  # puertas ACLK y PCLK en ahorro antes de reanudar
        self.accesses: list[dict[str, str | int]] = []
        self.unsupported: dict[str, str | int] | None = None
        uc.mmio_map(PL310, 4096, self.read_pl310, None, self.write_pl310, None)
        uc.mmio_map(SCU, 4096, self.read_scu, None, self.write_scu, None)
        for base in (GIC_DIST, TIMER_BANK, EXT_WATCHDOG, MISC, CLOCK3, AVB_CLOCK):
            uc.mmio_map(base, 4096, self.read_resume, base, self.write_resume, base)

    def snapshot(self) -> dict[str, object]:
        return {
            "gic_distributor_enabled": bool(self.gic[0] & 1),
            "gic_cpu_interface": self.private_regs[GIC_CPU_CTRL],
            "gic_priority_mask": self.private_regs[GIC_CPU_PRIMASK],
            "gic_irq_enable": [self.gic[off] for off in sorted(GIC_ENABLE)],
            "timer_control": [timer[TIMER_CTL] for timer in self.timers],
            "timer_compare": [timer[TIMER_CMP] for timer in self.timers],
            "watchdog_control": self.watchdog[TIMER_CTL],
            "reset_request_enabled": self.reset_request_enabled,
            "pcie_clock_disable_masks": dict(self.pcie_clock_disabled),
            "avb_clock_registers": dict(self.avb),
        }

    def access(self, operation: str, addr: int, size: int, value: int) -> None:
        self.accesses.append({"operation": operation, "address": addr, "size": size, "value": value})

    def reject(self, operation: str, addr: int, size: int, value: int = 0) -> None:
        self.unsupported = {"operation": operation, "address": addr, "size": size, "value": value}
        self.uc.emu_stop()

    def read_pl310(self, _uc: Uc, offset: int, size: int, _data: object) -> int:
        if size != 4 or offset not in (PL310_AUX, PL310_INV_WAY):
            self.reject("read", PL310 + offset, size)
            return 0
        value = self.pl310[offset]
        self.access("read", PL310 + offset, size, value)
        if offset == PL310_INV_WAY:
            self.pl310[offset] = 0  # una consulta ocupada antes de terminar la invalidación
        return value

    def write_pl310(self, _uc: Uc, offset: int, size: int, value: int, _data: object) -> None:
        if size != 4 or offset not in PL310_WRITABLE:
            self.reject("write", PL310 + offset, size, value)
            return
        if offset != PL310_CLEAN_LINE_PA:
            self.pl310[offset] = value  # La RAM de Unicorn no tiene líneas L2 sucias que escribir.
        self.access("write", PL310 + offset, size, value)

    def queue_reschedule(self) -> None:
        if not self.cpu1 or self.pending_irq is not None or self.irq_ack != self.irq_eoi:
            raise RuntimeError("CPU1 ya tiene una interrupción pendiente o activa")
        self.irq_ack = self.irq_eoi = None
        self.pending_irq = CPU1_RESCHEDULE_SGI & 0xF

    def read_scu(self, _uc: Uc, offset: int, size: int, _data: object) -> int:
        if self.cpu1 and size == 4 and offset == GIC_CPU_INTACK:
            value = 0x3FF
            if self.pending_irq is not None and self.private_regs[GIC_CPU_CTRL] & 1:
                value = self.irq_ack = self.pending_irq
                self.pending_irq = None
            self.access("read", SCU + offset, size, value)
            return value
        if size != 4 or (offset != SCU_CTRL and offset not in self.private_regs):
            self.reject("read", SCU + offset, size)
            return 0
        value = self.scu_control if offset == SCU_CTRL else self.private_regs[offset]
        self.access("read", SCU + offset, size, value)
        return value

    def write_scu(self, _uc: Uc, offset: int, size: int, value: int, _data: object) -> None:
        if size != 4:
            self.reject("write", SCU + offset, size, value)
            return
        if self.cpu1 and offset == GIC_CPU_EOI and value == self.irq_ack:
            self.irq_eoi = value
        elif offset == SCU_CTRL:
            self.scu_control = value
        elif offset == TWD_DISABLE and value == TWD_MAGIC_FIRST:
            self.twd_key_armed = True
        elif offset == TWD_DISABLE and value == TWD_MAGIC_SECOND and self.twd_key_armed:
            self.twd_key_armed = False
            self.private_regs[0x628] &= ~8  # TWD_WDOG_CONTROL_WDMODE
        elif offset == 0x630:  # TWD_WDOG_RESETSTAT, write-one-to-clear
            self.private_regs[offset] &= ~value
        elif offset in self.private_regs:
            self.private_regs[offset] = value
        elif offset != SCU_INVALIDATE:
            self.reject("write", SCU + offset, size, value)
            return
        self.access("write", SCU + offset, size, value)

    def read_resume(self, _uc: Uc, offset: int, size: int, base: int) -> int:
        address = base + offset
        channel, register = divmod(offset, 0x100)
        if size == 4 and base == TIMER_BANK and channel < len(self.timers) and register in self.timers[channel]:
            timer = self.timers[channel]
            value = timer[register]
            if register == TIMER_READ and timer[TIMER_CTL] & TIMER_START:
                timer[TIMER_READ] = (value + 1) & 0xFFFFFFFF
        elif size == 4 and base == AVB_CLOCK and offset in self.avb:
            value = self.avb[offset]
        elif (size == 4 and base == GIC_DIST and offset in self.gic
              and (not self.cpu1 or offset == 0x100 or offset in GIC_BANK0_PRI)):
            value = self.gic[offset]
        elif size == 4 and base == EXT_WATCHDOG and offset in self.watchdog:
            value = self.watchdog[offset]
        else:
            self.reject("read", address, size)
            return 0
        self.access("read", address, size, value)
        return value

    def write_resume(self, _uc: Uc, offset: int, size: int, value: int, base: int) -> None:
        address = base + offset
        channel, register = divmod(offset, 0x100)
        if size != 4:
            self.reject("write", address, size, value)
            return
        if base == TIMER_BANK and channel < len(self.timers) and register in (TIMER_CTL, TIMER_CLR, TIMER_CMP):
            timer = self.timers[channel]
            if register != TIMER_CLR:
                timer[register] = value
            elif value & TIMER_CLEAR_COUNT:
                timer[TIMER_READ] = 0
        elif base == EXT_WATCHDOG and offset in (TIMER_CTL, TIMER_CLR, TIMER_CMP):
            if offset != TIMER_CLR:
                self.watchdog[offset] = value
        elif base == MISC and offset in (RSTREQ_SET, RSTREQ_CLR) and value == RSTREQ_ENABLE:
            self.reset_request_enabled = offset == RSTREQ_SET
        elif base == CLOCK3 and offset in self.pcie_clock_disabled:
            self.pcie_clock_disabled[offset] |= value
        elif base == AVB_CLOCK and offset in self.avb:
            self.avb[offset] = value
        elif base == GIC_DIST and offset in self.gic and (not self.cpu1 or offset == 0x100):
            self.gic[offset] = self.gic[offset] | value if offset in GIC_ENABLE else value
        elif base == GIC_DIST and self.cpu1 and offset == GIC_BANK0_DISABLE:
            self.gic[0x100] &= ~value
        elif base == GIC_DIST and self.cpu1 and offset in GIC_BANK0_PRI:
            self.gic[offset] = value
        elif (base == GIC_DIST and offset == GIC_SOFTINT and value == CPU1_WAKE_SGI
              and self.allow_cpu1 and self.cpu1_sgi is None):
            self.cpu1_sgi = value
            self.uc.emu_stop()
        elif (base == GIC_DIST and offset == GIC_SOFTINT and value == CPU1_RESCHEDULE_SGI
              and self.allow_cpu1 and self.cpu1_sgi is not None and self.reschedule_sgi is None):
            self.reschedule_sgi = value
            self.uc.emu_stop()
        else:
            self.reject("write", address, size, value)
            return
        self.access("write", address, size, value)
