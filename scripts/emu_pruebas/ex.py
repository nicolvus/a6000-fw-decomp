"""ex.py → extrae la SD de la sesión de c.py y lista ExposureTime/ISO de cada JPEG."""
import sys, json, shutil, re
from pathlib import Path
sys.path.insert(0, '/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu')
import api
S = Path(re.search(r"Path\('([^']+)'\)", (Path(__file__).parent / 'c.py').read_text()).group(1))
dest = S.parent / 'sd-ex'; shutil.rmtree(dest, ignore_errors=True)
api.cliente(S, {'cmd': 'sd', 'accion': 'extrae', 'destino': str(dest)}, tope=600)
from PIL import Image
for p in sorted(dest.rglob('DSC*.JPG')):
    ex = Image.open(p).getexif().get_ifd(0x8769)
    print(p.name, ex.get(0x829A), 'ISO', ex.get(0x8827), 'prog', ex.get(0x8822), p.stat().st_size)
