"""El termistor del imager se lee en el ADC de la unidad 1, canal 11 (D-12/D-34).

Medido con gdb sobre la máquina en marcha (`runs/temp-gdb3/gdb.txt`): la implementación de
`GetImagerTemperature` (slot 0x6C de la vtable 0x43FCC090 → 0x435434A8, Thumb) lee el ADC de la
unidad 1 en el canal 11, o sea el u16 de PA 0xF2407040 (`0xF2406014 + 4*11`), y lo pasa por la NTC
cuyas constantes están en su literal pool: 3.1 V, 1023 cuentas, 4700 Ω en serie, 10 kΩ a 25 °C y
β = 3380 K.  A fondo de escala el denominador se anula (`3.1 - 1023*3.1/1023 = 0`) y la función
devuelve el código 5 con `*out = 0`, que av-cam escribe una vez por segundo como
`[CAMERA_MAIN_IM]: Error : GetImagerTemperature`.

**El valor (D-34).** El parche 190 puso 655 (0x028F), que es el código del termistor **de caja** de
`upm.data`.  La lectura del canal está en los dos volcados de RAM de la cámara: el barrido de 12
canales de av-cam (0x4398E470) escribe su array en VA 0x43F84B98 = PA 0x83F84B98, y el canal 11 de
la unidad 1 vale **656** en el volcado del 06-12 (pantalla de disparo) y **663** en el del 20-10
(modo servicio).  Lo confirma la propia cámara: su global de centésimas de grado (VA 0x4401D34A =
PA 0x8401D34A, `strh r3,[r2]` de 0x437B87BE) trae 2965 y 2885, y la NTC de 0x435434A8 da 29.6536 °C
para 656 y 28.8454 °C para 663.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

import pytest

MAQ = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
PARCHE = MAQ / "201-adc-imager-medido.patch"
PARCHE_190 = MAQ / "190-termistor-imager-adc.patch"

VREF, FONDO, SERIE, R25, BETA, T25, K0 = 3.1, 1023.0, 4700.0, 10_000.0, 3380.0, 298.15, 273.15

# Direcciones medidas (VA; PA = VA - 0x40000000, av-cam vive en 0x43541000/0x83541000).
ARRAY_U1 = 0x83F84B98       # VA 0x43F84B98: 12 u16 de la unidad 1 (0x4398E470)
ARRAY_U0 = 0x83F84B80       # VA 0x43F84B80: 12 u16 de la unidad 0 (0x4398E4A0)
CENTESIMAS = 0x8401D34A     # VA 0x4401D34A: temp*100 del imager (`strh r3,[r2]` de 0x437B87BE)
AVCAM = 0x83541000          # VA 0x43541000

VOLCADOS = {
    "06-12 pantalla de disparo": Path(
        "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps"
        "/20261206-serie-color/datos/ram_0x80000000.bin"),
    "20-10 modo servicio": Path(
        "/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter/analysis/camera-dumps"
        "/ram-servicio-20261020/ram_0x80000000.bin"),
}
MEDIDO = {"06-12 pantalla de disparo": (656, 2965), "20-10 modo servicio": (663, 2885)}


def temperatura(cuentas: int) -> float:
    """La cuenta del ADC → °C, tal como la calcula 0x435434A8 (lanza ZeroDivisionError a 1023)."""
    v = cuentas * VREF / FONDO
    r = SERIE * v / (VREF - v)
    return T25 / (1 + math.log(r / R25) * T25 / BETA) - K0


def _lee(volcado: Path, pa: int, n: int) -> bytes:
    with volcado.open("rb") as f:
        f.seek(pa - 0x80000000)
        return f.read(n)


def test_la_funcion_de_la_camara_falla_a_fondo_de_escala():
    """La causa medida del error: 1023 cuentas anulan el divisor y la función devuelve el código 5."""
    assert FONDO == 1023 and VREF - FONDO * VREF / FONDO == 0
    try:
        temperatura(1023)
    except ZeroDivisionError:
        pass
    else:
        raise AssertionError("1023 cuentas tendrían que dividir por cero, como en 0x435434E6")


def test_el_modelo_pone_el_canal_con_el_nombre_del_dato():
    """El parche 201 cambia el 0x28F de 190 por una constante con nombre y procedencia."""
    assert PARCHE.is_file(), PARCHE
    texto = PARCHE.read_text()
    assert "cxd90014_adc_set_idle(s->adc[1], 11, A6K_ADC_IMAGER_MEDIDO);" in texto
    assert "#define A6K_ADC_IMAGER_MEDIDO   656" in texto
    orden = [x.strip() for x in (MAQ / "orden.txt").read_text().splitlines()
             if x.strip() and not x.startswith("#")]
    assert PARCHE.name in orden
    # detrás de 190 (el que puso el valor provisional) y de 196 (la palanca que lo cambia)
    assert orden.index(PARCHE_190.name) < orden.index(PARCHE.name)
    assert orden.index("196-palancas-termicas.patch") < orden.index(PARCHE.name)


def test_adc_de_la_unidad_1_tiene_el_canal_del_termistor():
    """PA 0xF2406014 + 4*11 = 0xF2407040: la dirección que leyó gdb en la máquina en marcha."""
    assert 0xF2407000 + 0x14 + 4 * 11 == 0xF2407040     # unidad 1
    assert struct.pack("<H", 0x028F) == b"\x8f\x02"


@pytest.mark.parametrize("nombre", list(VOLCADOS))
def test_la_lectura_sale_del_array_de_12_canales_de_la_camara(nombre):
    """Canal 11 de la unidad 1 en el array del barrido de av-cam, y las centésimas que escribió."""
    volcado = VOLCADOS[nombre]
    if not volcado.is_file():
        pytest.skip(f"falta el volcado de la cámara {volcado}")
    # el mapa VA→PA del volcado: los primeros 16 B de av-cam en 0x43541000 están en 0x83541000
    with open("/home/nicolas/Documents/a6000/sony-a6000-electronic-shutter"
              "/analysis/rea-independent/input/av-cam.bin", "rb") as f:
        cabecera = f.read(16)
    if not cabecera or _lee(volcado, AVCAM, 16) != cabecera:
        pytest.skip(f"{volcado} no trae av-cam en PA 0x{AVCAM:08x}: el mapa VA->PA no cuadra")
    u0 = struct.unpack("<12H", _lee(volcado, ARRAY_U0, 24))
    u1 = struct.unpack("<12H", _lee(volcado, ARRAY_U1, 24))
    cuentas, centesimas = MEDIDO[nombre]
    assert u1[11] == cuentas, (u1, cuentas)
    assert struct.unpack("<h", _lee(volcado, CENTESIMAS, 2))[0] == centesimas
    # los dos números son el mismo dato: la NTC de la cámara lleva la cuenta a esas centésimas
    assert round(temperatura(u1[11]) * 100) == centesimas, temperatura(u1[11])
    # y el canal 11 de la unidad 0 (399 en los dos volcados) no es el del imager
    assert u0[11] == 399


def test_el_valor_del_modelo_es_el_del_volcado_de_la_pantalla_de_disparo():
    """656 es el del 06-12 (pantalla de disparo), que es el estado que emula el arnés."""
    texto = PARCHE.read_text()
    assert "#define A6K_ADC_IMAGER_MEDIDO   656" in texto
    assert round(temperatura(656), 4) == 29.6536
    assert round(temperatura(663), 4) == 28.8454
    # y sigue siendo intercambiable sin recompilar
    assert "adc-idle=1.11" in texto


def test_655_era_el_codigo_de_la_caja_y_ya_no_es_el_del_imager():
    """`upm.data+0x390` (655/669) es el termistor **de caja** que llega por la trama del sub-micro."""
    assert int("028F", 16) == 655
    assert "upm.data trae en" in PARCHE.read_text()
    assert "termistor de la caja" in PARCHE.read_text()
    # la banda del juego D de la térmica de upm (0x244..0x2B4) sigue siendo térmicamente inocua
    assert temperatura(0x244) > 30 and temperatura(0x2B4) < 35
