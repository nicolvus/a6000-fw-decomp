"""Prueba de `--lista` con cambios reales en /usr/bin/im.elf (paquete de PRUEBA: no instalar).
- Página 0 (EI_PAD, relleno ignorado de e_ident): está en la caché de páginas de la foto pero no mapeada por el
  proceso (la entrada 0x9119 cae en la página 0x1000), así que el auditor no la ve: se comprueba buscando en la RAM.
- /usr/lib/libmpr.so: un byte en +0x800 de 8 páginas r-x que el proceso im.elf tiene mapeadas en la foto (las que
  compara el auditor; se sacan de una auditoría de la base). Sin parche el auditor las marca (control negativo).
  Una página que solo está en la caché (no mapeada) no la ve el auditor: la cubre la búsqueda por contenido.
Uso (raíz del repo): .venv/bin/python analysis/wbi-lista-20261128/demo_parche.py SALIDA"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
import audita_wbi as A
import wbi_parche as W
from e25_27 import build, sums, tarball
from e25_27.tpzl import TpzlImage, patch_decompressed
from snapram import Ram

N15 = W.PD + "nflasha15"
PAG = 4096
LIB = "/lib/libmpr.so"


def debugfs(img: Path, orden: str) -> str:
    return subprocess.run(["debugfs", "-R", orden, str(img)], capture_output=True, text=True, check=True).stdout


def miembros_dir(d: Path, m: dict[str, bytes], wbi: bytes) -> Path:
    (d / W.PD).mkdir(parents=True, exist_ok=True)
    for v in W.VOLUMENES:
        (d / W.PD / v).write_bytes(m[W.PD + v])
    (d / W.PD / "nflasha5").write_bytes(wbi)
    return d


def mapeadas(base: bytes, wbi: bytes, out: Path) -> list[int]:
    """Offsets de página de libmpr.so que el auditor compara (mapeados y presentes, solo lectura) en la base."""
    vistos: list[int] = []
    original = A.compara_pagina

    def espia(pr, ruta, real, datos, fo, va):
        res = original(pr, ruta, real, datos, fo, va)
        if ruta == "/usr" + LIB and res[0] == "iguales" and fo >= 0x1000 and fo + PAG < 0x9BB000:  # segmento R E
            vistos.append(fo)
        return res

    A.compara_pagina = espia
    try:
        m = {e.name: e.data for e in tarball.parse(base)[0]}
        assert not A.fallos(A.audita(miembros_dir(out / "base", m, wbi)), None)
    finally:
        A.compara_pagina = original
    return sorted(set(vistos))[:8]


def origen_modificado(base: bytes, paginas: list[int]) -> tuple[bytes, bytes, bytes, list[int]]:
    """Tar derivado, páginas 0 de im.elf antes y después, y offsets tocados en libmpr.so."""
    m = {e.name: e.data for e in tarball.parse(base)[0]}
    img = TpzlImage.parse(m[N15])
    plano = bytearray(img.decompressed())
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "usr.img"
        f.write_bytes(plano)
        bs = int(next(ln.split()[-1] for ln in debugfs(f, "stats").splitlines() if ln.startswith("Block size:")))
        im = subprocess.run(["debugfs", "-R", "cat /bin/im.elf", str(f)], capture_output=True, check=True).stdout
        lib = subprocess.run(["debugfs", "-R", f"cat {LIB}", str(f)], capture_output=True, check=True).stdout
        offs = [o + 0x800 for o in paginas]
        cambios = [("/bin/im.elf", 0x9)] + [(LIB, o) for o in offs]
        bloques = {(r, o): int(debugfs(f, f"bmap {r} {o // bs}").split()[-1]) for r, o in cambios}
    assert im[:4] == b"\x7fELF" and im[9:16] == bytes(7), "e_ident inesperado"
    assert len(offs) == 8, offs
    for (r, o), b in bloques.items():
        pos = b * bs + o % bs
        assert plano[pos] == (im if r == "/bin/im.elf" else lib)[o]
        plano[pos] = 0x5A if r == "/bin/im.elf" else plano[pos] ^ 0xFF  # EI_PAD: el cargador lo ignora
    nuevo15, _ = patch_decompressed(img, bytes(plano))
    psum, _ = sums.update(m[build.PART_SUM].decode("ascii"), "dev/nflasha15", nuevo15)
    tar = tarball.rebuild(base, {N15: nuevo15, build.PART_SUM: psum.encode("ascii")})[0]
    return tar, im[:PAG], im[:9] + b"\x5a" + im[10:PAG], offs


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    base = W.BASE_TAR.read_bytes()
    assert W.sha256(base) == W.BASE_TAR_SHA
    (out / "wbi-base.bin").write_bytes(W.wbi_base())
    paginas = mapeadas(base, (out / "wbi-base.bin").read_bytes(), out)
    tar_bytes, viejo0, nuevo0, offs = origen_modificado(base, paginas)
    print("libmpr.so: bytes invertidos en", [hex(o) for o in offs])
    tar = out / "origen-im-eipad.tar"
    tar.write_bytes(tar_bytes)
    m = {e.name: e.data for e in tarball.parse(tar_bytes)[0]}
    d = miembros_dir(out / "control-negativo", m, (out / "wbi-base.bin").read_bytes())  # sin adaptar la WBI
    neg = A.fallos(A.audita(d), None)
    print("control negativo:", neg)
    assert any("/usr" + LIB in f for f in neg), "el control negativo debía fallar en libmpr.so"
    subprocess.run([sys.executable, str(ROOT / "scripts/gui/build_package_wbi_propio.py"), "--lista", str(tar),
                    str(out / "paquete"), "4.12"], check=True)
    hecho = {e.name: e.data for e in tarball.parse((out / "paquete/firmware.tar").read_bytes())[0]}
    (out / "wbi.bin").write_bytes(hecho[W.PD + "nflasha5"])
    r = Ram(out / "wbi.bin")
    viejos, nuevos = list(r.finds(viejo0)), list(r.finds(nuevo0))
    print("página 0 de im.elf (solo caché): vieja en", [hex(x) for x in viejos], "nueva en", [hex(x) for x in nuevos])
    assert not viejos and nuevos, "la página 0 de im.elf no se sustituyó en la caché"
    print("DEMO OK")


if __name__ == "__main__":
    main()
