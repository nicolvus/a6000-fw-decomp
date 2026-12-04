"""F4/ICON-1: qué hace cada método con el `image_cmn_169.uxc` de Sony y los mismos 53 iconos (medición para el informe)."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(RAIZ / "scripts/gui"), str(RAIZ / "scripts"), str(RAIZ / "scripts/lut")]
import iconos_film as I
import iso_ui_recursos as R
import uxc_imagenes as U

USR = RAIZ / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
d = (USR / "share/app/image_cmn_169.uxc").read_bytes()
film, pp = I.carga()
imgs = film + pp
ocupadas = R.refs_recurso([USR], 0x205)
out = {"sony": {"bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()}}
t = time.time()
viejo, ids_v = U.crece(d, imgs, ocupadas)
out["crece"] = {"bytes": len(viejo), "delta": len(viejo) - len(d), "sha256": hashlib.sha256(viejo).hexdigest(),
                "ids": [hex(x) for x in ids_v], "iguales_bytes": int((np.frombuffer(viejo[:len(d)], np.uint8) == np.frombuffer(d, np.uint8)).sum()),
                "s": round(time.time() - t, 1)}
t = time.time()
nuevo, ids_n = U.anade(d, imgs, ocupadas)
out["en_sitio"] = {"bytes": len(nuevo), "delta": len(nuevo) - len(d), "sha256": hashlib.sha256(nuevo).hexdigest(),
                   "ids": [hex(x) for x in ids_n], "bytes_cambiados": int((np.frombuffer(nuevo, np.uint8) != np.frombuffer(d, np.uint8)).sum()),
                   "s": round(time.time() - t, 1)}
print(json.dumps(out, indent=1))
(RAIZ / "analysis/gui/f4-iconos/metodos.json").write_text(json.dumps(out, indent=1))
