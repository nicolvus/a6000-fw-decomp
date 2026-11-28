"""Para cada llamada a pushEvent: id del Event (r1 de Event::Event, literal PC-relativo) y claves addParameter."""
import capstone, struct, sys
from elftools.elf.elffile import ELFFile
p=sys.argv[1]; e=ELFFile(open(p,'rb')); d=open(p,'rb').read()
def off(va):
    for s in e.iter_segments():
        if s['p_type']=='PT_LOAD' and s['p_vaddr']<=va<s['p_vaddr']+s['p_filesz']: return va-s['p_vaddr']+s['p_offset']
md=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_THUMB); md.detail=True
for c in [int(x,16) for x in sys.argv[2:]]:
    a=c-0x80; ins=[i for i in md.disasm(d[off(a):off(c)+4],a)]
    ins=[i for i in ins if i.address<=c]
    lit={}; out=[]
    for i in ins:
        if i.mnemonic.startswith('ldr') and '[pc, #' in i.op_str:
            reg=i.op_str.split(',')[0]; disp=i.operands[1].mem.disp
            v=struct.unpack_from('<I',d,off(((i.address+4)&~3)+disp))[0]; lit[reg]=v
        if i.mnemonic in('movs','mov.w','movw') and i.op_str.split(',')[0] in ('r1',) and '#' in i.op_str:
            lit['r1']=int(i.op_str.split('#')[1],0)
        if i.mnemonic=='blx' and i.op_str=='#0xdb66c': out.append(f"Event(id={lit.get('r1',0):#x})")
        if i.mnemonic=='blx' and i.op_str=='#0xdd194': out.append(f"param({lit.get('r1','?') if isinstance(lit.get('r1'),int) else '?'})")
    print(hex(c),' '.join(out))
