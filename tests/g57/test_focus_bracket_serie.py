"""G57 / F2 — regresión del motor de serie de Focus Bracket en `libObj` (un pulso = N tomas desde la cámara).

Cubre: bytes originales de los tres sitios, idempotencia y exclusión con el intervalo de g61, cueva dentro de la función muerta y sin referencias,
ramas a destino absoluto, y emulación Unicorn de los dos lados: **antes** (imagen original: el disparo no arma nada y el CMP de fábrica no rearma
⇒ una sola toma, el fallo del 4.27) y **después** (N tomas con N−1 rearmes y el objeto restaurado al final).
"""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/g57")]
import cfw_ajustes as C
import focus_bracket_serie as P

pytestmark = pytest.mark.skipif(not P.SRC.exists(), reason="sin libObj extraído del 3.21")


@pytest.fixture(scope="module")
def orig():
    return P.SRC.read_bytes()


@pytest.fixture(scope="module")
def img(orig):
    return P.apply_bytes(orig)


def test_sitios_originales_y_hueco(orig):
    for a, b in P.DISPARO:                                    # dos variantes del disparo inmediato: `bl 0x67b4b0`
        assert orig[a:a + 4] == b, hex(a)
        assert P.DESTINO_DISPARO == 0x67B4B0
    a, b = P.TOMA                                             # rearme del tick tras la toma: `bl 0x131f28`
    assert orig[a:a + 4] == b, hex(a)
    ini, largo = P.MUERTA                                     # la cueva cabe en el cuerpo de la función sin usar
    assert ini <= P.CAVE and P.CAVE_FIN <= ini + largo, (hex(P.CAVE), hex(P.CAVE_FIN))
    assert P.CAVE_FIN - P.CAVE >= 0x200, "la cueva necesita sitio para las dos piezas"
    assert len(P.piezas()) == 2


def test_apply_bytes_idempotente_y_excluyente(orig, img):
    assert len(img) == len(orig) and P.apply_bytes(orig) == img
    with pytest.raises(ValueError):                           # sobre la imagen ya parcheada los ganchos no son los originales
        P.apply_bytes(img)
    for a, _ in P.DISPARO:
        assert img[a:a + 4] != orig[a:a + 4] and img[a:a + 4] == P.bl(a, P.CAVE)
    assert img[P.TOMA[0]:P.TOMA[0] + 4] == P.bl(P.TOMA[0], P.TOMA_VA())
    diff = [i for i in range(len(orig)) if orig[i] != img[i]]
    assert all(P.CAVE <= i < P.CAVE_FIN or any(h <= i < h + 4 for h, _ in (*P.DISPARO, P.TOMA))
               or P.PUERTA_109[0] <= i < P.PUERTA_109[0] + len(P.PUERTA_109_SALTO) for i in diff)


def test_no_pisa_el_intervalo_de_g61():
    """g61 usa `0x2648d8…+0x500` y el mismo sitio `0x66df4e`: el hueco de F2 empieza después."""
    assert P.CAVE >= 0x2648D8 + 0x500
    assert P.TOMA[0] == 0x66DF4E                              # mismo gancho ⇒ los dos parches son excluyentes (apply_bytes lo rechaza)


def test_cueva_sin_referencias(orig):
    """Ninguna rama de 32 b entra en la cueva y ninguna palabra lleva su dirección: no se ejecuta salvo por el gancho.

    El barrido cubre todo el fichero (texto y datos: una `bl` puede decodificarse a partir de cualquier media palabra); el cuerpo de la función
    muerta 0x2648d8 recibe además patrones de datos que decodifican como ramas a direcciones interiores (se comprobó: 5 sitios, todos con la
    misma palabra `04f414f0` de una tabla), por eso la garantía se exige sobre la cueva, que es lo que se pisa.
    """
    import numpy as np
    n = (len(orig) // 2) * 2
    hs = np.frombuffer(orig[:n], dtype="<u2")
    cand = np.flatnonzero((hs[:-1] & 0xF800) == 0xF000)
    h1, h2 = hs[cand].astype(np.int64), hs[cand + 1].astype(np.int64)
    ok = (h2 & 0xD000) == 0xD000
    cand, h1, h2 = cand[ok], h1[ok], h2[ok]
    s = (h1 >> 10) & 1
    inm10, j1, j2, inm11 = h1 & 0x3FF, (h2 >> 13) & 1, (h2 >> 11) & 1, h2 & 0x7FF
    inm = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | (inm10 << 12) | (inm11 << 1)
    inm = np.where(inm & 0x01000000, inm - 0x02000000, inm)
    destino = (cand * 2 + 4 + inm) & 0xFFFFFFFF
    golpes = (destino >= P.CAVE) & (destino < P.CAVE_FIN)
    assert not golpes.any(), [hex(cand[k] * 2) for k in np.flatnonzero(golpes)][:5]
    for d in (P.CAVE, P.CAVE | 1):
        assert orig.find(struct.pack("<I", d)) < 0, hex(d)


def test_ramas_de_la_cueva_a_destino_exacto():
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
    destinos = set()
    for va, code in P.piezas().items():
        for i in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(code, va):
            if i.mnemonic in ("bl", "blx", "b.w"):
                destinos.add(int(i.op_str.lstrip("#"), 16))
    assert {P.DESTINO_DISPARO, P.DESTINO_REARME, 0xDD5F4} <= destinos, sorted(hex(d) for d in destinos)


def test_antes_del_parche_una_pulsacion_no_arma_nada(orig):
    """El fallo del 4.27 sobre los bytes reales: el disparo no toca el autodisparador y el CMP de fábrica no rearma ⇒ una sola toma."""
    est, celda = P.emular_pulsacion(orig, 3)
    assert est["0x1b4"] == 0, est                            # `0x66df10: ldr [+0x1b4]; cmp #1; bne` ⇒ no hay rearme
    assert est["0x1a4"] == 0 and est["0x1bc"] == 0, est
    assert celda[:2] == [0, 0], celda                       # sin serie: no hay segunda toma que pedir


def test_despues_la_pulsacion_arma_la_serie(img):
    est, celda = P.emular_pulsacion(img, 3)
    assert est == {"0x1a0": P.TICK_MS, "0x1a4": 1, "0x1b4": 1, "0x1b8": 0, "0x1bc": P.ESPERA_MS, "0x1c8": 1}, est
    assert celda[:2] == [0, 3], celda


#: Base del módulo medida en QEMU (`build/emu435/serie435p/watch-caliente.txt`: la cueva se
#: ejecutó con PC de proceso `0x05b73ed8`, es decir base `0x0590f000`).
BASE_MEDIDA = 0x0590F000


def test_la_celda_va_con_la_base_del_modulo_y_no_con_el_desplazamiento(img):
    """La celda vive en el `.bss` del módulo: es `base + 0x10E2C20`, no `0x10E2C20`.

    Medido el 09-12-2026 en la 4.35 sellada con las seis ventanas armadas
    (`build/emu435/serie435p/watch-caliente.txt`): la puerta pasa (24 búsquedas en `0x67DBF0`,
    ninguna en el rechazo `0x67DC80`), los dos sitios y la cueva se ejecutan… y la traza de la
    cueva **se corta en `0x264EE4`** (`ldr r1,[r0,#8]` con `r0 = 0x010E2C20`, que es el
    desplazamiento del fichero). Con el módulo cargado en `0x0590F000`, esa dirección no está
    mapeada: el disparo del modelo queda en `S2REQ high` = 1, `EXP_READY high` = 0 y cero JPEG.
    """
    est, celda = P.emular_pulsacion(img, 3, base=BASE_MEDIDA)
    assert est["0x1a4"] == 1 and est["0x1b4"] == 1, est
    assert celda[:2] == [0, 3], celda


def test_serie_antigua_en_la_celda_no_bloquea_la_siguiente(img):
    """Una serie cortada (captura fallida o cancelada) deja la celda con N y el objeto en reposo: la pulsación siguiente arma una serie nueva."""
    est, celda = P.emular_pulsacion(img, 3, celda=(1, 3))
    assert est == {"0x1a0": P.TICK_MS, "0x1a4": 1, "0x1b4": 1, "0x1b8": 0, "0x1bc": P.ESPERA_MS, "0x1c8": 1}, est
    assert celda[:2] == [0, 3], celda


def test_pulsacion_durante_la_serie_no_la_reinicia(img):
    armado = {0x1A0: P.TICK_MS, 0x1A4: 1, 0x1B4: 1, 0x1B8: 0, 0x1BC: P.ESPERA_MS}
    est, celda = P.emular_pulsacion(img, 5, celda=(2, 3), objeto=armado)
    assert celda[:2] == [2, 3] and est["0x1a4"] == 1, (est, celda)


@pytest.mark.parametrize("n", [3, 5, 10, 15, 20, 30])
def test_serie_de_n_tomas(img, n):
    """N tomas = el disparo + N−1 rearmes del tick; en la N-ésima no se rearma y el objeto vuelve a su estado de reposo."""
    disparos, rearmes, est, celda = P.emular(img, n)
    assert disparos == [P.DESTINO_DISPARO], "una pulsación pide una primera toma"
    assert rearmes == [(0x5C, P.TICK_MS)] * (n - 1) + ["fin"], rearmes
    assert est == {"0x1a0": P.TICK_MS, "0x1a4": 0, "0x1b4": 0, "0x1b8": 0, "0x1bc": 0, "0x1c8": 0}, est
    assert celda[:2] == [0, 0], celda


def test_off_y_byte_fuera_de_tabla_no_cambian_nada(img):
    for n in (0, 200):
        est, celda = P.emular_pulsacion(img, n)
        assert est["0x1a4"] == 0 and est["0x1b4"] == 0 and est["0x1bc"] == 0, (n, est)
        assert celda[:2] == [0, 0], (n, celda)
        _, rearmes, _, _ = P.emular(img, n)
        assert "fin" not in rearmes and len(rearmes) == 12, ("el rearme de fábrica sigue intacto", n, rearmes[:3])


def test_una_segunda_pulsacion_no_reinicia_la_serie(img):
    """Con la serie ya armada (`+4` ≠ 0) el gancho no vuelve a armarla: los campos y el contador no se tocan."""
    # se reproduce el estado intermedio: serie armada con N=5 y dos tomas hechas
    import unicorn
    from unicorn.arm_const import (
        UC_ARM_REG_CPSR,
        UC_ARM_REG_LR,
        UC_ARM_REG_PC,
        UC_ARM_REG_R4,
    )
    mu = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB)
    mu.mem_map(0, (len(img) + 0xFFF) & ~0xFFF)
    mu.mem_write(0, img)
    obj, pila = 0x20000000, 0x10000000
    mu.mem_map(obj, 0x1000)
    mu.mem_map(pila, 0x10000)
    mu.mem_map(0x10E2000, 0x2000)
    for off, val in ((0x1A0, 0x1F4), (0x1A4, 1), (0x1B4, 1), (0x1B8, 0x40), (0x1BC, 0x232), (0x268, 0x12345)):
        mu.mem_write(obj + off, struct.pack("<I", val))
    mu.mem_write(P.CELDA, struct.pack("<II", 2, 5))
    visto = []

    def code(uc, addr, size, _):
        if addr == 0xDD5F4:
            uc.mem_write(uc.reg_read(unicorn.arm_const.UC_ARM_REG_R1), bytes([1]))
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) & ~1)
            uc.reg_write(UC_ARM_REG_CPSR, uc.reg_read(UC_ARM_REG_CPSR) | 0x20)
        elif addr == P.DESTINO_DISPARO:
            visto.append(addr)
            uc.emu_stop()
    for a in (0xDD5F4, P.DESTINO_DISPARO):
        mu.hook_add(unicorn.UC_HOOK_CODE, code, begin=a, end=a)
    mu.reg_write(unicorn.arm_const.UC_ARM_REG_SP, pila + 0x8000)
    mu.reg_write(UC_ARM_REG_R4, obj)
    mu.reg_write(UC_ARM_REG_LR, P.DISPARO[0][0] + 4 | 1)
    mu.emu_start(P.DISPARO_INI | 1, 0, count=200000)
    leer = lambda b, o: struct.unpack("<I", mu.mem_read(b + o, 4))[0]
    assert visto == [P.DESTINO_DISPARO]
    assert [leer(P.CELDA, 0), leer(P.CELDA, 4)] == [2, 5], "la serie en curso no se reinicia"
    assert [leer(obj, o) for o in (0x1A0, 0x1A4, 0x1B4, 0x1B8, 0x1BC)] == [0x1F4, 1, 1, 0x40, 0x232]


def test_las_dos_mitades_cuentan_lo_mismo():
    """`av-cam` mueve el enfoque N−1 veces para N tomas (`focus_bracket_patch.emular`) y `libObj` pide N tomas con N−1 rearmes."""
    import focus_bracket_patch as A
    img_av = A.apply_bytes(A.SRC.read_bytes())
    _, celda = P.emular_pulsacion(P.apply_bytes(P.SRC.read_bytes()), 3)
    assert celda[1] == 3
    i5 = [v for _, v in C.POR_ID["fb_n"].opciones].index(3)
    tramas = A.emular(img_av, i5, 0, 3)
    assert len(tramas) == 2 and all(t[0] == 0x1D for t in tramas), tramas
    assert len(P.emular(P.apply_bytes(P.SRC.read_bytes()), 3)[1]) == 3


# --- D-43v: dónde puede vivir la cueva (el alcance lo da el segmento, no la distancia) ----------------------
#
# Medido el 09-12-2026 en el invitado (`scripts/emu_pruebas/radar_libobj.py`, `build/emu434/fb435a/radar-libobj.json`):
# VA y PA no siguen el desplazamiento del fichero (páginas residentes por demanda, D-43w). Lo que sí está medido en
# los bytes es que `libObj.so` tiene **un** `PT_LOAD` ejecutable con `p_vaddr == p_offset` (0, 0, filesz 0xfca5a4), de
# modo que la rama relativa acierta con cualquier base; el alcance que el cargador tiene que cubrir es ese segmento
# entero, no una ventana de páginas alrededor del sitio. Por eso la cueva vuelve a `0x264ED8`, dentro del cuerpo muerto
# que el verificador exige (`0x2648D8…+0x9D4`), y la prueba que la vigila es la cuenta del segmento.


def test_el_segmento_cubre_los_sitios_y_la_cueva_sin_depender_de_la_distancia(orig):
    import hueco_libobj as H
    seg = H.segmento_de(orig, P.DISPARO[0][0])
    assert seg is not None and seg.ejecutable
    assert seg.offset == 0 and seg.vaddr == seg.offset, seg
    for va in (P.DISPARO[0][0], P.DISPARO[1][0], P.TOMA[0], P.CAVE, P.CAVE_FIN - 1):
        assert seg.vaddr <= va < seg.vaddr + seg.filesz, (hex(va), seg)
    assert P.MUERTA[0] <= P.CAVE and P.CAVE_FIN <= P.MUERTA[0] + P.MUERTA[1]


def test_cueva_en_el_mismo_segmento_pt_load_que_los_sitios(orig):
    import hueco_libobj as H
    seg = H.segmento_de(orig, P.DISPARO[0][0])
    assert seg is not None and seg.ejecutable
    assert H.segmento_de(orig, P.CAVE) == seg and H.segmento_de(orig, P.CAVE_FIN - 1) == seg
    assert seg.vaddr == seg.offset, "la rama relativa solo vale si vaddr y offset van a la par"


def test_la_cueva_no_pisa_ninguna_funcion_referenciada(orig):
    import hueco_libobj as H
    muertas = dict(H.muertas(orig, minimo=0x100))
    dentro = [a for a in muertas if a <= P.CAVE and P.CAVE_FIN <= a + muertas[a]]
    assert len(dentro) == 1, [hex(a) for a in dentro]
    assert dentro[0] <= P.CAVE and P.CAVE_FIN <= dentro[0] + muertas[dentro[0]]


def test_comprueba_ramas_acepta_lo_parcheado(img):
    visto = P.comprueba_ramas(img)
    assert visto["ok"] is True and len(visto["ramas"]) == 3, visto


def test_comprueba_ramas_rechaza_una_cueva_que_no_cae_en_la_cueva(img):
    bad = bytearray(img)
    otro = 0xFCB010                                    # dentro del `LOAD` corto RWE que añade el paquete
    for a, _ in P.DISPARO:
        bad[a:a + 4] = P.bl(a, otro)
    with pytest.raises(ValueError, match="cueva"):
        P.comprueba_ramas(bytes(bad))


def test_comprueba_ramas_rechaza_una_cueva_en_otro_segmento(orig, monkeypatch):
    """Con la cueva fuera del `LOAD` ejecutable (aquí, en el hueco `0xfcb000` que no existe en la 3.21) la rama
    relativa dejaría de valer con una base real: `apply_bytes` se niega a entregarla."""
    monkeypatch.setattr(P, "CAVE", 0xFCB000)
    monkeypatch.setattr(P, "CAVE_FIN", 0xFCB200)
    monkeypatch.setattr(P, "MUERTA", (0xFCB000, 0x200))
    with pytest.raises(ValueError, match="segmento"):
        P.apply_bytes(orig)


def test_la_cueva_cuenta_los_impactos(img):
    """La celda lleva dos contadores monótonos (`+8` armados, `+12` fines de toma): el invitado los deja en RAM y se leen desde fuera."""
    _, _, _, celda = P.emular(img, 3)
    assert celda[2:] == [1, 3], celda                  # una pulsación, tres fines de toma
    _, _, _, celda = P.emular(img, 0)
    assert celda[:2] == [0, 0], celda                   # Off no arma serie (el contador de impactos sigue contando entradas)
