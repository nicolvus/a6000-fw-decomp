"""F5 — «Min.SS» del CFW: el gancho de `av-cam` y su fila, con y sin parche.

Fija lo que dice `reports/shutter-f5-min-ss-20261204.md`:
sin parche la AE puede bajar de L; con la fila activa el suelo es L; cuando el ISO toca el techo del rango
el suelo vuelve al de fábrica y la velocidad queda libre; en `Off` (o con el byte fuera de tabla) la salida
es idéntica a la de fábrica. Todo con los bytes reales del `av-cam` 3.21 en Unicorn.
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


def test_al_tocar_el_maximo_del_rango_la_velocidad_queda_libre():
    """Con la marca de saturación puesta (el ISO tocó el techo), el suelo vuelve al de fábrica."""
    fabrica = M.emular(con_parche=False, **OSCURA)
    assert M.emular(opcion=3, saturado=1, **OSCURA) == fabrica


def test_el_gancho_anota_la_saturacion_del_iso():
    out, mem = M.emular(opcion=6, **OSCURA, devolver_memoria=True)      # 1/1000 en una escena oscura
    assert out[2] == 0x7FF and out[3] == 0x801 and mem["sat"] == 1      # Sv en el techo
    out, mem = M.emular(opcion=3, **OSCURA, devolver_memoria=True)      # 1/125: no llega
    assert out[2] < 0x7FF and mem["sat"] == 0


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
    assert p[M.HOOK_SAT - M.BASE:M.HOOK_SAT - M.BASE + 4] == M.bl(M.CUEVA_SAT, M.HOOK_SAT)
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
    # fuera de los dos ganchos y de la cueva no cambia un solo byte
    fuera = [(a, b) for a, b in zip(d, p) if a != b]
    assert len(fuera) <= 8 + len([x for x in M.cueva() if x])
    for i, (a, b) in enumerate(zip(d, p)):
        if a != b:
            va = i + M.BASE
            assert (M.CUEVA <= va < M.CUEVA + len(M.cueva())
                    or M.HOOK_SUELO <= va < M.HOOK_SUELO + 4 or M.HOOK_SAT <= va < M.HOOK_SAT + 4)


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
    assert av[M.HOOK_SAT - M.BASE:M.HOOK_SAT - M.BASE + 4] == M.bl(M.CUEVA_SAT, M.HOOK_SAT)
    assert av[M.CUEVA - M.BASE:M.CUEVA - M.BASE + len(M.cueva())] == M.cueva()
    assert M.emular(opcion=0, **OSCURA, datos=av)[0] == 0x1400          # Off = de fábrica
    assert M.emular(opcion=3, **OSCURA, datos=av)[0] == L125            # límite aplicado
    assert M.emular(opcion=3, saturado=1, **OSCURA, datos=av)[0] == 0x1400   # ISO en el techo: libre
