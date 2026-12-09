"""foto.py NOMBRE [ms] → un pulso del disparador; cuenta JPEG nuevos y tramas 0x1D del objetivo."""
import sys, json, time
R = '/home/nicolas/Documents/a6000/work/auditoria-427-codex'
sys.path[:0] = [R + '/scripts', R + '/scripts/emu']
import api, camara as C
from pathlib import Path
U = Path('/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434/snap-rest')
c = lambda p: api.cliente(U / 'api.sock', p, tope=600)
log = lambda: (U / 'vm/qemu.log').read_text(errors='replace')
nombre = sys.argv[1]; ms = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
fotos = lambda: [f for f in c({'cmd': 'sd'})['ficheros'] if f.upper().endswith('.JPG')]
antes, t0 = fotos(), len(C.tramas_lente(log(), cmd=0x1D))
c({'cmd': 'tecla', 'k': 'spc', 'ms': ms})
nuevas, hist = [], []
for i in range(int(__import__("os").environ.get("VUELTAS", "20"))):
    time.sleep(4)
    nuevas = [f for f in fotos() if f not in antes]
    hist.append(len(nuevas))
    if len(hist) > 4 and hist[-1] == hist[-4]:
        break
tr = C.tramas_lente(log(), cmd=0x1D)[t0:]
e = c({'cmd': 'estado'})['estado']
import shutil; shutil.copyfile(e['pantalla'], U / f'{nombre}.png')
print(json.dumps({'nuevas': nuevas, 'hist': hist, 'tramas_1d': [str(t)[:120] for t in tr], 'backup': e['backup']}, ensure_ascii=False))
