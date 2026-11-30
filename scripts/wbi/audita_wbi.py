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
import re
import struct
import subprocess
import sys
import tempfile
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
            malas.append((o, ""))
    res = "iguales" if not malas else "distintas"
    det = {}
    if malas:
        det = {**diferencia(real, pagina_f, va, [o for o, _ in malas]), "motivos": sorted({m for _, m in malas if m})[:4],
               "palabras_distintas": len(malas)}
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
CTX = ("DACR", "CPACR", "TTBCR", "TTBR0", "TTBR1", "CONTEXTIDR", "TPIDRURW", "TPIDRURO", "TPIDRPRW", "PRRR", "NMRR",
       "SCTLR", "ACTLR")


def contexto_cpu(r: Ram) -> dict[str, int]:
    k = r.u(SLEEP_SAVE_SP) - 0x40000000
    return {n: r.u(k + 4 * i) for i, n in enumerate(CTX)}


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


def audita(origen: Path, volcado: Path | None = None) -> dict:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        ms, etiqueta = miembros(origen, tmp)
        wbi = volcado.read_bytes() if volcado else ms[PD + "nflasha5"]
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
                "contexto_cpu": {n: hex(v) for n, v in contexto_cpu(r).items()},
                "modulos": modulos(r, pgd, fich, Kernel()), "procesos": lista, "hilos": hilos, **resumen}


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


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paquete", type=Path)
    p.add_argument("--volcado", type=Path, help="WBI1 sellada, auditada contra los ficheros del paquete")
    p.add_argument("--referencia", type=Path, help="paquete de referencia (Sony) para comparar")
    p.add_argument("--base-411", action="store_true",
                   help="compara con la base de los CFW: el 4.11 y la WBI1 que selló la cámara (wbi_parche.py)")
    p.add_argument("--json", type=Path, help="informe completo")
    p.add_argument("--desensamblar", metavar="PROCESO:VA:BYTES[:thumb|arm]",
                   help="lista byte a byte la RAM de la foto (PROCESO = nombre o 'kernel') y termina")
    args = p.parse_args()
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
            for v in x["liro"].values():
                v.pop("_datos", None)
    if args.json:
        args.json.write_text(json.dumps(informe, indent=1, ensure_ascii=False, default=lambda o: sorted(o) if isinstance(o, set) else None if isinstance(o, bytes) else str(o)))
    return 1 if informe["fallos"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
