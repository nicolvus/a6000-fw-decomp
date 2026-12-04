"""F4/ICON-1: la regresión falla con el `uxc_imagenes` anterior (método que crece) y pasa con el actual.

Carga el módulo de HEAD como `uxc_imagenes`, importa el módulo de pruebas y ejecuta la prueba clave. Uso: regresion_antes.py RUTA_MODULO_VIEJO
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ / "scripts"))
viejo = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("uxc_imagenes", viejo)
mod = importlib.util.module_from_spec(spec)
sys.modules["uxc_imagenes"] = mod
spec.loader.exec_module(mod)
sys.path[:0] = [str(RAIZ / "tests"), str(RAIZ / "scripts/gui"), str(RAIZ / "scripts"), str(RAIZ / "scripts/lut")]
import test_iconos_f4 as T

print("módulo cargado:", Path(mod.__file__), "tiene `crece`:", hasattr(mod, "crece"))
corrida = T.corrida.__wrapped__()
d, nuevo, ids, imgs = corrida
print("tamaño con el método viejo:", len(nuevo), "Sony:", len(d), "delta:", len(nuevo) - len(d))
try:
    T.test_anade_no_cambia_el_tamano_ni_el_esqueleto(corrida)
except AssertionError as e:
    print("FALLA (lo esperado):", str(e).splitlines()[0][:120])
else:
    raise SystemExit("con el método viejo la prueba NO falla: la regresión no distingue los dos métodos")
