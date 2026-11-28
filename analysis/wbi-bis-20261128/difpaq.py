"""Diferencias miembro a miembro y fichero a fichero entre el CFW 4.10 y Sony 3.21."""
import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter")
sys.path[:0] = [str(ROOT / "scripts/wbi"), str(ROOT / "scripts")]
from audita_wbi import PD, VOLUMENES, Volumen, miembros  # noqa: E402
from e25_27.tpzl import TpzlImage  # noqa: E402

CFW = ROOT / "build/wbi_propio/candidato-sellada-410/package-4.10/firmware_packed.dat"
SONY = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked"
h = lambda b: hashlib.sha256(b).hexdigest()[:12]  # noqa: E731
def main():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "a").mkdir(), (t / "b").mkdir()
        ma, _ = miembros(CFW, t / "a")
        mb, _ = miembros(SONY, t / "b")
        for n in sorted(set(ma) | set(mb)):
            a, b = ma.get(n), mb.get(n)
            print(n, len(a) if a else None, len(b) if b else None, "IGUAL" if a == b else "distinto")
        for mp, n in VOLUMENES.items():
            k = PD + n
            if ma.get(k) == mb.get(k):
                continue
            ia = TpzlImage.parse(ma[k]).decompressed()
            ib = TpzlImage.parse(mb[k]).decompressed()
            nb = sum(1 for i in range(0, min(len(ia), len(ib)), 4096) if ia[i:i + 4096] != ib[i:i + 4096])
            print(f"== {mp} {n}: img {len(ia)} vs {len(ib)}, bloques 4K distintos {nb}")
            va, vb = Volumen(n, ma[k], t / "a"), Volumen(n, mb[k], t / "b")
            fa = {p.relative_to(va.dir).as_posix(): p for p in va.dir.rglob("*") if p.is_file() and not p.is_symlink()}
            fb = {p.relative_to(vb.dir).as_posix(): p for p in vb.dir.rglob("*") if p.is_file() and not p.is_symlink()}
            for r in sorted(set(fa) | set(fb)):
                if r not in fb:
                    print("  NUEVO", r, fa[r].stat().st_size)
                elif r not in fa:
                    print("  QUITADO", r)
                else:
                    da, db = fa[r].read_bytes(), fb[r].read_bytes()
                    if da != db:
                        nd = sum(1 for i in range(max(len(da), len(db))) if i >= len(da) or i >= len(db) or da[i] != db[i])
                        print("  CAMBIA", r, len(da), len(db), "bytes distintos", nd)


if __name__ == '__main__':
    main()
