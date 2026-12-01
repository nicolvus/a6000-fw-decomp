"""Auditoría estática completa de la WBI (nflasha5) de un paquete contra los ficheros del mismo paquete.

Uso (raíz del repo): .venv/bin/python scripts/wbi/audita_wbi.py PAQUETE [--volcado NFLASHA5] [--referencia PAQUETE] [--json SALIDA]
PAQUETE es un .dat (se descifra con el arnés) o un directorio de miembros del tar (p. ej. el 3.21 de Sony
extraído en firmware/extracted/fw321/firmware.tar_unpacked). Con --volcado compara una WBI sellada por la cámara
con los ficheros del paquete que la generó. Solo lee ficheros del PC.

Reconstruye el sistema guardado en la instantánea y lo compara byte a byte con lo que el paquete instala:
  - cabecera y escalera de Loader3, estado de fábrica (upm, memclr, wbimem), montajes;
  - kernel: páginas de vmlinux.bin (FAT de nflasha3) frente a la RAM en 0x40038000, con desensamblado de las
    páginas que difieren;
  - módulos: .text de cada .ko de /usr/kmod frente a su copia en la zona de módulos, descontando las palabras
    que reubica el cargador (.rel.text);
  - procesos: todas las tareas del kernel; para cada proceso, cada página presente de cada mapeo de fichero
    frente al fichero del paquete en su ruta absoluta (/ = nflasha7, /usr = nflasha15, /android/system =
    nflasha16, /system = nflasha3). Una página de solo lectura distinta es un fallo: el kernel la reutiliza
    al reanudar sin volver a leerla de la flash.
Mientras audita, cada paquete genera también las comprobaciones de verificación y regresión del arnés: el registro de
arranque (0x834C0000), el anillo klog (0x834E0000), la firma de todas las páginas de la DDR, `.data`/`.bss` de cada
módulo, el contexto de CPU y la palabra `enable[5]` de `gic_save`. `--veredicto` los reúne en una matriz de las cinco
versiones del repo (4.11, 4.13, 4.16, 4.19, 4.20) contra lo medido en la cámara y, si se le da `--emulador`, contra la
misma versión arrancada en el emulador, y comprueba que la pila de `scripts/emu/maquina` aplica en el orden de su
`orden.txt` (todo `*.patch` tiene que estar listado). Comando único del criterio 3:

    audita_wbi.py --veredicto [--emulador CARPETA] [--versiones 4.11,4.20] [--json SALIDA]

sale con 0 solo si no queda ninguna diferencia sin explicar (`--esperadas` añade las ya explicadas) y la pila aplica
entera; 1 si queda alguna casilla en `DIF` o un parche no está listado / no aplica; 2 si no se pudo auditar.
`--captura-emulador NAND --json CARPETA --segundos N` deja la contraparte del emulador para `--emulador`.
Con --referencia audita también otra WBI (Sony) y lista lo que solo aparece en una de las dos; con --base-411 la
referencia es la base de los CFW (el 4.11 con la WBI1 que selló la cámara).
Sale con 1 si hay páginas de solo lectura, kernel o módulos distintos, ficheros ausentes o checks de fábrica fallidos.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import io

import capstone
from e25_27.fatimg import Fat16
from e25_27.tpzl import TpzlImage
from elf_wbi import Elf
from elf_wbi import esperado as elf_esperado
from elftools.elf.elffile import ELFFile
from escalera import entradas, valida_loader3
from hilos_wbi import Kernel, hilo, mide_files, mide_pid
from logs_ram import zona
from montajes import dpath, mounts
from snapram import Missing, Ram
from verifica_captura import comprueba

PD = "0700_part_image/dev/"
VOLUMENES = {"/": "nflasha7", "/usr": "nflasha15", "/android/system": "nflasha16", "/system": "nflasha3"}
KERNEL_VA = 0x40038000  # vmlinux.bin se carga en PA 0x80038000; PAGE_OFFSET 0x40000000 = PA 0x80000000
# Desplazamientos del kernel 3.0 de la A6000, medidos en esta instantánea (ver informe).
T_TASKS, T_THREAD_GROUP, T_COMM, T_MM = 0xB0, 0x15C, 0x1E8, 0xCC
MM_PGD = 0x24
V_START, V_END, V_NEXT, V_FLAGS, V_PGOFF, V_FILE = 4, 8, 0xC, 0x18, 0x48, 0x4C
F_MNT, F_DENTRY = 8, 0xC
VM_WRITE, VM_EXEC = 0x2, 0x4
MAX_DIFS = 4  # páginas distintas desensambladas por fichero


# ---------------------------------------------------------------- paquete
def miembros(origen: Path, tmp: Path) -> tuple[dict[str, bytes], str]:
    if origen.is_dir():
        nombres = [PD + v for v in ("nflasha3", "nflasha5", "nflasha7", "nflasha15", "nflasha16")]
        return {n: (origen / n).read_bytes() for n in nombres if (origen / n).is_file()}, origen.name
    from gui.harness.audita_cfw import etapa_contenedor
    checks: list[dict] = []
    cont = etapa_contenedor(origen.resolve(), checks, tmp)
    malos = [c["id"] for c in checks if c["ok"] is False]
    if malos or "miembros" not in cont:
        raise ValueError(f"contenedor inválido: {malos}")
    return cont["miembros"], f"DAT {cont['version']}"


class Volumen:
    """Ficheros de una partición del paquete (TPZL → ext2 vía debugfs, o FAT con mtools)."""

    def __init__(self, nombre: str, datos: bytes, tmp: Path):
        img = TpzlImage.parse(datos).decompressed()
        self.dir = tmp / nombre
        self.dir.mkdir()
        f = tmp / f"{nombre}.img"
        f.write_bytes(img)
        if img[0x438:0x43A] == b"\x53\xef":
            subprocess.run(["debugfs", "-R", f"rdump / {self.dir}", str(f)], capture_output=True, check=True)
        else:
            subprocess.run(["mcopy", "-s", "-n", "-i", str(f), "::/*", str(self.dir)], capture_output=True, check=True)
        self.fat = None if img[0x438:0x43A] == b"\x53\xef" else Fat16.parse(img)
        f.unlink()

    def lee(self, rel: str) -> bytes | None:
        p = self.dir / rel.lstrip("/")
        if p.is_file() and not p.is_symlink():
            return p.read_bytes()
        if self.fat is not None and "/" not in rel.strip("/"):
            with contextlib.suppress(Exception):
                return self.fat.read(rel.strip("/"))
        return None


class Ficheros:
    def __init__(self, ms: dict[str, bytes], tmp: Path):
        self.raiz = tmp
        self.vol = {mp: Volumen(n, ms[PD + n], tmp) for mp, n in VOLUMENES.items() if PD + n in ms}
        self.cache: dict[str, bytes | None] = {}

    def initrd_kmod(self) -> list[Path]:
        """Módulos del initrd.img de /system (ext2), donde Loader3/linuxrc cargan los de arranque."""
        img = self.lee("/system/initrd.img")
        if not img:
            return []
        d = self.raiz / "initrd"
        if not d.exists():
            d.mkdir()
            (self.raiz / "initrd.img").write_bytes(img)
            subprocess.run(["debugfs", "-R", f"rdump /kmod {d}", str(self.raiz / "initrd.img")],
                           capture_output=True, check=True)
        return sorted(d.glob("kmod/*.ko"))

    def lee(self, ruta: str) -> bytes | None:
        if ruta not in self.cache:
            mp = max((m for m in self.vol if ruta == m or ruta.startswith(m.rstrip("/") + "/")), key=len, default=None)
            self.cache[ruta] = self.vol[mp].lee(ruta[len(mp.rstrip("/")):]) if mp else None
        return self.cache[ruta]


# ---------------------------------------------------------------- instantánea
def tablas(r: Ram, pgd: int, va: int) -> int | None:
    """VA de usuario → dirección de la RAM de la instantánea (VA lineal del kernel), o None."""
    try:
        t = r.u(pgd + 4 * (va >> 20))
        if t & 3 != 1:
            return None
        s = r.u((t & ~1023) - 0x40000000 + 4 * ((va >> 12) & 255))
    except Missing:
        return None
    return (s & ~4095) - 0x40000000 if s & 2 else None


def pagina(r: Ram, a: int | None) -> bytes | None:
    if a is None:
        return None
    try:
        return r.read(a, 4096)
    except Missing:
        return None


def tareas(r: Ram) -> list[tuple[int, str, int]]:
    """Todos los hilos: lista `tasks` (líderes, +0xb0) y, de cada líder, su `thread_group` (+0x15c)."""
    base, _ = next(r.tasks(b"im.elf"))
    out, cur = [], base

    def uno(t: int) -> tuple[int, str, int]:
        return t, r.read(t + T_COMM, 16).split(b"\0")[0].decode("latin1"), r.u(t + T_MM)
    for _ in range(4096):
        out.append(uno(cur))
        h = r.u(cur + T_THREAD_GROUP) - T_THREAD_GROUP
        for _ in range(4096):
            if h == cur:
                break
            if r.u(h + T_MM) != r.u(cur + T_MM):
                raise ValueError(f"hilo {h:#x} con otro mm en thread_group de {cur:#x}")
            out.append(uno(h))
            h = r.u(h + T_THREAD_GROUP) - T_THREAD_GROUP
        cur = r.u(cur + T_TASKS) - T_TASKS
        if cur == base:
            return out
    raise ValueError("lista de tareas sin cerrar")


def desensambla(datos: bytes, va: int) -> dict[str, list[str]]:
    out = {}
    for modo, nombre in ((capstone.CS_MODE_ARM, "arm"), (capstone.CS_MODE_THUMB, "thumb")):
        md = capstone.Cs(capstone.CS_ARCH_ARM, modo)
        out[nombre] = [f"{i.address:#x}: {i.mnemonic} {i.op_str}" for i in md.disasm(datos, va)][:6]
    return out


def diferencia(real: bytes, esperado: bytes, va: int, pal: list[int] | None = None) -> dict:
    pal = pal or [o for o in range(0, 4096, 4) if real[o:o + 4] != esperado[o:o + 4]]
    o = pal[0]
    v = max(0, o - 8)
    return {"va": hex(va), "palabras_distintas": len(pal), "primeras": [hex(va + x) for x in pal[:8]],
            "real": real[v:v + 24].hex(), "esperado": esperado[v:v + 24].hex(),
            "desensamblado_real": desensambla(real[v:v + 24], va + v),
            "desensamblado_esperado": desensambla(esperado[v:v + 24], va + v)}


# Variables que el kernel escribe dentro de .text (resume.S/sleep.S/proc-v7.S): difieren por diseño.
VARIABLES_EN_TEXTO = {"cxd90014_ssboot_stat", "sleep_save_sp_local", "__v7_setup_stack"}
ETEXT = 0x40333024  # _etext de kallsyms: a partir de aquí .data/.bss, que cambian en marcha


def kernel(r: Ram, vmlinux: bytes, k: Kernel) -> dict:
    texto = {"iguales": 0, "ausentes": 0, "distintas": []}
    datos = {"iguales": 0, "ausentes": 0, "distintas": 0}
    for o in range(0, len(vmlinux) & ~4095, 4096):
        real = pagina(r, KERNEL_VA + o)
        zona = texto if KERNEL_VA + o + 4096 <= ETEXT else datos
        if real is None:
            zona["ausentes"] += 1
        elif real == vmlinux[o:o + 4096]:
            zona["iguales"] += 1
        elif zona is texto:
            texto["distintas"].append(o)
        else:
            datos["distintas"] += 1
    detalle = []
    for o in texto["distintas"]:
        real, esp = r.read(KERNEL_VA + o, 4096), vmlinux[o:o + 4096]
        pal = [x for x in range(0, 4096, 4) if real[x:x + 4] != esp[x:x + 4]]
        detalle.append({**diferencia(real, esp, KERNEL_VA + o, pal),
                        "simbolos": sorted({k.simbolo(KERNEL_VA + o + x).split("+")[0] for x in pal})})
    return {"paginas": len(vmlinux) // 4096, "texto": {**texto, "distintas": len(texto["distintas"])},
            "datos": datos, "iguales": texto["iguales"] + datos["iguales"],
            "distintas": len(texto["distintas"]), "offsets_distintos": [hex(o) for o in texto["distintas"]],
            "detalle": detalle}


def secciones_elf(d: bytes) -> dict[str, tuple[int, int, int]]:
    shoff = struct.unpack_from("<I", d, 32)[0]
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", d, 46)
    sec = [struct.unpack_from("<10I", d, shoff + i * shentsize) for i in range(shnum)]
    nombres = sec[shstrndx][4]
    return {d[nombres + s[0]:].split(b"\0")[0].decode(): (s[4], s[5], s[1]) for s in sec}


class ZonaModulos:
    """Lectura de la zona de módulos (MODULES_VADDR 0x3f000000) por las tablas de páginas de im.elf."""

    def __init__(self, r: Ram, pgd: int):
        self.r = r
        self.lin = {}
        for mb in range(0x3F0, 0x400):
            for k in range(256):
                va = (mb << 20) | (k << 12)
                a = tablas(r, pgd, va)
                if a is not None:
                    self.lin[va] = a
        self.inv = {a: va for va, a in self.lin.items()}

    def lee(self, va: int, n: int) -> bytes:
        if not 0x3F000000 <= va < 0x40000000:
            return self.r.read(va, n)
        out = b""
        while n:
            k = min(n, 4096 - (va & 4095))
            a = self.lin.get(va & ~4095)
            if a is None:
                raise Missing(hex(va))
            out += self.r.read(a + (va & 4095), k)
            va, n = va + k, n - k
        return out

    def u(self, va: int) -> int:
        return struct.unpack("<I", self.lee(va, 4))[0]


M_LIST, M_NAME, M_CORE, M_CORE_SIZE, M_CORE_TEXT = 4, 0xC, 0xC4, 0xCC, 0xD4  # struct module (3.0), medido con upm
R_ARM_ABS32, R_ARM_CALL, R_ARM_JUMP24 = 2, 28, 29


def lista_modulos(z: ZonaModulos) -> list[tuple[str, int]]:
    """Recorre la lista `modules` desde el struct module de upm (localizado por su nombre y su list_head)."""
    for a in z.r.finds(b"upm\0"):
        va = z.inv.get(a & ~4095)
        if va is None:
            continue
        m = va + (a & 4095) - M_NAME
        with contextlib.suppress(Missing):
            if z.u(z.u(m + M_LIST) + 4) == m + M_LIST and z.u(z.u(m + M_LIST + 4)) == m + M_LIST:
                break
    else:
        raise ValueError("struct module de upm no encontrado")
    out, cur = [("upm", m)], z.u(m + M_LIST)
    while cur != m + M_LIST:
        if 0x3F000000 <= cur < 0x40000000:
            out.append((z.lee(cur - M_LIST + M_NAME, 56).split(b"\0")[0].decode("latin1"), cur - M_LIST))
        cur = z.u(cur)
    return out


def modulos(r: Ram, pgd: int, fich: Ficheros, k: Kernel) -> dict:
    """.text de cada módulo cargado frente a su .ko del paquete; verifica cada bl/b reubicado contra kallsyms."""
    z = ZonaModulos(r, pgd)
    candidatos = {}
    for raiz in [fich.vol["/usr"].dir / "kmod"] if "/usr" in fich.vol else []:
        candidatos.update({p.stem: p for p in raiz.glob("*.ko")})
    for p in fich.initrd_kmod():
        candidatos.setdefault(p.stem, p)
    nombres = dict(zip(k.name, k.addr, strict=True))
    cargados = lista_modulos(z)
    exportados: dict[str, int] = {}  # símbolos de .text de cada módulo cargado, para los que importan otros
    for nombre, m in cargados:
        ko = candidatos.get(nombre) or candidatos.get(nombre.replace("_", "-"))
        if ko is None:
            continue
        e = ELFFile(io.BytesIO(ko.read_bytes()))
        itext = next(n for n, sec in enumerate(e.iter_sections()) if sec.name == ".text")
        for sym in e.get_section_by_name(".symtab").iter_symbols():
            if sym["st_shndx"] == itext and sym["st_info"]["bind"] == "STB_GLOBAL":
                exportados.setdefault(sym.name, z.u(m + M_CORE) + sym["st_value"])
    out = {}
    for nombre, m in cargados:
        core, text = z.u(m + M_CORE), z.u(m + M_CORE_TEXT)
        ko = candidatos.get(nombre) or candidatos.get(nombre.replace("_", "-"))
        res = {"struct_module": hex(m), "core": hex(core), "core_size": z.u(m + M_CORE_SIZE), "core_text_size": text,
               "ko": str(ko.relative_to(fich.raiz)) if ko else None}
        if ko is None:
            out[nombre] = {**res, "resultado": "sin .ko en el paquete"}
            continue
        d = ko.read_bytes()
        e = ELFFile(io.BytesIO(d))
        tsec = e.get_section_by_name(".text")
        texto = tsec.data()
        symtab = e.get_section_by_name(".symtab")
        rels = {}
        relsec = e.get_section_by_name(".rel.text")
        for rel in relsec.iter_relocations() if relsec else []:
            sym = symtab.get_symbol(rel["r_info_sym"])
            rels[rel["r_offset"]] = (rel["r_info_type"], sym)
        iguales = distintas = ausentes = verificadas = no_verificadas = 0
        primeras, malas_rel = [], []
        itext = next(n for n, sec in enumerate(e.iter_sections()) if sec.name == ".text")
        for o in range(0, len(texto) & ~3, 4):
            try:
                real = z.u(core + o)
            except Missing:
                ausentes += 1
                continue
            orig = struct.unpack_from("<I", texto, o)[0]
            if o in rels:
                tipo, sym = rels[o]
                if sym["st_shndx"] == "SHN_UNDEF":
                    S = nombres.get(sym.name, exportados.get(sym.name))
                elif sym["st_shndx"] == itext:
                    S = core + sym["st_value"]
                else:
                    S = None  # símbolo en otra sección (.data, .init.text...): su posición depende del cargador
                destino = esperado_rel = None
                if S is not None and tipo in (R_ARM_CALL, R_ARM_JUMP24) and real >> 24 & 0x0E == 0x0A:
                    sext = (((orig & 0xFFFFFF) ^ 0x800000) - 0x800000) * 4
                    destino = (core + o + 8 + ((((real & 0xFFFFFF) ^ 0x800000) - 0x800000) * 4)) & 0xFFFFFFFF
                    esperado_rel = (S + sext + 8) & 0xFFFFFFFF
                elif S is not None and tipo == R_ARM_ABS32:
                    destino, esperado_rel = real, (S + orig) & 0xFFFFFFFF
                if esperado_rel is None:
                    no_verificadas += 1
                elif destino == esperado_rel:
                    verificadas += 1
                else:
                    malas_rel.append(f"{core + o:#x} {sym.name} tipo {tipo}: {destino:#x} ≠ {esperado_rel:#x}")
                continue
            if real == orig:
                iguales += 1
            else:
                distintas += 1
                if len(primeras) < 8:
                    primeras.append(hex(core + o))
        out[nombre] = {**res, "resultado": "igual" if not distintas and not malas_rel else "DISTINTO",
                       "palabras_iguales": iguales, "palabras_distintas": distintas, "palabras_ausentes": ausentes,
                       "reubicaciones_verificadas": verificadas, "reubicaciones_no_verificables": no_verificadas,
                       "reubicaciones_incorrectas": malas_rel[:8], "primeras_distintas": primeras}
        if distintas:
            o = int(primeras[0], 16) - core & ~3
            v = max(0, o - 8)
            with contextlib.suppress(Missing):
                out[nombre]["desensamblado"] = {"real": desensambla(z.lee(core + v, 24), core + v),
                                                "esperado": desensambla(texto[v:v + 24], core + v)}
    return out


class Proceso:
    """Espacio de usuario de un mm: tablas de páginas, mapeos y objetos ELF cargados con su desplazamiento."""

    def __init__(self, r: Ram, mm: int, ruta_de, fich: Ficheros, elfs: dict):
        self.r, self.pgd, self.fich = r, r.u(mm + MM_PGD), fich
        self.mapas = []
        v = r.u(mm)
        while v:
            fp = r.u(v + V_FILE)
            self.mapas.append((r.u(v + V_START), r.u(v + V_END), r.u(v + V_FLAGS), r.u(v + V_PGOFF),
                               ruta_de(fp) if fp else None))
            v = r.u(v + V_NEXT)
        self.bias: dict[str, int] = {}
        self.elf: dict[str, Elf | None] = {}
        for start, _, _, pgoff, ruta in self.mapas:
            if not ruta or ruta in self.bias:
                continue
            if ruta not in elfs:
                datos = fich.lee(ruta)
                try:
                    elfs[ruta] = Elf(datos) if datos and datos[:4] == b"\x7fELF" else None
                except Exception:  # noqa: BLE001 - un ELF que pyelftools no entiende se compara sin reubicar
                    elfs[ruta] = None
            e = elfs[ruta]
            d = e.delta(pgoff * 4096) if e else None
            if d is not None:
                self.bias[ruta] = start - pgoff * 4096 - d
            self.elf[ruta] = e

    def va(self, va: int) -> int | None:
        a = tablas(self.r, self.pgd, va & ~4095)
        return None if a is None else a + (va & 4095)

    def objeto(self, va: int):
        for start, end, _, _, ruta in self.mapas:
            if start <= va < end:
                return (ruta, self.elf.get(ruta), self.bias.get(ruta, 0)) if ruta else ("[anónimo]", None, 0)
        return None

    def simbolos(self, nombre: str) -> set[int]:
        return {self.bias[ru] + v for ru, e in self.elf.items() if e and ru in self.bias
                for v in (e.defs.get(nombre), e.plt_canon.get(nombre)) if v is not None}


def compara_pagina(pr: Proceso, ruta: str, real: bytes, datos: bytes, fo: int, va: int) -> tuple[str, dict]:
    pagina_f = datos[fo:fo + 4096].ljust(4096, b"\0")
    e, bias = pr.elf.get(ruta), pr.bias.get(ruta)
    pend: dict = {}
    cuenta = {"relativas": 0, "simbolo": 0, "otras": 0}
    if e is not None and bias is not None and e.relocs:
        pagina_f, info = elf_esperado(e, pagina_f, va - bias, bias, pr.simbolos)
        pend, cuenta = info["pendientes"], info["cuenta"]
    malas = []
    autorrel = 0
    for o in range(0, 4096, 4):
        a, b = real[o:o + 4], pagina_f[o:o + 4]
        if o in pend:
            sym, cands = pend[o]
            v = struct.unpack("<I", a)[0]
            if cands is not None and v in cands:
                continue
            destino = pr.objeto(v & ~1)
            nombre = destino[1].simbolo(v - destino[2]) if destino and destino[1] else None
            if nombre and nombre.split("+")[0] == sym and nombre.endswith("+0x0"):
                continue  # resuelto a un objeto que define el símbolo con ese nombre (interposición)
            malas.append((o, f"reubicación {sym} → {v:#x} ({destino[0] if destino else 'sin mapeo'}:{nombre})"))
        elif a != b:
            # Bloque anadido al .so (PT_LOAD sin seccion, ver reports/emu-wbi-100/tema-12):
            # el fichero guarda el puntero pre-enlazado a base 0 y el codigo le suma la base.
            if bias is not None and struct.unpack("<I", a)[0] == (struct.unpack("<I", b)[0] + bias) & 0xFFFFFFFF:
                autorrel += 1
                continue
            malas.append((o, ""))
    res = "iguales" if not malas else "distintas"
    det = {}
    if malas:
        det = {**diferencia(real, pagina_f, va, [o for o, _ in malas]), "motivos": sorted({m for _, m in malas if m})[:4],
               "palabras_distintas": len(malas)}
    if autorrel:
        cuenta["autorrelativas"] = autorrel
    return res, {"cuenta": cuenta, "detalle": det}


def resolutor(r: Ram):
    """(montajes, ruta absoluta de un struct file) de la foto."""
    ms = mounts(r)
    mp = {int(m["mnt"], 16): m["path"] for m in ms}

    def ruta_de(fp: int) -> str | None:
        try:
            return (mp.get(r.u(fp + F_MNT), "?").rstrip("/") + dpath(r, r.u(fp + F_DENTRY))) or "/"
        except (Missing, ValueError, AssertionError):
            return None
    return ms, ruta_de


def procesos(r: Ram, fich: Ficheros) -> tuple[list[dict], dict, list[dict]]:
    ms, ruta_de = resolutor(r)

    def montaje(ruta: str) -> str:
        m = max((x for x in ms if ruta == x["path"] or ruta.startswith(x["path"].rstrip("/") + "/")),
                key=lambda x: len(x["path"]), default=None)
        return m["dev"] if m else "?"
    ts = tareas(r)
    por_mm: dict[int, list[tuple[int, str]]] = collections.defaultdict(list)
    for t, comm, mm in ts:
        if mm:
            por_mm[mm].append((t, comm))
    elfs: dict = {}
    vistas: dict = {}
    rw_im: dict = {}  # páginas escribibles de im.elf por (fichero, offset): para comparar estado con la referencia
    ficheros: dict[str, dict] = {}
    lista = []
    prs: dict[int, Proceso] = {}
    for mm, hs in por_mm.items():
        pr = prs[mm] = Proceso(r, mm, ruta_de, fich, elfs)
        nombre = hs[0][1]
        lista.append({"mm": hex(mm), "nombre": nombre, "hilos": [c for _, c in hs], "vmas": len(pr.mapas),
                      "ficheros": sorted({m[4] for m in pr.mapas if m[4]}),
                      "dispositivos": sorted({(m[4], hex(m[3] * 4096), (m[1] - m[0]) // 4096) for m in pr.mapas
                                              if m[4] and "/dev/" in m[4]})})
        for start, end, flags, pgoff, ruta in pr.mapas:
            if not ruta:
                continue
            f = ficheros.setdefault(ruta, {"ruta": ruta, "en_paquete": None, "elf": None, "ro_iguales": 0,
                                           "ro_distintas": 0, "rw_iguales": 0, "rw_distintas": 0, "relro_iguales": 0,
                                           "relro_distintas": 0, "ausentes": 0,
                                           "reubicadas": collections.Counter(), "detalle": [], "procesos": set()})
            f["procesos"].add(nombre)
            f["dispositivo"] = montaje(ruta)
            datos = fich.lee(ruta)
            f["en_paquete"] = datos is not None
            f["elf"] = pr.elf.get(ruta) is not None
            if datos is None:
                continue
            clase0 = "rw" if flags & VM_WRITE else "ro"
            e, bias = pr.elf.get(ruta), pr.bias.get(ruta)
            for va in range(start, end, 4096):
                clase = "relro" if clase0 == "ro" and e and bias is not None and e.en_relro(va - bias) else clase0
                a = pr.va(va)
                real = pagina(r, a)
                if real is None:
                    f["ausentes"] += 1
                    continue
                clave = (a, clase)
                if clave in vistas:
                    f[f"{clase}_{vistas[clave]}"] += 1
                    continue
                fo = pgoff * 4096 + (va - start)
                res, info = compara_pagina(pr, ruta, real, datos, fo, va)
                vistas[clave] = res
                f[f"{clase}_{res}"] += 1
                if clase == "rw" and nombre == "im.elf":
                    rw_im[(ruta, fo)] = hashlib.sha1(real).hexdigest()[:16]
                f["reubicadas"].update(info["cuenta"])
                if res == "distintas" and clase == "ro" and len(f["detalle"]) < MAX_DIFS:
                    f["detalle"].append({"offset_fichero": hex(fo), **info["detalle"]})
    for f in ficheros.values():
        f["procesos"] = sorted(f["procesos"])
        f["reubicadas"] = dict(f["reubicadas"])
    k = Kernel()
    off_pid = mide_pid(r, ts)
    im = next(t for t, c, _ in ts if c == "im.elf")
    pr_im = prs[next(m for _, c, m in ts if c == "im.elf")]
    bias_sd = pr_im.bias.get("/usr/lib/libInfraMediaCommon.so")
    sd = None
    if bias_sd is not None:
        pa = pr_im.va(bias_sd + 0x4463C)
        if pa is not None:
            with contextlib.suppress(Missing):
                sd = r.u(pa)
    off_files = mide_files(r, im, ruta_de)
    hilos = []
    for t, comm, mm in ts:
        try:
            hilos.append(hilo(r, k, t, comm, mm, prs.get(mm), off_pid, off_files, ruta_de))
        except Missing as e:
            hilos.append({"task": hex(t), "comm": comm, "error": f"memoria ausente {e}"})
    return lista, {"tareas": len(ts), "nombres": collections.Counter(c for _, c, _ in ts), "ficheros": ficheros,
                   "rw_im_elf": rw_im,
                   "desplazamientos": {"pid": off_pid and hex(off_pid), "files": off_files and hex(off_files)},
                   "camara": camara(r, pr_im), "estado_sd": sd}, hilos


def sesion_bis(log: bytes, paginas_ausentes: int, estado_sd: int | None) -> dict:
    """Exige el apagado BIS y la traza de inicio de la app, sin encendido de la vista de disparo."""
    entradas_log = sorted(
        (float(m[1]), m[2]) for m in re.finditer(rb"\[ *(\d+\.\d{6})\]([^\r\n\x00\x1b]*)", log)
    )
    cierre = next((t for t, msg in entradas_log if b"OffFactor : OFF_BY_BIS" in msg), None)
    inicio = cierre is not None and any(t < cierre and b"Stm waiting!!!" in msg for t, msg in entradas_log)
    encendidos = [
        t for t, msg in entradas_log
        if (cierre is None or t <= cierre) and (
            b"getCurrentLayout_POWER_ON" in msg
            or re.search(rb"toActive.*insert key_code=0x0*2\b.*event_code=0x15010010\b", msg)
        )
    ]
    return {"ok": inicio and not paginas_ausentes and not encendidos and estado_sd == 0,
            "off_by_bis_s": cierre, "inicio_app_visible": inicio, "encendidos_antes_de_bis_s": encendidos,
            "paginas_ausentes": paginas_ausentes, "estado_sd": estado_sd}


def printk(r: Ram) -> list[str]:
    """Líneas del log_buf del kernel guardadas en la instantánea: el printk de la sesión en que se tomó."""
    out: dict = {}
    for _, b in r.secs:
        for m in re.finditer(rb"<(\d)>\[ *(\d+\.\d{6})\]([^\n\x00<]{0,200})", b):
            out[(float(m[2]), m[3])] = m[1]
    return [f"{t:12.6f} <{lvl.decode()}> {msg.decode('latin1')}" for (t, msg), lvl in sorted(out.items())]


LIRO_FT, LIRO_CP = 0x3F41F6B0, 0x3F41F6B4  # liro.ko .data: punteros a ft_backup/cp_backup (vmalloc)
CP_RANGO, FT_RANGO = (0x43F430D9, 0x4409CE00), (0x435410D8, 0x4354141C)  # del printk "[LIRO] cp_backup ..."
SWAPPER = 0x40034000  # swapper_pg_dir (PA 0x80034000)


def liro(r: Ram, z: ZonaModulos) -> dict:
    """Respaldo de av-cam que LIRO restaura en caliente (entry_resume): lo copia sobre el av-cam recién cargado."""
    out = {}
    for nombre, ptr, (a, b) in (("ft_backup", LIRO_FT, FT_RANGO), ("cp_backup", LIRO_CP, CP_RANGO)):
        va = z.u(ptr)
        datos, ausentes = bytearray(), 0
        for o in range(0, b - a, 4096):
            k = min(4096, b - a - o)
            p = tablas(r, SWAPPER, (va + o) & ~4095) if va else None
            pg = pagina(r, p)
            ausentes += pg is None
            datos += (pg or bytes(4096))[:k]
        out[nombre] = {"va": hex(va), "destino": f"{a:#x}-{b:#x}", "paginas_ausentes": ausentes,
                       "sha256": hashlib.sha256(datos).hexdigest(), "_datos": bytes(datos)}
    return out


# libObj.so (3.21 y CFW 4.09/4.10, mismo código salvo el parche G22 en 0x686de6): cadena de apagado de la cámara.
OBJCAMERA_VPTR = 0x1021078       # vtable de CamUser::ObjCamera (RTTI N7CamUser9ObjCameraE)
ESPERA_SUSPENSION = 0x987AE2     # onSuspending: mov.w r2,#-1; blx osal_rcv_msg_tmo (espera sin límite a CamManager)
PUERTA_CAMMANAGER = 0xAE7E4A     # CamManager: bl estado([this+0x60]); cmp r0,#0xb1; bne -> no atiende la cola
SEQ_BEGIN, SEQ_END = 0xA15EA4, 0xA15F3C  # SeqBase: estado 0xb0 al empezar una secuencia, 0xb1 al terminar
CAMARA_BYTES = {ESPERA_SUSPENSION: "4ff0ff325af7bccc", PUERTA_CAMMANAGER: "31f777feb12840f07f82"}


def camara(r: Ram, pr: Proceso) -> dict:
    """Estado de ObjCamera/CamManager guardado en la foto y direcciones de la cadena que puede dejarla colgada."""
    lib = next((ru for ru in pr.elf if ru.endswith("/libObj.so")), None)
    datos = pr.fich.lee(lib) if lib else None
    if not datos or any(datos[o:o + len(h) // 2].hex() != h for o, h in CAMARA_BYTES.items()):
        return {"resultado": "libObj.so distinto del analizado: direcciones no aplicables"}
    bias = pr.bias[lib]

    def u(va: int) -> int | None:
        a = pr.va(va)
        try:
            return None if a is None else r.u(a)
        except Missing:
            return None
    inst = None
    for start, end, flags, _, ruta in pr.mapas:
        if flags & VM_WRITE and inst is None:
            for va in range(start, end, 4096):
                pg = pagina(r, pr.va(va))
                o = pg.find(struct.pack("<I", bias + OBJCAMERA_VPTR)) if pg else -1
                if o >= 0 and o % 4 == 0:
                    inst = va + o
                    break
    if inst is None:
        return {"resultado": "instancia de ObjCamera no encontrada"}
    cm = u(inst + 0x50)
    est = u(cm + 0x60) if cm else None
    return {"objcamera": hex(inst), "cammanager": hex(cm) if cm else None,
            "estado_cammanager": hex(u(est)) if est else None, "estado_listo": "0xb1",
            "va_espera_suspension": hex(bias + ESPERA_SUSPENSION + 4), "va_puerta_cammanager": hex(bias + PUERTA_CAMMANAGER),
            "va_seq_begin": hex(bias + SEQ_BEGIN), "va_seq_end": hex(bias + SEQ_END)}


SLEEP_SAVE_SP = 0x4005249C  # sleep_save_sp: PA del contexto que guarda cpu_suspend (se restaura al reanudar)
GIC_SAVE, N_GIC = 0x40393F80, 154  # static struct gic_info gic_save (VA con PAGE_OFFSET; tema 13: cámara 153/154)
ENABLE5 = 5  # gic_save.enable[5] cubre las IRQ 160-191: LDEC 171 y NANDC 172
CTX = ("DACR", "CPACR", "TTBCR", "TTBR0", "TTBR1", "CONTEXTIDR", "TPIDRURW", "TPIDRURO", "TPIDRPRW", "PRRR", "NMRR",
       "SCTLR", "ACTLR")


def contexto_cpu(r: Ram) -> dict[str, int]:
    k = r.u(SLEEP_SAVE_SP) - 0x40000000
    return {n: r.u(k + 4 * i) for i, n in enumerate(CTX)}


def gic(r: Ram) -> dict[str, str]:
    """La foto del GIC que viaja en la WBI: solo la palabra que distingue cámara y emulador (tema 13/22)."""
    try:
        palabras = struct.unpack(f"<{N_GIC}I", r.read(GIC_SAVE, 4 * N_GIC))
    except Missing:
        return {}  # la instantánea no guarda esa página: no hay foto del GIC que comparar
    return {"enable[5]": f"{palabras[ENABLE5]:#010x}",
            "ldec_nandc": f"LDEC/171={'on' if palabras[ENABLE5] >> 11 & 1 else 'off'} "
                          f"NANDC/172={'on' if palabras[ENABLE5] >> 12 & 1 else 'off'}"}


def fallos_cpu(c: dict[str, int]) -> list[str]:
    """Lo que el Cortex-A5 de la cámara no admite al reanudar (informe film-pb-1-wbi-escalera-emulada §5b): sin
    ACTLR.SMP|FW no hay coherencia y el kernel se cuelga tras Kernel Jump; NOS se lee a 0 (sin Outer Shareable)."""
    out = []
    if c["ACTLR"] & 0x41 != 0x41:
        out.append(f"ACTLR {c['ACTLR']:#x} sin SMP|FW (cámara 0x6041)")
    if c["PRRR"] >> 24:
        out.append(f"PRRR {c['PRRR']:#x} con NOSn (cámara 0x000a81a8)")
    out += [f"{t} {c[t]:#x} con NOS (bit 5)" for t in ("TTBR0", "TTBR1") if c[t] & 0x20]
    return out


_CAM = dict(zip(CTX, (0x15, 0xC0F00000, 0, 0x8CF9404A, 0x8003404A, 0x41, 0, 0x040916D0, 0x282116, 0x000A81A8,
                      0x40E040E0, 0x10C5387D, 0x6041)))
assert fallos_cpu(_CAM) == []  # WBI1 sellada en la cámara (4.11)
assert len(fallos_cpu(_CAM | {"ACTLR": 0, "PRRR": 0xFF0A81A8, "TTBR0": 0x8DB3006A, "TTBR1": 0x8003406A})) == 4  # 4.16


def lee_volcado(p: Path) -> bytes:
    """WBI1 de la cámara: un fichero o la carpeta con los trozos `partNN.bin` del volcado por R48."""
    if p.is_dir():
        partes = sorted(p.glob("part*.bin"))
        if not partes:
            raise ValueError(f"{p}: sin trozos part*.bin")
        return b"".join(x.read_bytes() for x in partes)
    return p.read_bytes()


def audita(origen: Path, volcado: Path | None = None) -> dict:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        ms, etiqueta = miembros(origen, tmp)
        wbi = lee_volcado(volcado) if volcado else ms[PD + "nflasha5"]
        if wbi.startswith(b"invl"):
            raise ValueError("la cabecera invl inicia BIS, para auditar la captura usa --volcado con una WBI1 sellada")
        (tmp / "wbi").write_bytes(wbi)
        info, errores = valida_loader3(wbi)
        r = Ram(tmp / "wbi")
        with contextlib.redirect_stdout(sys.stderr):
            fabrica = comprueba(tmp / "wbi")
        fich = Ficheros(ms, tmp)
        vml = fich.lee("/system/vmlinux.bin")
        base, _ = next(r.tasks(b"im.elf"))
        pgd = r.u(r.u(base + T_MM) + MM_PGD)
        lista, resumen, hilos = procesos(r, fich)
        log, faltan = zona(r, 0x83400000, 0x80000)
        usr = TpzlImage.parse(ms[PD + "nflasha15"])
        toc = usr.data[usr.toc_offset:usr.toc_offset + 8 * len(usr.entries)]
        return {"paquete": etiqueta, "firma": wbi[:4].decode("latin1"), "secciones": info["secciones"],
                "vector": hex(info["vector"]), "stat_vector": entradas(r).get(info["vector"]), "loader3_errores": errores,
                "estado_fabrica": fabrica,
                "sesion_fotografiada": sesion_bis(log, faltan, resumen["estado_sd"]),
                "toc_usr_en_ram": [hex(va) for va in r.finds(toc)] if toc else [],
                "montajes": sorted((m["path"], m["dev"], m["fs"], m["ro"]) for m in mounts(r)),
                "kernel": kernel(r, vml, Kernel()) if vml else {"resultado": "vmlinux.bin no está en el paquete"},
                "printk": printk(r), "liro": liro(r, ZonaModulos(r, pgd)),
                "contexto_cpu": {n: hex(v) for n, v in contexto_cpu(r).items()}, "gic": gic(r),
                "modulos": modulos(r, pgd, fich, Kernel()), "procesos": lista, "hilos": hilos,
                "ram": firma_ram(r), "modulos_datos": datos_modulos(r, pgd), **resumen}


def fallos(a: dict, ref: dict | None) -> list[str]:
    out = []
    if a["firma"] != "WBI1" or a["stat_vector"] != 4 or a["loader3_errores"]:
        out.append(f"cabecera: {a['firma']} stat {a['stat_vector']} {a['loader3_errores']}")
    if not a["estado_fabrica"]:
        out.append("estado de fábrica (upm/memclr/wbimem) no cumple")
    sesion = a["sesion_fotografiada"]
    if not sesion["ok"]:
        out.append(f"sesión fotografiada: {sesion}")
    if not a["toc_usr_en_ram"]:
        out.append("la WBI no contiene el TOC TPZL completo de /usr del paquete")
    out += [f"contexto de CPU: {f}" for f in fallos_cpu({n: int(v, 16) for n, v in a["contexto_cpu"].items()})]
    k = a["kernel"]
    if "resultado" in k:
        out.append(k["resultado"])
    for d in k.get("detalle", []):
        otros = set(d["simbolos"]) - VARIABLES_EN_TEXTO
        if otros:
            out.append(f"kernel {d['va']}: texto distinto en {sorted(otros)}")
    for n, m in a["modulos"].items():
        if m["resultado"] == "DISTINTO":
            out.append(f"módulo {n}: {m['palabras_distintas']} palabras distintas")
    for f in a["ficheros"].values():
        del_paquete = any(f.get("dispositivo", "").endswith(v) for v in VOLUMENES.values())
        if f["en_paquete"] is False and del_paquete:
            out.append(f"{f['ruta']}: mapeado en la instantánea y ausente del paquete")
        if f["ro_distintas"]:
            out.append(f"{f['ruta']}: {f['ro_distintas']} páginas de solo lectura distintas del paquete")
    return out


def firma_hilo(h: dict) -> tuple:
    u = h.get("usuario", {})
    pila = [f"{(m.get('objeto') or '?').split('/')[-1]}:{m.get('simbolo') or m['pc']}" for m in u.get("pila", [])]
    return (h.get("estado", "?")[0], tuple(h.get("kernel", [])[:4]), tuple(pila[:6]))


def hilos_distintos(a: dict, ref: dict) -> dict:
    """Hilos (por nombre) cuyo punto de congelación no aparece en la referencia, y viceversa."""
    def idx(x):
        d = collections.defaultdict(collections.Counter)
        for h in x["hilos"]:
            if not h["comm"].startswith("kworker"):
                d[h["comm"]][firma_hilo(h)] += 1
        return d
    A, B = idx(a), idx(ref)
    return {c: {"aqui": [list(f) for f in A[c] - B[c]], "referencia": [list(f) for f in B[c] - A[c]]}
            for c in sorted(set(A) | set(B)) if A[c] != B[c]}


def dispositivos(x: dict) -> set:
    return {(p["nombre"], d[0], d[1], d[2]) for p in x["procesos"] for d in p["dispositivos"]}


def rw_distintas(a: dict, ref: dict) -> list:
    c: collections.Counter = collections.Counter()
    for k in a["rw_im_elf"].keys() & ref["rw_im_elf"].keys():
        if a["rw_im_elf"][k] != ref["rw_im_elf"][k]:
            c[k[0]] += 1
    return c.most_common(20)


def momento(x: dict) -> dict:
    """Cuándo y cómo se tomó la foto según su propio printk."""
    pk = x["printk"]
    sus = next((ln for ln in pk if "Suspending console" in ln), "")
    return {"suspension": sus[:13].strip(), "optimizada": any("optimizing image done" in ln for ln in pk),
            "drivers_suspendidos": sum("UDIF: suspend start" in ln for ln in pk),
            "drivers_saltados": sum("UDIF: suspend skipped" in ln for ln in pk),
            "liro": [ln[26:] for ln in pk if "LIRO" in ln or "_backup" in ln]}


def comparar(a: dict, ref: dict) -> dict:
    def proc(x: dict) -> set[str]:
        return {p["nombre"] for p in x["procesos"]}

    def fich(x: dict) -> set[str]:
        return set(x["ficheros"])

    def mods(x: dict) -> set[str]:
        return {n for n, m in x["modulos"].items() if m["resultado"] != "no cargado"}
    return {"procesos_solo_aqui": sorted(proc(a) - proc(ref)), "procesos_solo_referencia": sorted(proc(ref) - proc(a)),
            "ficheros_solo_aqui": sorted(fich(a) - fich(ref)), "ficheros_solo_referencia": sorted(fich(ref) - fich(a)),
            "modulos_solo_aqui": sorted(mods(a) - mods(ref)), "modulos_solo_referencia": sorted(mods(ref) - mods(a)),
            "montajes_solo_aqui": sorted(set(map(tuple, a["montajes"])) - set(map(tuple, ref["montajes"]))),
            "montajes_solo_referencia": sorted(set(map(tuple, ref["montajes"])) - set(map(tuple, a["montajes"]))),
            "tareas": [a["tareas"], ref["tareas"]],
            "hilos_en_otro_punto": hilos_distintos(a, ref),
            "dispositivos_solo_aqui": sorted(dispositivos(a) - dispositivos(ref)),
            "dispositivos_solo_referencia": sorted(dispositivos(ref) - dispositivos(a)),
            "im_elf_paginas_escribibles_distintas": rw_distintas(a, ref),
            "liro": {k: {"iguales": a["liro"][k]["sha256"] == ref["liro"][k]["sha256"],
                         "bytes_distintos": sum(x != y for x, y in zip(a["liro"][k]["_datos"], ref["liro"][k]["_datos"],
                                                                       strict=True))}
                     for k in ("ft_backup", "cp_backup")},
            "momento_de_la_foto": {"aqui": momento(a), "referencia": momento(ref)},
            "hilos_por_nombre_distintos": {n: [a["nombres"].get(n, 0), ref["nombres"].get(n, 0)]
                                           for n in set(a["nombres"]) | set(ref["nombres"])
                                           if a["nombres"].get(n, 0) != ref["nombres"].get(n, 0)}}


def resumen(a: dict) -> str:
    k = a["kernel"]
    ro = sum(f["ro_iguales"] for f in a["ficheros"].values())
    rod = sum(f["ro_distintas"] for f in a["ficheros"].values())
    rw = sum(f["rw_distintas"] for f in a["ficheros"].values())
    mods = collections.Counter(m["resultado"] for m in a["modulos"].values())
    return (f"{a['paquete']}: {a['firma']} {a['secciones']} secciones, vector {a['vector']} (stat {a['stat_vector']}), "
            f"fábrica={a['estado_fabrica']}; kernel {k.get('iguales')}/{k.get('paginas')} páginas iguales, "
            f"{k.get('distintas')} distintas; módulos {dict(mods)}; {a['tareas']} tareas, {len(a['procesos'])} procesos, "
            f"{len(a['ficheros'])} ficheros mapeados; páginas de solo lectura {ro} iguales / {rod} distintas; "
            f"escribibles modificadas {rw}")


def listado(origen: Path, proceso: str, va: int, n: int, modo: str) -> list[str]:
    """Desensamblado byte a byte de la RAM de la instantánea (kernel si proceso == 'kernel'), simbolizado."""
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        ms, _ = miembros(origen, tmp)
        (tmp / "wbi").write_bytes(ms[PD + "nflasha5"])
        r = Ram(tmp / "wbi")
        k = Kernel()
        if proceso == "kernel":
            datos, sim = r.read(va, n), k.simbolo
        else:
            fich = Ficheros(ms, tmp)
            ms_ = mounts(r)
            mp = {int(m["mnt"], 16): m["path"] for m in ms_}

            def ruta_de(fp: int) -> str | None:
                try:
                    return (mp.get(r.u(fp + F_MNT), "?").rstrip("/") + dpath(r, r.u(fp + F_DENTRY))) or "/"
                except (Missing, ValueError, AssertionError):
                    return None
            mm = next(m for _, c, m in tareas(r) if c == proceso and m)
            pr = Proceso(r, mm, ruta_de, fich, {})
            trozos, origenes = [], []
            for x in [va] + list(range((va & ~4095) + 4096, va + n, 4096)):
                k = min(4096 - (x & 4095), va + n - x)
                a = pr.va(x)
                if a is not None:
                    trozos.append(r.read(a, k))
                    origenes.append(f"{x:#x}: RAM de la foto")
                    continue
                # página no residente: el kernel la leerá del fichero mapeado al tocarla
                start, _, _, pgoff, ruta = next(m for m in pr.mapas if m[0] <= x < m[1])
                fo = pgoff * 4096 + (x - start)
                trozos.append((fich.lee(ruta) or b"")[fo:fo + k].ljust(k, b"\0"))
                origenes.append(f"{x:#x}: no residente, {ruta}+{fo:#x}")
            datos = b"".join(trozos)
            print("; " + " | ".join(origenes))

            def sim(x: int) -> str:
                o = pr.objeto(x)
                return f"{o[0]}:{o[1].simbolo(x - o[2])}" if o and o[1] else (o[0] if o else "?")
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB if modo == "thumb" else capstone.CS_MODE_ARM)
        md.skipdata = True
        return [f"{i.address:#010x}  {i.bytes.hex():<9} {i.mnemonic:<8} {i.op_str:<32} ; {sim(i.address)}"
                for i in md.disasm(datos, va)]


# ---------------------------------------------------------------- verificación y regresión
# Los tres registros que la cámara guarda en la DDR, en las mismas direcciones que usa el arnés. MEDIDO en cámara:
# `scripts/cam/swd_leer_klog.cfg` (0x834C0000 boottime, 0x834E0000 klog) y la línea de comandos del kernel
# (`klog: initialize logging buffer: 0x00020000@0x834e0000`).
PA_BOOTTIME, N_BOOTTIME = 0x834C0000, 0x20000
PA_KLOG, N_KLOG = 0x834E0000, 0x20000
RE_BT_CODIGO = re.compile(r"^(\d):\s+([0-9A-Fa-f]{2,4}) ([BEM])\s+(\S.*?)\s*$")
RE_BT_TEXTO = re.compile(r"^(\d):\s+(\S.*?)\s*$")
RE_BT_LOADER3 = re.compile(r"^(?:L: \S.*|WCUN)$")
RE_KLOG = re.compile(r"^(?:<\d+>\s*)?\[\s*(\d+\.\d+)\]\s*(.*?)\s*$")
# Cadena de apagado de CAM-418 tal cual la escribe la app: MEDIDO en 20261130-420-instalacion/lectura/*/bt.txt
# (líneas 214, 229, 234, 330 y 332) y en 20261130-419-reflash (214, 229, 234, 334, 335).
CADENA_CAM418 = ("EV OFF IM_RES_CMP -> ACT_ALL", "EV OFF add_off_factor: 0x13",
                 "EV OFF go inact_app(active) by check: 0x1", "EV OFF add_off_factor: 0x1d",
                 "EV OFF setting SUS_ERROR")


def lineas_texto(datos: bytes) -> list[str]:
    """Líneas imprimibles de una zona de la DDR: el registro no es contiguo (huecos a cero y basura de la cabecera)."""
    out: list[str] = []
    for trozo in re.split(rb"\x00+", datos):
        for ln in trozo.decode("latin1", "replace").replace("\r", "").split("\n"):
            ln = ln.strip()
            if ln and all(" " <= c <= "~" for c in ln):
                out.append(ln)
    return out


def eventos_boottime(datos: bytes) -> dict:
    """Registro de arranque (0x834C0000) como lista de `(código, B|E|M, texto)`, sin el número de CPU.

    Lleva las líneas de Loader3 (`L: …`) y los eventos de la app (`N:  83 B  Lc Layout`, `N:  92 M  EV OFF …`). El
    número de CPU que precede a cada línea cambia entre arranques, así que no forma parte del evento.
    """
    eventos: list[tuple[str, str, str]] = []
    sin_forma: list[str] = []
    for ln in lineas_texto(datos):
        if m := RE_BT_CODIGO.match(ln):
            eventos.append((m.group(2).upper(), m.group(3), m.group(4)))
        elif m := RE_BT_TEXTO.match(ln):
            eventos.append(("", "", m.group(2)))
        elif RE_BT_LOADER3.match(ln):
            eventos.append(("L", "L", ln))
        else:
            sin_forma.append(ln)
    return {"eventos": eventos, "sin_forma": sin_forma[:8], "sin_forma_n": len(sin_forma),
            "apagado": [e[2] for e in eventos if e[1] == "M" and e[2].startswith("EV ")]}


def cadena_apagado(apagado: list[str]) -> dict:
    """Si la cadena de CAM-418 aparece completa y en orden en los mensajes `EV OFF` del registro."""
    i = 0
    for e in apagado:
        if i < len(CADENA_CAM418) and e == CADENA_CAM418[i]:
            i += 1
    factores = [e.split(": ", 1)[-1] for e in apagado if "add_off_factor" in e]
    return {"completa": i == len(CADENA_CAM418), "pasos": i, "de": len(CADENA_CAM418), "factores": factores,
            "cierre": next((e for e in apagado if "SUS_ERROR" in e), None),
            "por_check": any("by check:" in e for e in apagado)}


def perfil_boottime(datos: bytes) -> dict:
    """Qué hizo el arranque, según su propio registro: Loader3, si llegó la app y cómo se apagó."""
    b = eventos_boottime(datos)
    textos = [e[2] for e in b["eventos"]]
    salto = next((t for t in textos if t.startswith("L: Kernel Jump")), None)
    modo = salto.split("[", 1)[1].split("]", 1)[0].split(" ")[0] if salto and "[" in salto else None
    app = [e for e in b["eventos"] if e[0] not in ("", "L")]
    return {"kernel_jump": salto, "modo": modo,
            "arranca": bool(app), "eventos_app": len(app), "apagado": len(b["apagado"]),
            "cadena_418": cadena_apagado(b["apagado"]), "sin_forma_n": b["sin_forma_n"]}


def lineas_klog(datos: bytes) -> list[str]:
    """Mensajes del anillo klog (0x834E0000) sin marca de tiempo ni nivel: el reloj no es comparable."""
    out: list[str] = []
    for ln in lineas_texto(datos):
        if m := RE_KLOG.match(ln):
            out.append(re.sub(r"\s+", " ", m.group(2)))
    return out


def firma_ram(r: Ram) -> dict[int, str]:
    """sha1 de cada página de 4 KiB presente en la instantánea, por PA: el diff cámara↔emulador del tema 9."""
    out: dict[int, str] = {}
    for s, b in r.secs:
        for o in range(0, len(b) - 4095, 4096):
            out[s + o] = hashlib.sha1(b[o:o + 4096]).hexdigest()[:16]
    return out


def datos_modulos(r: Ram, pgd: int) -> dict[str, dict]:
    """`.data`/`.bss` de cada módulo cargado (`core_size - core_text_size`): lo que el tema 11 explica."""
    z = ZonaModulos(r, pgd)
    out: dict[str, dict] = {}
    for nombre, m in lista_modulos(z):
        core, texto, total = z.u(m + M_CORE), z.u(m + M_CORE_TEXT), z.u(m + M_CORE_SIZE)
        res: dict = {"core_size": hex(total), "core_text_size": hex(texto)}
        if not 0 < texto < total:
            out[nombre] = {**res, "resultado": "sin .data/.bss en el struct module"}
            continue
        try:
            datos = z.lee(core + texto, total - texto)
        except Missing:
            out[nombre] = {**res, "resultado": "memoria ausente"}
            continue
        out[nombre] = {**res, "bytes": total - texto, "sha256": hashlib.sha256(datos).hexdigest()[:16],
                       "resultado": "leído"}
    return out


def compara_listas(a: list[str], b: list[str], maximo: int = 10) -> dict:
    """Diff de dos listas de líneas: cuántas casan y las que solo están en un lado (con su cuenta)."""
    ca, cb = collections.Counter(a), collections.Counter(b)
    solo_a, solo_b = ca - cb, cb - ca
    return {"iguales": sum((ca & cb).values()), "aqui_n": sum(solo_a.values()), "referencia_n": sum(solo_b.values()),
            "aqui": [f"{n}× {t}" for t, n in solo_a.most_common(maximo)],
            "referencia": [f"{n}× {t}" for t, n in solo_b.most_common(maximo)]}


def compara_ram(a: dict[int, str], b: dict[int, str]) -> dict:
    """Páginas distintas entre dos instantáneas, agrupadas por MiB para poder citarlas y explicarlas."""
    comun = a.keys() & b.keys()
    distintas = sorted(p for p in comun if a[p] != b[p])
    por_mib: dict[int, int] = collections.Counter(p >> 8 for p in distintas)
    return {"paginas_comunes": len(comun), "paginas_solo_aqui": len(a.keys() - b.keys()),
            "paginas_solo_referencia": len(b.keys() - a.keys()),
            "paginas_distintas": len(distintas),
            "bloques": {k << 8: n for k, n in por_mib.items()},
            "paginas": [hex(p) for p in distintas[:12]]}


def compara_verificacion(a: dict, b: dict) -> dict:
    """Los cinco planos del criterio de éxito, cámara↔emulador: boottime, klog, RAM, módulos y contexto de CPU."""
    return {"contexto_cpu": {n: [a["contexto_cpu"][n], b["contexto_cpu"][n]]
                             for n in a["contexto_cpu"] if a["contexto_cpu"].get(n) != b["contexto_cpu"].get(n)},
            "gic": [(f"enable[5]: emulador {b['gic']['enable[5]']} ({b['gic']['ldec_nandc']}) "
                     f"≠ cámara {a['gic']['enable[5]']} ({a['gic']['ldec_nandc']})")]
                   if a.get("gic", {}).get("enable[5]") != b.get("gic", {}).get("enable[5]") else [],
            "ram": compara_ram(a["ram"], b["ram"]),
            "modulos_datos": {n: {"aqui": a["modulos_datos"].get(n), "referencia": b["modulos_datos"].get(n)}
                              for n in sorted(a["modulos_datos"].keys() | b["modulos_datos"].keys())
                              if a["modulos_datos"].get(n) != b["modulos_datos"].get(n)},
            "liro": {k: {"iguales": a["liro"][k]["sha256"] == b["liro"][k]["sha256"],
                         "bytes_distintos": sum(x != y for x, y in zip(a["liro"][k]["_datos"], b["liro"][k]["_datos"],
                                                                       strict=True))}
                     for k in ("ft_backup", "cp_backup")},
            "tareas": [a["tareas"], b["tareas"]],
            "hilos_en_otro_punto": hilos_distintos(a, b)}


# Capturas del repo por versión: el paquete que la generó, la WBI sellada por la cámara (si se volcó) y sus registros.
# `esperado` es lo que la cámara hace con esa versión, MEDIDO en la captura que se cita en `nota`.
COMMIT_MAQUINA = "28455f9"  # a6k-emulator: commit sobre el que aplican los parches de scripts/emu/maquina
CAPTURAS: dict[str, dict] = {
    "4.11": {"paquete": "build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat",
             "volcado": "analysis/camera-dumps/20261128-411-wbi1",
             "boottime": "analysis/camera-dumps/20261128-reanudacion-normal/boottime.txt",
             "klog": "analysis/camera-dumps/20261128-reanudacion-normal/klog.txt",
             "esperado": {"arranca": True, "cadena_418": False, "modo": "MODE#11"},
             "nota": "WBI genuina de la cámara (R48, 28-11): reanuda y NO se apaga con el factor 0x13"},
    "4.13": {"paquete": "build/wbi_propio/candidato-bis-413/package-4.13/firmware_packed.dat",
             "volcado": None, "boottime": "analysis/camera-dumps/20261129-413-escalera/bt-2.txt",
             "klog": "analysis/camera-dumps/20261129-413-escalera/kl-2.bin",
             "esperado": {"arranca": True, "cadena_418": False, "modo": "MODE#12"},
             "nota": "escalera BIS sellada en la cámara el 29-11: sin cadena de apagado"},
    "4.16": {"paquete": "build/wbi_propio/cfw-416-sellada-pc-DEFECTUOSA-actlr0/package-4.16/firmware_packed.dat",
             "volcado": None, "boottime": "analysis/camera-dumps/20261130-416-instalacion/estado-3/bt.bin",
             "klog": "analysis/camera-dumps/20261130-416-instalacion/estado-3/kl.bin",
             "esperado": {"arranca": False, "cadena_418": None, "modo": "MODE#11"},
             "nota": "DEFECTUOSO conocido: ACTLR=0, se cuelga tras Kernel Jump (informe escalera-emulada §5b)"},
    "4.19": {"paquete": "build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19/firmware_packed.dat",
             "volcado": None, "boottime": "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin",
             "klog": "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/kl.bin",
             "esperado": {"arranca": True, "cadena_418": True, "modo": "MODE#11"},
             "nota": "reanuda y se apaga a ~20 s con el factor 0x13 y SUS_ERROR (CAM-418)"},
    "4.20": {"paquete": "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat",
             "volcado": None, "boottime": "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin",
             "klog": "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/kl.bin",
             "esperado": {"arranca": True, "cadena_418": True, "modo": "MODE#11"},
             "nota": "candidato 4.20 a5 sellado en el PC: reproduce CAM-418 en cámara (2 arranques)"},
}

# Diferencias cámara↔emulador ya explicadas, con su porqué y el tema que las estudia. Cada entrada casa por versión,
# comprobación y expresión regular sobre el texto de la diferencia; lo que no casa es una diferencia NO explicada.
ESPERADAS: list[dict] = [
    {"version": "*", "comprobacion": "klog", "patron": r"hwtimer_on: counter\(\d+\)",
     "tema": 10, "motivo": "el contador del temporizador es tiempo de silicio, no de la imagen"},
    {"version": "*", "comprobacion": "klog", "patron": r"CPU\d+: Booted secondary processor",
     "tema": 13, "motivo": "el orden de arranque de los cuatro núcleos depende del planificador"},
    {"version": "*", "comprobacion": "RAM", "patron": r"^(bloque 0x|\.\.\. y |\d+ páginas solo en)",
     "tema": 9, "motivo": "páginas escribibles (montón y punteros): el criterio 3 las admite y el tema 9 clasifica "
                          "bloque a bloque; código y datos de solo lectura siguen siendo la casilla estático"},
    {"version": "*", "comprobacion": "módulos (.data/.bss)", "patron": r"^\w+: \{",
     "tema": 11, "motivo": "datos escribibles del módulo (mismo tamaño, contenido con punteros); su .text ya se "
                           "compara byte a byte contra el .ko en la casilla estático"},
    {"version": "4.16", "comprobacion": "estático",
     "patron": r"(ACTLR 0x0 sin SMP|PRRR 0x[0-9a-f]+ con NOSn|TTBR[01] 0x[0-9a-f]+ con NOS \(bit 5\))",
     "tema": 13, "motivo": "el 4.16 sellado en el PC es DEFECTUOSO por diseño: el mismo `cxd90014_cpu_suspend` del "
                           "29-11 dejó ACTLR=0 (sin SMP|FW), PRRR con NOSn y TTBRn con NOS (bit 5) — las cuatro "
                           "palabras son el mismo defecto de sellado; la cámara se cuelga tras Kernel Jump y lo "
                           "sustituye el 4.18 (informe escalera-emulada §5b)"},
    {"version": "*", "comprobacion": "respaldo LIRO", "patron": r"^cp_backup:",
     "tema": 6, "motivo": "`cp_backup` es la copia de av-cam que liro.ko escribe al suspender y restaura al reanudar: "
                          "su contenido es RAM de la sesión (pila, montón y punteros), no una huella del sellado; solo "
                          "es comparable entre dos sellados de la misma sesión"},
    {"version": "4.11", "comprobacion": "estático (emulador)",
     "patron": r"contexto de CPU: (ACTLR 0x0 sin SMP|PRRR 0x[0-9a-f]+ con NOSn|TTBR[01] 0x[0-9a-f]+ con NOS)",
     "tema": 13, "motivo": "la única contraparte del 4.11 que hay en el árbol (`arnes/rtc411`) es el sellado del "
                           "29-11, con el mismo defecto de contexto que el 4.16 (ACTLR=0, PRRR con NOSn, TTBRn con "
                           "NOS): no es una diferencia del 4.11 sino de la contraparte. Criterio de cierre: volver a "
                           "sellar el 4.11 en el emulador con la pila de parches actual"},
    {"version": "4.11", "comprobacion": "contexto de CPU", "patron": r"^PRRR:",
     "tema": 13, "motivo": "PRRR de la contraparte del 29-11 con el defecto del 4.16 (ver la casilla «estático "
                           "(emulador)»). ACTLR se deja SIN explicar a propósito: es la palabra que hace inservible "
                           "la contraparte y tiene que seguir en rojo hasta que se vuelva a sellar"},
    {"version": "*", "comprobacion": "GIC (enable[5])", "patron": r"^enable\[5\]:",
     "tema": 22, "motivo": "la cámara enmascara LDEC (171) y NANDC (172) entre peticiones y su foto lo recoge "
                           "(0xe0000403); el emulador los sella habilitados (0xe0001c03) mientras su modelo del LDEC "
                           "deje un trabajo en vuelo. Es un defecto VIVO del modelo, no del sellado: parche 122. No "
                           "emite un factor de apagado por sí mismo (el 0x13 lo decide upm tras IM_RES_CMP->ACT_ALL)"},
    # CAM-418, las dos familias de diferencias del 4.20 con contraparte. La primera ES el fallo (el emulador no escribe
    # la cadena de apagado); la segunda es la ventana del anillo. Se registran con el motivo a la vista, no se esconden,
    # y los patrones van anclados al texto exacto para no explicar ninguna otra diferencia.
    {"version": "4.20", "comprobacion": "boottime (emulador)",
     "patron": r"^cadena CAM-418 completa=False \(0/5 pasos, factores \[\]\) y la cámara hace True$",
     "tema": 8, "motivo": "ESTE ES EL FALLO (CAM-418, criterio 1): el emulador reanuda y no escribe la cadena "
                          "IM_RES_CMP -> ACT_ALL -> add_off_factor 0x13 -> check 0x1 -> 0x1d -> SUS_ERROR que la "
                          "cámara sí escribe. No es artefacto de captura: se deja como ESPERADA con su motivo "
                          "visible y su cierre es que el emulador se apague igual (temas 8/30/38)"},
    {"version": "4.20", "comprobacion": "klog",
     "patron": r"^solo cámara: \d+× UDIF: resume (start|end): b-252$",
     "tema": 19, "motivo": "NO es el fallo: es la ventana del anillo. La captura de la cámara tiene dos reanudaciones "
                           "(`WARMBOOT` 2, 219 líneas) y la del emulador una (1, 110 líneas), y el UDIF imprime sus 5 "
                           "pares `start`/`end` de `b-252` en cada una: 10 y 10 frente a 5 y 5. Corrige el "
                           "diagnóstico del tema 35 §2.3, que daba el UDIF por no reanudado"},
    {"version": "*", "comprobacion": "contexto de CPU", "patron": r"^(TTBR0|TTBR1|CONTEXTIDR|TPIDRURO|TPIDRPRW):",
     "tema": 13, "motivo": "dirección de tabla de páginas y ASID/TPIDR: dependen de la asignación de la instantánea "
                           "(ACTLR, PRRR y los NOS de TTBRn siguen siendo fallo duro en `fallos_cpu`)"},
    {"version": "*", "comprobacion": "boottime (emulador)", "patron": r"^Loader3 None y en la cámara",
     "tema": 21, "motivo": "el anillo de boottime del emulador se borra al saltar de etapa (ARNES-BOOTTIME), así que "
                           "la captura no trae las líneas `L:` de Loader3 que sí conserva la de la cámara; no dice "
                           "nada del arranque. Criterio de cierre: parche 121 y recapturar con --captura-emulador"},
    {"version": "*", "comprobacion": "klog", "patron": r"^solo (cámara|emulador): \d+× (Restarting tasks \.\.\. done\.|done\.)$",
     "tema": 8, "motivo": "la vuelta del anillo corta la línea por la junta: el emulador guarda el final («done.») y la "
                          "cámara la frase entera («Restarting tasks ... done.»); es la misma línea del mismo paso"},
    {"version": "*", "comprobacion": "klog",
     "patron": r"^solo cámara: \d+× (WARMBOOT|Enabling non-boot CPUs( \.\.\.)?|CPU\d is up)$",
     "tema": 21, "motivo": "líneas de arranque que la captura del emulador ya no tiene: su anillo da la vuelta al "
                           "saltar de etapa y solo conserva el final del resume"},
    {"version": "*", "comprobacion": "klog", "patron": r"^solo (cámara|emulador): \d+× PM: .* after \d+\.\d+ msecs$",
     "tema": 10, "motivo": "los milisegundos que tarda el resume son tiempo de silicio, como el contador del "
                           "temporizador; el paso (early resume / resume of devices) sí es el mismo"},
]


def explica(version: str, comprobacion: str, texto: str, esperadas: list[dict]) -> dict | None:
    """Primera diferencia registrada que explica esta, o None si nadie la ha explicado todavía."""
    for e in esperadas:
        if (e["comprobacion"] in (comprobacion, "*") and e["version"] in (version, "*")
                and re.search(e["patron"], texto)):
            return e
    return None


def fila(version: str, comprobacion: str, diferencias: list[str], esperadas: list[dict], nota: str = "") -> dict:
    """Una casilla de la matriz: sus diferencias, las que están explicadas y las que no."""
    explicadas, no_explicadas = [], []
    for d in diferencias:
        e = explica(version, comprobacion, d, esperadas)
        if e is None:
            no_explicadas.append(d)
        else:
            explicadas.append(f"{d} [{e['motivo']} · tema {e['tema']}]")
    estado = "DIF" if no_explicadas else ("ESPERADA" if explicadas else "OK")
    return {"version": version, "comprobacion": comprobacion, "estado": estado, "no_explicadas": no_explicadas,
            "explicadas": explicadas, "nota": nota}


def _perfil_difs(obs: dict, esperado: dict) -> list[str]:
    """Compara el perfil observado con el medido en la cámara para esa versión."""
    out = []
    if esperado.get("arranca") is not None and obs["arranca"] != esperado["arranca"]:
        out.append(f"arranca={obs['arranca']} y la cámara hace {esperado['arranca']}")
    if esperado.get("modo") and obs["modo"] != esperado["modo"]:
        out.append(f"Loader3 {obs['modo']} y en la cámara {esperado['modo']}")
    if esperado.get("cadena_418") is not None and obs["cadena_418"]["completa"] != esperado["cadena_418"]:
        out.append(f"cadena CAM-418 completa={obs['cadena_418']['completa']} "
                   f"({obs['cadena_418']['pasos']}/{obs['cadena_418']['de']} pasos, "
                   f"factores {obs['cadena_418']['factores']}) y la cámara hace {esperado['cadena_418']}")
    return out


def verificacion(emulador: Path | None = None, versiones: tuple[str, ...] = (), esperadas: list[dict] | None = None,
                 audita_=None) -> dict:
    """Matriz captura × comprobación de las cinco versiones del repo, más la contraparte del emulador si la hay.

    `emulador` es una carpeta con `<versión>/bt.bin` (PA 0x834C0000), `<versión>/kl.bin` (PA 0x834E0000) y
    `<versión>/wbi.bin` (WBI1 sellada en el emulador); las que falten se dejan como «sin contraparte».
    `audita_` permite inyectar otra función de auditoría (pruebas).
    """
    hacer = audita_ or audita
    reglas = ESPERADAS if esperadas is None else esperadas
    filas: list[dict] = []
    for v in (versiones or tuple(CAPTURAS)):
        cap = CAPTURAS[v]
        paquete = ROOT / cap["paquete"]
        try:
            cam = hacer(paquete, ROOT / cap["volcado"] if cap["volcado"] else None)
            estaticos = fallos(cam, None)
        except (KeyError, ValueError, TypeError, struct.error) as e:
            # Un paquete BIS (`invl`) no trae WBI1: no hay nada que auditar, y eso no es una diferencia. Las capturas
            # de la cámara sí existen (escalera sellada), así que las casillas de boottime y klog se comprueban igual.
            bis = isinstance(e, ValueError) and "inicia BIS" in str(e)
            cam = None
            filas.append({"version": v, "comprobacion": "estático", "estado": "SIN-WBI1" if bis else "DIF",
                          "no_explicadas": [f"auditando: {e}"] if not bis else [], "explicadas": [],
                          "nota": f"{cap['nota']} · el paquete inicia BIS, no trae WBI1" if bis else cap["nota"]})
        if cam is not None:
            filas.append(fila(v, "estático", estaticos, reglas, cap["nota"]))
        bt_cam = (ROOT / cap["boottime"]).read_bytes()
        obs_cam = perfil_boottime(bt_cam)
        filas.append(fila(v, "boottime (cámara)", _perfil_difs(obs_cam, cap["esperado"]), reglas))
        kl_cam = lineas_klog((ROOT / cap["klog"]).read_bytes())
        filas.append({"version": v, "comprobacion": "klog (cámara)", "estado": "OK" if kl_cam else "SIN-DATOS",
                      "no_explicadas": [], "explicadas": [], "nota": f"{len(kl_cam)} mensajes en la captura"})
        dir_emu = None if (emulador is None or cam is None) else emulador / v
        if dir_emu is None or not dir_emu.is_dir():
            filas.append({"version": v, "comprobacion": "emulador", "estado": "SIN-CONTRAPARTE",
                          "no_explicadas": [], "explicadas": [],
                          "nota": "sin WBI1 en el paquete" if cam is None and emulador is not None else
                                  ("-" if emulador is None else str(dir_emu))})
            continue
        if (dir_emu / "bt.bin").is_file():
            obs_emu = perfil_boottime((dir_emu / "bt.bin").read_bytes())
            filas.append(fila(v, "boottime (emulador)", _perfil_difs(obs_emu, cap["esperado"]), reglas,
                              f"{obs_emu['eventos_app']} eventos de app"))
        if (dir_emu / "kl.bin").is_file():
            cmp_kl = compara_listas(kl_cam, lineas_klog((dir_emu / "kl.bin").read_bytes()))
            difs = [f"solo cámara: {t}" for t in cmp_kl["aqui"]] + [f"solo emulador: {t}" for t in cmp_kl["referencia"]]
            filas.append(fila(v, "klog", difs, reglas, f"{cmp_kl['iguales']} mensajes iguales"))
        if (dir_emu / "wbi.bin").is_file():
            assert cam is not None  # solo hay contraparte de un paquete con WBI1: si es BIS, dir_emu es None
            emu = hacer(paquete, dir_emu / "wbi.bin")
            cmp_v = compara_verificacion(cam, emu)
            filas.append(fila(v, "estático (emulador)", fallos(emu, None), reglas, "misma auditoría que la cámara"))
            filas.append(fila(v, "contexto de CPU",
                              [f"{n}: emulador {v2[1]} ≠ cámara {v2[0]}" for n, v2 in cmp_v["contexto_cpu"].items()],
                              reglas))
            if cmp_v["gic"]:
                filas.append(fila(v, "GIC (enable[5])", cmp_v["gic"], reglas,
                                  "LDEC 171 y NANDC 172: la cámara los sella enmascarados; el emulador, "
                                  "habilitados si su modelo del LDEC deja un trabajo en vuelo (parche 122)"))
            ram = cmp_v["ram"]
            difs_ram = [f"bloque {k:#010x}: {n} pág. distintas" for k, n in sorted(ram["bloques"].items())[:12]]
            if ram["paginas_solo_aqui"]:
                difs_ram.append(f"{ram['paginas_solo_aqui']} páginas solo en la cámara")
            if ram["paginas_solo_referencia"]:
                difs_ram.append(f"{ram['paginas_solo_referencia']} páginas solo en el emulador")
            total = ram["paginas_distintas"] + ram["paginas_solo_aqui"] + ram["paginas_solo_referencia"]
            if total > 12 and len(difs_ram) == 12:
                difs_ram = difs_ram[:11] + [f"... y {total - 11} páginas más en {len(ram['bloques'])} bloques"]
            filas.append(fila(v, "RAM", difs_ram,
                              reglas, f"{ram['paginas_distintas']} de {ram['paginas_comunes']} páginas comunes"))
            filas.append(fila(v, "módulos (.data/.bss)",
                              [f"{n}: {d['aqui']} ≠ {d['referencia']}" for n, d in cmp_v["modulos_datos"].items()],
                              reglas))
            filas.append(fila(v, "respaldo LIRO",
                              [f"{k}: {d['bytes_distintos']} B distintos" for k, d in cmp_v["liro"].items()
                               if not d["iguales"]], reglas))
    pendientes = [f"[{x['version']}] {x['comprobacion']}: {d}" for x in filas for d in x["no_explicadas"]]
    return {"filas": filas, "no_explicadas": len(pendientes), "pendientes": pendientes,
            "veredicto": "SIN DIFERENCIAS NO EXPLICADAS" if not pendientes else "HAY DIFERENCIAS NO EXPLICADAS"}


def matriz(informe: dict) -> str:
    """La matriz del veredicto en texto: una fila por comprobación y una columna por versión."""
    versiones = sorted({f["version"] for f in informe["filas"]})
    estados = {(f["version"], f["comprobacion"]): f["estado"] for f in informe["filas"]}
    ancho = max([14] + [len(e) for e in estados.values()]) + 1  # que «SIN-CONTRAPARTE» no pise la columna siguiente
    lineas = [f"{'comprobación':<24}" + "".join(f"{v:>{ancho}}" for v in versiones)]
    for comp in dict.fromkeys(f["comprobacion"] for f in informe["filas"]):
        celdas = "".join(f"{estados.get((v, comp), '-'):>{ancho}}" for v in versiones)
        lineas.append(f"{comp:<24}{celdas}")
    return "\n".join(lineas)


def pila_maquina(carpeta: Path | None = None) -> dict:
    """El orden de la pila de parches lo fija `scripts/emu/maquina/orden.txt`, el mismo que lee `montar.sh`.

    No es alfabético: varios parches insertan en los mismos dos puntos de `sony_a6000.c` y solo aplican en el orden
    de la lista (tema 25 §2). Se devuelve además lo que rompe la pila: parches del directorio que no están en la lista
    (`huerfanos`), nombres de la lista sin fichero (`faltan`) y nombres repetidos. `montar.sh` y
    `tests/test_emu_wbi_25_integracion.py` fallan en los tres casos, y el veredicto también.
    """
    carpeta = carpeta or (ROOT / "scripts/emu/maquina")
    lista = carpeta / "orden.txt"
    orden = [ln.strip() for ln in lista.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.strip().startswith("#")] if lista.is_file() else []
    disco = sorted(p.name for p in carpeta.glob("*.patch"))
    return {"carpeta": str(carpeta), "lista": lista.name if lista.is_file() else None, "orden": orden,
            "huerfanos": sorted(set(disco) - set(orden)), "faltan": [n for n in orden if n not in set(disco)],
            "repetidos": sorted({n for n in orden if orden.count(n) > 1})}


def parches_maquina(ref: Path | None = None, carpeta: Path | None = None) -> dict:
    """Aplica la pila de `scripts/emu/maquina` en el orden de `orden.txt` sobre un `git archive` de 28455f9.

    Es lo que hace `scripts/emu/montar.sh` (`patch -p1 -N -s --fuzz=0` en el orden de la lista), pero sobre una copia
    en un directorio temporal: no escribe en el clon de la referencia ni necesita que esté limpio. Los parches van
    apilados, así que comprobarlos por separado contra el árbol limpio daría falsos negativos, y aplicarlos en orden
    alfabético los rompe: 134 (2/5 hunks) y 138 (1/11) fallaban por eso, no por estar mal.
    """
    pila = pila_maquina(carpeta)
    ref = ref or (ROOT / "references/external/a6k-emulator")
    if not (ref / "a6000-qemu").is_dir() or not (ref / ".git").exists():
        return {"commit": None, "resultado": "no comprobable: falta el clon de a6k-emulator", "parches": [], **pila}
    commit = subprocess.run(["git", "-C", str(ref), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True, check=False).stdout.strip()
    with tempfile.TemporaryDirectory() as t:
        tar = subprocess.run(["git", "-C", str(ref), "archive", "HEAD:a6000-qemu"],
                             capture_output=True, check=False)
        if tar.returncode:
            return {"commit": commit, "resultado": "no comprobable: sin árbol en ese commit", "parches": [], **pila}
        subprocess.run(["tar", "-x", "-C", t], input=tar.stdout, check=True)
        entorno = dict(os.environ, TMPDIR=t)  # `patch` y `git` escriben sus temporales en /tmp, compartida y pequeña
        resultado = []
        for nombre in pila["orden"]:
            parche = Path(pila["carpeta"]) / nombre
            if not parche.is_file():
                resultado.append({"parche": nombre, "aplica": False, "error": "orden.txt lo nombra y no existe"})
                continue
            chk = subprocess.run(["git", "apply", "-p1", "--check", str(parche)], cwd=t, capture_output=True,
                                 text=True, env=entorno, check=False)
            if chk.returncode:
                resultado.append({"parche": nombre, "aplica": False,
                                  "error": f"git apply --check: {(chk.stdout + chk.stderr).strip()[:300]}"})
                continue
            r = subprocess.run(["patch", "-p1", "-N", "-s", "--fuzz=0", "-i", str(parche)], cwd=t,
                               capture_output=True, text=True, env=entorno, check=False)
            salida = (r.stdout + r.stderr).strip()
            aplica = r.returncode == 0 and "fuzz" not in salida.lower()
            resultado.append({"parche": nombre, "aplica": aplica, "error": salida[:400] if not aplica else ""})
        rechazados = sorted(str(p.relative_to(t)) for p in Path(t).rglob("*.rej"))
    bien = (commit == COMMIT_MAQUINA and bool(resultado) and not pila["huerfanos"] and not pila["faltan"]
            and not pila["repetidos"] and not rechazados and all(x["aplica"] for x in resultado))
    return {"commit": commit, "esperado": COMMIT_MAQUINA, "parches": resultado, "rechazados": rechazados,
            **pila, "resultado": "aplican limpios" if bien else "revisar (commit o parches)"}


def captura_emulador(nand: Path, carpeta: Path, segundos: int) -> dict:
    """Arranca la NAND en el emulador `segundos` y guarda `bt.bin`, `kl.bin` y `dmesg.txt` de su DDR.

    Es la contraparte de las capturas de la cámara (`partNN.bin` + `bt.bin`/`kl.bin`) para `--veredicto --emulador`;
    usa la misma `Sesion` que `scripts/emu/completa.py`, sin tocar el emulador ni sus parches.
    """
    sys.path.insert(0, str(ROOT / "scripts/emu"))
    import completa  # type: ignore[import-not-found]  # solo lo necesitan las capturas del emulador

    carpeta.mkdir(parents=True, exist_ok=True)
    copia = carpeta / "arranque.nand"   # igual que `completa.py arrancar`: la NAND de partida no se toca
    subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
    s = completa.Sesion(copia, carpeta / "vm")
    try:
        time.sleep(segundos)
        (carpeta / "bt.bin").write_bytes(s.memoria(PA_BOOTTIME, N_BOOTTIME))
        (carpeta / "kl.bin").write_bytes(s.memoria(PA_KLOG, N_KLOG))
        dmesg = s.dmesg()
        (carpeta / "dmesg.txt").write_text("\n".join(dmesg))
        (carpeta / "klog.txt").write_text("\n".join(s.klog()))
    finally:
        s.para()
    perfil = perfil_boottime((carpeta / "bt.bin").read_bytes())
    return {"carpeta": str(carpeta), "nand": str(nand), "segundos": segundos, "perfil": perfil,
            "klog": len(lineas_klog((carpeta / "kl.bin").read_bytes())), "dmesg": len(dmesg)}


def cargar_esperadas(ruta: Path | None) -> list[dict]:
    """Añade al registro las diferencias explicadas que traiga un fichero JSON (las de los temas 8/9/11/13)."""
    if ruta is None:
        return list(ESPERADAS)
    extra = json.loads(ruta.read_text())
    faltan = [e for e in extra if not {"version", "comprobacion", "patron", "motivo"} <= set(e)]
    if faltan:
        raise ValueError(f"{ruta}: entradas sin version/comprobacion/patron/motivo: {faltan[:2]}")
    return [*ESPERADAS, *extra]


def veredicto(args: argparse.Namespace) -> int:
    """Comando único del criterio de éxito: matriz de las cinco versiones y código 0 solo si no queda nada suelto."""
    try:
        esperadas = cargar_esperadas(args.esperadas)
        informe = verificacion(args.emulador, tuple(args.versiones.split(",")) if args.versiones else (),
                               esperadas)
    except (KeyError, ValueError, OSError, struct.error) as e:
        print(f"FALLO {e}", file=sys.stderr)
        return 2
    print(matriz(informe))
    print()
    maquina = parches_maquina()
    maquina_ok = maquina["resultado"] == "aplican limpios"
    for f in informe["filas"]:
        if f["estado"] == "DIF":
            for d in f["no_explicadas"]:
                print(f"DIF  [{f['version']}] {f['comprobacion']}: {d}")
        elif f["estado"] == "ESPERADA":
            for d in f["explicadas"]:
                print(f"EXP  [{f['version']}] {f['comprobacion']}: {d}")
    print(f"\n{informe['veredicto']}: {informe['no_explicadas']} diferencias sin explicar de "
          f"{len(informe['filas'])} casillas")
    print(f"parches de máquina sobre a6k-emulator {maquina.get('esperado', COMMIT_MAQUINA)}: "
          f"{maquina['resultado']} (HEAD {maquina['commit']}, orden de "
          f"scripts/emu/maquina/{maquina.get('lista') or 'orden.txt'}, {len(maquina['parches'])} parches)")
    for x in maquina["parches"]:
        if not x["aplica"]:
            print(f"DIF  parche {x['parche']}: {x['error']}")
    for n in maquina.get("huerfanos", []):
        print(f"DIF  parche {n}: está en scripts/emu/maquina y no en orden.txt (la pila no lo aplicaría)")
    for n in maquina.get("faltan", []):
        print(f"DIF  parche {n}: orden.txt lo nombra y no existe en scripts/emu/maquina")
    for n in maquina.get("repetidos", []):
        print(f"DIF  parche {n}: orden.txt lo repite")
    for n in maquina.get("rechazados", []):
        print(f"DIF  hunks rechazados tras la pila: {n}")
    if args.json:
        args.json.write_text(json.dumps({**informe, "parches_maquina": maquina}, indent=1, ensure_ascii=False))
    return 0 if informe["no_explicadas"] == 0 and maquina_ok else 1


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paquete", type=Path, nargs="?")
    p.add_argument("--volcado", type=Path, help="WBI1 sellada (fichero o carpeta de trozos), auditada contra el paquete")
    p.add_argument("--referencia", type=Path, help="paquete de referencia (Sony) para comparar")
    p.add_argument("--base-411", action="store_true",
                   help="compara con la base de los CFW: el 4.11 y la WBI1 que selló la cámara (wbi_parche.py)")
    p.add_argument("--json", type=Path, help="informe completo")
    p.add_argument("--desensamblar", metavar="PROCESO:VA:BYTES[:thumb|arm]",
                   help="lista byte a byte la RAM de la foto (PROCESO = nombre o 'kernel') y termina")
    p.add_argument("--veredicto", action="store_true",
                   help="matriz de las cinco capturas del repo contra lo medido en la cámara y contra el emulador, "
                        "más la pila de scripts/emu/maquina en el orden de orden.txt (0 = nada pendiente, 1 = queda, "
                        "2 = no se pudo auditar)")
    p.add_argument("--emulador", type=Path,
                   help="carpeta con <versión>/{bt.bin,kl.bin,wbi.bin} del emulador para la contraparte")
    p.add_argument("--versiones", help="solo estas versiones del veredicto, separadas por comas (4.11,4.20)")
    p.add_argument("--esperadas", type=Path, help="JSON con diferencias ya explicadas que se añaden al registro")
    p.add_argument("--captura-emulador", type=Path, metavar="NAND",
                   help="arranca la NAND en el emulador y deja bt.bin/kl.bin en --json-carpeta (con --segundos)")
    p.add_argument("--segundos", type=int, default=150, help="duración de la captura del emulador")
    args = p.parse_args()
    if args.veredicto:
        return veredicto(args)
    if args.captura_emulador:
        if not args.json:
            p.error("--captura-emulador necesita --json CARPETA para dejar las capturas")
        print(json.dumps(captura_emulador(args.captura_emulador, args.json, args.segundos), indent=1,
                         ensure_ascii=False, default=str))
        return 0
    if args.paquete is None:
        p.error("falta el paquete (o usa --veredicto)")
    if args.desensamblar:
        if args.volcado:
            p.error("--desensamblar requiere la WBI dentro del paquete")
        proc, va, n, *modo = args.desensamblar.split(":")
        print("\n".join(listado(args.paquete, proc, int(va, 16), int(n, 0), (modo or ["arm"])[0])))
        return 0
    try:
        a = audita(args.paquete, args.volcado)
    except (KeyError, ValueError, struct.error) as e:
        print(f"FALLO {e}", file=sys.stderr)
        return 1
    ref = audita(args.referencia) if args.referencia else None
    if args.base_411:
        import wbi_parche as W
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "wbi").write_bytes(W.wbi_base())
            ref = audita(W.BASE_DAT, Path(t) / "wbi")
    informe = {"auditada": a, "fallos": fallos(a, ref)}
    print(resumen(a))
    if ref:
        informe["referencia"] = ref
        informe["fallos_referencia"] = fallos(ref, None)
        informe["diferencias"] = comparar(a, ref)
        print(resumen(ref))
    for f in informe["fallos"]:
        print("FALLO", f)
    for x in (a, ref):  # fuera del JSON: claves de tupla y bytes crudos
        if x:
            x.pop("rw_im_elf", None)
            x["ram_resumen"] = {"paginas": len(x.pop("ram", {}))}
            for v in x["liro"].values():
                v.pop("_datos", None)
    if args.json:
        args.json.write_text(json.dumps(informe, indent=1, ensure_ascii=False, default=lambda o: sorted(o) if isinstance(o, set) else None if isinstance(o, bytes) else str(o)))
    return 1 if informe["fallos"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
