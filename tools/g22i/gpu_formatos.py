"""Resume un volcado GPUDUMP: que primitivas y formatos de textura pide el invitado.

Uso: gpu_formatos.py gpu.txt
Sirve para saber si la vista de reproduccion pide formatos que gpu_draw no dibuja (solo 4=RGBA4444 y 8=A8).
"""
import collections
import sys

prim = collections.Counter()
fmt = collections.Counter()
trabajos = con_vtx = vtx_total = 0

for bloque in open(sys.argv[1], 'r', errors='replace').read().split('JOB ')[1:]:
    trabajos += 1
    d202 = d58f = None
    vtx = 0
    for ln in bloque.splitlines():
        p = ln.split()
        if not p:
            continue
        if p[0] == 'VTX':
            vtx += 1
            continue
        if len(p) < 2:
            continue
        try:
            reg, val = int(p[0], 16), int(p[1], 16)
        except ValueError:
            continue
        if reg == 0x202:
            d202 = val
        elif reg == 0x58f:
            d58f = val
    if d202 is not None:
        prim[f'{d202 >> 24:#x}:{d202 & 0xfff:#x}'] += 1
    fmt['None' if d58f is None else hex(d58f)] += 1
    con_vtx += bool(vtx)
    vtx_total += vtx

print(f'trabajos: {trabajos}  con vertices: {con_vtx}  vertices: {vtx_total}')
print('primitivas (alto:bits bajos):', dict(prim.most_common(10)))
print('formatos 0x58f:', dict(fmt.most_common(10)))
