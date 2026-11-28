"""Vuelca palabras de im.elf en una WBI. Uso: vuelca.py WBI VA[:BYTES] ... ; VA puede ser *VA+OFF (indirecto)."""
import sys; from pathlib import Path
sys.path[:0]=['scripts/wbi','scripts']
from audita_wbi import MM_PGD, tablas
from snapram import Missing, Ram
r=Ram(Path(sys.argv[1])); import os; t,mm=next(r.tasks(os.environ.get('PROC','im.elf').encode())); pgd=r.u(mm+MM_PGD)
def u(va):
    a=tablas(r,pgd,va&~4095)
    if a is None: return None
    try: return r.u(a+(va&4095))
    except Missing: return None
for x in sys.argv[2:]:
    va,_,n=x.partition(':'); n=int(n or '0x40',16)
    if va.startswith('*'):
        b,_,o=va[1:].partition('+'); va=u(int(b,16))+int(o or '0',16)
    else: va=int(va,16)
    print(f'== {va:#x}')
    for k in range(0,n,16): print(f'  +{k:03x}',' '.join('--------' if (w:=u(va+k+j)) is None else f'{w:08x}' for j in range(0,16,4)))
