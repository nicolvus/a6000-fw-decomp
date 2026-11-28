"""Estado guardado de cada hilo de una WBI: registros, llamada al sistema, pila del kernel y pila de usuario.

Estructuras del kernel 3.0.27-rt de Sony (fuente OSS en analysis/session18/codex-g/oss-linux/linux, config
cxd90014_android_set_defconfig: THREAD_SIZE 8 KiB, CONFIG_FRAME_POINTER=y, sin THREAD_INFO_INDIRECT):
  task->state +0, task->saved_state +4 (-rt), task->stack +8; thread_info.task +0xc, cpu_context (r4..r11, sp, pc) +0x1c;
  pt_regs del espacio de usuario en stack + 8192 - 8 - 72 (r0..r12, sp, lr, pc, cpsr, orig_r0).
Cada desplazamiento se valida por hilo (thread_info.task == task); el de pid y files se miden en la propia imagen.
Símbolos del kernel: /proc/kallsyms leído en la cámara 3.21 (solo válido si vmlinux.bin es idéntico al de Sony).
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

from elf_wbi import Elf, desenrolla
from snapram import Missing, Ram

ROOT = Path(__file__).resolve().parents[2]
KALLSYMS = ROOT / "analysis/camera-dumps/senser-shell-20261020-180946/shell.txt"
UNISTD = ROOT / "analysis/session18/codex-g/oss-linux/linux/arch/arm/include/asm/unistd.h"
T_STATE, T_SAVED, T_STACK = 0, 4, 8  # -rt: state, saved_state, stack (include/linux/sched.h:1240)
TI_TASK, TI_CTX = 0xC, 0x1C
THREAD_SIZE = 8192
PT_REGS = THREAD_SIZE - 8 - 72
ESTADOS = {0: "R (ejecutable)", 1: "S (espera interrumpible)", 2: "D (espera ininterrumpible)", 4: "T (parado)",
           8: "t (traza)", 64: "X (muerto)", 128: "Z (zombi)"}


def kallsyms() -> tuple[list[int], list[str]]:
    sym = sorted({(int(m[1], 16), m[2]) for m in re.finditer(r"(?m)^([0-9a-f]{8}) [tTwW] (\S+)$",
                                                             KALLSYMS.read_text(errors="replace"))})
    return [a for a, _ in sym], [n for _, n in sym]


def syscalls() -> dict[int, str]:
    out = {}
    for m in re.finditer(r"#define __NR_(\w+)\s+\(__NR_SYSCALL_BASE\+\s*(\d+)\)", UNISTD.read_text()):
        out[int(m[2])] = m[1]
    return out


class Kernel:
    def __init__(self):
        self.addr, self.name = kallsyms()
        self.nr = syscalls()

    def simbolo(self, va: int) -> str:
        import bisect
        i = bisect.bisect_right(self.addr, va) - 1
        if i < 0 or va - self.addr[i] > 0x10000:
            return f"{va:#x}"
        return f"{self.name[i]}+{va - self.addr[i]:#x}"

    def en_texto(self, va: int) -> bool:
        return self.addr[0] <= va < 0x40333024  # _etext de kallsyms


def mide_pid(r: Ram, tareas: list[tuple[int, str, int]]) -> int | None:
    """Desplazamiento de task->pid: valores distintos entre tareas, init = 1 y 0 < pid < 32768."""
    init = next((t for t, c, _ in tareas if c == "init"), None)
    for off in range(0x100, 0x600, 4):
        try:
            vals = [r.u(t + off) for t, _, _ in tareas]
        except Missing:
            continue
        if init is not None and r.u(init + off) == 1 and all(0 < v < 32768 for v in vals) \
                and len(set(vals)) == len(vals):
            return off
    return None


def mide_files(r: Ram, task: int, ruta_de) -> int | None:
    """Desplazamiento de task->files: files->fdt->fd[0..max) con struct file cuya ruta se resuelve."""
    for off in range(0x200, 0x400, 4):
        try:
            fs = r.u(task + off)
            fdt = r.u(fs + 4)
            maxfds, fd = r.u(fdt), r.u(fdt + 4)
            if not 3 <= maxfds <= 65536:
                continue
            ok = sum(1 for i in range(min(maxfds, 64)) if r.u(fd + 4 * i) and ruta_de(r.u(fd + 4 * i)))
            if ok >= 3:
                return off
        except (Missing, ValueError, AssertionError):
            continue
    return None


def fd_ruta(r: Ram, task: int, off_files: int | None, fd: int, ruta_de) -> str | None:
    if off_files is None:
        return None
    try:
        fdt = r.u(r.u(task + off_files) + 4)
        if not 0 <= fd < r.u(fdt):
            return None
        fp = r.u(r.u(fdt + 4) + 4 * fd)
        return ruta_de(fp) if fp else None
    except (Missing, ValueError, AssertionError):
        return None


def hilo(r: Ram, k: Kernel, task: int, comm: str, mm: int, proceso, off_pid, off_files, ruta_de) -> dict:
    """proceso: objeto con .pgd, .va(va)->dir o None, .objeto(va)->(ruta, elf, bias) o None."""
    st = r.u(task + T_STACK)
    out = {"task": hex(task), "comm": comm, "pid": r.u(task + off_pid) if off_pid else None,
           "estado": ESTADOS.get(r.u(task + T_STATE), hex(r.u(task + T_STATE))),
           "saved_state": ESTADOS.get(r.u(task + T_SAVED), hex(r.u(task + T_SAVED)))}
    if r.u(st + TI_TASK) != task:
        out["error"] = "thread_info.task no apunta a la tarea"
        return out
    ctx = struct.unpack("<10I", r.read(st + TI_CTX, 40))
    fp, pc = ctx[7], ctx[9]
    pila = []
    for _ in range(24):  # marcos APCS del kernel: [fp-4]=pc, [fp-8]=sp, [fp-12]=fp
        pila.append(k.simbolo(pc))
        if not st < fp <= st + THREAD_SIZE:
            break
        try:
            fp, pc = r.u(fp - 12), r.u(fp - 4)
        except Missing:
            break
        if not k.en_texto(pc):
            break
    out["kernel"] = pila
    if not mm:
        return out
    regs = struct.unpack("<18I", r.read(st + PT_REGS, 72))
    upc, ulr, usp, cpsr = regs[15], regs[14], regs[13], regs[16]
    nr = regs[7]
    out["usuario"] = {"pc": hex(upc), "lr": hex(ulr), "sp": hex(usp), "cpsr": hex(cpsr),
                      "thumb": bool(cpsr & 0x20), "r0_r3": [hex(x) for x in regs[:4]], "orig_r0": hex(regs[17])}
    if "vector_swi" in " ".join(pila) or any(x.startswith(("sys_", "do_futex", "futex_wait")) for x in pila):
        out["usuario"]["syscall"] = f"{k.nr.get(nr, nr)}({nr})"
        if k.nr.get(nr) in ("ioctl", "read", "write", "poll", "epoll_wait", "recv", "recvfrom", "recvmsg",
                            "send", "sendmsg", "select", "_newselect", "fsync", "close"):
            out["usuario"]["fd"] = {"n": regs[17], "ruta": fd_ruta(r, task, off_files, regs[17], ruta_de)}
        if k.nr.get(nr) == "ioctl":
            out["usuario"]["ioctl_cmd"] = hex(regs[1])
    marcos = []
    cur, rr = upc, {i: regs[i] for i in range(15)}

    def lee(va):
        a = proceso.va(va)
        if a is None:
            return None
        try:
            return r.u(a)
        except Missing:
            return None
    for n in range(32):
        obj = proceso.objeto(cur)
        if obj is None:
            marcos.append({"pc": hex(cur), "objeto": None})
            break
        ruta, elf, bias = obj
        marcos.append({"pc": hex(cur), "objeto": ruta, "simbolo": elf.simbolo(cur - bias) if elf else None})
        if elf is None:
            break
        paso = desenrolla(elf, cur - bias, rr, lee)
        if paso is None:
            if n == 0 and ulr:  # función hoja sin entrada: el llamador está en lr
                cur = ulr
                continue
            break
        nuevo, rr = paso
        if not nuevo or nuevo == cur:
            break
        cur = (nuevo & ~1) - 2 if nuevo & 1 else nuevo - 4  # dirección de la instrucción de llamada
        cur = cur | (nuevo & 1)
    out["usuario"]["pila"] = marcos
    return out


__all__ = ["Elf", "Kernel", "hilo", "mide_files", "mide_pid"]
