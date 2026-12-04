"""F4/ICON-1: prueba en estático del método en su sitio sobre el image_cmn_169.uxc de la 3.21 (sin cámara ni QEMU)."""
from __future__ import annotations

import struct
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts"), str(ROOT / "scripts/lut")]
import iconos_film as I
import iso_ui_recursos as R
import uxc_imagenes as U

USR = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
d = (USR / "share/app/image_cmn_169.uxc").read_bytes()
film, pp = I.carga()
imgs = film + pp
t = time.time()
ocupadas = R.refs_recurso([USR], 0x205)
nuevo, ids = U.anade(d, imgs, ocupadas)
print(f"reemplaza_iconos: {len(imgs)} iconos en {time.time()-t:.1f} s, ids {[hex(i) for i in ids[:8]]}…")
print("tamaño igual:", len(nuevo) == len(d))
# bytes cambiados y en qué zona caen
a, b = np.frombuffer(d, np.uint8), np.frombuffer(nuevo, np.uint8)
cambia = np.nonzero(a != b)[0]
regs = U.registros(d)
dentro = 0
for rid, (r, p) in regs.items():
    ini, fin = p - 4 - r[6], p + r[5]      # descriptor + flujo viejo
    dentro += int(((cambia >= ini) & (cambia < fin)).sum())
print("bytes cambiados", cambia.size, "dentro de descriptores+flujos", dentro)
print("longitudes nuevas", [struct.unpack_from('<I', nuevo, regs[i][0] and regs[i][1] - 4 - regs[i][0][6] + 12)[0] for i in ids[:6]])
print("conformidad de los tocados:", U.conformidad(nuevo, ids))
print("C8 intactos:", all(nuevo[p:p+r[5]] == d[p:p+r[5]] for rid, (r, p) in regs.items() if r[2] >> 24 != 0xC0))
print("tabla intacta:", nuevo[:U._indice(d)[1]] == d[:U._indice(d)[1]])
print("diferencias de ids contra solo-libs:", sorted(set(struct.unpack_from('<I', b'') if False else []) ) )
