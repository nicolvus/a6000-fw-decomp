"""F5 — «Min.SS» del CFW: el gancho de `av-cam` y su fila, con y sin parche.

Fija lo que dice `reports/shutter-f5-min-ss-20261204.md`:
sin parche la AE puede bajar de L; con la fila activa el suelo es L; si con L el ISO pasaría del techo del rango
(en esa misma llamada) el suelo queda el de fábrica y la velocidad libre; en `Off` (o con el byte fuera de tabla)
la salida es idéntica a la de fábrica. Todo con los bytes reales del `av-cam` 3.21 en Unicorn.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut"), str(ROOT / "scripts/g57")]
import min_ss_patch as M

BIN = ROOT / "analysis/rea-independent/input/av-cam.bin"
pytestmark = pytest.mark.skipif(not BIN.exists(), reason="requiere av-cam.bin (no versionado)")

L125 = M.tv(125)
L1000 = M.tv(1000)
OSCURA = {"a": 0x1400, "b": 0x1000, "presupuesto": 0x1000}     # Tv propuesta por debajo de 1/125
# Medida en QEMU con la 4.31 (gdb en 0x437b061c y 0x437b0758, modos A y M): Tv 0xa00 (30 s), base 0x1095, suelo de
# fábrica 0xa00 y techo [AE+0x3a] 0x1015. Con L aplicada la decisión pedía el ISO del techo y la captura se colgaba.
QEMU = {"a": 0xA00, "b": 0x1095, "presupuesto": 0xA00, "ae": {"ae": {0x38: 0xA00, 0x3A: 0x1015}}}


def test_sin_parche_la_ae_puede_bajar_del_limite():
    assert M.emular(con_parche=False, **OSCURA)[0] == 0x1400


def test_con_la_fila_y_su_limite_la_ae_no_baja():
    out = M.emular(opcion=3, **OSCURA)                     # 3 = 1/125
    assert out[0] == L125 > 0x1400
    assert out[0] >= L125


def test_off_y_byte_fuera_de_tabla_son_de_fabrica():
    fabrica = M.emular(con_parche=False, **OSCURA)
    assert M.emular(opcion=0, **OSCURA) == fabrica         # Off
    assert M.emular(opcion=9, **OSCURA) == fabrica         # byte fuera de la tabla ⇒ Off


def test_iso_auto_con_el_iso_en_el_techo_el_limite_manda():
    """E2: en el extremo oscuro de QEMU, L manda **aunque** el ISO llegue al techo.

    Es el fallo que vio el usuario en la cámara (4.34): con ISO AUTO la «Vel. mín. A» no se
    respetaba y con ISO 25 600 fijo sí.  La causa está en bytes: el guardián del eje ISO
    abandonaba L cuando `r2 − (Tv(r3) − r6) − [AE+0x4c] − [AE+0x4e] < [sp,#0x10]` (0x801 = ISO
    25 600).  En este estado el extremo lento (30 s, ISO 100) pide 9 EV de golpe, el ISO no cabe
    y la fila quedaba en nada.  Ahora el suelo es L y el firmware acota el eje ISO en 0x437b07be
    (`max(r2,[sp,#0x10])`): `out2` = 0x7ff, o sea ISO 25 600, con la toma subexpuesta — que es
    lo que hace «ISO AUTO Min. SS» de fábrica.  Sin el arreglo este test falla con la salida de
    fábrica (`out0` = 0xa00 y `out2` = 0).
    """
    fabrica = M.emular(con_parche=False, **QEMU)
    assert fabrica[0] == 0x0A00 and fabrica[2] == 0
    for opcion in range(1, len(M.OPCIONES)):
        out = M.emular(opcion=opcion, **QEMU)
        assert out[0] == M.OPCIONES[opcion][1], M.OPCIONES[opcion]
        assert out[0] > fabrica[0], M.OPCIONES[opcion]
        assert out[2] == 0x7FF, M.OPCIONES[opcion]          # ISO al techo, no «de fábrica»


def test_con_margen_sube_la_velocidad_sin_tocar_el_techo_del_iso():
    out = M.emular(opcion=3, **OSCURA)                                  # 1/125: el ISO tiene margen
    assert out[0] == L125 and out[2] < 0x7FF
    out = M.emular(opcion=6, **OSCURA)                                  # 1/1000: ya no cabe, pero L manda
    assert out[0] == L1000 and out[2] == 0x7FF


def test_el_limite_se_lee_del_backup_y_se_cachea():
    _, mem = M.emular(opcion=3, **OSCURA, devolver_memoria=True)
    assert mem["lim"] == L125 and mem["cnt"] == M.REFRESCO              # leyó el Backup y reinició el contador


def test_un_cambio_del_menu_vale_en_la_llamada_siguiente():
    """Medido en QEMU (4.30): la decisión corre una vez por foto, no a 30 Hz. Con el contador tal como queda tras una
    llamada previa y el límite cacheado en Off, elegir 1/125 tiene que aplicarse ya, no 30 fotos después."""
    assert M.emular(opcion=3, contador=M.REFRESCO, **OSCURA) == M.emular(opcion=3, **OSCURA) != M.emular(con_parche=False, **OSCURA)


def test_los_valores_de_la_fila_son_codigos_de_tv():
    """`0x1000 + 256·log2(n)`: 1/60 = 0x15E8 (el suelo de fábrica de A) y 1/1000 = 0x19F7."""
    assert M.tv(60) == 0x15E8 and M.tv(125) == 0x16F7 and M.tv(1000) == 0x19F7
    assert [t for t, _ in M.OPCIONES] == ["Off", "1/30", "1/60", "1/125", "1/250", "1/500", "1/1000"]
    assert M.OPCIONES[0][1] == 0


def test_bytes_del_parche():
    d = BIN.read_bytes()
    p = M.apply_bytes(d)
    assert p != d and M.apply_bytes(p) == p                              # idempotente
    assert p[M.HOOK_SUELO - M.BASE:M.HOOK_SUELO - M.BASE + 4] == M.bl(M.CUEVA, M.HOOK_SUELO)
    cueva = p[M.CUEVA - M.BASE:M.CUEVA - M.BASE + len(M.cueva())]
    assert cueva == M.cueva()
    # el id de Backup va en la cueva como par movw/movt: es lo que se le pasa a `Backup_read`
    from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

    movw, valores = {}, set()
    for i in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(cueva, M.CUEVA):
        partes = i.op_str.replace("#", "").split(", ")
        if i.mnemonic == "movw" and len(partes) == 2:
            movw[partes[0]] = int(partes[1], 0)
        elif i.mnemonic == "movt" and len(partes) == 2 and partes[0] in movw:
            valores.add((int(partes[1], 0) << 16) | movw.pop(partes[0]))
    assert M.ID_BACKUP in valores
    # fuera del gancho y de la cueva no cambia un solo byte
    fuera = [(a, b) for a, b in zip(d, p) if a != b]
    assert len(fuera) <= 4 + len([x for x in M.cueva() if x])
    for i, (a, b) in enumerate(zip(d, p)):
        if a != b:
            va = i + M.BASE
            assert M.CUEVA <= va < M.CUEVA + len(M.cueva()) or M.HOOK_SUELO <= va < M.HOOK_SUELO + 4


def test_la_cueva_no_solapa_con_las_demas_funciones_del_4_28():
    """Intervalos de las cuevas de film/iso/nr/og/fb del 4.28 frente al de Min.SS (medidos con el mapa)."""
    import film_patch as FILM
    import focus_bracket_patch as FB
    import iso_avcam_patch as ISO
    import nr_avcam_patch as NR
    import og_avcam_patch as OG

    mio = (M.CUEVA, M.CUEVA + len(M.cueva()))
    otros = [(FILM.CELDA, FILM.CELDA + 0x2D0), (ISO.CUEVA, ISO.CUEVA + 0x120),
             (NR.CUEVA, NR.CUEVA + 0x100), (0x43FB8160, 0x43FB8260),        # fb, reubicado en `bionz_de`
             (FB.CELDA, FB.CELDA + 0x20)] + [(a, a + len(c)) for a, c in OG.cuevas()]
    for a, b in otros:
        assert mio[1] <= a or mio[0] >= b, f"solape con {a:#x}..{b:#x}"
    assert all(f > 0 for f in (mio[0], mio[1]))


PAQUETE = ROOT / "build/cfw428-SA4/pkg-4.28/firmware.tar"


@pytest.mark.skipif(not PAQUETE.is_file(), reason="requiere el paquete construido con --funciones …minss")
def test_el_avcam_del_paquete_lleva_el_parche_y_se_comporta():
    """El `av-cam` que viaja en el `.tar` (dentro de `nflasha3`) tiene los ganchos, la cueva, y responde igual."""
    sys.path[:0] = [str(ROOT / "scripts/gui")]
    import verifica_cfw428 as V

    m = V.miembros(PAQUETE)
    av = V.avcam(m["0700_part_image/dev/nflasha3"])
    assert len(av) == len(BIN.read_bytes())
    assert av[M.HOOK_SUELO - M.BASE:M.HOOK_SUELO - M.BASE + 4] == M.bl(M.CUEVA, M.HOOK_SUELO)
    assert av[M.CUEVA - M.BASE:M.CUEVA - M.BASE + len(M.cueva())] == M.cueva()
    assert M.emular(opcion=0, **OSCURA, datos=av)[0] == 0x1400          # Off = de fábrica
    assert M.emular(opcion=3, **OSCURA, datos=av)[0] == L125            # límite aplicado
    assert M.emular(opcion=3, **QEMU, datos=av)[0] == L125              # sin margen de ISO: L manda (4.35)
