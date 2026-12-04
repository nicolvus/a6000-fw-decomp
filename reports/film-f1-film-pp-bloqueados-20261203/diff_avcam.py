"""Volcado y comparación del av-cam (nflasha3) entre el 4.22 y el 4.25, y de /usr (nflasha15)."""
import sys, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
for d in ("scripts/gui", "scripts", "scripts/lut", "scripts/g57"):
    sys.path.insert(0, str(ROOT / d))
import build_cfw_completo as C
from e25_27 import build, fatimg, tarball, tpzl

T422 = Path("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/build/wbi_propio/cfw-422-w-fuera-de-film/firmware.tar")
T425 = ROOT / "build/cfw425/firmware.tar"
OUT = Path(__file__).parent

def miembros(tar):
    return {e.name: e.data for e in tarball.parse(tar.read_bytes())[0]}

def avcam(tar):
    m = miembros(tar)
    return fatimg.Fat16.parse(tpzl.TpzlImage.parse(m[build.NFLASHA3]).decompressed()).read(build.AVCAM_NAME)

if __name__ == "__main__":
    a22, a25, aorig = avcam(T422), avcam(T425), avcam(C.BASE_TAR)
    for n, b in (("avcam422.bin", a22), ("avcam425.bin", a25), ("avcam_orig.bin", aorig)):
        (OUT / n).write_bytes(b)
        print(n, len(b), hashlib.sha256(b).hexdigest()[:16])
    d = [i for i, (x, y) in enumerate(zip(a22, a25)) if x != y]
    print("422 vs 425: %d bytes distintos" % len(d))
    # agrupa en rangos contiguos
    rangos = []
    for i in d:
        if rangos and i - rangos[-1][1] <= 16:
            rangos[-1][1] = i
        else:
            rangos.append([i, i])
    for a, b in rangos:
        print("  0x%x..0x%x (%d B)" % (0x43541000 + a, 0x43541000 + b, b - a + 1))
