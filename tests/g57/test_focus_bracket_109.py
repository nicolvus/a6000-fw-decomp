"""RE de la propiedad `0x109` (`PARAMID_STS_SPINAL`): quién la pone a 1 y quién a 0, clavado en bytes.

La pregunta nace del portón `pvt_ActionExeCaptureStart` (`libObj` `0x67DBF0`): si `0x109` vale 1, la
función registra «CapStart» (línea `0x174`) y vuelve sin disparar, y el pulso se queda en una sola toma.
Estas pruebas fijan lo que dicen los **bytes del `/usr`** para que nadie vuelva a concluir «lee 1» sin
una lectura reproducible: cinco publicadores, todos con 0, y ningún inmediato que escriba 1.

Límite honesto: los dos sitios de despacho (`0xFFFCE`, `0x102B86`) leen el id de un mensaje, así que un
escritor que mandara `id = 0x109` por la cola no aparecería como inmediato; el valor en la cámara sigue
siendo **NO_VERIFICADO** hasta que se lea la `ParamList` con el disparador pulsado.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/g57")]
import propiedad_109 as P

pytestmark = pytest.mark.skipif(not P.USR.exists(), reason="sin /usr extraído del 3.21")

# Bytes alrededor de cada publicador (6 B antes, 14 después): es lo que se desensambló para decir «publica 0».
HUELLAS = {
    0xE35F4: "30ef20462a4640f20911eef7b6ec032006212246",
    0xE3636: "10ef20462a4640f20911eef796ec032005212246",
    0xE3676: "edf7eeee2a4640f209112046eef774eceff7dced",
    0xE36FE: "edf7aaee2a4640f209112046eef730eceff798ed",
    0xF2348: "1020d7f75eea40f2091100220446def7d4ea7968",
}


@pytest.fixture(scope="module")
def scalar():
    return (P.USR / "lib/libScalarDaemon.so").read_bytes()


def test_los_nueve_sitios_de_0x109_en_libscalardaemon(scalar):
    assert [hex(s) for s in P.sitios(scalar)] == [hex(s) for s in sorted(P.SITIOS_SCALARDAEMON)]


def test_los_cinco_publicadores_tienen_los_bytes_desensamblados(scalar):
    for sitio, huella in HUELLAS.items():
        assert scalar[sitio - 6:sitio + 14].hex() == huella, hex(sitio)


def test_publicadores_y_lectores_no_se_confunden(scalar):
    """Los cuatro emisores van seguidos de su `issueEvent` (`movs r0,#3` + evento 5/6/7) y `0xf2348` de `movs r2,#0`."""
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for sitio in (0xE35F4, 0xE3636, 0xE3676, 0xE36FE):          # los cuatro van a la API que añade el id
        texto = [(i.mnemonic, i.op_str) for i in md.disasm(scalar[sitio:sitio + 24], sitio)]
        assert ("blx", "#0xd1f68") in texto, (hex(sitio), texto)
    texto = [(i.mnemonic, i.op_str) for i in md.disasm(scalar[0xF2348:0xF2348 + 8], 0xF2348)]
    assert ("movs", "r2, #0") in texto, texto                    # añade el id con valor 0
    for sitio in (0xF37A4, 0x11FCF2):                            # lectores: llaman a la API de lectura, no a la de alta
        texto = [(i.mnemonic, i.op_str) for i in md.disasm(scalar[sitio:sitio + 12], sitio)]
        assert ("blx", "#0xd1f68") not in texto, (hex(sitio), texto)


def test_ninguna_otra_libreria_publica_0x109():
    """Solo `libScalarDaemon` toca el id con la API de la `ParamList`; el resto son constantes que no son 0x109."""
    cuentas = P.cuenta(P.USR)
    assert cuentas["lib/libScalarDaemon.so"] == 9
    esperado = {"lib/libObj.so": 141, "lib/libmpr.so": 85, "lib/viewUnified2.so": 38}
    for ruta, n in esperado.items():
        assert cuentas[ruta] == n, (ruta, cuentas.get(ruta))
    assert sum(cuentas.values()) == 376, sum(cuentas.values())   # 375 en el informe del 09-12-2026 (una más aquí: revisado)


def test_barrido_de_todo_el_firmware():
    """`--todo`: 981 `movw #0x109` en todo el firmware extraído y 9 en `libScalarDaemon.so`.

    Es la cifra que sostiene «ningún binario escribe `0x109 = 1`»; si alguien cambia el barrido o la
    fuente, este test lo dice en vez de dejar el informe citando un número que ya no sale.
    """
    import propiedad_109 as P

    if not P.TODO.is_dir():
        pytest.skip("falta el firmware extraído")
    cuenta = P.cuenta(P.TODO)
    assert sum(cuenta.values()) == 981
    assert cuenta["0700_part_image/dev/nflasha15_unpacked_unpacked/lib/libScalarDaemon.so"] == 9
