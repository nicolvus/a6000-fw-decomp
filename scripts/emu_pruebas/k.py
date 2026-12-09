"""k.py NOMBRE tecla[:ms] ... → pulsa con pausa y captura NOMBRE.png; imprime fila/pestaña y Backup."""
import sys, json, time
sys.path.insert(0, '/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu')
import api
from pathlib import Path
S = Path('/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434/snap-rest/api.sock')
c = lambda p: api.cliente(S, p, tope=600)
nombre, *teclas = sys.argv[1:]
for t in teclas:
    if t.startswith('w'):
        time.sleep(float(t[1:])); continue
    k, _, ms = t.partition(':')
    c({'cmd': 'tecla', 'k': k, 'ms': int(ms or 250)}); time.sleep(1.2)
time.sleep(0.8)
e = c({'cmd': 'estado'})['estado']
import shutil
d = Path(e['pantalla']).with_name(f'{nombre}.png'); shutil.copyfile(e['pantalla'], d)
print(d, 'fila', e['fila'], 'pestana', e['pestana'], {k: v for k, v in e['backup'].items()})
