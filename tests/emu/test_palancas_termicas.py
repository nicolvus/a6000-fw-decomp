"""Palancas térmicas medidas en el modelo: caja (sub-micro) y sensor (ADC 1.11) — D-05, parche 196.

La cadena térmica del invitado no se modela: `upm` compara el código que publica av-cam
(`upm.data+0x346` = `{validez,00,u16}`) con sus cuatro juegos de umbrales de 10 bits, y con `kind==1`
y nivel 3..5 encola el factor **19** (`0x13`) — que es lo que la cámara dejó en su propio boottime
(`analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.txt:229`).  Por eso una palanca
tiene que ser un dato del invitado: el código de caja, o el valor del canal del ADC del que sale la
temperatura del imager.  Este test vigila las dos y la aritmética con la que se eligen los números.
"""
from __future__ import annotations

import math
from pathlib import Path

MAQ = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
PARCHE = MAQ / "196-palancas-termicas.patch"

VREF, FONDO, SERIE, R25, BETA, T25, K0 = 3.1, 1023.0, 4700.0, 10_000.0, 3380.0, 298.15, 273.15


def temperatura(cuentas: int) -> float:
    """La NTC del literal pool de 0x435434A8 (la misma que usa `test_temperatura_imager.py`)."""
    v = cuentas * VREF / FONDO
    r = SERIE * v / (VREF - v)
    return T25 / (1 + math.log(r / R25) * T25 / BETA) - K0


def _orden() -> list[str]:
    return [x.strip() for x in (MAQ / "orden.txt").read_text().splitlines()
            if x.strip() and not x.startswith("#")]


def test_el_parche_esta_en_la_pila_detras_del_inventario():
    assert PARCHE.is_file(), PARCHE
    orden = _orden()
    assert orden.index("195-mmio-inventario.patch") < orden.index(PARCHE.name)


def test_la_palanca_del_sensor_es_el_canal_del_termistor_del_imager():
    """ADC 1.11 = PA 0xF2407040: `0xF2406014 + 4*11`.  La propiedad se aplica DESPUÉS del defecto de 190."""
    texto = PARCHE.read_text()
    assert 'object_class_property_add_str(oc, "adc-idle"' in texto
    assert "cxd90014_adc_set_idle(s->adc[u], c, (uint16_t)v);" in texto
    # el defecto del canal (hoy 656, parche 201; era 0x28F = 655 en 190) sigue y la palanca se
    # aplica detrás: el `set_idle` va ANTES de `a6k_adc_idle(s)`, así que `-M adc-idle=1.11=V` manda.
    orden_en_init = texto.index("a6k_adc_idle(s);")
    assert "cxd90014_adc_set_idle(s->adc[1], 11, " in texto[:orden_en_init]
    assert "0xF2406014 + 4 * 11" in texto or "0xF2407040" in texto


def test_la_palanca_no_puede_tocar_unidades_que_no_existen():
    """El modelo crea ADC 0 y 1 (`for (int u = 0; u < 2; u++)`): con u>1 sería un puntero nulo."""
    texto = PARCHE.read_text()
    assert "u > 1 || c > 15" in texto


def test_los_numeros_de_la_prueba_salen_del_invitado():
    """655 = código vivo de `upm.data`; 1023 = fondo de escala (código 5); 300 = caliente."""
    assert round(temperatura(655), 1) == 29.8          # el código de la caja en upm.data (06-12)
    assert round(temperatura(1000), 1) == -37.7   # frío extremo: 3.03 V, 207 kΩ
    assert round(temperatura(300), 1) == 75.2     # caliente: 0.909 V, 1.95 kΩ
    try:
        temperatura(1023)
    except ZeroDivisionError:
        pass
    else:
        raise AssertionError("1023 cuentas tienen que dividir por cero, como en 0x435434E6")
    texto = PARCHE.read_text()
    for n in ("655", "1000", "300", "1023"):
        assert n in texto


def test_la_palanca_de_caja_sigue_siendo_la_de_la_camara():
    """`thermal-codes` (170/186) no se toca: los códigos medidos son 655 y 669, y 0 es «sin medida»."""
    texto = PARCHE.read_text()
    assert "thermal-codes" not in [ln for ln in texto.splitlines() if ln.startswith("+")]
    assert "a6k_set_therm" not in texto
