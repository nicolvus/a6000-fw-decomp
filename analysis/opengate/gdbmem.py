#!/usr/bin/env python3
"""G125 — escritura/lectura de RAM física de la cámara emulada por el *gdbstub* de QEMU (sin shell en el invitado).

El shell de la UART2 (`A6K_SHELL`) no llega a aparecer cuando la cámara arranca **reanudando el WBI** (la consola del snapshot no
es `ttyAM1`), así que la vía para escribir RAM es el stub de GDB que QEMU trae: se arranca la máquina con `-gdb tcp:127.0.0.1:PUERTO`,
se pone el stub en **modo memoria física** (`Qqemu.PhyMemMode:1`), se para la CPU con un byte 0x03, y se leen/escriben direcciones
físicas con los paquetes `m`/`M` del protocolo RSP.

Lo usan los guiones de `analysis/opengate/` para el A/B del OpenGate: los mismos bytes que lleva el paquete, escritos en la RAM de
la máquina virtual y releídos después.
"""
from __future__ import annotations

import socket


class Gdb:
    """Cliente mínimo de RSP (qSupported, memoria física, `m`/`M`, parar/seguir)."""

    def __init__(self, puerto: int, host: str = "127.0.0.1", espera: float = 30.0) -> None:
        self.s = socket.create_connection((host, puerto), timeout=espera)
        self.s.settimeout(espera)
        self.buf = b""
        self.diario: list[str] = []

    def saluda(self) -> str | None:
        """`qSupported` y, si hace falta, `?`: deja el stub hablando el dialecto que espera `_pkt`."""
        r = self._pkt("qSupported:multiprocess+;swbreak+;hwbreak+")
        self.diario.append(f"qSupported→{r}")
        return r

    # ---------------------------------------------------------------- RSP
    def _recv_pkt(self) -> str:
        while True:
            i = self.buf.find(b"$")
            if i < 0:
                self.buf = b""
                self.buf += self.s.recv(65536)
                continue
            j = self.buf.find(b"#", i)
            if j < 0 or len(self.buf) < j + 3:
                self.buf += self.s.recv(65536)
                continue
            cuerpo = self.buf[i + 1:j].decode("latin1")
            self.buf = self.buf[j + 3:]
            self.s.sendall(b"+")
            return cuerpo

    def _pkt(self, cuerpo: str, respuesta: bool = True) -> str | None:
        datos = cuerpo.encode("latin1")
        self.s.sendall(b"$" + datos + b"#" + f"{sum(datos) & 0xFF:02x}".encode())
        if not respuesta:
            return None
        return self._recv_pkt()

    def para(self, espera: float = 10.0) -> str:
        """Interrumpe la CPU (0x03) y espera el paquete de parada; si no llega, pregunta con `?`."""
        self.s.sendall(b"\x03")
        self.s.settimeout(espera)
        try:
            r = self._recv_pkt()
        except TimeoutError:
            r = self._pkt("?") or ""
        self.s.settimeout(30.0)
        self.diario.append(f"parada→{r[:24]}")
        return r

    def sigue(self) -> None:
        self._pkt("vCont;c", respuesta=False)

    def fisica(self, activo: bool = True) -> str | None:
        return self._pkt(f"Qqemu.PhyMemMode:{1 if activo else 0}")

    def lee(self, pa: int, n: int) -> bytes:
        r = self._pkt(f"m{pa:x},{n:x}")
        if not r or r.startswith("E"):
            raise RuntimeError(f"m{pa:x},{n:x} → {r!r}")
        return bytes.fromhex(r)

    def escribe(self, pa: int, datos: bytes) -> None:
        r = self._pkt(f"M{pa:x},{len(datos):x}:{datos.hex()}")
        if r == "" or r == "OK":
            return
        if r is None or not r.startswith("OK"):
            raise RuntimeError(f"M{pa:x} → {r!r}")
        leido = self.lee(pa, len(datos))
        if leido != datos:
            raise RuntimeError(f"relectura distinta en {pa:#x}: {leido.hex()} != {datos.hex()}")
