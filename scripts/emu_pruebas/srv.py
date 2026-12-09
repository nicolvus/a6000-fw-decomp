"""Servidor de la API del emulador con la orden extra `hmp` (dial de modo) y arranque hasta la pantalla de disparo."""
import sys, json
from pathlib import Path
R = Path('/home/nicolas/Documents/a6000/work/auditoria-427-codex')
sys.path[:0] = [str(R / 'scripts'), str(R / 'scripts/emu')]
import api, completa as K, camara as C

orig = api.despacha


def despacha(ses, p, *, carpeta=None):
    if p.get('cmd') == 'hmp':
        return {'ok': True, 'salida': ses.hmp(p['orden'])}
    if p.get('cmd') == 'listo':
        return {'ok': True, 'dialogos': C.listo(ses, Path(carpeta), tope_s=int(p.get('tope', 240)))}
    if p.get('cmd') == 'log':
        t = ses.qemu_log(); return {'ok': True, 'n': len(t), 'cola': t[int(p.get('desde', 0)):][-int(p.get('max', 4000)):]}
    return orig(ses, p, carpeta=carpeta)


api.despacha = despacha
nand, sd, carpeta, sock = map(Path, sys.argv[1:5])
carpeta.mkdir(parents=True, exist_ok=True)
if not sd.exists():
    K.sd_crea(sd)
props = "sony-a6000,lens=ekit,thermal-codes=655,adc-idle=1.11=656"
import os
s = K.Sesion(nand, carpeta / 'vm', sd=sd, extra=('-M', props), sensor=Path(os.environ['SENSOR']) if os.environ.get('SENSOR') else None)
try:
    api.sirve(s, sock, carpeta=carpeta)
finally:
    s.para()
