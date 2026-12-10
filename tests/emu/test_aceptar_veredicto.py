"""El veredicto de la aceptación no puede dar verde a lo que no se midió.

`scripts/emu/aceptar.py` traduce cada paso a PASS/FAIL, pero un paso **omitido** (pytest devuelve 5 o
dice `skipped`) y un paso que **depende de la UI** cuando la UI no aparece tienen que salir
bloqueados, no en verde: si no, un `LISTO` no significa nada. Esto vigila esa regla sin arrancar QEMU.
"""
from __future__ import annotations

import completa as K
import pytest
from aceptar import IDS_OFICIALES, maquina, veredicto  # type: ignore[import-not-found]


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


@pytest.mark.parametrize("factor, termico", [(b"13", True), (b"1d", False)])
def test_aceptacion_arranca_la_nand_pedida_y_distingue_factor_termico(tmp_path, monkeypatch, factor, termico):
    origen = tmp_path / "firmware-427.nand"
    origen.write_bytes(b"4.27")
    maestra = tmp_path / "maestra.nand"
    maestra.write_bytes(b"otro firmware")
    monkeypatch.setattr(K, "copia_perfil", lambda _: {"nand": maestra, "props": "sony-a6000"})
    monkeypatch.setattr(K, "sd_crea", lambda _: None)

    class Sesion:
        def __init__(self, nand, carpeta, **kwargs):
            assert nand != origen
            assert nand.read_bytes() == b"4.27"
            nand.write_bytes(b"escritura del invitado")

        def vivo(self):
            return False

        def klog(self):
            return []

        def ulog(self):
            return []

        def memoria(self, pa, n):
            assert (pa, n) == (0x834C0000, 0x20000)
            return b"EV OFF add_off_factor: 0x" + factor + b"\n"

        def para(self):
            pass

    monkeypatch.setattr(K, "Sesion", Sesion)
    pasos = maquina(origen, tmp_path / "resultado")
    assert origen.read_bytes() == b"4.27"
    assert pasos["arranque"]["factor_termico_observado"] is termico
