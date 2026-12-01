#!/usr/bin/env python3
"""Diff global de RAM entre dos WBI1: qué cambia, en qué espacio virtual y por qué.

Uso (raíz del repo):
  .venv/bin/python scripts/wbi/diff_ram.py --a SPEC --b SPEC [--json SALIDA]

SPEC puede ser:
  - un `.dat` de paquete (se descifra con el arnés),
    p. ej. build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat
  - un directorio de miembros del tar (con `0700_part_image/dev/nflasha5`)
  - un directorio con trozos `part00.bin`… (volcado de la cámara)
  - un fichero WBI1

Reconstruye el espacio de direcciones de cada imagen (símbolos del kernel por kallsyms, zona de módulos por las
tablas de páginas, mapeos de usuario por las tablas de cada `mm`, pilas de tarea, tablas de páginas) y compara las
dos imágenes *por espacio virtual*: una página movida de dirección física no es una diferencia; una página en la
misma dirección con otro contenido, sí. Cada palabra distinta se clasifica y se le busca el símbolo que la
contiene. Solo lee ficheros del PC; no toca la cámara.

Convenio de direcciones: todo el modelo vive en el espacio lineal del kernel (`PAGE_OFFSET` = 0x40000000), que es
el que usan `snapram.Ram` (sección física − 0x40000000) y las PTE traducidas. Dirección física = VA + 0x40000000.
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
import audita_wbi as A
from hilos_wbi import Kernel
from snapram import Missing, Ram

KERNEL_INICIO = 0x40000000
KERNEL_FIN = 0x58000000      # 384 MiB de RAM (última sección del volcado: 0x9682f000)
MODULOS = (0x3F000000, 0x40000000)
T_STACK = 0x08               # task->stack (T_STATE 0, T_SAVED 4, T_STACK 8)
TEXT_ETEXT = 0x40333024      # _etext de kallsyms
USER_FIN = 0x40000000        # VMSPLIT_1G
VMLINUX = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin"
KERNEL_BASE = 0x40038000     # PA 0x80038000 (audita_wbi.KERNEL_VA)
KERNEL_END = KERNEL_BASE + (((VMLINUX.stat().st_size if VMLINUX.is_file() else 0x3512C0) + 0xFFF) & ~0xFFF)
KO_DIRS = (ROOT / "analysis/camera-extract/main/initrd.img_unpacked/kmod",   # los de arranque
           ROOT / "analysis/camera-extract/usr/kmod",
           ROOT / "analysis/camera-extract/rootfs/kmod")


# ------------------------------------------------------------------ carga
def carga(spec: Path, tmp: Path) -> tuple[bytes, str]:
    """Bytes de la WBI1 de una imagen y su etiqueta."""
    if spec.is_dir() and (spec / "part00.bin").is_file():
        partes = sorted(spec.glob("part[0-9][0-9].bin"))
        return b"".join(p.read_bytes() for p in partes), f"{spec.name} ({len(partes)} trozos)"
    if spec.is_dir() and (spec / (A.PD + "nflasha5")).is_file():
        return (spec / (A.PD + "nflasha5")).read_bytes(), spec.name
    if spec.is_dir() or spec.suffix == ".dat":
        ms, etiqueta = A.miembros(spec, tmp)
        return ms[A.PD + "nflasha5"], etiqueta
    return spec.read_bytes(), spec.name


def secciones(datos: bytes):
    """(phys, size, contenido) de cada sección de la WBI1, sin pasar por un fichero temporal."""
    sys.path.insert(0, str(ROOT / "references/fwtool"))
    from fwtool.sony import wbi as W  # type: ignore[import-not-found]

    for c in W.readWbi(io.BytesIO(datos)):
        yield c.physicalAddr, c.size, bytes(c.contents.read())


# ------------------------------------------------------------------ imágenes del paquete
class Mod:
    """Un `.ko` del paquete: secciones con sus bytes y símbolos por sección (desplazamiento dentro de ella)."""

    def __init__(self, ruta: Path):
        from elftools.elf.elffile import ELFFile

        self.ruta = ruta
        datos = ruta.read_bytes()
        e = ELFFile(io.BytesIO(datos))
        self.secs: dict[str, dict] = {}
        for sec in e.iter_sections():
            flags, tipo = sec["sh_flags"], sec["sh_type"]
            if not flags & 0x2 or sec.name in (".symtab", ".strtab", ".shstrtab") or sec.name.startswith(".debug"):
                continue
            cuerpo = b"" if tipo == 8 else sec.data()      # SHT_NOBITS = .bss
            rel = e.get_section_by_name(f".rel{sec.name}")
            relocs = {r["r_offset"] for r in rel.iter_relocations()} if rel else set()  # type: ignore[attr-defined]
            self.secs[sec.name] = {"size": sec["sh_size"], "align": sec["sh_addralign"] or 1,
                                   "tipo": tipo, "data": cuerpo, "relocs": relocs,
                                   "flags": int(flags)}
        self.syms: dict[str, list[tuple[int, str, int]]] = {n: [] for n in self.secs}
        st = e.get_section_by_name(".symtab")
        shndx = {i: sec.name for i, sec in enumerate(e.iter_sections())}
        for s in st.iter_symbols() if st else []:  # type: ignore[attr-defined]
            tipo = s["st_info"]["type"]
            if tipo == "STT_SECTION" or not s.name:
                continue
            nom_sec = shndx.get(s["st_shndx"])
            if nom_sec in self.syms:
                self.syms[nom_sec].append((s["st_value"], s.name, s["st_size"]))
        for v in self.syms.values():
            v.sort()


_MOD: dict[str, Mod | None] = {}


def ko(nombre: str) -> Mod | None:
    if nombre not in _MOD:
        ruta = next((d / f"{nombre}.ko" for d in KO_DIRS if (d / f"{nombre}.ko").is_file()), None)
        _MOD[nombre] = Mod(ruta) if ruta else None
    return _MOD[nombre]


def ancla(m: Mod, blob: bytes) -> dict[str, int]:
    """Base de cada sección dentro del core, medida por contenido (el orden del cargador no se supone).

    Se busca una ventana de 8 B de la sección que aparezca pocas veces en el core y se acepta la base solo si
    coinciden *todas* las demás ventanas no reubicadas. Si una sección no se puede anclar (p. ej. `.data` diminuta
    y llena de reubicaciones) se deja fuera: el símbolo se citará como `core+0x…`, nunca inventado.
    """
    bases: dict[str, int] = {}
    for nombre, sec in m.secs.items():
        cuerpo, relocs = sec["data"], sec["relocs"]
        if sec["tipo"] == 8 or len(cuerpo) < 16:
            continue                       # .bss no tiene bytes con los que anclarse
        paso = max(4, (len(cuerpo) - 8) // 200 or 4)
        muestras = [o for o in range(0, len(cuerpo) - 8, paso)
                    if not any((o + k) in relocs for k in range(0, 8, 4)) and cuerpo[o:o + 8].count(0) < 8]
        mejor: tuple[int, int] | None = None      # (aciertos, base)
        for o in muestras:
            w = cuerpo[o:o + 8]
            pos: list[int] = []
            i = blob.find(w)
            while i >= 0 and len(pos) < 24:
                pos.append(i)
                i = blob.find(w, i + 1)
            for p in pos:
                base = p - o
                if base < 0 or base + len(cuerpo) > len(blob):
                    continue
                aciertos = sum(1 for q in muestras if blob[base + q:base + q + 8] == cuerpo[q:q + 8])
                if mejor is None or aciertos > mejor[0]:
                    mejor = (aciertos, base)
            if mejor and mejor[0] >= max(4, len(muestras) * 4 // 10):
                break
        if mejor and mejor[0] >= max(4, len(muestras) * 4 // 10):
            bases[nombre] = mejor[1]
    return bases


# ------------------------------------------------------------------ imagen
class Imagen:
    """Una WBI1 decodificada y atribuida a espacios (kernel, módulos, usuario, pilas, tablas)."""

    def __init__(self, datos: bytes, etiqueta: str, tmp: Path):
        self.etiqueta = etiqueta
        self.firma = datos[:4].decode("latin1")
        self.ruta = tmp / ((re.sub(r"[^0-9A-Za-z]+", "_", etiqueta)[:40] or "img") + ".wbi")
        self.ruta.write_bytes(datos)
        self.r = r = Ram(self.ruta)
        self.paginas: dict[int, bytes] = {}          # VA lineal -> 4 KiB
        self.secs: list[tuple[int, int]] = []        # (phys, size)
        for pa, size, c in secciones(datos):
            self.secs.append((pa, size))
            for o in range(0, size, 4096):
                self.paginas[pa - KERNEL_INICIO + o] = c[o:o + 4096]
        self.k = Kernel()
        _base, mm = next(r.tasks(b"im.elf"))
        self.pgd = r.u(mm + A.MM_PGD)
        self.tareas = A.tareas(r)
        self.off_pid = A.mide_pid(r, self.tareas)
        self.z = A.ZonaModulos(r, self.pgd)
        self.modulos = A.lista_modulos(self.z)
        self._atribuye()

    # -- lectura sobre la propia instantánea
    def lee(self, a: int, n: int) -> bytes:
        out = b""
        while n:
            p = self.paginas.get(a & ~4095)
            if p is None:
                raise Missing(hex(a))
            k = min(n, 4096 - (a & 4095))
            out += p[a & 4095:(a & 4095) + k]
            a, n = a + k, n - k
        return out

    def u(self, a: int) -> int:
        return struct.unpack("<I", self.lee(a, 4))[0]

    # -- tablas de páginas de un mm (espacio de usuario)
    def tablas(self, pgd: int) -> tuple[dict[int, int], dict[int, tuple[int, str]]]:
        tablas: dict[int, int] = {}
        pags: dict[int, tuple[int, str]] = {}
        try:
            base = self.lee(pgd, 16384)
        except Missing:
            return tablas, pags
        lee, duenio = self.lee, self.procesos.get(pgd, hex(pgd))
        for i in range(MODULOS[0] >> 20):          # 0 … 0x3F000000 (la zona de módulos se copia en cada pgd)
            e = struct.unpack_from("<I", base, 4 * i)[0]
            if not e:
                continue
            if e & 1:                              # tabla gruesa (256 entradas de 4 KiB)
                l2 = (e & ~1023) - 0x40000000
                tablas.setdefault(l2, 0)
                try:
                    l2d = lee(l2, 1024)
                except Missing:
                    continue
                for j in range(256):
                    e2 = struct.unpack_from("<I", l2d, 4 * j)[0]
                    if e2 & 3 == 0:
                        continue
                    pags[(e2 & 0xFFFFF000) - 0x40000000] = ((i << 20) | (j << 12), duenio)
            elif e & 2:                            # sección de 1 MiB
                for o in range(0, 1 << 20, 4096):
                    pags[((e & 0xFFF00000) + o) - 0x40000000] = ((i << 20) + o, duenio)
        return tablas, pags

    # -- mapeos de un mm, para nombrar las páginas de usuario
    def mapeos(self, mm: int, ruta_de) -> list[tuple[int, int, str]]:
        out = []
        v = self.r.u(mm)
        for _ in range(4096):
            if not v:
                break
            try:
                ini, fin = self.r.u(v + A.V_START), self.r.u(v + A.V_END)
                fp = self.r.u(v + A.V_FILE)
                ruta = ruta_de(fp) if fp else None
            except (Missing, ValueError, AssertionError):
                break
            out.append((ini, fin, ruta or "[anónimo]"))
            v = self.r.u(v + A.V_NEXT)
        return out

    def _atribuye(self) -> None:
        self.clase: dict[int, tuple[str, str]] = {}
        self.ptab: dict[int, str] = {}
        self.usuario: dict[int, tuple[int, str, str]] = {}   # página -> (VA, proceso, mapeo)
        self.procesos: dict[int, str] = {}

        def pon(a: int, clase: str, detalle: str) -> None:
            self.clase.setdefault(a & ~4095, (clase, detalle))

        # 1. procesos: mm distintos y sus tablas
        mms: dict[int, str] = {}
        for t, comm, mm in self.tareas:
            if mm:
                mms.setdefault(mm, comm)
        pidsmm: dict[int, tuple[str, int, int]] = {}
        pidmm: dict[int, int] = {}
        if self.off_pid is not None:
            for t, comm, mm in self.tareas:
                try:
                    pidmm.setdefault(mm, self.r.u(t + self.off_pid))
                except Missing:
                    pass
        for mm, comm in mms.items():
            try:
                pgd = self.r.u(mm + A.MM_PGD)
            except Missing:
                continue
            pid = pidmm.get(mm, 0)
            pidsmm[mm] = (comm, pid, pgd)
            self.procesos[pgd] = f"{comm}[{pid}]" if pid else comm
        for mm, (comm, pid, pgd) in sorted(pidsmm.items()):
            tablas, pags = self.tablas(pgd)
            for pa in tablas:
                self.ptab.setdefault(pa, self.procesos[pgd])
            self.usuario.update({pa: (va, self.procesos[pgd], "[?]") for pa, (va, _) in pags.items()
                                 if pa not in self.usuario and pa in self.paginas})
            for pa in tablas:
                if pa not in self.paginas:
                    self.ptab.pop(pa, None)
        # 2. nombres de los mapeos (mmap del líder de cada proceso)
        try:
            _, ruta_de = A.resolutor(self.r)
        except (Missing, ValueError, AssertionError):
            ruta_de = None
        self.rangos: dict[str, list[tuple[int, int, str]]] = {}
        for mm, (comm, pid, pgd) in sorted(pidsmm.items()):
            if not ruta_de:
                break
            try:
                self.rangos[self.procesos[pgd]] = self.mapeos(mm, ruta_de)
            except Missing:
                pass
        # 3. pilas de tarea (8 KiB), por (comm, pid)
        self.pilas: dict[tuple[str, int], list[int]] = {}
        for t, comm, _ in self.tareas:
            try:
                pa = self.r.u(t + T_STACK)
                pid = self.r.u(t + self.off_pid) if self.off_pid is not None else 0
            except Missing:
                continue
            self.pilas.setdefault((comm, pid), [])
            for o in (0, 4096):
                self.pilas[(comm, pid)].append(pa + o)
                pon(pa + o, "pila", f"{comm}[{pid}]")
        # 4. zona de módulos: se compara por VA de módulo, no por página física
        self.core: dict[str, int] = {}
        self.tam_modulo: dict[str, int] = {}
        self.modulos_va: dict[str, dict[int, int]] = {}
        for nombre, m in self.modulos:
            try:
                core, size = self.z.u(m + A.M_CORE), self.z.u(m + A.M_CORE_SIZE)
            except Missing:
                continue
            self.core[nombre] = core
            self.modulos_va[nombre] = {}
            self.tam_modulo[nombre] = size
            for va in range(core & ~4095, core + size, 4096):
                pag = self.z.lin.get(va)
                if pag is not None:
                    self.modulos_va[nombre][va - core] = pag
                    pon(pag, "modulo", nombre)
        # 4b. base real de cada sección de cada módulo, medida por contenido
        self.anclas: dict[str, dict[str, int]] = {}
        for nombre, m in self.modulos:
            cmod, mod = self.core.get(nombre), ko(nombre)
            if cmod is None or mod is None:
                continue
            core = cmod
            try:
                blob = self.z.lee(core, self.z.u(m + A.M_CORE_SIZE))
            except Missing:
                continue
            bases = ancla(mod, blob)
            ultimo = max((b + mod.secs[c]["size"] for c, b in bases.items()), default=0)
            bss = mod.secs.get(".bss")
            tam = self.z.u(m + A.M_CORE_SIZE)
            if bss and ultimo and ultimo <= tam and tam - bss["size"] >= ultimo \
                    and (tam - bss["size"]) % bss["align"] == 0 and tam - bss["size"] + bss["size"] == tam:
                bases[".bss"] = tam - bss["size"]   # .bss va al final del core (alineada y pegada al final)
            self.anclas[nombre] = bases
        # 5. resto del espacio lineal del kernel: imagen del kernel o montón
        for a in list(self.paginas):
            if a in self.clase or a in self.usuario:
                continue
            pon(a, *self._kernel_clase(a, self.k.simbolo(a)))
        # 6. lo que no cuadre: se declara
        for a in self.paginas:
            if a not in self.clase and a not in self.usuario:
                pon(a, "fuera-de-espacio", "")
                self.ptab.pop(a, None)

    def _kernel_clase(self, va: int, nombre: str) -> tuple[str, str]:
        base = nombre.split("+")[0]
        if va < KERNEL_BASE:
            return "kernel:reservado", base
        if va < TEXT_ETEXT:
            return "kernel:texto", base
        if va < KERNEL_END:
            return "kernel:datos", base
        return "kernel:monton", base

    def simbolo_mod(self, nombre: str, off: int) -> str:
        """Sección y símbolo del `.ko` que contiene el desplazamiento `off` del core (base medida por contenido)."""
        import bisect

        mod = ko(nombre)
        if mod is None:
            return f"core+{off:#x}"
        for sec, base in sorted(self.anclas.get(nombre, {}).items(), key=lambda x: x[1]):
            if not base <= off < base + mod.secs[sec]["size"]:
                continue
            o = off - base
            syms = mod.syms.get(sec) or []
            if not syms:
                return f"{sec}+{o:#x}"
            dirs = [t[0] for t in syms]
            i = bisect.bisect_right(dirs, o) - 1
            if i < 0:
                return f"{sec}+{o:#x}"
            va, nom, size = syms[i]
            if (size and o < va + size) or (i + 1 < len(syms) and o < syms[i + 1][0]):
                return f"{sec}:{nom}+{o - va:#x}"
            return f"{sec}+{o:#x}"
        return f"core+{off:#x}"

    def mapeo_de(self, proceso: str, va: int) -> str:
        for ini, fin, ruta in self.rangos.get(proceso, []):
            if ini <= va < fin:
                return ruta
        return "[?]"

    def censo(self) -> dict[str, int]:
        c: collections.Counter[str] = collections.Counter()
        for a in self.paginas:
            if a in self.usuario:
                c["usuario"] += 1
            elif a in self.ptab:
                c["tabla"] += 1
            else:
                c[self.clase.get(a, ("?", ""))[0]] += 1
        return dict(c)


# ------------------------------------------------------------------ clasificación de un cambio
def clase_valor(x: int, y: int, tabla: bool = False) -> str:
    """Qué tipo de palabra cambia (heurística explícita; el informe la usa tal cual)."""
    if x == y:
        return "igual"
    if tabla and (x & 0xFFF) == (y & 0xFFF):
        return "pte-misma-atribucion"          # sólo cambia la página a la que apunta la entrada
    if KERNEL_INICIO <= x < KERNEL_FIN and KERNEL_INICIO <= y < KERNEL_FIN:
        return "puntero-lineal"
    if MODULOS[0] <= x < MODULOS[1] and MODULOS[0] <= y < MODULOS[1]:
        return "puntero-modulo"
    if x < 0x1000 and y < 0x1000:
        return "bandera"
    if max(x, y) < 0x100000:
        return "contador"
    if 0x5C000000 < x < 0x70000000 and 0x5C000000 < y < 0x70000000:
        return "reloj-epoch"
    if x in (0, 0xFFFFFFFF) or y in (0, 0xFFFFFFFF):
        return "centinela"
    if x < USER_FIN or y < USER_FIN:
        return "puntero-usuario"
    return "valor"


def texto_ascii(b: bytes) -> bool:
    return all(0x20 <= c < 0x7F for c in b) and len(b) >= 4


# ------------------------------------------------------------------ comparación
def _cuenta(g: dict[str, Any], pa: bytes, pb: bytes, clase: str, det: str, im_a: Imagen,
            nombre_mod: str | None = None, base_mod: int = 0, fin: int = 4096) -> None:
    g["paginas"] += 1
    for o in range(0, min(fin, 4096), 4):
        x = struct.unpack_from("<I", pa, o)[0]
        y = struct.unpack_from("<I", pb, o)[0]
        if x == y:
            continue
        g["palabras"] += 1
        g["tipos"][clase_valor(x, y)] += 1
        if nombre_mod is not None:
            off = base_mod + o
            g["simbolos"][im_a.simbolo_mod(nombre_mod, off)] += 1
        elif clase == "kernel:texto":
            g["simbolos"][im_a.k.simbolo(base_mod + o)] += 1
        elif clase in ("kernel:datos", "kernel:reservado"):
            g["simbolos"][f"{base_mod + o:#x}"] += 1


def compara(im_a: Imagen, im_b: Imagen) -> dict[str, Any]:
    """Compara por espacio: imagen del kernel, montón, módulos (por VA), pilas (por tarea) y usuario."""
    res: dict[str, Any] = {}

    def grupo(clave: str) -> dict[str, Any]:
        g: dict[str, Any] = {"clase": clave, "paginas": 0, "palabras": 0,
                             "tipos": collections.Counter(), "simbolos": collections.Counter(),
                             "detalle": collections.Counter(), "vas": []}
        return res.setdefault(clave, g)

    # 1. espacio lineal del kernel (identidad PA↔VA): texto, datos de la imagen y montón
    for a in sorted(set(im_a.paginas) & set(im_b.paginas)):
        if a in im_a.usuario or a in im_b.usuario:
            continue
        clase, det = im_a.clase.get(a, ("fuera-de-espacio", ""))
        if clase in ("modulo", "pila"):
            continue
        pa, pb = im_a.paginas[a], im_b.paginas[a]
        if pa == pb:
            continue
        clave = f"kernel:texto:{det}" if clase == "kernel:texto" else clase
        g = grupo(clave)
        if len(g["vas"]) < 400:
            g["vas"].append(a)
        _cuenta(g, pa, pb, clase, det, im_a, None, a)
    # 2. módulos: mismos VA (el cargador los coloca en el mismo sitio en las dos imágenes)
    for nombre in sorted(set(im_a.modulos_va) & set(im_b.modulos_va)):
        va_a, va_b = im_a.modulos_va[nombre], im_b.modulos_va[nombre]
        mod_tam = im_a.tam_modulo[nombre]
        g = grupo(f"modulo:{nombre}")
        for off in sorted(set(va_a) & set(va_b)):
            pga = im_a.paginas.get(va_a[off])
            pgb = im_b.paginas.get(va_b[off])
            if pga is None or pgb is None or pga == pgb:
                continue
            fin = min(4096, im_a.core[nombre] + mod_tam - (im_a.core[nombre] + off))
            _cuenta(g, pga, pgb, "modulo", nombre, im_a, nombre, off, fin)
    # 3. pilas de tarea: por (comm, pid) y desplazamiento dentro de la pila
    g = grupo("pila")
    for par in set(im_a.pilas) & set(im_b.pilas):
        for a, b in zip(im_a.pilas[par], im_b.pilas[par], strict=False):
            pga = im_a.paginas.get(a)
            pgb = im_b.paginas.get(b)
            if pga is None or pgb is None or pga == pgb:
                continue
            g["paginas"] += 1
            g["detalle"][f"{par[0]}[{par[1]}]"] += 1
            for o in range(0, 4096, 4):
                if pga[o:o + 4] != pgb[o:o + 4]:
                    g["palabras"] += 1
                    g["tipos"][clase_valor(struct.unpack_from("<I", pga, o)[0],
                                           struct.unpack_from("<I", pgb, o)[0])] += 1
    return res


def compara_usuario(im_a: Imagen, im_b: Imagen, res: dict[str, Any]) -> dict[str, Any]:
    """Páginas de usuario por (proceso, VA): mismo mapeo en las dos imágenes, distinto contenido."""
    def indice(im: Imagen) -> dict[tuple[str, int], int]:
        d: dict[tuple[str, int], int] = {}
        for pa, (va, proc, _) in im.usuario.items():
            if pa in im.paginas:
                d.setdefault((proc, va), pa)
        return d

    ia, ib = indice(im_a), indice(im_b)
    info: dict[str, Any] = {"paginas": 0, "palabras": 0, "procesos": collections.Counter(),
            "mapeos": collections.Counter(), "solo_en_a": collections.Counter(),
            "solo_en_b": collections.Counter(), "paginas_solo_a": 0, "paginas_solo_b": 0}
    for clave in set(ia) & set(ib):
        pga, pgb = im_a.paginas[ia[clave]], im_b.paginas[ib[clave]]
        if pga == pgb:
            continue
        proc, va = clave
        mapeo = f"{im_a.mapeo_de(proc, va)}"
        info["paginas"] += 1
        info["procesos"][proc] += 1
        info["mapeos"][mapeo] += 1
        for o in range(0, 4096, 4):
            if pga[o:o + 4] != pgb[o:o + 4]:
                info["palabras"] += 1
    for clave in set(ia) - set(ib):
        info["solo_en_a"][clave[0]] += 1
        info["paginas_solo_a"] += 1
    for clave in set(ib) - set(ia):
        info["solo_en_b"][clave[0]] += 1
        info["paginas_solo_b"] += 1
    res["usuario"] = {"clase": "usuario", "paginas": info["paginas"], "palabras": info["palabras"],
                      "tipos": collections.Counter(), "simbolos": collections.Counter(), "vas": []}
    res["_usuario"] = info
    return info


def palabras(im_a: Imagen, im_b: Imagen, clase: str, tope: int) -> list[str]:
    """Diferencias palabra a palabra de una clase, con su símbolo y los dos valores."""
    out: list[str] = []

    def linea(va: int, x: int, y: int, etiqueta: str) -> None:
        out.append(f"{va:#010x} {etiqueta:44s} A={x:#010x} B={y:#010x} {clase_valor(x, y)}")

    if clase.startswith("modulo:"):
        nombre = clase.split(":", 1)[1]
        va_a, va_b = im_a.modulos_va.get(nombre, {}), im_b.modulos_va.get(nombre, {})
        for off in sorted(set(va_a) & set(va_b)):
            pa, pb = im_a.paginas.get(va_a[off]), im_b.paginas.get(va_b[off])
            if pa is None or pb is None:
                continue
            for o in range(0, 4096, 4):
                x, y = struct.unpack_from("<I", pa, o)[0], struct.unpack_from("<I", pb, o)[0]
                if x != y:
                    linea(im_a.core[nombre] + off + o, x, y, im_a.simbolo_mod(nombre, off + o))
                    if len(out) >= tope:
                        return out
    elif clase in ("kernel:datos", "kernel:texto", "kernel:reservado", "kernel:monton"):
        for a in sorted(set(im_a.paginas) & set(im_b.paginas)):
            if a in im_a.usuario or a in im_b.usuario:
                continue
            c, _ = im_a.clase.get(a, ("", ""))
            if c != clase:
                continue
            pa, pb = im_a.paginas[a], im_b.paginas[a]
            for o in range(0, 4096, 4):
                x, y = struct.unpack_from("<I", pa, o)[0], struct.unpack_from("<I", pb, o)[0]
                if x != y:
                    linea(a + o, x, y, im_a.k.simbolo(a + o))
                    if len(out) >= tope:
                        return out
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--a", type=Path, required=True, help="imagen A (paquete .dat, miembros, trozos o WBI1)")
    p.add_argument("--b", type=Path, required=True, help="imagen B")
    p.add_argument("--json", type=Path, help="volcar el informe completo")
    p.add_argument("--top", type=int, default=10, help="símbolos por clase en la salida")
    p.add_argument("--palabras", metavar="CLASE", action="append", default=[],
                   help="vuelca palabra a palabra las diferencias de una clase (p. ej. modulo:upm)")
    p.add_argument("--max-palabras", type=int, default=60)
    p.add_argument("--tmp", type=Path, default=Path.home() / ".cache/a6000-emu/tmp-diff-ram",
                   help="directorio de trabajo (las WBI se escriben ahí: /tmp es tmpfs en este equipo)")
    args = p.parse_args()
    args.tmp.mkdir(parents=True, exist_ok=True)
    tmp = args.tmp
    da, la = carga(args.a, tmp)
    db, lb = carga(args.b, tmp)
    im_a, im_b = Imagen(da, la, tmp), Imagen(db, lb, tmp)
    for et, im in ((la, im_a), (lb, im_b)):
        print(f"{et}: firma {im.firma} secciones {len(im.secs)} páginas {len(im.paginas)} censo {im.censo()}")
    res = compara(im_a, im_b)
    u = compara_usuario(im_a, im_b, res)
    for clave in sorted(res):
        if clave.startswith("_"):
            continue
        g = res[clave]
        print(f"{clave:26s} {g['paginas']:5d} págs {g['palabras']:7d} palabras {dict(g['tipos'])}")
        for n, c in g["simbolos"].most_common(args.top):
            print(f"     {n}: {c}")
    print(f"usuario: {u['paginas']} págs {u['palabras']} palabras; solo en A "
          f"{u['paginas_solo_a']} / solo en B {u['paginas_solo_b']}")
    for n, c in u["procesos"].most_common(args.top):
        print(f"     proceso {n}: {c}")
    for n, c in u["mapeos"].most_common(args.top):
        print(f"     mapeo {n}: {c}")
    print("     solo en A:", u["solo_en_a"].most_common(8))
    print("     solo en B:", u["solo_en_b"].most_common(8))
    for clase in args.palabras:
        print(f"--- {clase}")
        for linea in palabras(im_a, im_b, clase, args.max_palabras):
            print(linea)
    if args.json:
        limpio = {k: {**v, "tipos": dict(v["tipos"]), "simbolos": dict(v["simbolos"]),
                      "detalle": dict(v.get("detalle", {})), "vas": [hex(x) for x in v["vas"]]}
                  for k, v in res.items() if not k.startswith("_")}
        limpio["usuario"].update({k: (dict(u[k]) if isinstance(u[k], collections.Counter) else u[k])
                                  for k in ("procesos", "mapeos", "solo_en_a", "solo_en_b",
                                            "paginas_solo_a", "paginas_solo_b")})
        args.json.write_text(json.dumps(limpio, indent=1))
    for f in tmp.glob("*.wbi"):
        f.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
