"""D-33: con la hora puesta el micro deja de decir «RTC perdido» (parche 188, medido en runs/d33-fix)."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
P = RAIZ / "scripts/emu/maquina/188-rtc-hora-puesta.patch"


def test_188_baja_rtc_lost_al_poner_la_hora_y_reescribe_el_traspaso():
    texto = P.read_text()
    assert "+    if (s->rtc_lost) {\n+        s->rtc_lost = false;\n+        a6k_handoff_rtc(s);" in texto
    # tras cada restauración de la página de fábrica se vuelve a escribir la palabra 0x800210E4
    assert texto.count("+    a6k_handoff_rtc(s);") == 2
    assert "stl_le_p(blob + off, s->rtc_lost ? 1 : 0);" in texto


def test_la_prueba_completa_el_asistente_y_no_cancela():
    """Las corridas que daban «el aviso vuelve» lo cerraban con Cancelar (m / Abajo+Intro)."""
    texto = (RAIZ / "scripts/emu/prueba_d33_intro.py").read_text()
    assert 'ASISTENTE = ("ret", "ret", "down", "ret", "up", "ret", "down", "down", "ret", "ret")' in texto
    assert '"m"' not in texto
