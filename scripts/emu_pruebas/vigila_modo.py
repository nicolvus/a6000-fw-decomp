"""vigila_modo.py SEGUNDOS [acciones...] → capturas seguidas; guarda cada cambio del icono de modo (esquina sup. izq.).
Acciones: tecla[:ms]@t (t en s desde el inicio)."""
import sys, time, json, hashlib, shutil, re
sys.path.insert(0, '/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu')
import api
from pathlib import Path
from PIL import Image
S = Path(re.search(r"Path\('([^']+)'\)", (Path(__file__).parent / 'c.py').read_text()).group(1)); D = S.parent / 'modo'
D.mkdir(exist_ok=True)
c = lambda p: api.cliente(S, p, tope=120)
dur = float(sys.argv[1]); acc = []
for a in sys.argv[2:]:
    k, _, t = a.partition('@'); k, _, ms = k.partition(':'); acc.append([float(t), k, int(ms or 300)])
t0 = time.time(); prev = None; n = 0
while time.time() - t0 < dur:
    t = time.time() - t0
    for a in acc:
        if a[0] is not None and t >= a[0]:
            c({'cmd': 'tecla', 'k': a[1], 'ms': a[2]}); print(f'{t:6.1f} tecla {a[1]}', flush=True); a[0] = None
    png = Path(c({'cmd': 'captura', 'nombre': 'vm'})['png'])
    im = Image.open(png).convert('L').crop((0, 0, 60, 70))
    h = hashlib.md5(im.point(lambda v: 255 if v > 128 else 0).tobytes()).hexdigest()[:8]
    if h != prev:
        n += 1; shutil.copyfile(png, D / f'{n:03d}-{t:05.1f}-{h}.png'); print(f'{t:6.1f} icono {h}', flush=True); prev = h
