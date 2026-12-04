"""F4/ICON-1: longitud del flujo LZPT de cada icono propio (70×60) y reparto sobre las ranuras libres."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts"), str(ROOT / "scripts/lut")]
import iconos_film as I
import uxc_imagenes as U

film, pp = I.carga()
largos = [(f"film_{k:02d}", len(U.codifica(img))) for k, img in enumerate(film)]
largos += [(f"pp_{k:02d}", len(U.codifica(img))) for k, img in enumerate(pp)]
print("n", len(largos), "min", min(l for _, l in largos), "max", max(l for _, l in largos))
print("mayores", sorted(largos, key=lambda kv: -kv[1])[:10])
