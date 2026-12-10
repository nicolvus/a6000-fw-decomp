#!/usr/bin/env python3
# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
"""Barrido de la imagen completa por el respondedor de `(0x3100, 0x753F)` (Focus Bracket, CMP `0x66DE94`).

Recorre TODOS los ficheros de las imágenes que hay en disco (paquete 3.21 y paquetes 4.34/4.35 descomprimidos,
`av-cam.bin`, `im.elf`, todo el `/usr`, los módulos de `nflasha3`, `nflasha7`/`nflasha16` de recursos, el cuerpo del
actualizador y las copias de otros modelos) y busca, binario a binario:

(a) la constante `0x753F` y la `0x3100` en **todas** sus formas: `movw`/`movt` (T3), inmediata modificada
    (`mov.w`/`orr.w`/…, `thumb_expand_imm`) y el patrón literal `3f 75` / `00 31` (pools y tablas) a cualquier
    alineación; con contexto de instrucción y símbolo contenedor;
(b) los sitios que construyen un mensaje con id `0x9502` **y** valor `0xF000` (`movw #0x9502` + `movw`/`mov.w
    #0xf000` en la misma ventana, con las llamadas de la ventana y sus símbolos) = patrón `AddParam(0x9502,0xf000)`;
(c) las tablas de despacho/suscripción por id: apariciones de `3f 75`/`00 31` en secciones **no** ejecutables,
    que es donde viven las listas de ids (fuera del `/usr` se listan una a una).

Sin dependencias fuera de numpy/capstone/pyelftools. Solo lectura: no toca la cámara ni el paquete.

Uso:
    barrido.py --manifiesto salida.json     # escribe el barrido completo
    barrido.py --manifiesto salida.json --resumen
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
FW = "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev"

# Las cuatro constantes y qué significa cada una en este problema.
CONSTANTES = {0x753F: "id_753f", 0x3100: "cat_3100", 0x9502: "res_9502", 0xF000: "ok_f000"}
# Base VA de los binarios planos cuyo mapa ya está fijado en el proyecto (`scripts/rea_tanda20261212/dz.py`).
BASES = {"av-cam.bin": 0x43541000, "av-cam-a6300.bin": 0x43541000, "av-cam-a7s.bin": 0x43541000}

# Grupos: (nombre, raíz, patrón de inclusión, nota). El orden fija la precedencia del grupo en el informe.
GRUPOS = [
    ("usr-321", FW + "/nflasha15_unpacked_unpacked", None, "partición /usr de la 3.21 de Sony (paquete oficial)"),
    ("part-321", FW + "/nflasha3_unpacked_unpacked", None, "partición de arranque/cámara de la 3.21 (av-cam, vmlinux, initrd, sabin)"),
    ("root-321", FW + "/nflasha7_unpacked_unpacked", None, "partición raíz de la 3.21 (busybox y utilidades)"),
    ("android-321", FW + "/nflasha16_unpacked_unpacked", None, "partición Android de la 3.21 (recursos)"),
    ("appli-321", "firmware/extracted/fw321/firmware.tar_unpacked/0800_appli", None, "recursos del paquete (lente, facedmy, init_bk)"),
    ("updater", "firmware/extracted/fw321/updater.img_unpacked", None, "cuerpo del actualizador del paquete 3.21"),
    ("usr-434", "build/rea753f/v434/nflasha15_unpacked", None, "partición /usr del paquete 4.34 descomprimido"),
    ("cam-434", "build/rea753f/v434/nflasha3_unpacked", None, "partición de cámara del paquete 4.34 descomprimido"),
    ("usr-435", "build/rea753f/v435/nflasha15_unpacked", None, "partición /usr del paquete 4.35 descomprimido"),
    ("cam-435", "build/rea753f/v435/nflasha3_unpacked", None, "partición de cámara del paquete 4.35 descomprimido"),
    ("cfw-435", "build/cfw435/stage/files", None, "los 6 .so que el CFW 4.35 sustituye en /usr/lib"),
    ("cfw-435pp", "build/cfw435/stage/pp", None, "los mismos 6 .so de la imagen pp"),
    ("avcam-input", "analysis/rea-independent/input", None, "los av-cam.bin de trabajo"),
    ("ref-a7s", "firmware/extracted/a7s-fw320/payload/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked", None, "otro modelo (referencia)"),
    ("ref-a6300", "firmware/extracted/a6300-fw201/payload/firmware.tar_unpacked/0700_part_image/dev", None, "otro modelo (referencia)"),
]
# Contenedores/cifrados: se barren descomprimidos, no comprimidos (se declaran en el informe). Las particiones
# TPZL y sus imágenes ext2/FAT se barren como árbol de ficheros ya extraído, que es su contenido.
CONTENEDOR = re.compile(r"(\.apk|\.jar|\.zip|\.gz|\.xz|\.bz2|\.lz4|\.jpg|\.jpeg|\.png|\.mp4|\.dmg|\.exe|"
                        r"\.uxc\.gz|^nflasha\d+$|^nflasha\d+_unpacked$)$", re.IGNORECASE)
MAGIAS_COMPRIMIDAS = {b"TPZL": "TPZL (partición comprimida)", b"\x1f\x8b": "gzip", b"\xfd7zXZ": "xz",
                      b"BZh": "bzip2", b"PK\x03\x04": "zip"}


def patron_movw(imm: int) -> bytes:
    imm4, i, imm3, imm8 = (imm >> 12) & 0xF, (imm >> 11) & 1, (imm >> 8) & 7, imm & 0xFF
    return ((0xF240 | (i << 10) | imm4).to_bytes(2, "little")
            + ((imm3 << 12) | imm8).to_bytes(2, "little"))


def patron_movt(imm: int) -> bytes:
    imm4, i, imm3, imm8 = (imm >> 12) & 0xF, (imm >> 11) & 1, (imm >> 8) & 7, imm & 0xFF
    return ((0xF2C0 | (i << 10) | imm4).to_bytes(2, "little")
            + ((imm3 << 12) | imm8).to_bytes(2, "little"))


def expand_imm12(v: int) -> int:
    """`ThumbExpandImm_C` (ARM ARM A5.3.2) para las 4096 inmediatas de 12 bits."""
    if (v >> 10) == 0:
        caso = (v >> 8) & 3
        imm8 = v & 0xFF
        if caso == 0:
            return imm8
        if imm8 == 0:
            return None
        if caso == 1:
            return (imm8 << 16) | imm8
        if caso == 2:
            return (imm8 << 24) | (imm8 << 8)
        return (imm8 << 24) | (imm8 << 16) | (imm8 << 8) | imm8
    sin_rotar = 0x80 | (v & 0x7F)
    return ((sin_rotar >> (v >> 7)) | (sin_rotar << (32 - (v >> 7)))) & 0xFFFFFFFF


OPCODES = {0x0: "AND", 0x1: "BIC", 0x2: "MOV", 0x3: "MVN", 0x4: "EOR", 0x6: "PKH", 0x8: "ADD",
           0xA: "ADC", 0xB: "SBC", 0xD: "SUB", 0xE: "RSB"}
IMM12 = {c: {v for v in range(4096) if expand_imm12(v) == c} for c in CONSTANTES}


@dataclass
class Bin:
    path: Path
    rel: str
    data: bytes
    secciones: list = field(default_factory=list)   # (name, va, off, size, exec)
    syms: list = field(default_factory=list)        # (va, name) ordenado
    va_de_off: object = None
    nota: str = ""
    sha: str = ""

    def va(self, off: int):
        for n, a, o, sz, ex in self.secciones:
            if o <= off < o + sz:
                return a + (off - o), n, ex
        return None, None, None

    def simbolo(self, va: int):
        if not self.syms:
            return None
        i = bisect.bisect_right(self.syms, (va, chr(0x10FFFF))) - 1
        return self.syms[i][1] if i >= 0 else None


def carga(p: Path, rel: str) -> Bin:
    data = p.read_bytes()
    b = Bin(path=p, rel=rel, data=data, sha=hashlib.sha256(data).hexdigest())
    if data[:4] == b"\x7fELF":
        try:
            f = ELFFile(p.open("rb"))
        except Exception as e:  # noqa: BLE001
            b.nota = f"ELF ilegible: {e}"
            return b
        for s in f.iter_sections():
            if s["sh_size"] and s["sh_offset"]:
                b.secciones.append((s.name, s["sh_addr"], s["sh_offset"], s["sh_size"], bool(s["sh_flags"] & 0x4)))
        st = f.get_section_by_name(".symtab")
        if st:
            b.syms = sorted((s["st_value"], s.name) for s in st.iter_symbols() if s["st_value"])
    elif p.name in BASES:
        b.secciones = [("", BASES[p.name], 0, len(data), True)]
        b.nota = f"binario plano, mapa offset = VA − 0x{BASES[p.name]:08X}"
    return b


def barre(b: Bin, ventana_9502: int = 0x60) -> dict:
    """Todas las apariciones de las cuatro constantes y las ventanas de `0x9502`."""
    n = len(b.data)
    u16 = np.frombuffer(b.data[: n - (n & 1)], dtype="<u2")
    hw1, hw2 = u16[:-1], u16[1:]
    apariciones: dict = {hex(c): {"movw": [], "movt": [], "inm": [], "lit16": [], "lit32": []} for c in CONSTANTES}

    # --- movw / movt (T3): imm16 exacto, cualquier Rd
    for c in CONSTANTES:
        for nombre, fn, fijo in (("movw", patron_movw, 0xF240), ("movt", patron_movt, 0xF2C0)):
            imm4, i, imm3, imm8 = (c >> 12) & 0xF, (c >> 11) & 1, (c >> 8) & 7, c & 0xFF
            # hw1 entero fijo (Rd vive en hw2); en hw2 solo imm3 (bits 14-12) e imm8 (bits 7-0) son fijos.
            m = (hw1 == (fijo | (i << 10) | imm4)) & ((hw2 & 0xF0FF) == ((imm3 << 12) | imm8))
            for k in np.nonzero(m)[0]:
                apariciones[hex(c)][nombre].append(int(k) * 2)

    # --- inmediata modificada (familia data-processing): imm12 → valor
    fam = ((hw1 & 0xFA00) == 0xF000) & ((hw1 & 0x0200) == 0)
    if fam.any():
        imm12 = (((hw1 & 0x0400) >> 10) << 11) | (((hw2 >> 12) & 7) << 8) | (hw2 & 0xFF)
        tabla = np.zeros(4096, dtype=np.int64)
        for c, vals in IMM12.items():
            for v in vals:
                tabla[v] = c
        m = fam & (tabla[imm12] != 0)
        for k in np.nonzero(m)[0]:
            h1 = int(hw1[k])
            apariciones[hex(int(tabla[imm12[k]]))]["inm"].append((int(k) * 2, OPCODES.get((h1 >> 5) & 0xF, "op%X" % ((h1 >> 5) & 0xF)),
                                                                  bool((h1 >> 4) & 1), h1 & 0xF))

    # --- literales: `3f 75` / `00 31` a cualquier alineación, y la palabra de 32 bits
    for c in CONSTANTES:
        le16 = c.to_bytes(2, "little")
        pos = b.data.find(le16)
        while pos >= 0:
            apariciones[hex(c)]["lit16"].append(pos)
            pos = b.data.find(le16, pos + 1)
        le32 = c.to_bytes(4, "little")
        pos = b.data.find(le32)
        while pos >= 0:
            apariciones[hex(c)]["lit32"].append(pos)
            pos = b.data.find(le32, pos + 1)

    # --- (c) pares categoría+id a menos de 8 B: firma de tabla de despacho/suscripción
    pares = []
    a31 = apariciones[hex(0x3100)]["lit16"]
    a75 = apariciones[hex(0x753F)]["lit16"]
    for x in a31:
        for y in a75:
            if abs(x - y) <= 8:
                pares.append({"off_3100": x, "off_753f": y})
                break

    # --- enriquecido: sección, VA, símbolo y contexto de instrucción
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    detalle = []
    for c in CONSTANTES:
        for forma, offs in apariciones[hex(c)].items():
            if forma in ("lit16", "lit32") and (c in (0xF000, 0x9502) or len(offs) > 64):
                continue  # coincidencia de bytes en datos: se cuenta, no se lista (ruido de fondo)
            por_off = {o[0]: o for o in offs if isinstance(o, tuple)}
            for off in sorted({o[0] if isinstance(o, tuple) else o for o in offs}):
                extra = por_off.get(off)
                va, sec, ex = b.va(off)
                if sec is None:
                    continue
                fila = {"const": hex(c), "forma": forma, "off": off, "va": None if va is None else va,
                        "sec": sec, "exec": bool(ex), "sim": b.simbolo(va) if va is not None else None,
                        "bytes": b.data[off:off + 4].hex()}
                if extra:
                    fila["mn"] = extra[1] + ("s" if extra[2] else "") if extra[1] != "MOV" else "MOV"
                    fila["op"] = extra[1]
                    fila["S"] = extra[2]
                    fila["Rn"] = extra[3]
                if ex and va is not None:
                    ini = max(0, off - 8)
                    ctx = []
                    for i in md.disasm(b.data[ini:off + 20], va - (off - ini)):
                        if abs(i.address - va) <= 10:
                            ctx.append(f"{i.address:08x} {i.bytes.hex():<10s} {i.mnemonic} {i.op_str}")
                    fila["ctx"] = ctx
                detalle.append(fila)

    # --- (b) ventanas de 0x9502: qué valor de resultado y qué llamadas
    ventanas, todas = [], 0
    for off in sorted({o[0] if isinstance(o, tuple) else o for o in apariciones[hex(0x9502)]["movw"]}):
        todas += 1
        va, sec, ex = b.va(off)
        if sec is None or not ex or va is None:
            continue
        ini, fin = max(0, off - 0x40), min(n, off + ventana_9502)
        f000 = []
        for forma in ("movw", "movt", "inm"):
            for o in apariciones[hex(0xF000)][forma]:
                off_o = o[0] if isinstance(o, tuple) else o
                construye = forma in ("movw", "movt") or (o[1] == "MOV" and o[3] == 0xF)
                if construye and ini <= off_o < fin:
                    f000.append(off_o)
        llamadas = []
        for i in md.disasm(b.data[ini:fin], va - (off - ini)):
            if i.mnemonic in ("bl", "blx", "b"):
                inmediato = i.op_str.split("#")[-1] if "#" in i.op_str else ""
                if inmediato.startswith("0x"):
                    destino = int(inmediato, 16)
                    llamadas.append({"va": i.address, "mn": i.mnemonic, "dst": destino,
                                     "sim": b.simbolo(destino), "bytes": i.bytes.hex()})
        ventanas.append({"off": off, "va": va, "sec": sec, "sim": b.simbolo(va),
                         "f000_en_ventana": [{"off": o, "bytes": b.data[o:o + 4].hex()} for o in sorted(f000)],
                         "llamadas": llamadas,
                         "ctx": [f"{i.address:08x} {i.bytes.hex():<10s} {i.mnemonic} {i.op_str}"
                                 for i in md.disasm(b.data[ini:min(fin, off + 0x30)], va - (off - ini))]})

    resumen = {c: {f: len(v) for f, v in d.items()} for c, d in apariciones.items()}
    return {"resumen": resumen, "detalle": detalle, "ventanas_9502": ventanas, "ventanas_total": todas,
            "pares_3100_753f": pares}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", default=str(ROOT / "build/rea753f/barrido.json"))
    ap.add_argument("--resumen", action="store_true")
    a = ap.parse_args()
    ficheros, saltados = [], []
    for grupo, raiz, _pat, nota in GRUPOS:
        base = ROOT / raiz
        if not base.exists():
            saltados.append({"grupo": grupo, "raiz": raiz, "motivo": "no existe en disco"})
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            if CONTENEDOR.search(p.name):
                saltados.append({"grupo": grupo, "rel": str(p.relative_to(ROOT)), "motivo": "contenedor comprimido (se barre su extracción)"})
                continue
            with p.open("rb") as fh:
                cab = fh.read(6)
            if cab[:4] in MAGIAS_COMPRIMIDAS:
                saltados.append({"grupo": grupo, "rel": str(p.relative_to(ROOT)),
                                 "motivo": "comprimido " + MAGIAS_COMPRIMIDAS[cab[:4]] + " (se barre su extracción)"})
                continue
            ficheros.append((grupo, p))
    por_sha: dict = {}
    for grupo, p in ficheros:
        try:
            b = carga(p, str(p.relative_to(ROOT)))
        except Exception as e:  # noqa: BLE001
            saltados.append({"grupo": grupo, "rel": str(p.relative_to(ROOT)), "motivo": f"ilegible: {e}"})
            continue
        r = barre(b)
        clave = b.sha
        if clave not in por_sha:
            por_sha[clave] = {"sha256": clave, "bytes": len(b.data), "elf": b.data[:4] == b"\x7fELF",
                              "nota": b.nota, "grupos": [], "rutas": [], "resumen": r["resumen"],
                              "detalle": r["detalle"], "ventanas_9502": r["ventanas_9502"],
                              "pares_3100_753f": r["pares_3100_753f"], "ventanas_total": r["ventanas_total"]}
        por_sha[clave]["grupos"].append(grupo)
        por_sha[clave]["rutas"].append(b.rel)
    salida = {"grupos": [{"nombre": g, "raiz": r, "nota": n} for g, r, _p, n in GRUPOS],
              "saltados": saltados, "binarios": list(por_sha.values()),
              "ficheros_barridos": len(ficheros), "unicos": len(por_sha),
              "bytes_barridos": sum(v["bytes"] for v in por_sha.values())}
    Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
    Path(a.salida).write_text(json.dumps(salida, indent=1))
    if a.resumen:
        print(json.dumps({"ficheros_barridos": salida["ficheros_barridos"], "unicos": salida["unicos"],
                          "bytes_barridos": salida["bytes_barridos"], "saltados": len(saltados)}, indent=1))


main()
