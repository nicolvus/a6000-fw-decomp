"""Register model for the PL310 and SCU setup in CXD90014 resume.S."""

from __future__ import annotations

from unicorn.unicorn_py3.unicorn import Uc

PL310 = 0xF8002000
PL310_AUX = 0x104
PL310_INV_WAY = 0x77C
PL310_WRITABLE = frozenset((0x100, PL310_AUX, 0x108, 0x10C, 0x220, 0x730, PL310_INV_WAY))
SCU = 0xF8000000
SCU_CTRL = 0x00
SCU_INVALIDATE = 0x0C


class ResumeSoc:
    def __init__(self, uc: Uc) -> None:
        self.uc = uc
        self.pl310 = {PL310_AUX: 0, PL310_INV_WAY: 0}
        self.scu_control = 0
        self.accesses: list[dict[str, str | int]] = []
        self.unsupported: dict[str, str | int] | None = None
        uc.mmio_map(PL310, 4096, self.read_pl310, None, self.write_pl310, None)
        uc.mmio_map(SCU, 4096, self.read_scu, None, self.write_scu, None)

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
        self.pl310[offset] = value
        self.access("write", PL310 + offset, size, value)

    def read_scu(self, _uc: Uc, offset: int, size: int, _data: object) -> int:
        if size != 4 or offset != SCU_CTRL:
            self.reject("read", SCU + offset, size)
            return 0
        self.access("read", SCU, size, self.scu_control)
        return self.scu_control

    def write_scu(self, _uc: Uc, offset: int, size: int, value: int, _data: object) -> None:
        if size != 4 or offset not in (SCU_CTRL, SCU_INVALIDATE):
            self.reject("write", SCU + offset, size, value)
            return
        if offset == SCU_CTRL:
            self.scu_control = value
        self.access("write", SCU + offset, size, value)
