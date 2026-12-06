#!/usr/bin/env python3
"""Una toma de la serie de PP (el PP se pone a mano en el menú): serie_pp.py <etiqueta>."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import serie_color as S

h = sys.argv[2] if len(sys.argv) > 2 else '192.168.1.30'; et = sys.argv[1]
out=Path('/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps/20261206-serie-color/serie')
for _ in range(60):
    try: S.http(h,'/info',3); break
    except OSError: time.sleep(1)
pp=S.bk_r(h,0x107031c); film=S.bk_r(h,S.FILM_TODAS)
for r in ('/fmt?v=rawjpeg','/iso?v=6400','/wb?v=daylight'): print(S.http(h,r).decode().strip())
reg=json.loads((out/'serie.json').read_text())
S.dispara(h, out/'pp', et, reg)
reg[-1]['pp_backup']=pp; reg[-1]['film']=film
(out/'serie.json').write_text(json.dumps(reg, indent=1))
print('PP backup', pp, 'film', film)
