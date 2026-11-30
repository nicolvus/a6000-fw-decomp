import sys, io, struct, tempfile, contextlib
sys.path[:0]=['scripts','scripts/wbi']
from pathlib import Path
import audita_wbi as A
from elftools.elf.elffile import ELFFile

def estado(wbi_path, etiqueta):
    r = A.Ram(Path(wbi_path))
    base,_ = next(r.tasks(b"im.elf"))
    pgd = r.u(r.u(base + A.T_MM) + A.MM_PGD)
    z = A.ZonaModulos(r, pgd)
    mods = dict(A.lista_modulos(z))
    m = mods["upm"]
    core, size, tsz = z.u(m + A.M_CORE), z.u(m + A.M_CORE_SIZE), z.u(m + A.M_CORE_TEXT)
    blob = z.lee(core, size)
    ko = ELFFile(io.BytesIO(Path("analysis/camera-extract/usr/kmod/upm.ko").read_bytes()))
    d = ko.get_section_by_name(".data").data()
    # buscar un trozo de .data sin reubicar: primera ventana de 24 B no nula y estable
    rel = ko.get_section_by_name(".rel.data")
    reloc = {e["r_offset"] for e in rel.iter_relocations()} if rel else set()
    pos = None
    for o in range(0, len(d)-24, 4):
        w = d[o:o+24]
        if any(w) and all(((o+k) & ~3) not in reloc for k in range(0,24,4)) and len(set(w))>6:
            idx = [i for i in range(0, len(blob)-24, 4) if blob[i:i+24] == w]
            if len(idx) == 1:
                pos = idx[0] - o; break
    print(etiqueta, "core", hex(core), "size", hex(size), "text", hex(tsz), "data en core+", hex(pos) if pos is not None else None)
    return blob, pos, d

def main():
    ours = tempfile.NamedTemporaryFile(delete=False).name
    ms, _ = A.miembros(Path("build/wbi_propio/cfw-419-sellada-pc-a5/package-4.19/firmware_packed.dat"), Path(tempfile.mkdtemp()))
    Path(ours).write_bytes(ms[A.PD + "nflasha5"])
    gen = tempfile.NamedTemporaryFile(delete=False).name
    with open(gen, "wb") as f:
        for i in range(8):
            f.write(Path(f"analysis/camera-dumps/20261128-411-wbi1/part0{i}.bin").read_bytes())
    res = {}
    for e, p in (("PC4.19", ours), ("CAM4.11", gen)):
        blob, pos, d = estado(p, e); res[e] = (blob, pos)
    (a, pa), (b, pb) = res["PC4.19"], res["CAM4.11"]
    if pa is None or pb is None: print("sin .data"); return
    n = 0x8c8
    da, db = a[pa:pa+n], b[pb:pb+n]
    diff = [i for i in range(0, n, 4) if da[i:i+4] != db[i:i+4]]
    print("palabras de .data distintas:", len(diff))
    for i in diff[:80]:
        print(f"  +0x{i:03x} PC={struct.unpack('<I',da[i:i+4])[0]:08x} CAM={struct.unpack('<I',db[i:i+4])[0]:08x}")
    for off in (0x33e, 0x340, 0x300, 0x306, 0x3ca, 0x448, 0x384):
        print(f"  @0x{off:03x}  PC={da[off:off+4].hex()} CAM={db[off:off+4].hex()}")
if __name__ == "__main__":
    main()
