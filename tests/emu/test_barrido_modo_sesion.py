"""`barrido_modo.py --sesion NOMBRE`: vigilar el icono de modo en una build sellada distinta.

Por qué: el vigilante del salto A→P (E3) leía la ruta de la sesión de `c.py`, que reescribe
`reinicia.sh` y que siempre arranca desde la NAND de la 4.34.  La prueba de humo de la 4.35
mide el modo en **esa** build (`arranca_ae.sh` deja la sesión en `build/emu434/<NOMBRE>`), así
que el guion necesita poder nombrarla sin tocar `c.py` (fuente única de `c.py`: `reinicia.sh`).

Se comprueba lo que de verdad usa el guion: que `sesion(nombre)` devuelve el `api.sock` de
`build/emu434/<nombre>` y que sin nombre sigue leyendo `c.py`.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
GUION = RAIZ / "scripts/emu_pruebas/barrido_modo.py"


def modulo():
    spec = importlib.util.spec_from_file_location("barrido_modo", GUION)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_sesion_por_nombre_apunta_a_build_emu434() -> None:
    m = modulo()
    sock = m.sesion("humo435")
    assert sock == RAIZ / "build/emu434/humo435/api.sock"
    assert sock.name == "api.sock"


def test_sin_nombre_sigue_leyendo_c_py() -> None:
    m = modulo()
    texto = (RAIZ / "scripts/emu_pruebas/c.py").read_text()
    esperado = Path(re.search(r"Path\('([^']+)'\)", texto).group(1))
    assert m.sesion() == esperado
    assert m.sesion(None) == esperado
