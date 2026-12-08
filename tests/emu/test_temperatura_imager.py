"""El termistor del imager se lee en el ADC de la unidad 1, canal 11 (D-12).

Medido con gdb sobre la máquina en marcha (`runs/temp-gdb3/gdb.txt`): la implementación de
`GetImagerTemperature` (slot 0x6C de la vtable 0x43FCC090 → 0x435434A8, Thumb) lee el ADC de la
unidad 1 en el canal 11, o sea el u16 de PA 0xF2407040 (`0xF2406014 + 4*11`), y lo pasa por la NTC
cuyas constantes están en su literal pool: 3.1 V, 1023 cuentas, 4700 Ω en serie, 10 kΩ a 25 °C y
β = 3380 K. A fondo de escala el denominador se anula (`3.1 - 1023*3.1/1023 = 0`) y la función
devuelve el código 5 con `*out = 0`, que av-cam escribe una vez por segundo como
`[CAMERA_MAIN_IM]: Error : GetImagerTemperature`. El modelo pone 655 (0x028F), el código vivo del
termistor en upm.data de la cámara del 06-12, que da 29.8 °C.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

MAQ = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
PARCHE = MAQ / "190-termistor-imager-adc.patch"

VREF, FONDO, SERIE, R25, BETA, T25, K0 = 3.1, 1023.0, 4700.0, 10_000.0, 3380.0, 298.15, 273.15


def temperatura(cuentas: int) -> float:
    """La cuenta del ADC → °C, tal como la calcula 0x435434A8 (lanza ZeroDivisionError a 1023)."""
    v = cuentas * VREF / FONDO
    r = SERIE * v / (VREF - v)
    return T25 / (1 + math.log(r / R25) * T25 / BETA) - K0


def test_la_funcion_de_la_camara_falla_a_fondo_de_escala():
    """La causa medida del error: 1023 cuentas anulan el divisor y la función devuelve el código 5."""
    assert FONDO == 1023 and VREF - FONDO * VREF / FONDO == 0
    try:
        temperatura(1023)
    except ZeroDivisionError:
        pass
    else:
        raise AssertionError("1023 cuentas tendrían que dividir por cero, como en 0x435434E6")


def test_el_modelo_pone_el_termistor_del_imager():
    assert PARCHE.is_file(), PARCHE
    parche = PARCHE.read_text()
    assert "cxd90014_adc_set_idle(s->adc[1], 11, 0x28f)" in parche
    orden = [x.strip() for x in (MAQ / "orden.txt").read_text().splitlines()
             if x.strip() and not x.startswith("#")]
    # No tiene que ser el último de la pila (194 y los de D-05/D-06/D-07 van detrás): lo que se
    # comprueba es que esté y en qué orden.
    assert PARCHE.name in orden
    assert orden.index("189-sd-capacidad-de-la-camara.patch") < orden.index(PARCHE.name)


def test_655_cuentas_son_provisionales_y_dan_una_temperatura_plausible():
    """655 (0x028F) es el código del termistor **de caja** en upm.data (PA 0x8d0d4940 +0x390, 06-12).

    Es PROVISIONAL: sirve para que el ADC 1.11 no esté a fondo de escala y la función devuelva una
    temperatura, pero no es la lectura del sensor del imager. Lo sustituirá la ficha
    `EMU-FID-TEMP-IMAGER-VALOR` en cuanto la cámara diga qué trae PA 0xF2407040 (C-23).
    """
    ficha = "EMU-FID-TEMP-IMAGER-VALOR"
    assert int("028F", 16) == 655          # el código de upm.data, en hexadecimal
    pendientes = (MAQ.parents[2] / "docs/PENDIENTES.md").read_text()
    assert f"| {ficha} |" in pendientes and "ABIERTO" in pendientes.split(f"| {ficha} |")[1].split("\n")[0]
    assert ficha in PARCHE.read_text(), "el parche dice qué ficha sustituirá el valor"
    t = temperatura(0x028F)
    assert 29.0 < t < 30.5, t
    # la banda del juego D de la térmica de upm (0x244..0x2B4) sigue siendo térmicamente inocua
    assert temperatura(0x244) > 30 and temperatura(0x2B4) < 35


def test_el_adc_de_la_unidad_1_tiene_el_canal_del_termistor():
    """PA 0xF2406014 + 4*11 = 0xF2407040: la dirección que leyó gdb en la máquina en marcha."""
    assert 0xF2407000 + 0x14 + 4 * 11 == 0xF2407040     # unidad 1
    assert struct.pack("<H", 0x028F) == b"\x8f\x02"
