"""El veredicto de la aceptación no puede dar verde a lo que no se midió.

`scripts/emu/aceptar.py` traduce cada paso a PASS/FAIL, pero un paso **omitido** (pytest devuelve 5 o
dice `skipped`) y un paso que **depende de la UI** cuando la UI no aparece tienen que salir
bloqueados, no en verde: si no, un `LISTO` no significa nada. Esto vigila esa regla sin arrancar QEMU.
"""
from __future__ import annotations

from aceptar import IDS_OFICIALES, veredicto  # type: ignore[import-not-found]


def test_todo_en_verde_es_listo():
    v, causa = veredicto({"pila": {"ok": True}, "arranque": {"ok": True}})
    assert v == "LISTO"
    assert causa == ""


def test_una_omitida_es_bloqueada_y_no_verde():
    v, causa = veredicto({"arranque_frio": {"ok": False, "bloqueado": True}, "pila": {"ok": True}})
    assert v == "NO LISTO"
    assert "bloqueados: ['arranque_frio']" in causa


def test_sin_pantalla_de_disparo_las_funciones_quedan_bloqueadas():
    pasos = {"arranque": {"ok": True}, "ui": {"ok": False}}
    v, causa = veredicto(pasos)
    assert v == "NO LISTO"
    assert pasos["funciones"]["bloqueado"] is True
    assert all(f in pasos["funciones"]["detalle"] for f in IDS_OFICIALES)
    assert "fallan ['ui']" in causa           # la UI sí falla…
    assert "bloqueados: ['funciones']" in causa   # …y las funciones quedan bloqueadas, no caídas


def test_un_fallo_de_verdad_si_cae():
    v, causa = veredicto({"arranque": {"ok": False}})
    assert v == "NO LISTO"
    assert "fallan ['arranque']" in causa
