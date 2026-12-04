#!/usr/bin/env python3
"""G125 — escritura y lectura de RAM de la cámara emulada con el shell de root del invitado (`A6K_SHELL`).

El emulador de máquina completa arranca el userland de Sony y deja un intérprete de root en la UART2 detrás de un socket TCP
(`A6K_SHELL=<puerto> ./run.sh`, servidor `tools/a6kshell.py`). Desde ahí se lee y se escribe `/dev/mem` **igual que el proyecto
externo `nathan-real/sony-a6000-open-gate` en la cámara real**: direcciones fijas, comprobando los bytes originales y releyendo
después. Aquí no hay riesgo de NAND ni de cámara: todo vive en la RAM de una máquina virtual que se tira al acabar.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHELL = Path(os.environ.get("A6K_SHELL_TOOL") or
             Path.home() / ".cache/a6000-emu/completo/a6000-qemu/tools/a6kshell.py")
PORTA = int(os.environ.get("A6K_SHELL_PORT") or 46312)
ANDROID = "/android/a6k"


def corre(comando: str, timeout: float = 60) -> str:
    """Ejecuta `comando` en el invitado y devuelve su salida (stdout+stderr del shell)."""
    r = subprocess.run([sys.executable, "-I", str(SHELL), "--port", str(PORTA), "--wait", f"{timeout:g}",
                        "run", comando], capture_output=True, text=True, timeout=timeout + 30, check=False)
    return (r.stdout or "") + (r.stderr or "")


def lee(pa: int, n: int, timeout: float = 60) -> bytes:
    """`n` bytes de la RAM física `pa` leídos por el invitado (`dd if=/dev/mem` + `od`)."""
    txt = corre(f"dd if=/dev/mem bs=1 skip={pa} count={n} 2>/dev/null | od -An -tx1 -v", timeout)
    hexa = "".join(re.findall(r"\b[0-9a-fA-F]{2}\b", txt))
    datos = bytes.fromhex(hexa)
    if len(datos) < n:
        raise RuntimeError(f"lectura corta en {pa:#x}: {len(datos)}/{n} bytes ({txt[:200]!r})")
    return datos[:n]


def escribe(pa: int, datos: bytes, timeout: float = 90) -> None:
    """Escribe `datos` en la RAM física `pa` con `echo -ne` en octal + `dd of=/dev/mem` (como el proyecto externo)."""
    octal = "".join(f"\\0{o:03o}" for o in datos)
    txt = corre(f"echo -ne '{octal}' | dd of=/dev/mem bs=1 seek={pa} count={len(datos)} 2>&1", timeout)
    if "records in" not in txt and "records out" not in txt:
        raise RuntimeError(f"escritura sin confirmación en {pa:#x}: {txt[:300]!r}")
    leido = lee(pa, len(datos), timeout)
    if leido != datos:
        raise RuntimeError(f"relectura distinta en {pa:#x}: {leido.hex()} != {datos.hex()}")


def escribe_fichero(pa: int, datos: bytes, nombre: str = "g125.bin", timeout: float = 120) -> None:
    """Igual que `escribe` pero subiendo un fichero a `/android/a6k` (para bloques largos: `echo -ne` tiene tope de línea)."""
    local = Path(f"/tmp/{nombre}")
    local.write_bytes(datos)
    r = subprocess.run([sys.executable, "-I", str(SHELL), "--port", str(PORTA), "push", str(local),
                        f"{ANDROID}/{nombre}"], capture_output=True, text=True, timeout=timeout, check=False)
    if r.returncode:
        raise RuntimeError(f"push falló: {r.stdout} {r.stderr}")
    corre(f"dd if={ANDROID}/{nombre} of=/dev/mem bs=1 seek={pa} count={len(datos)} 2>&1", timeout)
    leido = lee(pa, len(datos), timeout)
    if leido != datos:
        raise RuntimeError(f"relectura distinta en {pa:#x}: {leido.hex()[:64]}…")
    corre(f"rm -f {ANDROID}/{nombre}")


def escribe_bloque(pa: int, datos: bytes, timeout: float = 120) -> None:
    """Escribe un bloque de cualquier tamaño: corto → `echo -ne`; largo → fichero subido y `dd`."""
    if len(datos) <= 40:
        escribe(pa, datos, timeout)
    else:
        escribe_fichero(pa, datos, f"g125-{pa:08x}.bin", timeout)


def propiedad(lector, pid: int) -> int | None:
    """Dirección física del 1.er byte del valor de `pid` en la imagen BK4 que el userland tiene en RAM."""
    import struct
    e = lector.entrada(pid)
    if e is None:
        return None
    _attr, ptr = struct.unpack_from("<HI", lector.d, e)
    return lector.pa + (ptr & 0xFFFFFF)
