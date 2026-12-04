"""G57 / F2 — regresión del reconocimiento de pantalla que decide si se puede disparar.

El 03-12-2026 cuatro sesiones de emulador dieron 0 capturas con el disparador bien pulsado: la cámara estaba **dentro** del aviso de área/fecha que
`listo()` deja abierto (no tiene el botón naranja que mira `completa.dialogo()`). Esta prueba fija los tres casos con los OCR **reales** medidos:

- `build/g57-f8/disparo-1.png` → «Ajustar area/fecha/hora · Cancelar < Seleccionar @ Intro» = aviso (no se dispara);
- `build/g57-f8/disparo-2.png` → OSD de la pantalla de disparo (`FINE`/`AWB`) = se puede disparar;
- una pantalla cualquiera no se confunde con ninguna de las dos.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "build/emu425"),
                str(ROOT / "scripts/g57")]
import prueba_emulador_fb as P

AVISO = "Ajustar area/fecha/hora. Cancelar < Seleccionar @ Intro"
DISPARO = ('P 7 456 EE3 24w FINE N 100% el O AWB LVF] A6t [DRO] 3] AUTO [o] Std.) "on % Dgﬁ P Ev G’C\\OFF 30" F-- +0.5 150 AUTO')


def test_el_aviso_de_fecha_se_reconoce():
    assert P.que_hay_en_pantalla(AVISO) == "aviso"
    assert P.que_hay_en_pantalla("ajustar area/fecha/hora") == "aviso"
    assert P.que_hay_en_pantalla("Ajuste fecha/hora") == "aviso"


def test_la_pantalla_de_disparo_se_reconoce():
    assert P.que_hay_en_pantalla(DISPARO) == "disparo"
    assert P.que_hay_en_pantalla("... FINE ...") == "disparo"
    assert P.que_hay_en_pantalla("AWB 5500K") == "disparo"


def test_ni_una_ni_otra():
    assert P.que_hay_en_pantalla("") == "otra"
    assert P.que_hay_en_pantalla("Menu principal") == "otra"
    assert P.que_hay_en_pantalla("Ajustar area") == "aviso"          # sin «/hora» también es el aviso
