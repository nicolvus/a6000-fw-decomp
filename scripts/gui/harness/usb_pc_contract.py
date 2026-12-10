"""G22 fila 12 — contrato offline de «conectarse a un PC» (almacenamiento masivo / MTP).

Lee, sin ejecutar nada, el `/usr` del firmware 3.21 y comprueba las piezas que la fila
necesita: las cuatro vistas USB que registra `viewUnified2.so`, sus puntos de entrada
reales en `viewUnified6.so`, la selección por el ajuste de Backup `0x107001F`, los estados
(layouts) de cada vista y los modelos `ModelUsb*`. Solo lectura: no arranca QEMU, no toca
la cámara y no escribe ficheros.

La segunda mitad de la fila es la acción que abre esas vistas: `DefRootView::ActionOpenUSB`
se registra en el árbol raíz con el id 3 y lee el Backup `0x107001F` para elegir vista. Los
dos controles `accion-usb-…` y `ruta-de-ejecucion-usb` fijan esos bytes: la vtable y el id
se derivan del RTTI y de los `movs`/`bl` del registro, no de números copiados a mano.

Uso:  python scripts/gui/harness/usb_pc_contract.py [--usr DIR] [--json]
Salida: 0 contrato cumplido · 1 algún control falla o el .so está truncado · 2 falta el
firmware (o argumentos de uso incorrectos, que argparse sale con 2).
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from elf_string_xrefs import sections, xrefs  # type: ignore[import-not-found]

RAIZ = Path(__file__).resolve().parents[3]
USR = (RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image"
       / "dev/nflasha15_unpacked_unpacked")
REQUERIDOS = ("lib/viewUnified2.so", "lib/viewUnified6.so", "lib/libObj.so")

# Nombre de vista en el registro de viewUnified2.so (orden del menú Ajustes → USB).
VISTAS = {"AUTO": "view/USBAUTO", "MASS": "view/USBMASSSTORAGE",
          "MTP": "view/USBMTP", "REMOTE": "view/USBREMOTEPC"}
# Lo que el registro nombra como biblioteca y punto de entrada de cada vista.
LANZADORES = {"AUTO": ("viewUsbAuto.so", "ViewUsbAutoToInstance"),
              "MASS": ("viewUsbMassStorage.so", "ViewUsbMassStorageToInstance"),
              "MTP": ("viewUsbMTP.so", "ViewUsbMTPToInstance"),
              "REMOTE": ("viewUsbRemotePc.so", "ViewUsbRemotePcToInstance")}
# Estados (clases Layout del grupo) que trae cada vista; las ausencias también cuentan.
ESTADOS = {"viewusbmassstorage": {"CHK_DEVICE", "CONNECTING", "CONNECTED_MASS", "PMH_USB",
                                 "USB_SUPPLY_DIALOG"},
           "viewusbmtp": {"CHK_DEVICE", "CONNECTING", "CONNECTED_MASS", "CONNECTED_MTP",
                          "PMH_USB", "USB_SUPPLY_DIALOG"},
           "viewusbauto": {"CHK_DEVICE", "CONNECTING", "CONNECTING_MASS", "CONNECTING_MTP",
                           "CONNECTED_MASS", "CONNECTED_MTP", "PMH_USB",
                           "USB_SUPPLY_DIALOG"},
           "viewusbremotepc": {"CONNECTING", "TIMEOUT"}}
MODELOS = ("ModelUsbAutoToInstance", "ModelUsbMassToInstance", "ModelUsbMtpToInstance",
           "ModelUsbPowerToInstance", "ModelUsbHostToInstance")
MODELOS_SO = ("modelUsbMass.so", "modelUsbMtp.so", "modelUsbAuto.so")
SELECTOR = 0x0107001F  # Backup que lee DefRootView::ActionOpenUSB
TAM_ENTRADA = 36       # bytes de cada View*ToInstance en 3.21
# Acción USB del árbol raíz (medida en viewUnified2.so de 3.21; ver docs/gui/g22-usb-pc-contrato.md).
ACCION: dict[str, Any] = {"rtti": "N11DefRootView13ActionOpenUSBE",   # nombre RTTI de la clase
          "lista_rtti": "13FirstViewExec",           # árbol raíz que la registra
          "id": 3,                                   # clave del registro (addAction)
          "vtable": 0x4510E8, "exec": 0x172CAD,      # tabla virtual y su ranura +0x8
          "ctor": 0x176794, "fabrica": 0x176AEE,     # ctor (vptr por GOT) y su fábrica
          "registro": 0x176ED6,                      # Initialize del árbol: id 0,1,2,3,…
          "adden": 0x176EFC, "adden_bl": 0x176EFE,   # `movs r2,#3` + `bl` a la fábrica
          "fab_ctor": 0x176B04, "fab_accion": 0x176B12,  # `bl` al ctor + `b.w` a addAction
          "addaction": 0xE5F44,                      # addAction@plt (veneer Thumb en -4)
          "lista_vtable": 0x4515C8, "lista_exec": 0x176589,  # vtable del árbol y su Exec
          "execaction": 0x1765B4,                    # `execAction(3)` dentro de ese Exec
          "dispatch": 0x176550}                      # DispatchEvent del árbol (solo ids 2 y 4)
LIBOBJ_TRAMPOLINE = 0xEABD0  # ActionBase::exec en libObj: si this+4 != NULL llama a vptr[+8]


class Estructura(Exception):
    """El .so está, pero no tiene la forma esperada (truncado o sin las secciones)."""


def cadenas(b: bytes) -> dict[str, int]:
    """Cadenas ASCII (>=4) con su VA: en estos .so .text/.rodata cumplen VA==offset."""
    return {m.group().decode(): m.start() for m in re.finditer(rb"[ -~]{4,}", b)}


def dynsym(b: bytes) -> list[tuple[str, int, int, int, int]]:
    """(nombre, VA, tamaño, tipo, shndx) de `.dynsym`; tipo 2 = FUNC."""
    s = sections(b)
    dyn, st = s[".dynsym"], s[".dynstr"]
    if not dyn[9]:
        raise Estructura("`.dynsym` sin tamaño de entrada")
    out = []
    for i in range(dyn[5] // dyn[9]):
        n, va, sz, info, _o, shn = struct.unpack_from("<IIIBBH", b, dyn[4] + i * dyn[9])
        if n:
            fin = b.index(b"\0", st[4] + n)
            out.append((b[st[4] + n:fin].decode(), va, sz, info & 0xF, shn))
    return out


def palabras(b: bytes, valor: int, desde: int, hasta: int) -> list[int]:
    """VAs donde aparece `valor` como palabra little-endian en [desde, hasta)."""
    desde, hasta = max(0, desde), min(hasta, len(b) - 4)
    return [o for o in range(desde, hasta, 2)
            if struct.unpack_from("<I", b, o)[0] == valor]


def cita(c: dict[str, int], nombre: str) -> str:
    """Evidencia de una cadena: VA, o aviso de que no está (nunca KeyError)."""
    return f"{nombre} @{c[nombre]:#x}" if nombre in c else f"{nombre} (falta)"


def refs(vu2: bytes, c2: dict[str, int], nombre: str) -> list[int]:
    """Sitios de código que cargan la cadena `nombre` (VA, `elf_string_xrefs`); [] si falta."""
    if nombre not in c2:
        return []
    return sorted(xrefs(vu2, {c2[nombre]})[c2[nombre]])


def tiene_estado(c6: dict[str, int], vista: str, estado: str) -> bool:
    """¿Existe la clase de layout `LayoutST_<estado>` de esa vista? (nombre RTTI)."""
    aguja = f"LayoutST_{estado}E"
    return any(aguja in n and vista in n for n in c6)


def va_a_off(b: bytes, va: int) -> int:
    """Offset de fichero de una VA (en estos .so el segmento RW va +0x8000 respecto al fichero)."""
    for s in sections(b).values():
        if s[5] and s[3] <= va < s[3] + s[5]:
            return s[4] + va - s[3]
    raise Estructura(f"VA {va:#x} fuera de sección")


def off_a_va(b: bytes, off: int) -> int:
    """VA de un offset de fichero (inversa de `va_a_off`)."""
    for s in sections(b).values():
        if s[5] and s[4] <= off < s[4] + s[5]:
            return s[3] + off - s[4]
    return off


def palabra_en(b: bytes, va: int) -> int:
    """Palabra little-endian en esa VA."""
    return struct.unpack_from("<I", b, va_a_off(b, va))[0]


def sitios(b: bytes, valor: int, seccion: str = ".data.rel.ro") -> list[int]:
    """VAs (palabras 4-alineadas) donde aparece `valor` dentro de esa sección."""
    s = sections(b)[seccion]
    return [off_a_va(b, o) for o in range(s[4], s[4] + s[5] - 4, 4)
            if struct.unpack_from("<I", b, o)[0] == valor]


def vtable_de(b: bytes, rtti: str) -> tuple[int, int]:
    """(typeinfo, vptr) de la clase con ese nombre RTTI, leídos de los bytes.

    nombre en .rodata → su único puntero (campo `name` del typeinfo) → typeinfo → único
    puntero a él en `.data.rel.ro`, que es la ranura anterior al primer método virtual.
    """
    va = b.find(rtti.encode() + b"\0")
    if va < 0:
        raise Estructura(f"falta el RTTI {rtti}")
    campo = sitios(b, va)
    if len(campo) != 1:
        raise Estructura(f"{rtti}: {len(campo)} punteros al nombre (se espera 1)")
    ti = campo[0] - 4
    vt = [a + 4 for a in sitios(b, ti)]
    if len(vt) != 1:
        raise Estructura(f"{rtti}: {len(vt)} tablas virtuales (se espera 1)")
    return ti, vt[0]


def rama(b: bytes, va: int) -> int:
    """Destino de un `bl`/`blx`/`b.w` Thumb de 32 bits (T1/T2/T4) en esa VA."""
    h0, h1 = struct.unpack_from("<HH", b, va_a_off(b, va))
    if h0 & 0xF800 != 0xF000:
        raise Estructura(f"{va:#x}: no es una rama de 32 bits")
    s, imm10, j1, j2, imm11 = (h0 >> 10) & 1, h0 & 0x3FF, (h1 >> 13) & 1, (h1 >> 11) & 1, h1 & 0x7FF
    off = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | (imm10 << 12) | (imm11 << 1)
    if s:
        off -= 1 << 25
    return (va + 4 + off) & 0xFFFFFFFF


def vptr_del_ctor(b: bytes, blx: int) -> int:
    """vptr que instala el ctor de una acción, leído del propio ctor.

    Forma medida (3.21): `ldr r4,[pc,#a]` (blx−4) / `blx ActionBase::C2` / `ldr r3,[pc,#c]`
    (blx+4) / `add r4,pc` (blx+6) / `ldr r3,[r4,r3]` / `adds r3,#8` / `str r3,[r5]`, así que
    el vptr es `*(GOT) + 8` con GOT = palabra(a) + pc(add) + palabra(c). Sin ejecutar nada.
    """
    a = struct.unpack_from("<H", b, va_a_off(b, blx - 4))[0] & 0xFF
    pool = ((blx & ~3) + a * 4) & 0xFFFFFFFF          # el literal va 4-alineado desde el `ldr`
    r4 = (palabra_en(b, pool) + blx + 10) & 0xFFFFFFFF  # `add r4,pc`: pc = dirección + 4
    return (palabra_en(b, (r4 + palabra_en(b, pool + 4)) & 0xFFFFFFFF) + 8) & 0xFFFFFFFF


def _contrato(usr: Path) -> dict[str, dict]:
    vu2 = (usr / "lib/viewUnified2.so").read_bytes()
    vu6 = (usr / "lib/viewUnified6.so").read_bytes()
    obj = (usr / "lib/libObj.so").read_bytes()
    c2, c6, co = cadenas(vu2), cadenas(vu6), cadenas(obj)
    sym6 = {n: (va, sz, t) for n, va, sz, t, shn in dynsym(vu6) if shn}
    c: dict[str, dict] = {}

    falta = [n for n in VISTAS.values() if n not in c2]
    c["registro-de-vistas"] = {
        "ok": not falta,
        "evidencia": " / ".join(cita(c2, n) for n in VISTAS.values())
        + (f" · faltan {falta}" if falta else "")}

    pares = [p for par in LANZADORES.values() for p in par]
    falta = [p for p in pares if p not in c2]
    ejemplo = (f" · {cita(c2, 'viewUsbMassStorage.so')}"
               f" + {cita(c2, 'ViewUsbMassStorageToInstance')}")
    c["lanzadores-en-el-registro"] = {
        "ok": not falta,
        "evidencia": f"{len(pares) - len(falta)}/{len(pares)} cadenas"
        + (f" · faltan {falta}" if falta else ejemplo)}

    entradas = {k: sym6.get(p[1]) for k, p in LANZADORES.items()}
    malas = [k for k, v in entradas.items() if not v or v[2] != 2 or v[1] != TAM_ENTRADA]
    c["entradas-reales-en-viewUnified6"] = {
        "ok": not malas,
        "evidencia": " / ".join(f"{LANZADORES[k][1]} "
                                + (f"@{v[0]:#x} {v[1]}B" if v else "(no exportada)")
                                for k, v in entradas.items())
        + (f" · mal {malas}" if malas else "")}

    en_disco = [p[0] for p in LANZADORES.values() if (usr / "lib" / p[0]).exists()]
    en_disco += [n for n in MODELOS_SO if (usr / "lib" / n).exists()]
    c["lanzadores-sin-fichero"] = {
        "ok": not en_disco,
        "evidencia": "ninguno de los 7 nombres del registro existe en lib/ ⇒ el registro no "
                     "apunta a ficheros (resolución por símbolo: INFERENCIA)"
        if not en_disco else f"aparecen {en_disco}"}

    refs_por_vista = {k: [a for a in refs(vu2, c2, n) if a < 0x180000]
                      for k, n in VISTAS.items()}
    sitio = sorted(a for v in refs_por_vista.values() for a in v)
    span = (sitio[0], sitio[-1]) if sitio else (0, 0)
    ida = palabras(vu2, SELECTOR, span[0] - 0x40, span[1] + 0x40) if sitio else []
    c["seleccion-por-backup"] = {
        "ok": len(sitio) == 4 and span[1] - span[0] <= 0x60 and bool(ida),
        "evidencia": f"{len(sitio)} nombres referidos"
        + (f" en {span[0]:#x}..{span[1]:#x} ({span[1] - span[0]:#x} B)" if sitio else "")
        + f" · Backup {SELECTOR:#x} en "
        + (", ".join(f"{a:#x}" for a in ida) if ida else "(no encontrado)")}

    faltan = {k: [s for s in ESTADOS[k] if not tiene_estado(c6, k, s)] for k in ESTADOS}
    c["estados-de-cada-vista"] = {
        "ok": not any(faltan.values()),
        "evidencia": "; ".join(f"{k}: {len(ESTADOS[k])} estados"
                               + (f" faltan {v}" if v else "") for k, v in faltan.items())}

    mpr = all(s in co for s in ("_ZN5MprIf7USBExitEm", "_ZN5MprIf8USBEntryEm",
                                "_ZN5MprIf12USBHostEntryEm"))
    c["modelos-usb-en-libObj"] = {
        "ok": all(m in co for m in MODELOS) and mpr,
        "evidencia": f"{sum(m in co for m in MODELOS)}/{len(MODELOS)} ModelUsb*ToInstance"
        + (" · MprIf::USBEntry/USBExit/USBHostEntry" if mpr else " · falta MprIf::USB*")}

    nodos = ("cmnViewSettingNodeRootSetupUSBConnection", "cmnViewSettingNodeRootUSBSupply",
             "cmnViewSettingNodeRootSetupUSBLunSetting")
    c["ajustes-usb-de-la-ui"] = {
        "ok": all(n in c2 for n in nodos),
        "evidencia": f"{sum(n in c2 for n in nodos)}/3 nodos de ajuste en viewUnified2.so"}

    # --- la acción que abre las vistas: DefRootView::ActionOpenUSB, registrada con el id 3 ---
    ti_acc, vt = vtable_de(vu2, ACCION["rtti"])
    _, vt_lista = vtable_de(vu2, ACCION["lista_rtti"])
    ejec = palabra_en(vu2, vt + 8)                      # ranura +0x8 = exec (ActionBase+0xeabd0)
    id_reg = struct.unpack_from("<H", vu2, va_a_off(vu2, ACCION["adden"]))[0] & 0xFF
    clase_ctor = vptr_del_ctor(vu2, ACCION["ctor"] + 8)  # el ctor llama a ActionBase::C2 en +8
    fab = rama(vu2, ACCION["adden_bl"])
    ok_accion = (vt == ACCION["vtable"] and ejec == ACCION["exec"]
                 and id_reg == ACCION["id"] and fab == ACCION["fabrica"]
                 and rama(vu2, ACCION["fab_ctor"]) == ACCION["ctor"]
                 and rama(vu2, ACCION["fab_accion"]) == ACCION["addaction"] - 4
                 and clase_ctor == ACCION["vtable"])
    c["accion-usb-en-el-arbol-raiz"] = {
        "ok": ok_accion,
        "evidencia": f"ActionOpenUSB vtable {vt:#x} (RTTI {ACCION['rtti']} → typeinfo {ti_acc:#x}), "
                     f"exec {ejec:#x} · registro {ACCION['registro']:#x}: `movs r2,#{id_reg}` → "
                     f"fábrica {fab:#x} → `bl` ctor {ACCION['ctor']:#x} (vptr {clase_ctor:#x}) + "
                     f"`b.w` addAction@plt {ACCION['addaction']:#x} ⇒ id {ACCION['id']}"}

    exec_l = palabra_en(vu2, vt_lista + 12)             # `Exec` del árbol = ranura +0xc
    inmediato = struct.unpack_from("<H", vu2, va_a_off(vu2, ACCION["execaction"]))[0]
    llamada = rama(vu2, ACCION["execaction"] + 2) & ~3
    plt = sections(vu2)[".plt"]
    en_plt = plt[3] <= llamada < plt[3] + plt[5]
    disp = struct.unpack_from("<HHHHHH", vu2, va_a_off(vu2, ACCION["dispatch"]))
    tramp = struct.unpack_from("<HH", obj, va_a_off(obj, LIBOBJ_TRAMPOLINE) + 8)
    ok_ruta = (exec_l == ACCION["lista_exec"] and inmediato == 0x2103 and en_plt
               and disp[0] == 0x2902 and disp[4] == 0x2904 and tramp == (0x6803, 0x689B))
    c["ruta-de-ejecucion-usb"] = {
        "ok": ok_ruta,
        "evidencia": f"«{ACCION['lista_rtti']}» (vtable {vt_lista:#x}, Exec {exec_l:#x}) ejecuta el id "
                     f"{ACCION['id']} con `movs r1,#{inmediato & 0xFF}`+`blx` {llamada:#x} en "
                     f"{ACCION['execaction']:#x}; libObj+{LIBOBJ_TRAMPOLINE:#x} llama a la ranura +0x8 de la "
                     f"acción · DispatchEvent {ACCION['dispatch']:#x} solo distingue los ids 2 y 4 ⇒ "
                     f"DispatchEvent({ACCION['id']}) no ejecuta la acción · el Backup {SELECTOR:#x} lo elige "
                     f"dentro del exec ({ACCION['exec']:#x})"}
    return c


def contrato(usr: Path) -> dict[str, dict]:
    """Los controles del contrato: {nombre: {"ok": bool, "evidencia": str}}.

    Un .so truncado o sin las secciones esperadas no revienta: se traduce a `Estructura`.
    """
    try:
        return _contrato(usr)
    except Estructura:
        raise
    except (struct.error, ValueError, IndexError, KeyError, OSError) as e:
        raise Estructura(f"{type(e).__name__}: {e}") from e


def informe(c: dict[str, dict]) -> str:
    return "\n".join(f"{'OK  ' if v['ok'] else 'FALLA'} {k}: {v['evidencia']}"
                     for k, v in c.items())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--usr", type=Path, default=USR,
                    help="árbol /usr extraído del firmware (por defecto, 3.21 del repo)")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    args = ap.parse_args(argv)

    falta = [r for r in REQUERIDOS if not (args.usr / r).is_file()]
    if falta:
        print(f"falta el firmware en {args.usr}: {falta}", file=sys.stderr)
        return 2
    try:
        c = contrato(args.usr)
    except Estructura as e:
        print(f"estructura del .so no válida: {e}", file=sys.stderr)
        return 1
    print(json.dumps(c, indent=1, ensure_ascii=False) if args.json else informe(c))
    return 0 if all(v["ok"] for v in c.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
