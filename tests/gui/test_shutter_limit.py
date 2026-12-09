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
LIBOBJ = ROOT / "build/cmp/t425/lib/libObj.so"

SALTAR = pytest.mark.skipif(not AVCAM.exists(), reason="requiere av-cam.bin (no versionado)")


from functools import lru_cache


@lru_cache(maxsize=1)
def _datos() -> bytes:
    """El `av-cam.bin` se lee una vez: son 11 MB y cada prueba lo necesita entero."""
    return AVCAM.read_bytes()


def _cacheado(nombre: str, calcula):
    """Barrido de ~25 s en Python puro: se guarda en disco con clave = hash(av-cam.bin + escáner + nombre)."""
    import hashlib
    import pickle

    import shutter_limit_scan as S

    h = hashlib.sha256(_datos())
    h.update(Path(S.__file__).read_bytes())
    h.update(nombre.encode())
    f = ROOT / "build/.cache-tests" / f"shutter_limit-{h.hexdigest()[:20]}.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())
    r = calcula(S)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(pickle.dumps(r))
    return r


@lru_cache(maxsize=1)
def _refs() -> tuple[tuple[int, int], ...]:
    """Referencias al objeto-espejo, resueltas con tolerancia ±0x40 (una sola pasada: ~25 s, luego en caché)."""
    return tuple(_cacheado("refs", lambda S: S.referencias(_datos(), 0x43EDF684, tol=0x40)))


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
def test_tabla_de_comandos_del_espejo():
    """Los ids `0x40xx` que emite `libObj` son una tabla de `av-cam` (id, manejador, 0) de 12 B.

    Cada manejador escribe **un** campo del espejo `G` desde el byte `payload[8]`. La tabla de este
    traspaso tenía un error: el denominador de la velocidad (`+0x29c`) **no** lo escribe `0x4072`
    (`+0x1fc`) sino `0x407c`.
    """
    datos = _datos()
    tabla, n = 0x43FFF3D8, 203
    entradas = {}
    for i in range(n):
        ident, maneja, marca = struct.unpack_from("<III", datos, tabla - 0x43541000 + 12 * i)
        assert marca in (0, 1), f"entrada {i} de la tabla con marca {marca}"

        entradas[ident] = maneja & ~1
    esperado = {                      # id → (manejador, campo del espejo que escribe)
        0x4060: (0x4380299C, 0x3E8, True),   # el del envoltorio 0x6fc210 (float): NO es la velocidad
        0x4063: (0x438029B0, 0x1F8, True),   # numerador de la velocidad
        0x4061: (0x438029C4, 0x514, True),   # numerador del máximo
        0x4062: (0x438029D8, 0x51C, True),   # denominador del máximo
        0x4065: (0x4380253C, 0x2E4, False),  # denominador del mínimo: constante 3, sin payload
        0x407C: (0x43802BF4, 0x29C, True),   # denominador de la velocidad
        0x4089: (0x43802CD4, 0x2A0, True),   # numerador del mínimo
    }
    for ident, (maneja, campo, lee) in esperado.items():
        assert entradas.get(ident) == maneja, f"{ident:#x} → {entradas.get(ident) and hex(entradas[ident])}"
        cuerpo = " ".join(f"{i.mnemonic} {i.op_str}" for i in _des(maneja, 0x20))
        assert f"str.w r2, [r3, #{campo:#x}]" in cuerpo, f"{maneja:#x}: {cuerpo}"
        if lee:
            assert "ldrb r2, [r0, #8]" in cuerpo, f"{maneja:#x} no lee payload[8]: {cuerpo}"


@SALTAR
def test_el_espejo_de_la_velocidad_es_de_solo_escritura():
    """Ningún sitio que construye `G` **lee** sus campos de la velocidad: el espejo no pinta ni expone.

    Es lo que refuta la hipótesis de F5 «limitar en el emisor de `libObj` (`0x6fc210`/`0x6fc730`)
    hace que OSD y foto coincidan»: lo único que esos mensajes tocan es este espejo, y aquí no hay
    lector. El único campo de `G` que se lee es `+0x544`, en el manejador `0x43802fe0`.
    """

    campos_vel = {0x1F8, 0x29C, 0x2A0, 0x2E4, 0x514, 0x51C}
    usos = _cacheado("campos", lambda S: S.campos(_datos(), 0x43EDF684, campos_vel | {0x544}))
    lecturas = {c for _, _, c, tipo in usos if tipo == "lee"}
    assert lecturas == {0x544}, f"aparecieron lectores nuevos del espejo: {sorted(map(hex, lecturas))}"
    assert [a for a, _, c, t in usos if t == "lee"] == [0x43802FE6]
    escrituras = {c for _, _, c, tipo in usos if tipo == "escribe"}
    assert campos_vel <= escrituras, f"faltan escritores: {sorted(map(hex, campos_vel - escrituras))}"
    # el manejador que sí lee +0x544 lo compara con un campo del solicitante y responde, no expone
    des = " ".join(f"{i.mnemonic} {i.op_str}" for i in _des(0x43802FE0, 0x18))
    assert "ldr.w r2, [r3, #0x544]" in des and "cmp r2, r3" in des, des


@SALTAR
def test_el_emisor_de_libobj_lleva_la_via_de_ajuste_no_la_del_osd():
    """`0x6fc210` (id `0x4060`) y su gemelo `0x6fc730` (id `0x4072`) están en `libObj` y no tienen
    llamante directo: son un familia de *setters* por mensaje. La cadena del OSD es la contraria
    (`av-cam` → `0x2014` → `pvt_ActionObjectShutSpeedEvt`), así que limitar aquí no cambia el OSD.
    """
    lib = LIBOBJ
    if not lib.exists():
        pytest.skip("requiere libObj.so del 4.25 (no versionado)")
    d = lib.read_bytes()
    assert d[0x6FC210:0x6FC218] == bytes.fromhex("90b5" "2ded" "028b" "08ee")  # push {r4,r7,lr}; vpush {d8}; vmov s16,r0
    assert d[0x6FC226:0x6FC22A] == bytes.fromhex("44f26000")                 # movw r0,#0x4060
    assert d[0x6FC73C:0x6FC740] == bytes.fromhex("44f27200")                 # movw r0,#0x4072
    # la familia: 16 envoltorios consecutivos, uno por id del espejo
    familia = {0x6FC0A0: 0x405A, 0x6FC1D0: 0x405F, 0x6FC210: 0x4060, 0x6FC260: 0x4061, 0x6FC2A0: 0x4062,
               0x6FC370: 0x4065, 0x6FC6A0: 0x4070, 0x6FC730: 0x4072, 0x6FC9F0: 0x407C, 0x6FCD70: 0x4089}
    for inicio, ident in familia.items():
        cuerpo = d[inicio:inicio + 0x60]
        esperado = struct.pack("<HH", 0xF240 | ((ident >> 11) & 1) << 10 | (ident >> 12),
                               ((ident >> 8) & 7) << 12 | (ident & 0xFF))
        assert esperado in cuerpo, f"{inicio:#x} no emite {ident:#x}"
    # y ninguno tiene un `bl` que los llame (se invocan por tabla): barrido de todo el .text
    llamadas = _llamadas_a(d, set(familia), 0xE2B70, 0xE2B70 + 0xAE6A1C)
    assert llamadas == {}, f"aparecieron llamadas directas: {llamadas}"


def _llamadas_a(d: bytes, objetivos: set[int], ini: int, fin: int) -> dict[int, list[int]]:
    """Direcciones de `bl`/`b.w` cuyo destino está en `objetivos` (decodificación Thumb-2 a mano)."""
    fuera: dict[int, list[int]] = {}
    for a in range(ini, fin - 4, 2):
        hw1, hw2 = struct.unpack_from("<HH", d, a)
        if (hw1 & 0xF800) != 0xF000 or not hw2 & 0x8000:
            continue
        s, j1, j2 = (hw1 >> 10) & 1, (hw2 >> 13) & 1, (hw2 >> 11) & 1
        off = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
        if s:
            off -= 1 << 25
        destino = a + 4 + off
        if destino in objetivos:
            fuera.setdefault(destino, []).append(a)
    return fuera


@SALTAR
def test_el_osd_copia_el_0x2014_en_libobj():
    """El OSD se alimenta del mensaje `0x2014` de `av-cam`: `pvt_ActionObjectShutSpeedEvt` (`0x4d1984`)
    vuelca sus claves en el objeto del modelo y el info `0x35` las sirve. Claves y destinos, en bytes."""
    lib = LIBOBJ
    if not lib.exists():
        pytest.skip("requiere libObj.so del 4.25 (no versionado)")
    d = lib.read_bytes()
    esperado = {                       # clave del 0x2014 → (offset en el objeto, instrucción que guarda)
        0x951C: (0x200, 0x4D19D2), 0x951D: (0x204, 0x4D19F0),
        0x95BA: (0x208, 0x4D1A0E), 0x95BB: (0x20C, 0x4D1A2C),
        0x95B8: (0x210, 0x4D1A4A), 0x95B9: (0x214, 0x4D1A68),
        0x9871: (0x218, 0x4D1A86), 0x95BC: (0x1FC, 0x4D1AA2, "strb.w r2"),
    }
    for clave, destino in esperado.items():
        sitio = destino[1]
        codificacion = struct.pack("<HH", 0xF240 | ((clave >> 11) & 1) << 10 | (clave >> 12),
                                   ((clave >> 8) & 7) << 12 | 1 << 8 | (clave & 0xFF))
        assert codificacion in d[0x4D1984:0x4D1AC0], f"falta la clave {clave:#x}"
        guarda = [f"{i.mnemonic} {i.op_str}" for i in _des_lib(d, sitio, 4)]
        mnemonico = destino[2] if len(destino) > 2 else "str.w r3"
        assert guarda == [f"{mnemonico}, [r4, #{destino[0]:#x}]"], f"{sitio:#x}: {guarda}"
    # el info 0x35 se arma en la misma función
    txt = " ".join(f"{i.mnemonic} {i.op_str}" for i in _des_lib(d, 0x4D19A0, 8))
    assert txt.startswith("mov r0, r4 movs r1, #0x35"), txt


def _des_lib(d: bytes, desde: int, n: int):
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

    return list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(d[desde:desde + n], desde))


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
