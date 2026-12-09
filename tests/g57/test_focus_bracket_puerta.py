"""G57 / F2 — la puerta de fábrica de `pvt_ActionExeCaptureStart` (0x67DBF0): por qué un pulso no llegaba a los ganchos de la serie.

Los bytes del 3.21 dicen que 0x67DD50/58 (los dos sitios que engancha `focus_bracket_serie`) están **por debajo** de cinco rechazos con retorno
temprano, y que el primero lee la ParamList `0x109` (`PARAMID_STS_SPINAL`) y exige **0**. Estas pruebas ejecutan la función real en Unicorn,
con solo las funciones externas sustituidas, y comprueban que la réplica `puerta()` y los bytes coinciden caso por caso.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/g57")]
import focus_bracket_serie as P

pytestmark = pytest.mark.skipif(not P.SRC.exists(), reason="sin libObj extraído del 3.21")


@pytest.fixture(scope="module")
def orig():
    return P.SRC.read_bytes()


CASOS = [
    # (v109, v265, objeto, disparo esperado, línea esperada; None en la línea = no se compara)
    (0, 0, {}, 0x67DD58, None),                       # camino normal: dispara por 0x67DD58
    (0, 2, {}, 0x67DD50, None),                       # 0x265 == 2 y [0xd0c] == 0: dispara por 0x67DD50
    (0, 2, {0xD0C: 1}, None, P.LINEA_DESPUERTA_D0C),  # 0x265 == 2 con [0xd0c] != 0: 0x67DF10
    (1, 0, {}, None, P.LINEA_109_NO_CERO),            # ← el caso que el informe del 4.32 atribuyó al emulador: «CapStart», línea 0x174
    (2, 0, {}, None, P.LINEA_ESTADO_109),             # valor fuera de rango: «Invalid PARAMID_STS_SPINAL (state)»
    (None, 0, {}, None, P.LINEA_LECTURA_109),         # la lista no tiene 0x109: «Invalid ParamList» y retorno
    (0, None, {}, 0x67DD58, None),                    # 0x265 ilegible: queda en 1, se salta el filtro y dispara por 0x67DD58
    (0, 1, {}, None, P.LINEA_265),                    # 0x265 leído fuera de {0,2,3}
    (0, 0, {0x318: 3}, None, P.LINEA_318),            # «Skip Capture Start!!»
    (0, 0, {0xB2C: 0}, None, P.LINEA_DESPUES_PUERTA),  # «Skip Capture Start Dev» (0x67DF00), sin disparo
]


def _valores(v109, v265):
    valores = {}
    if v109 is not None:
        valores[P.STS_SPINAL] = v109
    if v265 is not None:
        valores[P.CAPTURE_KEY_TYPE] = v265
    return valores


def test_modo_autodisparador_no_llega_al_enganche_inmediato():
    """Con `[+0x19c] != 2` la función se va a la cuenta atrás (0x67DDE8), fuera de los dos sitios enganchados."""
    for modo in (0, 1, 4, 5):
        r = P.puerta(0, 0, modo_19c=modo)
        assert r["disparo"] is None and "autodisparador" in r["motivo"], (modo, r)


@pytest.mark.parametrize("v109,v265,objeto,disparo,linea", CASOS)
def test_puerta_replica_y_bytes_coinciden(orig, v109, v265, objeto, disparo, linea):
    medido = P.emular_puerta(orig, _valores(v109, v265), objeto)
    previsto = P.puerta(v109, v265, campo_318=objeto.get(0x318, 0), b2c=objeto.get(0xB2C, 1),
                        b2d=objeto.get(0xB2D, 1), modo_19c=objeto.get(0x19C, 2), d0c=objeto.get(0xD0C, 0))
    assert medido["disparo"] == disparo, (v109, v265, objeto, medido)
    assert medido["linea"] == linea, (v109, v265, objeto, medido)
    if disparo is not None:
        assert medido["disparo"] in (0x67DD50, 0x67DD58), hex(medido["disparo"])
    # la réplica en Python tiene que decir lo mismo que los bytes
    assert previsto["disparo"] == disparo, (v109, v265, objeto, previsto)
    if linea is not None:
        assert previsto["linea"] == linea, (v109, v265, objeto, previsto)


def test_0x109_no_cero_bloquea_los_dos_sitios_enganchados(orig):
    """Regresión del fallo: con 0x109 = 1 la función retorna y **no** pasa por 0x67DD50 ni por 0x67DD58."""
    for v109 in (1, 2, 3, 0xFF):
        assert P.emular_puerta(orig, _valores(v109, 0))["disparo"] is None, v109
    assert P.emular_puerta(orig, _valores(0, 0))["disparo"] in (0x67DD50, 0x67DD58)


def test_los_ganchos_estan_debajo_de_la_puerta(orig):
    """Bytes: la lectura de 0x109 (0x67DC32) y sus rechazos van antes de los dos sitios que el motor engancha."""
    a109 = 0x67DC32                                        # `bl 0x42ac00` con `movw r1,#0x109` en 0x67DC2A
    assert orig[a109:a109 + 4] == bytes.fromhex("acf5e5ff"), orig[a109:a109 + 4].hex()
    for sitio, esperado in P.DISPARO:
        assert sitio > a109, hex(sitio)
        assert orig[sitio:sitio + 4] == esperado, hex(sitio)
    # y los dos siguen dentro de la misma función (epílogo 0x67DFC2)
    assert max(s for s, _ in P.DISPARO) < 0x67DFC2


def test_ids_y_literales_del_rechazo(orig):
    """Los ids son los del binario: `movw r1,#0x109` en 0x67DC2A y `movw r1,#0x265` en 0x67DC94."""
    assert orig[0x67DC2A:0x67DC2E] == bytes.fromhex("40f20911")      # movw r1, #0x109
    assert orig[0x67DC94:0x67DC98] == bytes.fromhex("40f26521")      # movw r1, #0x265
    assert P.STS_SPINAL == 0x109 and P.CAPTURE_KEY_TYPE == 0x265


# --- la puerta de la 0x109, abierta por el CFW (sesión N) ------------------------------------------
# El valor 1 no tiene productor en todo el firmware (981 `movw #0x109`, los cinco publicadores con 0:
# `scripts/g57/propiedad_109.py --todo`) y con el 1 la función retorna **sin emitir** la orden de
# captura `0x3100:0x750a`, cuyo único productor inmediato está debajo de la puerta. Un 1 pegado deja
# el disparo mudo y sin diagnóstico; el CFW abre ese caso (0 sigue pasando y ≥2 sigue siendo estado
# inválido, que lo corta el `bls` de 0x67DC5C).

def test_el_parche_de_la_puerta_hace_disparar_con_0x109_igual_a_1(orig):
    """La prueba que falla sin el arreglo: con `0x109 = 1` los bytes de fábrica no disparan y los parcheados sí."""
    assert P.emular_puerta(orig, _valores(1, 0))["disparo"] is None      # de fábrica: «CapStart», 0x174
    arreglado = P.apply_bytes(orig)
    assert arreglado[P.PUERTA_109[0]:P.PUERTA_109[0] + 2] == P.PUERTA_109_SALTO, \
        arreglado[P.PUERTA_109[0]:P.PUERTA_109[0] + 4].hex()
    medido = P.emular_puerta(arreglado, _valores(1, 0))
    assert medido["disparo"] in (0x67DD50, 0x67DD58), medido
    assert medido["disparo"] == P.puerta(1, 0, sin_puerta_109=True)["disparo"]


def test_el_parche_no_abre_los_estados_invalidos(orig):
    """≥2 sigue siendo «Invalid PARAMID_STS_SPINAL (state)» (0x16F): el parche solo toca el caso 1."""
    arreglado = P.apply_bytes(orig)
    for v in (2, 3, 0xFF):
        medido = P.emular_puerta(arreglado, _valores(v, 0))
        assert medido["disparo"] is None and medido["linea"] == P.LINEA_ESTADO_109, (v, medido)


def test_el_parche_solo_cambia_dos_bytes_de_la_puerta(orig):
    """En toda la ventana de la puerta (`0x67DC00`-`0x67DD00`) el parche cambia **solo** esos dos bytes.

    Así el resto del orden de rechazos (0x265, [0x318], [0xb2c], [0x19c], la rama de 0x67DD5E) queda
    exactamente como el de fábrica y no hay que volver a medirlo.
    """
    arreglado = P.apply_bytes(orig)
    distintos = [a for a in range(0x67DC00, 0x67DD00) if arreglado[a] != orig[a]]
    assert distintos == [0x67DC7E, 0x67DC7F], [hex(a) for a in distintos]
    assert P.emular_puerta(orig, _valores(0, 0))["disparo"] == P.emular_puerta(arreglado, _valores(0, 0))["disparo"]
