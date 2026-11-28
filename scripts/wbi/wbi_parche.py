"""WBI lista en una pasada: la WBI1 que selló la cámara con el CFW 4.11 se adapta a un tar derivado sin volver a la cámara.

La base es la pareja auditada (reports/film-pb-1-cfw411-camara-20261128.md §1b): el tar del 4.11 (`BASE_TAR`) y la
WBI1 que la cámara fabricó con él (`VOLCADO`, SSBI 2/3/0/2/2, 0 fallos). Para otro tar se comparan sus particiones con
las de la base y cada página de 4 KB que cambia (imagen descomprimida de la partición, contenido de cada fichero y
miembros fuera de particiones) se busca en la RAM de la foto y se sustituye por la nueva; el TOC TPZL de cada volumen
se sustituye byte a byte. Solo se recomprimen las secciones tocadas, con registros de 4096 B como los que escribe el
kernel (LZ77 `0xF0` o almacenado `0x0F`, los dos presentes en la WBI sellada); el resto de la imagen queda idéntico.
Rechaza lo que la RAM no permite rehacer sin la escalera BIS: kernel, initrd, módulos y ficheros creados, borrados o
con otro tamaño (los inodos en memoria guardan el tamaño viejo). La auditoría del paquete final decide (audita_wbi).
"""
from __future__ import annotations

import concurrent.futures
import filecmp
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from e25_27.tpzl import TpzlImage, _inflate_segment, _splice

PD = "0700_part_image/dev/"
BASE_TAR = ROOT / "build/wbi_propio/candidato-bis-411/firmware.tar"
BASE_TAR_SHA = "36e33363c9ca220f2fdb33941c9296250ac35cafd8b5ac412e80e68cdc6b6539"
BASE_DAT = ROOT / "build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat"
VOLCADO = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
CABECERA = 0x40000
SECTOR = 0x200
PAGINA = 4096
MONTAJE = {"nflasha3": "/system", "nflasha7": "", "nflasha15": "/usr", "nflasha16": "/android/system"}
VOLUMENES = tuple(MONTAJE)
NO_REHACIBLES = ("/vmlinux.bin", "/initrd.img")  # en nflasha3 (/system): el kernel de la foto es el viejo


def sha256(d: bytes) -> str:
    return hashlib.sha256(d).hexdigest()


def carga_volcado(carpeta: Path = VOLCADO) -> bytes:
    """Concatena los trozos del volcado verificando SHA256SUMS (los .bin no van al repo)."""
    sumas = {n: h for h, n in (ln.split() for ln in (carpeta / "SHA256SUMS").read_text().splitlines() if ln.strip())}
    trozos = sorted(sumas)
    datos = []
    for n in trozos:
        d = (carpeta / n).read_bytes()
        if sha256(d) != sumas[n]:
            raise ValueError(f"{carpeta / n}: SHA-256 distinto de SHA256SUMS")
        datos.append(d)
    return b"".join(datos)


def wbi_base() -> bytes:
    """La WBI1 sellada de la base, recortada a cabecera + datos + tabla como el miembro nflasha5 de Sony."""
    d = carga_volcado()
    nsec, vector, rd = (struct.unpack_from("<I", d, o)[0] for o in (4, 12, 24))
    if d[:4] != b"WBI1" or vector != 0x800523BC:
        raise ValueError("el volcado base no es una WBI1 sellada")
    return d[:CABECERA + rd + 32 * nsec]


# ---------------------------------------------------------------- formato WBI


def secciones(wbi: bytes) -> tuple[list[list[int]], list[bytes]]:
    nsec, rd = struct.unpack_from("<I", wbi, 4)[0], struct.unpack_from("<I", wbi, 24)[0]
    desc = [list(struct.unpack_from("<8I", wbi, CABECERA + rd + 32 * i)) for i in range(nsec)]
    cargas, off = [], CABECERA
    for e in desc:
        cargas.append(wbi[off:off + e[1]])
        off += e[1]
    return desc, cargas


def descomprime(carga: bytes, olen: int) -> bytes:
    out, pos = bytearray(), 0
    while len(out) < olen:
        trozo, pos = _inflate_segment(carga, pos)
        out += trozo
    if len(out) != olen:
        raise ValueError(f"sección de {len(out)} B, esperado {olen} B")
    return bytes(out)


def _descomprime_job(a: tuple[bytes, int]) -> bytes:
    return descomprime(*a)


def ram(desc: list[list[int]], cargas: list[bytes]) -> list[bytes]:
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool:
        return list(pool.map(_descomprime_job, [(c, e[4]) for e, c in zip(desc, cargas)], chunksize=8))


def reemite(wbi: bytes, desc: list[list[int]], cargas: list[bytes]) -> bytes:
    """Cabecera original (r_data_size nuevo), cargas en orden de tabla y tabla al final (D9 §3.1)."""
    rd = sum(len(c) for c in cargas)
    tabla = bytearray()
    for e, c in zip(desc, cargas):
        e[1] = len(c)
        meta = 0x0F0F0F0F
        for x in e[:7]:
            meta ^= x
        e[7] = meta
        tabla += struct.pack("<8I", *e)
    cab = bytearray(wbi[:CABECERA])
    struct.pack_into("<I", cab, 24, rd)
    return bytes(cab) + b"".join(cargas) + bytes(tabla)


def parchea(wbi: bytes, paginas: dict[bytes, bytes], exactos: list[tuple[bytes, bytes]],
            por_pa: dict[int, bytes] | None = None) -> tuple[bytes, dict]:
    """Sustituye cada página alineada cuyo contenido está en `paginas`, cada secuencia de `exactos` (misma longitud)
    y cada página de `por_pa` (dirección física -> contenido nuevo)."""
    por_pa = por_pa or {}
    desc, cargas = secciones(wbi)
    planos = ram(desc, cargas)
    tocadas: dict[int, int] = {}
    vistos_exactos = [0] * len(exactos)
    for i, (e, plano) in enumerate(zip(desc, planos)):
        if e[0] % PAGINA or e[4] % PAGINA:
            raise ValueError(f"sección {i} sin alinear a página: {e[0]:#x}+{e[4]:#x}")
        nuevo = bytearray(plano)
        for p in range(0, len(plano), PAGINA):
            if (n := por_pa.get(e[0] + p, paginas.get(plano[p:p + PAGINA]))) is not None:
                nuevo[p:p + PAGINA] = n
                tocadas[e[0] + p] = i
        for k, (viejo, nue) in enumerate(exactos):
            j = nuevo.find(viejo)
            while j >= 0:
                nuevo[j:j + len(viejo)] = nue
                tocadas.setdefault(e[0] + j - j % PAGINA, i)
                vistos_exactos[k] += 1
                j = nuevo.find(viejo, j + len(viejo))
        if nuevo != plano:
            c = _splice(cargas[i], bytes(nuevo))  # registros originales en páginas iguales; recomprime las demás
            cargas[i] = c + b"\0" * (-len(c) % SECTOR)
    if not tocadas:
        return wbi, {"paginas_sustituidas": 0, "secciones": 0, "exactos": vistos_exactos}
    salida = reemite(wbi, desc, cargas)
    return salida, {"paginas_sustituidas": len(tocadas), "secciones": len(set(tocadas.values())),
                    "exactos": vistos_exactos, "pa": sorted(hex(a) for a in tocadas)}


# ---------------------------------------------------------------- qué cambió


def _por_pagina(viejo: bytes, nuevo: bytes, origen: str, mapa: dict[bytes, bytes], quien: dict[bytes, str]) -> int:
    """Añade al mapa las páginas que cambian. Una misma página vieja con dos destinos distintos no se puede resolver."""
    n = 0
    for p in range(0, max(len(viejo), len(nuevo)), PAGINA):
        a = viejo[p:p + PAGINA].ljust(PAGINA, b"\0")
        b = nuevo[p:p + PAGINA].ljust(PAGINA, b"\0")
        if a == b or a.count(a[:1]) == PAGINA:  # páginas uniformes (ceros, 0xFF) no identifican a nadie
            continue
        if mapa.setdefault(a, b) != b:
            raise ValueError(f"página ambigua: {origen}+{p:#x} y {quien[a]} tienen el mismo contenido y destinos distintos")
        quien.setdefault(a, f"{origen}+{p:#x}")
        n += 1
    return n


def _vuelca(img: bytes, dirs: Path) -> None:
    f = dirs.with_suffix(".img")
    f.write_bytes(img)
    dirs.mkdir()
    if img[0x438:0x43A] == b"\x53\xef":
        subprocess.run(["debugfs", "-R", f"rdump / {dirs}", str(f)], capture_output=True, check=True)
    else:
        subprocess.run(["mcopy", "-s", "-n", "-i", str(f), "::/*", str(dirs)], capture_output=True, check=True)
    f.unlink()


def _ficheros_distintos(a: Path, b: Path, rel: str = "") -> tuple[list[str], list[str]]:
    """(cambiados con el mismo tamaño, problemas) entre dos árboles."""
    c = filecmp.dircmp(a, b)
    problemas = [f"{rel}/{n}: solo en la base" for n in c.left_only] + [f"{rel}/{n}: fichero nuevo" for n in c.right_only]
    for n in c.common_funny + c.funny_files:  # enlaces rotos: os.stat falla en los dos árboles
        pa, pb = a / n, b / n
        if not (pa.is_symlink() and pb.is_symlink()):
            problemas.append(f"{rel}/{n}: tipo distinto")
        elif os.readlink(pa) != os.readlink(pb):
            problemas.append(f"{rel}/{n}: enlace distinto")
    cambiados: list[str] = []
    for n in c.common_files:
        pa, pb = a / n, b / n
        if pa.is_symlink() or pb.is_symlink():
            if os.readlink(pa) != os.readlink(pb):
                problemas.append(f"{rel}/{n}: enlace distinto")
            continue
        if pa.stat().st_size != pb.stat().st_size:
            problemas.append(f"{rel}/{n}: cambia de tamaño")
        elif pa.read_bytes() != pb.read_bytes():
            cambiados.append(f"{rel}/{n}")
    for d in c.common_dirs:
        x, y = _ficheros_distintos(a / d, b / d, f"{rel}/{d}")
        cambiados += x
        problemas += y
    return cambiados, problemas


Cambios = tuple[dict[bytes, bytes], list[tuple[bytes, bytes]], dict[str, tuple[bytes, bytes]], dict]


def cambios(base: dict[str, bytes], nuevo: dict[str, bytes]) -> Cambios:
    """Páginas por contenido, secuencias exactas y ficheros (ruta absoluta -> viejo, nuevo) que cambian de `base` a
    `nuevo`; ValueError si no es rehacible sin la escalera."""
    ficheros: dict[str, tuple[bytes, bytes]] = {}
    mapa: dict[bytes, bytes] = {}
    quien: dict[bytes, str] = {}
    exactos: list[tuple[bytes, bytes]] = []
    resumen: dict = {"ficheros": [], "miembros": [], "toc": []}
    problemas: list[str] = []
    ignorar = {PD + "nflasha5", "0701_part_image_sum/part_image.sum"}
    for k in sorted(set(base) | set(nuevo)):
        if k in ignorar or base.get(k) == nuevo.get(k) or k.removeprefix(PD) in VOLUMENES:
            continue
        if k not in base or k not in nuevo or len(base[k]) != len(nuevo[k]):
            resumen["miembros"].append(f"{k} (tamaño distinto, sin páginas)")
            continue
        _por_pagina(base[k], nuevo[k], k, mapa, quien)
        resumen["miembros"].append(k)
    with tempfile.TemporaryDirectory() as t:
        for v in VOLUMENES:
            a, b = base.get(PD + v), nuevo.get(PD + v)
            if a == b:
                continue
            if a is None or b is None:
                problemas.append(f"{v}: partición ausente")
                continue
            ia, ib = TpzlImage.parse(a), TpzlImage.parse(b)
            da, db = ia.decompressed(), ib.decompressed()
            if len(da) != len(db):
                problemas.append(f"{v}: la imagen descomprimida cambia de tamaño")
                continue
            _por_pagina(da, db, f"{v}.img", mapa, quien)
            ta = ia.data[ia.toc_offset:ia.toc_offset + 8 * len(ia.entries)]
            tb = ib.data[ib.toc_offset:ib.toc_offset + 8 * len(ib.entries)]
            if ta != tb:
                if len(ta) != len(tb):
                    problemas.append(f"{v}: el TOC TPZL cambia de longitud")
                exactos.append((ta, tb))
                resumen["toc"].append(v)
            pa, pb = Path(t) / f"{v}-base", Path(t) / f"{v}-nuevo"
            _vuelca(da, pa)
            _vuelca(db, pb)
            cambiados, malos = _ficheros_distintos(pa, pb)
            problemas += [f"{v}{m}" for m in malos]
            for rel in cambiados:
                if rel.endswith(NO_REHACIBLES) or rel.endswith(".ko"):
                    problemas.append(f"{v}{rel}: kernel/initrd/módulo")
                    continue
                viejo, nue = (pa / rel.lstrip("/")).read_bytes(), (pb / rel.lstrip("/")).read_bytes()
                n = _por_pagina(viejo, nue, f"{v}{rel}", mapa, quien)
                ficheros[MONTAJE[v] + rel] = (viejo, nue)
                resumen["ficheros"].append(f"{MONTAJE[v]}{rel} ({n} páginas)")
    if problemas:
        raise ValueError("no rehacible sin la escalera BIS (--bis): " + "; ".join(problemas))
    resumen["paginas_distintas"] = len(mapa)
    return mapa, exactos, ficheros, resumen


def delta_pagina(real: bytes, viejo: bytes, nuevo: bytes, tipo_reub) -> bytes:
    """Página de RAM nueva: a cada palabra que cambia en el fichero se le suma `nuevo − viejo` (ver `mapeadas`)."""
    from elf_wbi import R_ARM_ABS32, R_ARM_RELATIVE

    out = bytearray(real)
    for o in range(0, len(viejo), 4):
        vo, vn = viejo[o:o + 4].ljust(4, b"\0"), nuevo[o:o + 4].ljust(4, b"\0")
        if vo == vn:
            continue
        wo, wn, w = struct.unpack("<I", vo)[0], struct.unpack("<I", vn)[0], struct.unpack_from("<I", out, o)[0]
        tipo = tipo_reub(o)
        if tipo is None and w != wo:
            raise ValueError(f"+{o:#x}: la RAM vale {w:#x} y el fichero viejo {wo:#x}")
        if tipo not in (None, R_ARM_ABS32, R_ARM_RELATIVE):
            raise ValueError(f"+{o:#x}: cambio sobre una reubicación no aditiva (tipo {tipo})")
        struct.pack_into("<I", out, o, (w + wn - wo) & 0xFFFFFFFF)
    return bytes(out)


def mapeadas(wbi: bytes, ficheros: dict[str, tuple[bytes, bytes]]) -> dict[int, bytes]:
    """Páginas que los procesos de la foto tienen mapeadas de los ficheros cambiados: dirección física -> página nueva.

    Cubre las copias privadas que la búsqueda por contenido no encuentra, como el texto reubicado de una biblioteca
    TEXTREL. A cada palabra cambiada se le suma `nuevo − viejo`. Es exacto si la palabra no se reubica (la RAM vale lo
    viejo) o si su reubicación es aditiva (REL de ARM: ABS32 y RELATIVE suman el addend del fichero). En cualquier otro
    caso se niega.
    """
    import audita_wbi as A
    from elf_wbi import Elf

    for ruta, (fv, fn) in ficheros.items():
        if fv[:4] == b"\x7fELF" and (Elf(fv).relocs != Elf(fn).relocs or Elf(fv).loads != Elf(fn).loads):
            raise ValueError(f"{ruta}: cambian las reubicaciones o los segmentos; hace falta la escalera BIS (--bis)")
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "wbi").write_bytes(wbi)
        r = A.Ram(Path(t) / "wbi")
    _, ruta_de = A.resolutor(r)

    class Viejos:  # Proceso solo lee los ELF para situar segmentos y reubicaciones
        def lee(self, ruta: str) -> bytes | None:
            return ficheros[ruta][0] if ruta in ficheros else None

    elfs: dict = {}
    salida: dict[int, bytes] = {}
    for mm in sorted({mm for _, _, mm in A.tareas(r) if mm}):
        pr = A.Proceso(r, mm, ruta_de, Viejos(), elfs)  # type: ignore[arg-type]
        for start, end, _, pgoff, mapeo in pr.mapas:
            if mapeo not in ficheros:
                continue
            ruta = mapeo
            viejo, nuevo = ficheros[ruta]
            e = pr.elf.get(ruta)
            for va in range(start, end, PAGINA):
                fo = pgoff * PAGINA + va - start
                a = pr.va(va)
                if viejo[fo:fo + PAGINA] == nuevo[fo:fo + PAGINA] or a is None or a + 0x40000000 in salida:
                    continue
                real = A.pagina(r, a)
                if real is None:
                    continue
                d = e.delta(fo) if e else None
                tipos = e.relocs if e is not None and d is not None else {}
                try:
                    real = delta_pagina(real, viejo[fo:fo + PAGINA], nuevo[fo:fo + PAGINA],
                                        lambda o, t=tipos, base=fo + (d or 0): t.get(base + o, (None,))[0])
                except ValueError as x:
                    raise ValueError(f"{ruta}+{fo:#x} ({va:#x} en mm {mm:#x}): {x}") from None
                salida[a + 0x40000000] = real
    return salida


def wbi_lista(base: dict[str, bytes], nuevo: dict[str, bytes], wbi: bytes) -> tuple[bytes, dict]:
    mapa, exactos, ficheros, resumen = cambios(base, nuevo)
    por_pa = mapeadas(wbi, ficheros) if ficheros else {}
    salida, hecho = parchea(wbi, mapa, exactos, por_pa)  # un TOC viejo que no está en la RAM no deja copia rancia
    return salida, resumen | hecho | {"paginas_mapeadas": len(por_pa)}
