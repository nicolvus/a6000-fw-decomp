#!/usr/bin/env python3
"""Selector de Picture Profile del Backup (`0x107031C`), medido en la cámara.

Medido el 06-12-2026 en la serie de color de la 4.27 (`analysis/camera-dumps/20261206-serie-color`,
README de `serie/pp`), leyendo el selector en cada toma: **PP1…PP9 = `00`…`08`, Off = `09`,
PP10 = `0A`**. No es correlativo con Off al principio: suponerlo hacía escribir `06` creyendo «Off»
cuando se estaba poniendo **PP7** (de ahí que el efecto del PP se midiera con dos valores que
resultaron ser dos perfiles).
"""
from __future__ import annotations

OFF = b"\x09"
NOMBRES: dict[str, bytes] = {"off": OFF, "pp10": b"\x0a"} | {
    f"pp{i}": bytes([i - 1]) for i in range(1, 10)
}


def nombre(valor: bytes | int | None) -> str:
    """Etiqueta del selector (`pp1`…`pp10`, `off`) o `0xNN` si no está en la tabla."""
    if valor is None:
        return "?"
    if isinstance(valor, int):
        valor = bytes([valor])
    return next((k for k, v in NOMBRES.items() if v == valor), f"0x{valor.hex()}")


def valor(etiqueta: str) -> bytes:
    """Bytes del selector para `pp1`…`pp10`/`off`; falla si la etiqueta no es de la tabla."""
    return NOMBRES[etiqueta.strip().lower()]


def otro(valor_actual: bytes | None) -> tuple[str, bytes]:
    """(etiqueta, bytes) de otro perfil válido, para medir el efecto en diferencial."""
    return ("off", OFF) if valor_actual != OFF else ("pp1", NOMBRES["pp1"])
