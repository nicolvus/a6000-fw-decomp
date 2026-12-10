"""Palancas de fallo del objetivo: 241 LENS FIRMERR, 253 timeout y 255 gave up — D-07, parche 197.

Los tres estados de error de la tabla del objetivo (`RE_LENS_EMOUNT.md` 2.2) no eran alcanzables
porque con `lens=ekit` el objetivo emulado contesta siempre y el sub-micro acusa siempre la
alimentación.  Cada palanca mueve una de las tres entradas que el invitado mira, y este test fija
**cuál** y **dónde**:

* 241 «LENS FIRMERR» — `436B7CD8` copia el bloque 7 en `*lensInfo + 33` y compara `lensInfo[38]` con 0,
  o sea el **byte 5** del bloque (`power-class` va en el byte 1 = `lensInfo[34]`, medido).
* 253 timeout — el cuerpo espera la respuesta dentro del periodo de VD; sin respuesta, «[BL]SYNC
  TIMEOUT» y estado 253.
* 255 gave up — el estado 4 necesita `+0x3A == +0x3B` (TLV 0x03 data[3] bit0, consumidor `436B75CC`);
  sin acuse sondea 500 veces y pasa a 0xFF.
"""
from __future__ import annotations

from pathlib import Path

MAQ = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
PARCHE = MAQ / "197-palancas-lente.patch"


def _orden() -> list[str]:
    return [x.strip() for x in (MAQ / "orden.txt").read_text().splitlines()
            if x.strip() and not x.startswith("#")]


def test_el_parche_esta_en_la_pila_detras_del_termico():
    assert PARCHE.is_file(), PARCHE
    orden = _orden()
    assert orden.index("196-palancas-termicas.patch") < orden.index(PARCHE.name)


def test_firmerr_va_al_byte_5_del_bloque_7_y_no_al_1():
    texto = PARCHE.read_text()
    assert "o[1] = s->power_class;" in texto      # el byte 1 sigue siendo la clase (lensInfo[34])
    assert "o[5] = s->firmware_error;" in texto   # el byte 5 es lensInfo[38]
    assert "lensInfo[38]" in texto and "436B7CD8" in texto


def test_timeout_deja_la_trama_sin_respuesta_despues_de_registrarla():
    """El cuerpo envió la trama de verdad: se parsea y se traza, y sólo después no se contesta."""
    texto = PARCHE.read_text()
    i_silencio = texto.index("+    if (s->silent) {")
    # el silencio va después del filtro de tipo (contexto del hunk) y antes de construir la respuesta
    assert texto.index("         return;\n     }\n+    /*") < i_silencio
    assert texto.index("+        a6k_lens_sin_respuesta(s, n, b[5]);") > i_silencio
    assert texto.index("answer every requested block in order") > i_silencio
    assert "trace_a6k_lens_frame" not in texto, "el parche no toca la traza: la trama ya se registraba"


def test_gave_up_es_el_acuse_del_micro_no_el_del_objetivo():
    texto = PARCHE.read_text()
    assert "s->lens_ekit && s->lens_power_ack && s->lens_pwr_req" in texto
    assert "TLV 0x03" in texto and "436B75CC" in texto
    assert "lens_power_ack = true" in texto      # por omisión el micro acusa: no cambia nada


def test_por_omision_no_cambia_nada():
    """Las tres palancas nacen en 0/false/true y el objetivo contesta como siempre."""
    texto = PARCHE.read_text()
    assert 'DEFINE_PROP_UINT8("firmware-error", LensState, firmware_error, 0)' in texto
    assert 'DEFINE_PROP_BOOL("silent", LensState, silent, false)' in texto
    assert "if (s->lens_fw_error) {" in texto and "if (s->lens_silent) {" in texto
