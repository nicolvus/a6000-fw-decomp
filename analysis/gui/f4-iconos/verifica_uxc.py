"""F4/ICON-1: verificación por bytes del `image_cmn_169.uxc` de una build frente al de Sony.

Uso: verifica_uxc.py UXС_NUEVO [SONY]
Comprueba: mismo tamaño; solo cambian flujos y su campo de longitud; tabla y descriptores intactos; los 90 C8 intactos; los flujos tocados
conforman como los de Sony; y da el SHA-256 (el que va en la aprobación del emulador).
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ / "scripts/gui"), str(RAIZ / "scripts")]
import uxc_imagenes as U

SONY = RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/share/app/image_cmn_169.uxc"


def main(nuevo_ruta: Path, sony_ruta: Path = SONY) -> dict:
    d, n = sony_ruta.read_bytes(), nuevo_ruta.read_bytes()
    regs, res = U.registros(d), {"uxc": str(nuevo_ruta), "sha256": hashlib.sha256(n).hexdigest(),
                                 "sony_sha256": hashlib.sha256(d).hexdigest(), "bytes": len(n)}
    res["mismo_tamano"] = len(n) == len(d)
    if not res["mismo_tamano"]:
        return res
    mascara = np.zeros(len(d), bool)
    tocados = []
    regs_n = U.registros(n)
    for rid, (r, p) in regs_n.items():
        r0, p0 = regs[rid]
        if (r, p) == (r0, p0) and n[p:p + r[5]] == d[p:p + r[5]]:
            continue
        tocados.append(rid)
        mascara[p - 4 - r[6] + 12:p - 4 - r[6] + 16] = True
        mascara[p:p + r[5]] = True
        if r[3:5] != r0[3:5] or r[2] != r0[2]:
            res.setdefault("errores", []).append(f"{rid:#06x}: cambia formato o tamaño")
    fuera = np.nonzero((np.frombuffer(d, np.uint8) != np.frombuffer(n, np.uint8)) & ~mascara)[0]
    res.update(tocados=len(tocados), ids=[hex(x) for x in sorted(tocados)], bytes_cambiados=int((np.frombuffer(d, np.uint8) != np.frombuffer(n, np.uint8)).sum()),
               fuera_de_los_flujos=int(fuera.size), conformidad=U.conformidad(n, tocados))
    # los C8 (nine-patch) no están en `registros`: se comprueban por la tabla
    _, base, _, tabla = U._indice(d)
    c8 = 0
    for t in tabla:
        if t == U.VACIA:
            continue
        pos = base + 4 * t
        if d[pos + 7] == 0xC8:
            size, offset = struct.unpack_from("<II", d, pos + 32)
            ini = pos + 4 + offset
            c8 += 1
            if n[pos:pos + 40] != d[pos:pos + 40] or n[ini:ini + size] != d[ini:ini + size]:
                res.setdefault("errores", []).append(f"C8 {d[pos:pos+2].hex()} tocado")
    res["c8_intactos"] = c8
    return res


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else SONY), indent=1, ensure_ascii=False))
