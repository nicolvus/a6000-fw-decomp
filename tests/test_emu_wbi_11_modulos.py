"""Tema 11 de EMU-WBI-100: estado de `.data`/`.bss` de TODOS los módulos del kernel en la WBI.

Compara la WBI sellada en el PC (la que va en el paquete `--sellada-pc`) con la genuina que selló la
cámara (4.11) palabra a palabra, sección por sección y símbolo por símbolo, y separa lo que es
**libro del cargador** (struct module/kobject: nunca injertable), **puntero a heap/pool** (dirección de
este arranque: nunca injertable) y **dato** (escalar que puede venir de hardware vivo: candidato a
modelar o injertar).

Mapa del core de un módulo (Linux 3.0, `load_module`/`layout_sections`), medido en esta instantánea:

    core+0              .text y demás secciones EXEC|ALLOC      (mod->core_text_size = fin)
    ...                 rodata/ksymtab/modinfo
    core+X              .data            ← X = struct_module − sizeof(.data)   (medido)
    core+Y              .gnu.linkonce.this_module  ← Y = struct module de la lista `modules`
    core+Y+0x12c        .bss
    ...                 copia de .symtab/.strtab/.shstrtab que guarda el cargador (no se compara)

Uso como script (desde la raíz del repo):

    .venv/bin/python tests/test_emu_wbi_11_modulos.py \
        --pc build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat \
        --camara analysis/camera-dumps/20261128-411-wbi1 --tabla --json /tmp/modulos-11.json

`--pc` acepta un `.dat` (se saca el miembro `0700_part_image/dev/nflasha5`), un fichero WBI o una
carpeta de trozos `part*.bin`. `--camara` lo mismo. Solo lee ficheros del PC.
"""
from __future__ import annotations

import argparse
import collections
import io
import json
import struct
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/wbi")]
KMOD = RAIZ / "analysis/camera-extract/usr/kmod"
# los cinco módulos de arranque van en el initrd.img de /system (idénticos a los del paquete):
# devno, dmac, ldec, lld y nand
KMOD_INITRD = RAIZ / "analysis/camera-extract/main/initrd.img_unpacked/kmod"
MAX_PALABRAS = 4  # palabras mostradas por símbolo en la tabla

# Clases de cada palabra distinta
KB = "libro-cargador"      # struct module/kobject del cargador (this_module)
PTR = "puntero"            # dirección de kernel/módulo/alias: de este arranque
DATO = "dato"              # escalar: puede ser hardware vivo


def carga_wbi(origen: Path) -> bytes:
    """Bytes de una WBI: fichero, carpeta de trozos `part*.bin` (verifica SHA256SUMS) o `.dat`."""
    import hashlib

    if origen.is_dir():
        sumas = {}
        if (origen / "SHA256SUMS").is_file():
            sumas = {n: h for h, n in (ln.split() for ln in (origen / "SHA256SUMS").read_text().splitlines() if ln.strip())}
        datos = []
        for n in sorted(sumas or {p.name for p in origen.glob("part*.bin")}):
            d = (origen / n).read_bytes()
            if sumas and hashlib.sha256(d).hexdigest() != sumas[n]:
                raise ValueError(f"{origen / n}: SHA-256 distinto de SHA256SUMS")
            datos.append(d)
        return b"".join(datos)
    if origen.suffix == ".dat":
        import audita_wbi as A  # type: ignore[import-not-found]

        with tempfile.TemporaryDirectory() as t:
            ms, _ = A.miembros(origen, Path(t))
        return ms[A.PD + "nflasha5"]
    return origen.read_bytes()


def estado(datos: bytes):
    """(Ram, ZonaModulos, {nombre: struct module}) de una WBI."""
    import audita_wbi as A  # type: ignore[import-not-found]

    with tempfile.NamedTemporaryFile(suffix=".wbi", delete=False) as f:
        f.write(datos)
        ruta = Path(f.name)
    try:
        r = A.Ram(ruta)
    finally:
        ruta.unlink()
    base, _ = next(r.tasks(b"im.elf"))
    pgd = r.u(r.u(base + A.T_MM) + A.MM_PGD)
    z = A.ZonaModulos(r, pgd)
    return r, z, dict(A.lista_modulos(z))


def lee(z, va: int, n: int) -> bytes:
    """Lee n B de la zona de módulos; las páginas ausentes salen como '?'."""
    out = b""
    while n:
        k = min(n, 4096 - (va & 4095))
        try:
            out += z.lee(va, k)
        except Exception:  # noqa: BLE001 - Missing de snapram
            out += b"?" * k
        va, n = va + k, n - k
    return out


def _seccion(e, nombre: str):
    """Sección del `.ko` por nombre; falla si no está (todas las que usamos son obligatorias)."""
    s = e.get_section_by_name(nombre)
    if s is None:
        raise ValueError(f"el .ko no tiene {nombre}")
    return s


def layout_modulo(m_off: int, ko: bytes) -> dict[str, tuple[int, int]]:
    """Offsets (.data, this_module, .bss) dentro del core, a partir del `struct module` (m_off)."""
    from elftools.elf.elffile import ELFFile

    e = ELFFile(io.BytesIO(ko))
    d, tm, bss = (_seccion(e, n) for n in (".data", ".gnu.linkonce.this_module", ".bss"))
    al = d["sh_addralign"] or 4
    off_data = m_off - d["sh_size"]
    off_data -= off_data % al
    off_bss = m_off + tm["sh_size"]
    ab = bss["sh_addralign"] or 4
    off_bss += (-off_bss) % ab
    return {".data": (off_data, d["sh_size"]), ".gnu.linkonce.this_module": (m_off, tm["sh_size"]),
            ".bss": (off_bss, bss["sh_size"])}


def simbolos(ko: bytes) -> dict[tuple[str, int], tuple[str, int]]:
    """(sección, offset) → (nombre, tamaño) de los símbolos de objeto del `.ko`."""
    from elftools.elf.elffile import ELFFile

    e = ELFFile(io.BytesIO(ko))
    secs = [s.name for s in e.iter_sections()]
    out: dict[tuple[str, int], tuple[str, int]] = {}
    for x in _seccion(e, ".symtab").iter_symbols():
        sh = x["st_shndx"]
        if isinstance(sh, int) and sh and x["st_info"]["type"] == "STT_OBJECT":
            out.setdefault((secs[sh], x["st_value"]), (x.name, x["st_size"]))
    return out


def nombre(syms, sec: str, off: int) -> tuple[str | None, int]:
    """(símbolo, desplazamiento dentro del símbolo) de un offset de sección."""
    mejor = None
    for (s, o), (n, tam) in syms.items():
        if s == sec and o <= off and (mejor is None or o > mejor[0]) and (tam == 0 or off < o + tam):
            mejor = (o, n)
    return (mejor[1], off - mejor[0]) if mejor else (None, 0)


def es_direccion(v: int) -> bool:
    """¿La palabra es una dirección del kernel/módulo/alias no cacheado?"""
    return (0x3F000000 <= v < 0x50000000) or (0x80000000 <= v < 0xE0000000)


def clase(sec: str, pc: int, cam: int) -> str:
    if sec == ".gnu.linkonce.this_module":
        return KB
    return PTR if es_direccion(pc) and es_direccion(cam) else DATO


def dif_modulo(z_pc, m_pc: int, z_cam, m_cam: int, ko: bytes) -> list[dict]:
    """Palabras distintas de `.data`/`this_module`/`.bss` de un módulo, con sección, símbolo y clase."""
    import audita_wbi as A  # type: ignore[import-not-found]

    core, tam = z_pc.u(m_pc + A.M_CORE), z_pc.u(m_pc + A.M_CORE_SIZE)
    if (z_cam.u(m_cam + A.M_CORE), z_cam.u(m_cam + A.M_CORE_SIZE)) != (core, tam):
        raise ValueError(f"el módulo no está en la misma dirección/tamaño en las dos WBI: {core:#x}")
    n = tam // 4 * 4
    a, b = lee(z_pc, core, n), lee(z_cam, core, n)
    lay = layout_modulo(m_pc - core, ko)
    syms = simbolos(ko)
    filas = []
    for o in range(0, n, 4):
        if a[o:o + 4] == b[o:o + 4]:
            continue
        sec = next((s for s, (off, sz) in lay.items() if off <= o < off + sz), None)
        vpc, vcam = struct.unpack_from("<I", a, o)[0], struct.unpack_from("<I", b, o)[0]
        sy, d = nombre(syms, sec, o - lay[sec][0]) if sec else (None, 0)
        filas.append({"seccion": sec or "?", "va": core + o, "off": o, "rel": o - lay[sec][0] if sec else o,
                      "simbolo": sy, "dsimbolo": d, "pc": vpc, "camara": vcam,
                      "clase": clase(sec or "?", vpc, vcam)})
    return filas


def audita(datos_pc: bytes, datos_cam: bytes, kmod: Path | None = None) -> dict:
    """Diff completo de los módulos cargados en las dos WBI."""
    _rp, zp, mp = estado(datos_pc)
    _rc, zc, mc = estado(datos_cam)
    kos: dict[str, bytes] = {}
    for d in (kmod,) if kmod else (KMOD, KMOD_INITRD):
        kos.update({p.stem: p.read_bytes() for p in d.glob("*.ko")})
    res: dict = {"modulos": {}, "filas": [], "sin_ko": []}
    for nom, m in mp.items():
        if nom not in mc:
            res["sin_ko"].append(nom)
            continue
        if nom not in kos:
            res["sin_ko"].append(nom)
            continue
        filas = dif_modulo(zp, m, zc, mc[nom], kos[nom])
        c = collections.Counter(f["clase"] for f in filas)
        res["modulos"][nom] = {"core": zp.u(m + 0xC4), "tamano": zp.u(m + 0xCC),
                               "palabras": len(filas), "por_clase": dict(c)}
        res["filas"] += [{"modulo": nom, **f} for f in filas]
    res["resumen"] = {"modulos": len(res["modulos"]), "palabras": len(res["filas"]),
                      "por_clase": dict(collections.Counter(f["clase"] for f in res["filas"])),
                      "por_seccion": dict(collections.Counter(f["seccion"] for f in res["filas"]))}
    return res


def tabla_modulos(res: dict) -> str:
    """Tabla markdown por módulo."""
    out = ["| módulo | core | tamaño | palabras | libro-cargador | puntero | dato |",
           "|---|---|---|---|---|---|---|"]
    for nom, m in res["modulos"].items():
        c = m["por_clase"]
        out.append(f"| `{nom}` | `{m['core']:#010x}` | `{m['tamano']:#07x}` | {m['palabras']} | "
                   f"{c.get(KB, 0)} | {c.get(PTR, 0)} | {c.get(DATO, 0)} |")
    return "\n".join(out)


def tabla_datos(res: dict) -> str:
    """Tabla markdown de las palabras escalares (clase dato), agrupadas por módulo y símbolo."""
    g: dict[tuple, list] = collections.OrderedDict()
    for f in res["filas"]:
        if f["clase"] != DATO:
            continue
        g.setdefault((f["modulo"], f["seccion"], f["simbolo"]), []).append(f)
    out = ["| módulo | sección | símbolo | desplazamiento | nº | PC | cámara |", "|---|---|---|---|---|---|---|"]
    for (nom, sec, sy), v in g.items():
        vals = "<br>".join(f"`{x['rel']:#x}`" for x in v[:MAX_PALABRAS])
        pc = "<br>".join(f"`{x['pc']:#010x}`" for x in v[:MAX_PALABRAS])
        cam = "<br>".join(f"`{x['camara']:#010x}`" for x in v[:MAX_PALABRAS])
        out.append(f"| `{nom}` | {sec} | `{sy or '—'}` | {vals} | {len(v)} | {pc} | {cam} |")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pc", type=Path, required=True, help="WBI sellada en el PC (.dat, .wbi o carpeta de trozos)")
    ap.add_argument("--camara", type=Path, required=True, help="WBI genuina de la cámara")
    ap.add_argument("--kmod", type=Path, help="directorio único de .ko (por defecto usr/kmod + initrd)")
    ap.add_argument("--json", type=Path, help="salida JSON con todas las palabras")
    ap.add_argument("--tabla", action="store_true", help="tablas markdown por módulo y de escalares")
    a = ap.parse_args(argv)
    res = audita(carga_wbi(a.pc), carga_wbi(a.camara), a.kmod)
    print(json.dumps(res["resumen"], indent=1, ensure_ascii=False))
    if res["sin_ko"]:
        print("sin .ko:", res["sin_ko"])
    if a.tabla:
        print()
        print(tabla_modulos(res))
        print()
        print(tabla_datos(res))
    if a.json:
        a.json.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return 0


# ------------------------------------------------------------------ pruebas
def test_layout_modulo():
    """`.data` acaba justo antes del `struct module` y `.bss` empieza después (upm.ko real)."""
    ko = (KMOD / "upm.ko").read_bytes()
    from elftools.elf.elffile import ELFFile

    e = ELFFile(io.BytesIO(ko))
    m = 0x15208
    lay = layout_modulo(m, ko)
    assert lay[".data"] == (m - e.get_section_by_name(".data")["sh_size"], e.get_section_by_name(".data")["sh_size"])
    assert lay[".gnu.linkonce.this_module"] == (m, e.get_section_by_name(".gnu.linkonce.this_module")["sh_size"])
    assert lay[".bss"][0] == m + e.get_section_by_name(".gnu.linkonce.this_module")["sh_size"]
    assert lay[".bss"][1] == e.get_section_by_name(".bss")["sh_size"]


def test_simbolos_y_nombre():
    """Los símbolos de `upm.ko` dan nombre a los offsets medidos en la WBI."""
    syms = simbolos((KMOD / "upm.ko").read_bytes())
    assert nombre(syms, ".data", 0x5E8) == ("g_bf", 0)          # g_bf = .data+0x5e8
    assert nombre(syms, ".data", 0x5F0) == ("g_bf", 8)          # palabra distinta PC=0 cámara=3
    assert nombre(syms, ".data", 0x660) == ("g_ps", 0)
    assert nombre(syms, ".bss", 0x00)[0] is None                # el .bss de upm no tiene símbolos


def test_clase():
    """Direcciones de kernel/módulo/alias → puntero; el resto, dato; this_module siempre libro."""
    assert clase(".bss", 0x4CF1BB60, 0x4CE098A0) == PTR
    assert clase(".bss", 0xC2A9E840, 0xC2A9EEE0) == PTR      # alias no cacheado de la cámara
    assert clase(".data", 0x00001000, 0x00000800) == DATO     # geometría de la NAND
    assert clase(".data", 0x01106091, 0x01106093) == DATO     # timetag
    assert clase(".gnu.linkonce.this_module", 0x4CF9FC80, 0x4CFDFC80) == KB


def test_parche_111_devinfo():
    """El parche 111 lleva la geometría de NAND medida en la cámara (lld.bss+0x9f40)."""
    p = RAIZ / "scripts/emu/maquina/111-nand-devinfo-camara.patch"
    texto = p.read_text()
    for v in ("0x00000000, 0xc0000c00, 0x00000006, 0x00000001, 0x00001000",
              "0x00000056, 0x00000005, 0x000186a0, 0x00000001, 0, 0, 0, 0x00000001"):
        assert v in texto, v


if __name__ == "__main__":
    if len(sys.argv) > 1:
        raise SystemExit(main())
    import pytest

    raise SystemExit(pytest.main([__file__, "-q"]))
