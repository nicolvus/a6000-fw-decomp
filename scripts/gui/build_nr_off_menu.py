#!/usr/bin/env python3
"""Modo «RR ISO Alta: OFF (total)» en el menú de la A6000 fw3.21 (solo ficheros; no toca la cámara).

El ajuste **High ISO NR** (`StillHighISONR`, ProcessId `0x1c`, 4 opciones: High/Normal/Low/Off) es el único
control de NR del disparo que está visible en el menú de la A6000 y que llega al BIONZ como
`PARAMID_HIGH_ISO_NR_MODE` (libObj `CamMsgConv`, `MSGID_SET_HIGH_ISO_NR_MODE_CMD`). Sus funciones de NR
(`FUN_4389f834`, `FUN_4389f900`, `FUN_438a0058`, `FUN_438a1e04` de `av-cam.bin`) eligen un bloque de
parámetros por nivel leído en `[ctx+0x84]` (valores 0, 1, 2) y **escriben ceros con cualquier otro valor**
(rama `else` con traza `NR::CalcOnOff: ApiIdx`). Este script añade una quinta opción al ajuste, con el
valor interno de «Off» (3), para que el usuario tenga un modo explícito y visible; el parche de `av-cam`
(`nr_avcam_patch.py`) fija esa rama de ceros y añade los ceros que faltan (offset/clamp del sensor).

  lib/CautionConfig.so  nodo de datos `StillHighISONROffTotal` (vtable genérica `CmnViewSettingNode`),
                        array de 5 hijos nuevo y `cmnViewSettingNodesNumOfStillHighISONRDefault` = 5
  lib/viewUnified2.so   `D[0x1c]`: nº de opciones (byte 0x15) de 4 a 5, nº de entradas de la tabla
                        opción→valor (byte 0x21 del modelo) de 4 a 5 y tabla nueva de 5 palabras en un
                        segmento añadido: 3, 2, 1, 0, 3
  share/app/string_*.uxc  etiqueta nueva «OFF (total)» en una ranura libre de cada idioma latino

Uso: build_nr_off_menu.py DIR_DEV_A6000 SALIDA
"""
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import add_menu_entry as A
import uxc_strings

PID = 0x1C                       # «High ISO NR» (process-bindings-a6000.json: 0x1c StillHighISONR, modelo @M00F)
TABLA_D_VU2 = 0x4457D4           # D[pid] en viewUnified2.so (G28: es la que usa la UI)
TEXTO_AYUDA = 0xF00F             # «Will not process high ISO NR.» (ya existe en la A6000)
VALOR = 3                        # el de «Off»: la rama de ceros de av-cam
RES = 0x0204_0000
HIJOS = ("StillHighISONRHigh", "StillHighISONRNormal", "StillHighISONRLow", "StillHighISONROff")
TABLA = (3, 2, 1, 0, VALOR)      # tabla opción→valor del descriptor, con la quinta opción
ETIQUETA = "OFF (total)"


def syms(lib: Path) -> dict[str, int]:
    out = subprocess.run(["nm", "-D", lib], capture_output=True, text=True, check=True).stdout
    return {f[2]: int(f[0], 16) for f in (l.split() for l in out.splitlines()) if len(f) == 3}


class Segmento:
    """PT_LOAD RW añadido: palabras con relocaciones (`rel`: índice → 'R' relativa o índice de símbolo ABS32)."""

    def __init__(self, va: int) -> None:
        self.va, self.words, self.rels = va, [], []

    def alloc(self, words, rel=None) -> int:
        va = self.va + 4 * len(self.words)
        self.words += list(words)
        for i, r in (rel or {}).items():
            self.rels.append((va + 4 * i, r))
        return va


def free_ids(dev: Path, n: int, excluir=()) -> list[int]:
    """Ranuras vacías en todos los idiomas latinos y sin referencia 0x0204xxxx en las bibliotecas."""
    ocupadas, heads = set(), []
    for f in (dev / "share/app").glob("string_*.uxc"):
        if f.name.endswith("_guide.uxc"):
            continue
        try:
            head, _, recs = uxc_strings.parse(f.read_bytes())
            assert uxc_strings.build(head, recs) == f.read_bytes()
        except AssertionError:
            continue
        ocupadas |= set(recs)
        heads.append(len(head))
    refs = set()
    for so in (dev / "lib").glob("*.so*"):
        b = so.read_bytes()
        refs |= {w & 0xFFFF for (w,) in struct.iter_unpack("<I", b[: len(b) // 4 * 4]) if w >> 16 == 0x0204}
    ini = min(heads)
    return [i for i in range(0xF745, 0xE000, -1)
            if i not in ocupadas and i not in refs and i not in excluir and i - 0xE000 < (ini - 0x10) // 2][:n]


def patch_caution(data: bytes, lib: Path, id_texto: int) -> bytes:
    out = bytearray(data)
    segs = A._segments(data)
    _, dyn = A._dynamic(data, segs)
    tags = {t: v for t, v in dyn if t}
    rel_sz = tags[0x12]
    s = syms(lib)
    symtab = A._off(segs, tags[6])
    entry = lambda name: symtab + 16 * A._symbol_index(data, segs, dyn, name.encode())
    vt = s["_ZTV18CmnViewSettingNode"] + 8
    top = max(v + ms for t, _, v, _, _, ms, _, _ in segs if t == 1)
    new_va = (top + A.ALIGN - 1) // A.ALIGN * A.ALIGN
    seg = Segmento(new_va + (rel_sz + 8 * 16 + 15) // 16 * 16)
    tripletas = [(0, 0, RES | id_texto), (6, 0, RES | TEXTO_AYUDA), (0xB, 1, 0), (0xC, 1, 1),
                 (0xF, 1, VALOR), (0x10, 1, VALOR)]
    props = seg.alloc([x for t in tripletas for x in t])
    lista = seg.alloc([props, len(tripletas)], {0: "R"})
    kids = seg.alloc([], {})
    nodo = seg.alloc([vt, kids, 0, lista] + [0] * 6, {0: "R", 1: "R", 3: "R"})
    idx = {n: A._symbol_index(data, segs, dyn, f"cmnViewSettingNode{n}".encode()) for n in HIJOS}
    hijos = seg.alloc([0] * len(HIJOS) + [nodo],
                      {i: idx[n] for i, n in enumerate(HIJOS)} | {len(HIJOS): "R"})
    ent_h = entry("cmnViewSettingNodesStillHighISONRDefault")
    struct.pack_into("<II", out, ent_h + 4, hijos, 4 * len(TABLA))
    ent_n = entry("cmnViewSettingNodesNumOfStillHighISONRDefault")
    struct.pack_into("<I", out, A._off(segs, struct.unpack_from("<III", data, ent_n + 4)[0]), len(TABLA))
    tags = {t: v for t, v in dyn if t}
    rel = data[A._off(segs, tags[0x11]):A._off(segs, tags[0x11]) + tags[0x12]]
    rel_new = bytearray(rel)
    for va, r in seg.rels:
        rel_new += struct.pack("<II", va, 0x17 if r == "R" else (r << 8) | A.R_ARM_ABS32)
    blob = b"".join(struct.pack("<I", w) for w in seg.words)
    new_off = (len(data) + A.ALIGN - 1) // A.ALIGN * A.ALIGN
    body = bytes(rel_new).ljust(seg.va - new_va, b"\0") + blob
    rel_new_size = len(rel_new)
    phdr_off = new_off + len(body)
    new_ph = [list(x) for x in segs] + [[1, new_off, new_va, new_va, 0, 0, 6, A.ALIGN]]
    new_ph[-1][4] = new_ph[-1][5] = len(body) + 32 * len(new_ph)
    body += b"".join(struct.pack("<8I", *x) for x in new_ph)
    res = bytearray(bytes(out).ljust(new_off, b"\0") + body)
    struct.pack_into("<I", res, 28, phdr_off)
    struct.pack_into("<H", res, 44, len(new_ph))
    doff, _ = A._dynamic(data, segs)
    for i, (t, _) in enumerate(dyn):
        if t == 0x11:
            struct.pack_into("<I", res, doff + 8 * i + 4, new_va)
        if t == 0x12:
            struct.pack_into("<I", res, doff + 8 * i + 4, rel_new_size)
    return bytes(res)


def patch_vu2(data: bytes) -> bytes:
    """`D[0x1c]`: 5 opciones y quinta entrada de la tabla opción→valor **en su sitio**.

    Tras las 4 palabras de la tabla (`0x4ba3b4`: 3, 2, 1, 0) el fichero trae palabras `0x00000a45`
    de relleno (marcador de hueco de la UI): la quinta entrada se escribe ahí, sin segmento nuevo.
    """
    segs = A._segments(data)
    desc = struct.unpack_from("<I", data, A._off(segs, TABLA_D_VU2 + 4 * PID))[0]
    d_off = A._off(segs, desc)
    mva = struct.unpack_from("<I", data, d_off + 24)[0]
    m_off = A._off(segs, mva)
    assert data[d_off + 0x15] == 4 and data[m_off + 0x21] == 4, (data[d_off + 0x15], data[m_off + 0x21])
    tabla = struct.unpack_from("<I", data, m_off + 0x1C)[0]
    t_off = A._off(segs, tabla)
    assert struct.unpack_from("<4I", data, t_off) == (3, 2, 1, 0)
    assert struct.unpack_from("<I", data, t_off + 16)[0] == 0xA45, hex(struct.unpack_from("<I", data, t_off + 16)[0])
    out = bytearray(data)
    out[d_off + 0x15] = len(TABLA)
    out[m_off + 0x21] = len(TABLA)
    struct.pack_into("<I", out, t_off + 16, TABLA[-1])
    return bytes(out)


def main(dev: Path, dest: Path) -> None:
    dev, dest = Path(dev) / "nflasha15_unpacked_unpacked", Path(dest)
    (dest / "lib").mkdir(parents=True, exist_ok=True)
    (dest / "share/app").mkdir(parents=True, exist_ok=True)
    man = {"originales": {}, "parcheados": {}, "idiomas": [], "ids": {}}
    ids = free_ids(dev, 1, excluir={0xF3E8, 0xF515, 0xF56A})   # slots de build_silent_menu_test (G09)
    assert ids, "sin ranuras libres"
    man["ids"]["etiqueta"] = hex(ids[0])
    for rel in ("lib/CautionConfig.so", "lib/viewUnified2.so"):
        orig = (dev / rel).read_bytes()
        new = patch_caution(orig, dev / rel, ids[0]) if rel.endswith("CautionConfig.so") else patch_vu2(orig)
        (dest / rel).write_bytes(new)
        man["originales"][rel] = hashlib.sha256(orig).hexdigest()
        man["parcheados"][rel] = hashlib.sha256(new).hexdigest()
    for f in sorted((dev / "share/app").glob("string_*.uxc")):
        if f.name.endswith("_guide.uxc"):
            continue
        try:
            head, _, recs = uxc_strings.parse(f.read_bytes())
            assert uxc_strings.build(head, recs) == f.read_bytes()
        except AssertionError:
            continue
        if ids[0] in recs:
            continue
        recs[ids[0]] = ETIQUETA
        data = uxc_strings.build(head, recs)
        (dest / "share/app" / f.name).write_bytes(data)
        man["idiomas"].append(f.name)
    (dest / "MANIFEST.json").write_text(json.dumps(man, indent=1, sort_keys=True))
    (dest / "SHA256SUMS").write_text("".join(f"{h}  {r}\n" for r, h in man["parcheados"].items()))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
