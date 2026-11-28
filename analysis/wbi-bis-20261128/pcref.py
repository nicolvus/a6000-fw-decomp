"""Referencias PC-relativas Thumb (ldr rX,=lit ; add rX,pc) a una dirección de libObj. Uso: pcref.py ELF VA..."""
import struct, sys
d=open(sys.argv[1],'rb').read()
objs=[int(x,16) for x in sys.argv[2:]]
n=len(d)//4
ws=struct.unpack('<%dI'%n, d[:n*4])
for i,w in enumerate(ws):
    for t in objs:
        a=t-w-4  # dirección del add rX,pc (pc = a+4)
        if 0<=a<len(d)-1 and a%2==0:
            h=d[a]|d[a+1]<<8
            if h&0xfff8==0x4478 and 0<i*4-a<1024:
                print(f'{t:#x}: literal en {i*4:#x}, add r{h&7},pc en {a:#x}')
