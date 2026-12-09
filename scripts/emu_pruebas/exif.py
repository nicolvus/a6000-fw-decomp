"""exif.py ETIQUETA → dispara, extrae la SD y saca ExposureTime/ISO/modo del JPEG nuevo."""
import sys, json, subprocess, shutil, time
from pathlib import Path
SP = Path(__file__).parent
P = '/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/.venv/bin/python'
r = json.loads(subprocess.run([P, str(SP / 'foto.py'), sys.argv[1]], capture_output=True, text=True).stdout)
sys.path.insert(0, '/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu')
import api
U = Path('/home/nicolas/Documents/a6000/work/camara-integrado/build/emu434/snap-rest')
dest = U / f'sd-{sys.argv[1]}'
shutil.rmtree(dest, ignore_errors=True)
api.cliente(U / 'api.sock', {'cmd': 'sd', 'accion': 'extrae', 'destino': str(dest)}, tope=600)
from PIL import Image
out = {}
for f in r['nuevas']:
    p = next(dest.rglob(Path(f).name))
    ex = Image.open(p).getexif().get_ifd(0x8769)
    out[Path(f).name] = {'ExposureTime': str(ex.get(0x829A)), 'ISO': ex.get(0x8827), 'ExposureProgram': ex.get(0x8822), 'FNumber': str(ex.get(0x829D))}
print(json.dumps({'nuevas': r['nuevas'], 'exif': out}))
