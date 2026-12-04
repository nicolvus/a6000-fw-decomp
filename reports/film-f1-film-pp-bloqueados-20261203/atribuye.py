"""Atribuye cada byte distinto entre el av-cam del 4.22 y el del 4.25 al módulo de parche que lo produce."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
for d in ("scripts/gui", "scripts", "scripts/lut", "scripts/g57", "scripts/g22"):
    sys.path.insert(0, str(ROOT / d))
import build_cfw_film as F

O = (Path(__file__).parent / "avcam_orig.bin").read_bytes()
A22 = (Path(__file__).parent / "avcam422.bin").read_bytes()
A25 = (Path(__file__).parent / "avcam425.bin").read_bytes()

def dif(a, b):
    return {i for i, (x, y) in enumerate(zip(a, b)) if x != y}

mods = {}
def reg(name, fn):
    try:
        mods[name] = dif(O, fn(O))
    except Exception as e:
        print(name, "ERROR", type(e).__name__, e)

F._reubica_fb()
reg("film", F.film_patch.apply_bytes)
reg("nr", lambda d: F.nr_avcam_patch.apply_bytes(d)[0])
reg("fb", F.focus_bracket_patch.apply_bytes)
for n in ("iso", "og"):
    reg(n, getattr(F, n + "_avcam_patch").apply_bytes)

d22, d25 = dif(O, A22), dif(O, A25)
print("bytes tocados: 4.22 %d, 4.25 %d" % (len(d22), len(d25)))
for name, s in mods.items():
    print("%-6s %5d B   en 4.22: %d/%d   en 4.25: %d/%d" % (name, len(s), len(s & d22), len(s), len(s & d25), len(s)))
huerf = d25 - set().union(*mods.values())
print("sin atribuir en 4.25: %d" % len(huerf))
def rangos(s):
    out = []
    for i in sorted(s):
        if out and i - out[-1][1] <= 8:
            out[-1][1] = i
        else:
            out.append([i, i])
    return out
for a, b in rangos(huerf):
    print("  0x%x..0x%x (%d B)  orig=%s 425=%s" % (0x43541000 + a, 0x43541000 + b, b - a + 1, O[a:b+1][:12].hex(), A25[a:b+1][:12].hex()))
