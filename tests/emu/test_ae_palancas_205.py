"""El 205 (palancas de la medida de la AE) y el tope medido de la decisión.

Lo que se vigila, y por qué:

  * la medida de la AE llega a la decisión como presupuesto de luz en `[AE+0x154]`
    y la decisión (`0x437B061C`) devuelve el par (Tv, Sv); medido el 09-12-2026,
    `out0` **sí** sigue a la entrada (presupuesto 0x0A00 → `out0` 0x0A00) y se
    queda **clavado en 0x1095/0x1015** cuando la entrada pasa de ~0x10xx.  Es un
    TOPE, no un desplazamiento de escala: el 6 EV que la sesión C midió no se
    arreglan calibrando `k`;
  * el tope está localizado en bytes: la decisión termina en
    `r7 = max(r7, [AE+0x38], min(r6, [AE+0x3a]))` (0x437B0754-0x437B076E) y el
    campo `+0x3A` del objeto de la AE (`*(0x43EAE26C)`) vale **0x1015** en el
    emulador; `+0x38` vale 0x0A00 y el "Tv elegido" sale de `[arg3+0x1C]` =
    0x1095.  Si alguien vuelve a decir que el tope es `+0x1C` (lo que decía el
    204), este test lo contradice con las direcciones;
  * las palancas nuevas tienen que estar **apagadas por omisión** y ser movibles
    en marcha: la de dispositivo (`DEFINE_PROP_*`) la rechaza QEMU después de
    `realize` («Attempt to set property … after it was realized», medido el
    09-12: el valor se quedaba en 0 y el barrido entero no cambiaba nada), así
    que `medida-ae-fijo` va como propiedad QOM de la clase;
  * el sondeo de gdb tenía un breakpoint **en mitad de una instrucción**
    (`0x437B07E0` está dentro del `rsb.w` de `0x437B07DE`): nunca disparaba y la
    sesión se quedaba sin la línea `OUT`.  El ancla buena es `0x437B07E2` (el
    `strh` del primer campo).  Eso se comprueba aquí con capstone.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PARCHE = RAIZ / "scripts/emu_pruebas/parches/205-medida-ae-palancas.patch"
AUDIT = Path("/home/nicolas/Documents/a6000/work/auditoria-427-codex/scripts/emu/maquina")
PARCHE_AUDIT = AUDIT / "205-medida-ae-palancas.patch"
ORDEN = AUDIT / "orden.txt"
BARRIDO = RAIZ / "scripts/emu_pruebas/ae_barrido.py"
BIN = RAIZ / "analysis/rea-independent/input/av-cam.bin"
BASE = 0x43541000

#: La decisión del par y sus hitos (av-cam.bin 3.21 = el av-cam de la 4.34 en estos sitios).
DECISION = 0x437B061C
TRAS_GETTERS = 0x437B06BE      # después de los dos getters: r5..r8 ya son la entrada del cálculo
ANTES_TOPE = 0x437B0792        # ya aplicado el tope: r7 = max(r7, [AE+0x38], min(r6, [AE+0x3A]))
GUARDA_SALIDA = 0x437B07E2     # `strh r7,[r0]` — el primer campo que devuelve la decisión
OBJETO_AE_PTR = 0x43EAE26C     # el puntero del .bss al objeto de la AE


def test_el_patch_esta_en_los_dos_repos_y_en_la_lista_del_motor() -> None:
    assert PARCHE.is_file()
    if PARCHE_AUDIT.parent.is_dir():
        assert PARCHE_AUDIT.read_text() == PARCHE.read_text()
    if ORDEN.is_file():
        listados = {l.strip() for l in ORDEN.read_text().splitlines()
                    if l.strip() and not l.strip().startswith("#")}
        faltan = sorted(p.name for p in PARCHE.parent.glob("*.patch") if p.name not in listados)
        assert not faltan, f"parches sin línea en orden.txt: {faltan}"
        assert PARCHE.name in listados


def test_las_palancas_del_205_estan_apagadas_por_omision() -> None:
    texto = PARCHE.read_text()
    # el techo se sirve sólo si se pide; por omisión, el invitado se queda con el suyo
    assert 'DEFINE_PROP_UINT32("medida-ae-techo", CxdOpdState, medida_ae_techo, 0)' in texto
    assert 'DEFINE_PROP_UINT32("medida-ae-obj-va", CxdOpdState, medida_ae_obj_va, 0x43EAE26C)' in texto
    # el presupuesto a mano NO puede volver a ser una DEFINE_PROP: tras `realize` no se puede mover
    assert 'DEFINE_PROP_UINT32("medida-ae-fijo"' not in texto
    assert '"medida-ae-fijo", "uint32"' in texto, "tiene que ser propiedad QOM de la clase"
    assert "after it was realized" in texto, "el motivo medido tiene que quedar escrito"


def test_el_tope_localizado_es_el_campo_0x3a_y_no_el_0x1c() -> None:
    texto = PARCHE.read_text()
    assert "0x1015" in texto, "el valor medido del techo (≈1/1,06 s) tiene que estar"
    assert "+0x3A" in texto or "+0x3a" in texto
    assert "0x43EAE26C" in texto
    # el 204 servía +0x1C como "tope rápido"; medido: servir 0x1C00 no movía la salida
    assert "0x1C" in texto  # sigue documentado como lo que NO era


def test_el_sondeo_no_pone_breakpoints_en_mitad_de_una_instruccion() -> None:
    pytest.importorskip("capstone")
    import capstone

    datos = BIN.read_bytes()
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    inicios = set()
    for i in md.disasm(datos[DECISION - BASE: DECISION - BASE + 0x200], DECISION):
        inicios.add(i.address)
    for ancla in (DECISION, TRAS_GETTERS, ANTES_TOPE, GUARDA_SALIDA):
        assert ancla in inicios, f"{ancla:#x} no es inicio de instrucción"
    # la que falló: 0x437B07E0 cae dentro del `rsb.w` de 0x437B07DE
    assert 0x437B07E0 not in inicios
    assert (0x437B07DE in inicios) and (0x437B07E2 in inicios)


def test_el_guion_de_barrido_usa_las_mismas_anclas_y_parsea_la_salida() -> None:
    texto = BARRIDO.read_text()
    for ancla in (DECISION, TRAS_GETTERS, ANTES_TOPE, GUARDA_SALIDA):
        assert f"{ancla:#x}" in texto, f"falta el ancla {ancla:#x}"
    assert "qom-set /machine ae-fijo" in texto
    assert "0x43F79F94" in texto          # la ventana del presupuesto (204)
    plan = RAIZ / "build/emu434/ae10/barrido/plan.json"
    if plan.is_file():                     # evidencia de una corrida real, si está
        datos = json.loads(plan.read_text())
        assert {"valores", "medidas"} <= set(datos)
