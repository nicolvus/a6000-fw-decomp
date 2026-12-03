"""FN-PP-1: inyecta el LIRO 0x4066 de PP1/PP2/PP3 en la LIRO VM con el av-cam REAL de un CFW (uso: pp_perfiles_vm.py AV-CAM.BIN; sácalo con avcam_fuente.py)."""
import sys, struct, time
sys.path.insert(0,'/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/scripts/gui/avcam')
sys.path.insert(0,'/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/scripts/gui')
from pathlib import Path
import liro_vm as L, puente as P
av=Path(sys.argv[1])
t0=time.time(); vm,t=P.arranca(av); print('arranque',round(time.time()-t0,1),'s t=',t, 'log',len(vm.log))
def msg(sel,black=0,kmax=4,ksens=1,seq=0x80000010):
    body=bytearray(0x36)           # índices de mensaje (cabecera de 8 B incluida)
    body[0]=5; struct.pack_into('<H',body,2,0x4066); struct.pack_into('<I',body,4,seq)
    body[0x17+0]=black&0xff; body[0x17+1]=1; body[0x17+3]=sel
    body[0x17+4]=0; body[0x17+5]=kmax; body[0x17+6]=ksens; body[0x1a]=sel
    return bytes(body)
def deliver(b):
    m=vm.malloc(0x80)+12
    vm.uc.mem_write(m-12,bytes.fromhex('000000000100000002000200')); vm.uc.mem_write(m,b); vm.msz[m]=len(b)
    L.entrega(vm,0x30001,m); L.planifica(vm,30_000_000)
nlog=len(vm.log)
for nombre,sel in (('PP1 movie',4),('PP2 still',5),('PP3 itu709',3),('PP1 movie',4),('PP2 still',5)):
    try:
        deliver(msg(sel))
        snap=bytes(vm.uc.mem_read(0x43FB7500,16))
        print(nombre,'snapshot pp',snap.hex(),'log nuevo:',[l[:90] for l in vm.log[nlog:]][:4]); nlog=len(vm.log)
    except Exception as e:
        print(nombre,'EXC',type(e).__name__,e); break
print('tareas',{t.name:t.estado for t in vm.tasks.values()} if len(vm.tasks)<40 else len(vm.tasks))
