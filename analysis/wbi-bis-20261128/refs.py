"""Direcciones de im.elf (memoria escribible) que contienen un valor. Uso: refs.py WBI VALOR"""
import sys,struct,re; from pathlib import Path
sys.path[:0]=['scripts/wbi','scripts']
from audita_wbi import MM_PGD,V_START,V_END,V_NEXT,V_FLAGS,tablas
from snapram import Missing, Ram
r=Ram(Path(sys.argv[1])); t,mm=next(r.tasks(b'im.elf')); pgd=r.u(mm+MM_PGD); val=struct.pack('<I',int(sys.argv[2],16))
v=r.u(mm)
while v:
    s,e,f=r.u(v+V_START),r.u(v+V_END),r.u(v+V_FLAGS)
    if f&2:
        for va in range(s,e,4096):
            a=tablas(r,pgd,va)
            if a is None: continue
            try: b=r.read(a,4096)
            except Missing: continue
            for m in re.finditer(re.escape(val),b):
                if m.start()%4==0: print(hex(va+m.start()))
    v=r.u(v+V_NEXT)
