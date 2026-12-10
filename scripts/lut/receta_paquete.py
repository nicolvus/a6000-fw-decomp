#!/usr/bin/env python3
"""receta_paquete.py SO.json SALIDA.json — la tabla RECETA_GUI (i16[41][9]) leída de los bytes del userland.

Comprueba que el `viewUnified2.so` de un paquete lleva, en su tabla `RECETA_GUI`, exactamente lo que
escribe `film_userland.receta_gui(orden())` (la receta neutra de G119): fila por fila, 0 diferencias.
Sirve para cualquier build; la 4.34 tiene su evidencia en `analysis/lut/g97/receta-paquete-434.json`
(la vigila `tests/lut/test_film_medida.py`).

  python3 scripts/lut/receta_paquete.py build/cfw435/stage/files/lib/viewUnified2.so \\
      reports/evidence/humo-435-20261212/receta-paquete-435.json --paquete \\
      build/cfw435/final/package-4.35/firmware_packed.dat --stage build/cfw435/stage/files/lib/viewUnified2.so
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/gui"), str(RAIZ / "scripts/lut")]
import film_userland as FU

OFFSET, FILAS, STRIDE = 0x7D7FA0, 41, 18


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("so", type=Path)
    ap.add_argument("salida", type=Path)
    ap.add_argument("--paquete", type=Path, help="el .dat instalable, para dejar su sha256")
    ap.add_argument("--tpzl", type=Path, nargs="*", default=[],
                    help="particiones TPZL (el nflasha15 del paquete) donde comprobar que los 738 B están: "
                         "es la cadena del .so al .dat, porque el fichero va comprimido")
    a = ap.parse_args()
    d = a.so.read_bytes()
    crudo = d[OFFSET:OFFSET + STRIDE * FILAS]
    leido = [list(struct.unpack_from("<9h", d, OFFSET + STRIDE * k)) for k in range(FILAS)]
    ids = FU.orden()
    esperado = [FU.receta_gui(FU.RECETA_DE.get(i, i)) for i in ids]
    dif = [{"fila": k, "id": ids[k], "leido": leido[k], "esperado": esperado[k]}
           for k in range(FILAS) if leido[k] != esperado[k]]
    out = {"que": "tabla RECETA_GUI del viewUnified2.so instalable frente a film_userland.receta_gui(orden())",
           "so": str(a.so), "sha256_so": hashlib.sha256(d).hexdigest(), "offset": OFFSET,
           "filas": FILAS, "stride": STRIDE, "diferencias": len(dif), "detalle_diferencias": dif,
           "ids": ids, "tabla": leido}
    crudo = d[OFFSET:OFFSET + STRIDE * FILAS]
    if a.tpzl:
        sys.path.insert(0, str(RAIZ / "scripts/e25_27"))
        import tpzl
        out["tpzl"] = []
        for f in a.tpzl:
            img = tpzl.TpzlImage.parse(f.read_bytes())
            raw = img.decompressed(workers=1)
            out["tpzl"].append({"ruta": str(f), "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                                "bytes_crudos": len(raw), "sha256_crudo": hashlib.sha256(raw).hexdigest(),
                                "apariciones_de_la_tabla": raw.count(crudo),
                                "desplazamiento": raw.find(crudo)})
    if a.paquete and a.paquete.is_file():
        out["paquete"] = {"ruta": str(a.paquete),
                          "sha256": hashlib.sha256(a.paquete.read_bytes()).hexdigest()}
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    a.salida.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({k: out[k] for k in ("sha256_so", "diferencias", "filas")}, indent=1))
    return 0 if not dif else 1


if __name__ == "__main__":
    raise SystemExit(main())
