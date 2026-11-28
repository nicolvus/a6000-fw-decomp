import sys, json; sys.path[:0]=['scripts','scripts/wbi']
from pathlib import Path
import audita_wbi as A
if __name__ == '__main__':
    a=A.audita(Path('build/wbi_propio/candidato-bis-411/package-4.11/firmware_packed.dat'), Path(sys.argv[1]))
    print(A.resumen(a))
    print('fallos', A.fallos(a, None))
    print('claves', list(a))
    for k in ('sesion_bis','camara','estado_fabrica','modulos_resumen'):
        if k in a: print(k, a[k] if not isinstance(a[k],dict) else {kk:a[k][kk] for kk in list(a[k])[:12]})
    print('sesion_fotografiada', a['sesion_fotografiada'], 'estado_sd', a['estado_sd'])
