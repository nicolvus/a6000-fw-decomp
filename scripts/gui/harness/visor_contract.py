#!/usr/bin/env python3
"""G22 fila 14 — contrato estático del visor/EVF (sin VM, sin cámara).

Comprueba contra los ELF de referencia (fw 3.21, solo lectura) los hechos en que se apoya
`docs/gui/g22-visor-contrato.md`: la tabla de nombres de tecla de `libObj.so`, la ausencia de
callback de entrada para el visor, el parámetro `0x1200600b` y las funciones del selector *panel/EVF*
en `libObj` y en `libScalarDaemon`. Si un ELF no está, la comprobación correspondiente es SKIP; si
está pero no se puede leer o está truncado, es FALLO declarado (nunca una excepción). El contrato
sirve igual como dato citable.

Uso:
  python3 scripts/gui/harness/visor_contract.py [--libobj ELF] [--scalardaemon ELF] [-v]
Salida: una línea por comprobación; código 0 sin fallos, 1 si algo no cuadra, 2 si todo es SKIP.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

# ELF de referencia (nflasha15 del fw 3.21) en el árbol `firmware/` de este worktree.
REF = (
    Path(__file__).resolve().parents[3]
    / "firmware/extracted/fw321/firmware.tar_unpacked"
    / "0700_part_image/dev/nflasha15_unpacked_unpacked/lib"
)
FIRMA_LIBOBJ = "8e8a937aed23c2783e7bbee8a4afa2fb4bcd897606f190b17dccadd207d05b6a"
FIRMA_SCALARDAEMON = "ca28cbf4c5c6402160ad80f6ad9f5e99052f42c3fabc382c557fcded18addc29"

# Tabla {u32 id, u32 nombre} de libObj: 129 entradas desde 0x109df4c (§1 de g22-t7-mapa-teclas).
TABLA_TECLAS = (0x109DF4C, 0x109E350)
# Nombres que el contrato necesita: (nombre en .rodata, id esperado).
TECLAS = {
    "KEY_TACT_FINDER": 0x0020,
    "SLIKEY_EVF_OPEN": 0x01D5,
    "SLIKEY_EVF_CLOSE": 0x01D6,
    "SLIKEY_PANEL": 0x01FF,
    "KEY_TACT_PANEL_EO_SW": 0x7063,
    "KEY_TACT_CAP": 0x00A7,
}
# Id del ajuste «visor/monitor» que lee `ModelDisplay` y publica `SystemEventIssuerDisplay`.
PARAM_DISPLAY = 0x1200600B
# (VA, primeros 8 B) — bytes del ELF de referencia. Ojo: varias clases comparten prefijo
# (`98b50446054b00af`), así que estos 8 B sólo identifican el arranque de la función, no su semántica.
FUNCIONES = {
    "libObj": {
        "ModelDisplay accion 0x3d": ("0x521250", "b0b584b004af0446"),
        "ModelDisplay::setPanelEvfSwitch": ("0x5235b4", "b0b58ab004af0546"),
        "ModelDisplay::setEvfSwitch": ("0x52366c", "b0b58ab004af0546"),
        "SequenceAppSetPanelEvfSwitchCmd": ("0xb9e6c4", "98b50446054b00af"),
        "ExecCommandSetPanelEvfSwitch": ("0xba0498", "98b50446054b00af"),
        "SequenceAppGetPanelEvfSwitchCmd": ("0xba0074", "98b50446054b00af"),
        "ExecCommandSetPanelSwitch": ("0xb6835c", "98b50446054b00af"),
        "ExecCommandSetEvfSwitch": ("0xb7a1a8", "98b50446054b00af"),
        "notify VDF de parametro": ("0xb47e54", "b0b510f47f0f0f4c"),
    },
    "libScalarDaemon": {
        "SystemEventIssuerDisplay::setPanelEvfSwitch": ("0xe7f50", "2de9f041054600af"),
    },
}
# Nombres RTTI (Itanium, sin el `N10OBJDISPLAY` de delante) que deben existir en libObj: prueban
# que la clase del selector está en el binario; la dirección de código la fija FUNCIONES.
RTTI = (
    "SequenceAppSetPanelEvfSwitchCmd",
    "ExecCommandSetPanelEvfSwitch",
    "SequenceAppGetPanelEvfSwitchCmd",
    "ExecCommandSetPanelSwitch",
    "ExecCommandSetEvfSwitch",
    "ExecCommandGetPanelEvfLightState",
    "SequenceAppGetPanelEvfLightStateCmd",
    "ExecCommandEvfIllumi",
)
# Literales (VA del literal, valor) que atan el parametro 0x1200600b a cada binario.
LITERALES = {
    "libObj": [(0x521328, PARAM_DISPLAY)],
    "libScalarDaemon": [(0xE7F94, PARAM_DISPLAY)],
}
# `movs r0,#0xc; movs r1,#0x2f` -> evento (tipo 0x0c, subtipo 0x2f) en setPanelEvfSwitch.
EVENTO_DISPLAY = (0xE7F7C, "0c202f21")
FIRMAS = {"libObj": FIRMA_LIBOBJ, "libScalarDaemon": FIRMA_SCALARDAEMON}


def _cstr(data: bytes, va: int, limite: int = 96) -> str:
    if not 0 <= va < len(data):
        return ""
    fin = data.find(b"\0", va, va + limite)
    if fin < 0:
        return ""
    return data[va:fin].decode("ascii", "replace")


def _tabla_teclas(libobj: bytes) -> dict[str, int]:
    teclas: dict[str, int] = {}
    ini, fin = TABLA_TECLAS
    for va in range(ini, fin, 8):
        clave, nombre_ptr = struct.unpack_from("<II", libobj, va)
        nombre = _cstr(libobj, nombre_ptr)
        if nombre:
            teclas[nombre] = clave
    return teclas


def _callbacks_inputservice(libobj: bytes) -> set[str]:
    """Nombres `callback_<x>` que libObj registra para InputService («[INPUTSERVICE] callback_x() ...»)."""
    nombres: set[str] = set()
    aguja = b"[INPUTSERVICE] callback_"
    i = libobj.find(aguja)
    while i >= 0:
        resto = _cstr(libobj, i + len(b"[INPUTSERVICE] "))
        nombres.add(resto.split("(")[0].replace("[INPUTSERVICE] ", ""))
        i = libobj.find(aguja, i + 1)
    return nombres


def _necesario(clave: str) -> int:
    """Bytes del fichero que el contrato necesita leer: por debajo de eso está truncado."""
    necesario = 0
    for va_txt, _hexa in FUNCIONES[clave].values():
        necesario = max(necesario, int(va_txt, 16) + 8)
    for va, valor in LITERALES.get(clave, ()):
        necesario = max(necesario, va + 4, len(struct.pack("<I", valor)))
    if clave == "libObj":
        necesario = max(necesario, TABLA_TECLAS[1])
    if clave == "libScalarDaemon":
        necesario = max(necesario, EVENTO_DISPLAY[0] + len(EVENTO_DISPLAY[1]) // 2)
    return necesario


def _carga(clave: str, ruta: Path | None) -> tuple[bytes | None, str, str]:
    """(bytes, estado, detalle): SKIP si no está, FALLO si no se puede leer o está truncado."""
    if ruta is None or not Path(ruta).is_file():
        return None, "SKIP", f"{clave}: ELF no disponible; comprobación no ejecutada"
    try:
        crudo = Path(ruta).read_bytes()
    except OSError as exc:
        return (
            None,
            "FALLO",
            f"{clave}: no se pudo leer {ruta} ({type(exc).__name__}: {exc})",
        )
    necesario = _necesario(clave)
    if len(crudo) < necesario:
        return (
            None,
            "FALLO",
            f"{clave}: ELF truncado, {len(crudo)} B < {necesario} B que exige el contrato",
        )
    firma = hashlib.sha256(crudo).hexdigest()
    nota = (
        "coincide con la referencia"
        if firma == FIRMAS[clave]
        else "distinto (CFW o build parcheado)"
    )
    return crudo, "OK", f"{clave}: sha256 {firma[:16]}… {nota}"


def verifica(libobj: Path | None, scalar: Path | None) -> list[tuple[str, str, str]]:
    salida: list[tuple[str, str, str]] = []
    datos: dict[str, bytes | None] = {}
    for clave, ruta in (("libObj", libobj), ("libScalarDaemon", scalar)):
        datos[clave], estado, detalle = _carga(clave, ruta)
        salida.append((estado, f"{clave}: ELF", detalle))

    obj = datos["libObj"]
    if obj is not None:
        teclas = _tabla_teclas(obj)
        for nombre, esperado in TECLAS.items():
            real = teclas.get(nombre)
            if real is None:
                salida.append(
                    ("FALLO", f"tecla {nombre}", "no está en la tabla {id, nombre}")
                )
            elif real != esperado:
                salida.append(
                    (
                        "FALLO",
                        f"tecla {nombre}",
                        f"id {real:#06x} ≠ esperado {esperado:#06x}",
                    )
                )
            else:
                salida.append(
                    ("OK", f"tecla {nombre}", f"id {real:#06x} leído de la tabla")
                )
        callbacks = _callbacks_inputservice(obj)
        sin_visor = sorted(
            c for c in callbacks if "finder" in c.lower() or "evf" in c.lower()
        )
        salida.append(
            (
                "FALLO" if sin_visor else "OK",
                "InputService sin callback de visor",
                f"{len(callbacks)} callbacks; con finder/evf: {sin_visor or 'ninguno'}",
            )
        )
        salida.append(
            (
                "OK" if "callback_panel" in callbacks else "FALLO",
                "InputService::callback_panel",
                "existe: el único callback con PANEL es el giro de pantalla"
                if "callback_panel" in callbacks
                else "no encontrado",
            )
        )
        faltan = [n for n in RTTI if f"{len(n)}{n}E".encode() not in obj]
        salida.append(
            (
                "FALLO" if faltan else "OK",
                "clases RTTI del selector en libObj",
                f"{len(RTTI) - len(faltan)}/{len(RTTI)} presentes"
                + (f"; faltan {faltan}" if faltan else ""),
            )
        )

    for clave, funciones in FUNCIONES.items():
        elf = datos[clave]
        if elf is None:
            salida.append(
                ("SKIP", f"{clave}: funciones del selector", "ELF no disponible")
            )
            continue
        for nombre, (va_txt, esperado_hex) in funciones.items():
            va_func = int(va_txt, 16)
            real_hex = elf[va_func : va_func + 8].hex()
            estado = "OK" if real_hex == esperado_hex else "FALLO"
            salida.append(
                (
                    estado,
                    f"{clave}: {nombre}@{va_txt}",
                    f"{real_hex} {'=' if estado == 'OK' else '≠'} {esperado_hex}",
                )
            )

    for clave, literales in LITERALES.items():
        elf = datos[clave]
        if elf is None:
            salida.append(
                ("SKIP", f"{clave}: literal {PARAM_DISPLAY:#010x}", "ELF no disponible")
            )
            continue
        for va_lit, esperado in literales:
            valor = struct.unpack_from("<I", elf, va_lit)[0]
            salida.append(
                (
                    "OK" if valor == esperado else "FALLO",
                    f"{clave}: literal@{va_lit:#x}",
                    f"{valor:#010x} {'=' if valor == esperado else '≠'} {esperado:#010x}",
                )
            )

    sca = datos["libScalarDaemon"]
    if sca is not None:
        va_evento, esperado_evento = EVENTO_DISPLAY
        evento = sca[va_evento : va_evento + len(esperado_evento) // 2].hex()
        salida.append(
            (
                "OK" if evento == esperado_evento else "FALLO",
                "evento display (0x0c, 0x2f)",
                f"{evento} {'=' if evento == esperado_evento else '≠'} {esperado_evento}",
            )
        )
    return salida


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Contrato estático del visor/EVF (G22 fila 14)"
    )
    p.add_argument("--libobj", type=Path, default=REF / "libObj.so")
    p.add_argument("--scalardaemon", type=Path, default=REF / "libScalarDaemon.so")
    p.add_argument(
        "-v", "--verbose", action="store_true", help="muestra también los OK"
    )
    args = p.parse_args(argv)
    salida = verifica(args.libobj, args.scalardaemon)
    for estado, nombre, detalle in salida:
        if estado == "OK" and not args.verbose:
            continue
        print(f"{estado:<5} {nombre}: {detalle}")
    cuenta = {e: sum(1 for s in salida if s[0] == e) for e in ("OK", "FALLO", "SKIP")}
    print(f"resumen: {cuenta['OK']} OK, {cuenta['FALLO']} FALLO, {cuenta['SKIP']} SKIP")
    if cuenta["FALLO"]:
        return 1
    return 2 if cuenta["OK"] == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
