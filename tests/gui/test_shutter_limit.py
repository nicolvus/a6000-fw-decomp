"""F5 — regresión de los datos verificados de la cadena de velocidad de la AE en `av-cam` (SA-4).

Estas pruebas fijan en bytes lo que la sonda y el barrido de esta tarea establecieron, para que
ninguna sesión futura vuelva a partir de cero ni patche sobre una premisa caducada:

* el objeto-espejo de la AE (`G = 0x43edf684`, constructor `0x43804610`) y sus *setters* de un byte
  desde el `payload[8]` del mensaje: `+0x1f8` (numerador de la velocidad), `+0x29c` (denominador),
  `+0x2a0` (numerador del mínimo), `+0x2e4` (denominador del mínimo);
* el **consumidor real** de la velocidad: el control de exposición `EC` en `0x4383fe10`, que lee
  `[r8+0x15e]` (Tv), `[r8+0x164]` (Sv) y `[r8+0x58]` (ISO mínimo) y pasa el Tv a `0x4382fefc`;
* las **escaleras de denominadores** `0x43bc5fa0` (paso 1/3 EV) y `0x43bc6068` (1/2 EV), que son
  la tabla con la que hay que nombrar los límites («1/60», «1/2000»…);
* que `ZONA_G18` —el único hueco admitido para cuevas— está lejos de todo eso.

Se saltan en CI sin firmware (política de `tests/conftest.py`).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/gui"))
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"

SALTAR = pytest.mark.skipif(not AVCAM.exists(), reason="requiere av-cam.bin (no versionado)")


from functools import lru_cache


@lru_cache(maxsize=1)
def _datos() -> bytes:
    """El `av-cam.bin` se lee una vez: son 11 MB y cada prueba lo necesita entero."""
    return AVCAM.read_bytes()


@lru_cache(maxsize=1)
def _refs() -> tuple[tuple[int, int], ...]:
    """Referencias al objeto-espejo, resueltas con tolerancia ±0x40 (una sola pasada: ~25 s)."""
    import shutter_limit_scan as S

    return tuple(S.referencias(_datos(), 0x43EDF684, tol=0x40))


def _b(desde: int, n: int) -> bytes:
    return _datos()[desde - 0x43541000:desde - 0x43541000 + n]


@SALTAR
def test_objeto_espejo_de_la_ae():
    """El espejo de la AE está en `0x43edf684` y el constructor lo pone a cero: `str r5,[r4]` con r5=0."""
    import shutter_limit_scan as S

    exactas = [r for r in _refs() if r[1] == 0x43EDF684]
    assert len(exactas) >= 60, f"solo {len(exactas)} referencias exactas al objeto-espejo de la AE"
    # el `add r4, pc` del constructor resuelve a G−2 (el ajuste de alineado del literal); con la
    # tolerancia de 0x40 entra, y confirma que el barrido sigue la pista del registro
    ancho = dict(_refs())
    assert 0x43804652 in ancho, "no aparece el `add r4, pc` del constructor 0x43804610"
    assert ancho[0x43804652] == 0x43EDF682, f"el constructor resuelve a {ancho[0x43804652]:#x}"
    txt = " ".join(S.desensambla(_datos(), 0x4380467C, 0x10))
    assert "str r3, [r4, #0x54]" in txt, txt


@SALTAR
def test_setters_de_la_velocidad_en_el_espejo():
    """Cada campo del espejo se escribe en un *setter* diminuto desde `payload[8]` del mensaje."""
    esperado = {
        0x438029A2: "str.w r2, [r3, #0x1f8]",   # numerador de la velocidad
        0x43802BE6: "str.w r2, [r3, #0x29c]",   # denominador de la velocidad
        0x43802CC6: "str.w r2, [r3, #0x2a0]",   # numerador del mínimo (id 0x4089, G40)
        0x4380252C: "str.w r2, [r3, #0x2e4]",   # denominador del mínimo (id 0x4065)
    }
    for add_sitio, texto in esperado.items():
        textos = [f"{i.mnemonic} {i.op_str}" for i in _des(add_sitio, 0x1C)]
        assert texto in textos, f"{add_sitio:#x}: no aparece {texto!r} en {textos}"


def _des(desde: int, n: int):
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    o = desde - 0x43541000
    return list(md.disasm(_datos()[o:o + n], desde))


@SALTAR
def test_consumidor_del_tv_en_el_control_de_exposicion():
    """`EC` (`0x4383fe10`) lee el Tv de `[r8+0x15e]` y lo pasa a `0x4382fefc`; el Sv, de `[r8+0x164]`."""
    assert _b(0x4383FF6E, 4) == bytes.fromhex("b8f85e01"), "0x4383ff6e ya no es `ldrh.w r0,[r8,#0x15e]`"
    dis = [f"{i.mnemonic} {i.op_str}" for i in _des(0x4383FF6E, 8)]
    assert dis[1].startswith("bl "), dis
    assert dis[1].endswith(hex(0x4382FEFC)), dis
    # lectores de Sv y del ISO mínimo dentro de la misma función
    cuerpo = " ".join(f"{i.mnemonic} {i.op_str}" for i in _des(0x4383FE10, 0x300))
    for campo in ("[r8, #0x164]", "[r8, #0x58]"):
        assert campo in cuerpo, f"falta la lectura {campo} en el control de exposición"
    # y el registro del error de ISO mínimo (la cadena que identifica la función)
    assert b"EC::CapISO Error" in _datos(), "desapareció el registro EC::CapISO"


@SALTAR
def test_escaleras_de_denominadores():
    """Las tablas de denominadores con las que hay que nombrar los límites (u32, G38 §3 / G40 §6)."""
    datos = _datos()
    for base, esperado in (
        (0x43BC5FA0, [60, 80, 100, 130, 150, 200, 250, 300, 400, 500, 600, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000]),
        (0x43BC6068, [64, 80, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000, 5000]),
    ):
        o = base - 0x43541000
        vals = [struct.unpack_from("<I", datos, o + 4 * i)[0] for i in range(len(esperado))]
        assert vals == esperado, f"{base:#x}: {vals}"


@SALTAR
def test_la_ae_esta_lejos_de_la_zona_de_cuevas():
    """`ZONA_G18` (0x43FB7E80–0x43FB8EE0) es el único hueco admitido; la cadena de la AE no lo toca."""
    sys.path.insert(0, str(ROOT / "scripts/gui"))
    import avcam_dinamico as D

    ini, fin = D.ZONA_G18
    for dir_ in (0x43EDF684, 0x4383FE10, 0x4382FEFC, 0x43BC5FA0, 0x43BC6068):
        assert not (ini <= dir_ < fin), f"{dir_:#x} cae dentro de ZONA_G18"


@SALTAR
def test_la_cadena_de_la_ae_no_toca_el_nucleo_iso():
    """G105-B: el 4.24 entró en bucle por el núcleo y la UI de ISO. La cadena de la velocidad que
    estudia F5 (`AE` en `0x4380xxxx`, control de exposición en `0x4383fxxx`) no comparte ni un byte
    con lo que toca el núcleo ISO (`iso_avcam_patch`: gancho `0x43b074f2` + su cueva y tabla en
    `ZONA_G18`), así que reutilizar esta vía no arrastra aquel código."""
    import avcam_dinamico as D
    import iso_avcam_patch as I

    iso = [(I.SV, I.SV + 8), (I.CUEVA, I.CUEVA + 0x20), (I.TABLA_NUEVA, I.TABLA_NUEVA + 4 * 48),
           (D.ZONA_G18[0], D.ZONA_G18[0] + 0x400)]
    cadena = {
        "setter del numerador de la velocidad": (0x438029A2, 0x438029C0),
        "setter del mínimo": (0x43802CC6, 0x43802CE8),
        "control de exposición": (0x4383FE10, 0x43840000),
        "conversor Tv→Sv del EC": (0x4382FEFC, 0x4382FF40),
    }
    for nombre, (ini, fin) in cadena.items():
        for a, b in iso:
            assert fin <= a or b <= ini, f"{nombre} ({ini:#x}…{fin:#x}) se solapa con el núcleo ISO ({a:#x}…{b:#x})"
