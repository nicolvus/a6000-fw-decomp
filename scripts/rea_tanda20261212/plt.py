# ruff: noqa  (script de evidencia de un solo uso, REA 12-12-2026)
import struct
import sys

sys.path.insert(0,'/tmp/rea-run')
import dz


def ror_imm(imm12):
    imm8, rot = imm12 & 0xFF, ((imm12 >> 8) & 0xF) * 2
    return ((imm8 >> rot) | (imm8 << (32 - rot))) & 0xFFFFFFFF if rot else imm8

def build(b):
    f = b.elf
    # .rel.plt → símbolo por r_offset
    slot2name = {}
    rp = f.get_section_by_name('.rel.plt')
    dynsym = f.get_section_by_name('.dynsym')
    if rp is None:
        return {}
    dyn = list(dynsym.iter_symbols())
    for r in rp.iter_relocations():
        nm = dyn[r['r_info_sym']].name
        slot2name[r['r_offset']] = nm
    # recorrer .plt y mapear stub→slot
    plt = f.get_section_by_name('.plt')
    addr, size = plt['sh_addr'], plt['sh_size']
    data = plt.data()
    out = {}
    for o in range(0, size - 11, 4):
        w0, w1, w2 = struct.unpack('<III', data[o:o+12])
        if (w0 & 0xFFFFF000) == 0xE28FC000:
            pc = addr + o + 8
            imm = ror_imm(w0 & 0xFFF)
            ip = pc + imm
            if (w1 & 0xFFFFF000) == 0xE28CC000:
                ip2 = ip + ror_imm(w1 & 0xFFF)
                if (w2 & 0xFFFFF000) == 0xE5BCF000:
                    slot = ip2 + (w2 & 0xFFF)
                    out[addr + o] = (slot, slot2name.get(slot))
    return out

if __name__ == '__main__':
    b = dz.Bin(sys.argv[1] if len(sys.argv) > 1 else 'libScalarDaemon')
    m = build(b)
    print('stubs', len(m), 'con nombre', sum(1 for v in m.values() if v[1]))
    for a in (0xcf06c, 0xcc5b4):
        print(hex(a), m.get(a))
