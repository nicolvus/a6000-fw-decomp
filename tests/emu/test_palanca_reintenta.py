"""La palanca: 300 ms basta, 600 es margen, y se reintenta esperando el evento (D-24).

El arnés mantenía la palanca 600 ms porque una pulsación de 300 ms se había perdido una vez
(`runs/d33-final-1`, 07-12, con el invitado entrando en suspensión). Medido el 08-12 con el chip de la
cámara, **300 ms apagan las tres veces**:

* `runs/d24` (perfil «cámara en uso», pantalla de disparo): 300 ms → apagado en 4,0 s; 600 ms → 3,5 s;
  el tercer arranque (1 200 ms) **no** apagó, pero ese arranque tomó el reinicio del vigilante
  (`EMU-FID-LIRO-OOPS`: dos `LD3: Load Image`, `klog` 1 012) — la pérdida era del arranque, no de la
  duración.
* `runs/d24b` (NAND sellada, **justo al aceptar el aviso de PlayMemories**): 300 ms y 600 ms apagan
  en 3,5 s, con la misma cadena del sub-micro (`stay off (poff=auto, off data latched, next 0x21,
  sus_error 0)` → `sub-micro power off (factor 7, warm, wake 81 81 81)`).

Lo que no se toca es esperar el evento (`sub-micro power off`) y reintentar: es lo que hace que un
invitado a medio suspender no se lea como «no apaga».
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K


def test_la_pulsacion_corta_es_la_primera():
    """300 ms primero (medido suficiente) y 600 como margen: antes era 600 a secas."""
    assert K.PALANCA_MS[0] == 300
    assert K.PALANCA_MS == (300, 600, 600)


def test_apaga_usa_la_tabla_y_espera_el_evento():
    """`Sesion.apaga` recorre `PALANCA_MS`, pulsa y espera `sub-micro power off` con la marca."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    apaga = fuente[fuente.index("    def apaga("):]
    apaga = apaga[:apaga.index("    def para(")]
    assert "for ms in (PALANCA_MS" in apaga
    assert 'self.tecla("o", ms)' in apaga
    assert 'self.espera("sub-micro power off"' in apaga
    assert "desde = self.marca()" in apaga


def test_la_medida_esta_en_el_codigo():
    """La ficha se cierra con la medida, no con «siempre se hizo así»."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    assert "runs/d24" in fuente and "runs/d24b" in fuente
    assert "EMU-FID-LIRO-OOPS" in fuente
