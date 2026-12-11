"""`film_rapido.py` — la prueba corta de Film: el blob contra `blob_esperado`, los dos looks y el veredicto.

Lo barato va sin QEMU: el blob del Backup comparado byte a byte con `film_userland.blob_esperado` (la copia de los
ajustes del usuario no cuenta y el byte 6 del número de looks se informa aparte), la elección del look propio y del
primero `of_*` de la lista única, el resumen del ISP sin los búferes, y qué convierte un look —y la prueba entera—
en verde.  También se comprueba que el cerrojo de `/tmp/emu.lock` se toma una sola vez (el `bloqueo()` de
`arranca_paquete` se sustituye mientras dura: dos `flock` sobre el mismo fichero se esperan 3600 s).

La medida real arranca QEMU (26,7 s de arranque + ~60 s de los dos looks, medido el 11-12-2026) y va opt-in:
`A6000_FILM_RAPIDO=1`, con el motor en `$A6000_COMPLETO` y el paquete/NAND/catálogo presentes.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/emu_pruebas"),
                str(RAIZ / "scripts/lut"), str(RAIZ / "scripts/gui")]

import arranca_paquete as AP
import film_rapido as F
import film_userland as FU

NPZ = RAIZ / "analysis/lut/g97/looks.npz"
NPZ_OF = RAIZ / "analysis/lut/of6k/looks-todos.npz"
CATALOGO = RAIZ / "analysis/lut/of6k/catalogo.json"
PAQUETE = Path(os.environ.get("A6000_FILM_RAPIDO_PAQUETE") or RAIZ / "build/cfw-of/film-of/pkg-4.35")
NAND = Path(os.environ.get("A6000_FILM_RAPIDO_NAND") or RAIZ / "build/emu435/isp-film/ctl/camara.nand")


def _esperado(look: int = 1) -> bytes:
    return FU.blob_esperado(look, NPZ)


# --------------------------------------------------------------------------- el blob
def test_compara_blob_igual_aunque_cambie_la_copia_del_usuario():
    """Los 44 B de `OFF_REC` los escribe la GUI: no son del look y no pueden teñir la comparación."""
    esp = _esperado()
    blob = bytearray(esp)
    blob[FU.OFF_REC:FU.OFF_REC + FU.COPIA_TAM] = b"\x7f" * FU.COPIA_TAM
    r = F.compara_blob(bytes(blob), esp)
    assert r["igual"] is True and r["n_difs"] == 0 and not r["solo_el_n_looks"]
    assert r["tabla_igual"] and r["t_igual"] and r["look_igual"] and r["magia"] == "46494c4d"
    assert r["offsets_ignorados"] == [FU.OFF_REC, FU.OFF_REC + FU.COPIA_TAM]


def test_compara_blob_separa_el_byte_del_numero_de_looks():
    """Lo único que puede no cuadrar es el byte 6 (nº de looks del CFW): se dice, y no es una tabla distinta."""
    esp = _esperado()
    blob = bytearray(esp)
    blob[6] = 70                                   # medido: 70 en el blob frente a 69 en looks-todos.npz
    r = F.compara_blob(bytes(blob), esp)
    assert r["igual"] is False and r["solo_el_n_looks"] is True and r["difs"] == [6]
    assert r["tabla_igual"] and r["t_igual"] and r["n_looks_blob"] == 70 and r["n_looks_catalogo"] == esp[6]


def test_compara_blob_rojo_cuando_cambia_la_tabla():
    esp = _esperado()
    blob = bytearray(esp)
    blob[16 + 400] ^= 0x01
    r = F.compara_blob(bytes(blob), esp)
    assert r["igual"] is False and r["tabla_igual"] is False and r["solo_el_n_looks"] is False
    assert r["difs"] == [416]


def test_compara_blob_dice_que_no_hay_blob():
    """Sin blob publicado (todo a cero) no se puede decir que sea el del look: `igual` False y `magia` no es FILM."""
    r = F.compara_blob(b"", _esperado())
    assert r["igual"] is False and r["bytes"] == 0 and r["magia"] == "" and r["look"] is None


# --------------------------------------------------------------------------- los looks
def test_elige_looks_coge_el_primero_of_y_respeta_el_que_se_pide():
    orden = ["kodak_ektachrome_100", "kodak_ektar_100", "of_cc_200", "of_cs_800t"]
    r = F.elige_looks(orden, 2, None)
    assert (r["propio"], r["nombre_propio"]) == (2, "kodak_ektar_100")
    assert (r["of"], r["nombre_of"], r["n_of"]) == (3, "of_cc_200", 2)
    assert F.elige_looks(orden, 1, 4)["of"] == 4


def test_sin_catalogo_no_hay_look_of(monkeypatch):
    """Sin `A6000_FILM_OF` la lista única es la de los looks propios: el OF no se inventa."""
    monkeypatch.delenv("A6000_FILM_OF", raising=False)
    orden = F.pon_catalogo(None)
    assert F.elige_looks(orden)["of"] is None


def test_con_el_catalogo_el_of_es_el_42_y_hay_28(monkeypatch):
    monkeypatch.setenv("A6000_FILM_OF", str(CATALOGO))
    r = F.elige_looks(F.pon_catalogo(CATALOGO))
    assert (r["of"], r["nombre_of"], r["n_of"], r["n_looks"]) == (42, "of_cc_200", 28, 69)


# --------------------------------------------------------------------------- los veredictos
def _blob_bueno() -> dict:
    return {"magia": "46494c4d", "look_igual": True, "tabla_igual": True, "t_igual": True, "igual": True,
            "solo_el_n_looks": False, "n_difs": 0, "difs": [], "n_looks_blob": 41, "n_looks_catalogo": 41,
            "sha256": "a" * 64}


def _isp_bueno() -> dict:
    return {"implementada": True, "bytes_no_cero": 1202, "modelo_igual": True, "modelo_difs": 0,
            "tabla_blob_vs_21bits": True, "curva_t_igual_al_blob": True, "coincide_modelo": True}


def _look(papel: str, look: int, nombre: str, **cambios) -> dict:
    r = {"papel": papel, "look": look, "nombre": nombre, "blob": _blob_bueno(), "isp": _isp_bueno()}
    for clave, valor in cambios.items():
        r[clave] = valor
    r["veredicto_look"] = F.veredicto_look(r)
    return r


def test_veredicto_look_en_verde_y_en_rojo():
    bueno = F.veredicto_look({"papel": "propio", "look": 1, "nombre": "kodak_ektachrome_100",
                              "blob": _blob_bueno(), "isp": _isp_bueno()})
    assert bueno["ok"] is True and "sí" in bueno["veredicto"]
    blob = dict(_blob_bueno(), tabla_igual=False, igual=False, n_difs=3)
    malo = F.veredicto_look({"papel": "propio", "look": 1, "nombre": "x", "blob": blob, "isp": _isp_bueno()})
    assert malo["ok"] is False and malo["por_que"]["blob_ok"] is False
    isp = dict(_isp_bueno(), modelo_igual=False, modelo_difs=9)
    malo2 = F.veredicto_look({"papel": "of", "look": 42, "nombre": "of_cc_200", "blob": _blob_bueno(), "isp": isp})
    assert malo2["ok"] is False and malo2["por_que"]["isp_ok"] is False


def test_veredicto_look_acepta_el_byte_6_del_numero_de_looks():
    blob = dict(_blob_bueno(), igual=False, solo_el_n_looks=True, n_difs=1, difs=[6],
                n_looks_blob=70, n_looks_catalogo=69)
    v = F.veredicto_look({"papel": "of", "look": 42, "nombre": "of_cc_200", "blob": blob, "isp": _isp_bueno()})
    assert v["ok"] is True and "byte 6" in v["veredicto"]


def test_veredicto_verde_con_los_dos_looks():
    res = {"looks": [_look("propio", 1, "kodak_ektachrome_100"), _look("of", 42, "of_cc_200")],
           "tiempos": {"total_s": 96.4}, "tope_s": 300}
    v = F.veredicto(res)
    assert v["ok"] is True and v["malos"] == [] and v["dentro_del_tope"] is True


def test_veredicto_rojo_si_no_hay_look_of():
    res = {"looks": [_look("propio", 1, "kodak_ektachrome_100")], "tiempos": {"total_s": 60}, "tope_s": 300}
    v = F.veredicto(res)
    assert v["ok"] is False and "of_*" in v["motivo"] and "A6000_FILM_OF" in v["motivo"]


def test_veredicto_rojo_si_pasa_del_tope_de_los_cinco_minutos():
    res = {"looks": [_look("propio", 1, "kodak_ektachrome_100"), _look("of", 42, "of_cc_200")],
           "tiempos": {"total_s": 301.5}, "tope_s": 300}
    v = F.veredicto(res)
    assert v["ok"] is False and v["dentro_del_tope"] is False and "tope" in v["motivo"]


# --------------------------------------------------------------------------- cerrojo y resumen
def test_el_cerrojo_de_arranca_paquete_se_sustituye_solo_mientras_dura():
    """Sin esto, `film_rapido` (que ya tiene `/tmp/emu.lock`) se esperaría 3600 s a sí mismo."""
    original = AP.bloqueo
    with F._sin_bloqueo_interno(True):
        assert AP.bloqueo is not original
        with AP.bloqueo():                        # el `arranca()` interno no bloquearía
            pass
    assert AP.bloqueo is original
    with F._sin_bloqueo_interno(False):
        assert AP.bloqueo is original


def test_resumen_isp_no_arrastra_los_datos():
    medida = {"bancos_isp": {"implementada": True, "bytes_no_cero": 1202,
                             "bancos": [{"n": 300, "sha256": "aa"}, {"n": 240, "sha256": "bb"}],
                             "sonda_gamma": {"palabras_no_cero": 96}, "datos": b"\x01" * 1620},
              "comparacion": {"empaqueta_hw": {"igual": True, "n_dif": 0},
                              "tabla_del_blob_vs_21bits_del_isp": {"igual": True},
                              "curva_t_vs_blob": {"igual": True}, "coincide_modelo": True},
              "curva_t": {"n": 1024, "sha256": "cc", "es_la_identidad_de_fabrica": False},
              "tiempos": {"total_s": 31.2}}
    r = F.resumen_isp(medida)
    assert r["bytes"] == 540 and r["bancos"] == ["aa", "bb"] and r["modelo_igual"] is True
    assert "datos" not in json.dumps(r)
    assert r["curva_t"]["n"] == 1024 and r["repetida_igual"] is None


# --------------------------------------------------------------------------- de punta a punta (opt-in)
@pytest.mark.skipif(not os.environ.get("A6000_FILM_RAPIDO"),
                    reason="arranca QEMU (~2 min): A6000_FILM_RAPIDO=1")
@pytest.mark.skipif(not (AP.E / "provision.sh").is_file(), reason="falta el motor ($A6000_COMPLETO)")
def test_la_prueba_corta_da_los_dos_looks_en_verde_y_bajo_5_min(tmp_path):
    """Un look propio y el primero OF, por la lista única, con el paquete que se le pase: blob y ISP del modelo."""
    for ruta in (PAQUETE, NAND, NPZ_OF, CATALOGO):
        if not ruta.exists():
            pytest.skip(f"falta {ruta}")
    r = F.corre(PAQUETE, tmp_path / "run", nand_base=NAND, npz=NPZ_OF, catalogo=CATALOGO, parar=True)
    assert r.get("ok"), r.get("motivo")
    assert r["arranque"]["viva"] is True and r["arranque"]["cfw"]["usr_igual"] is True
    papeles = {x["papel"]: x for x in r["looks"]}
    assert set(papeles) == {"propio", "of"}
    assert papeles["of"]["nombre"].startswith("of_") and papeles["of"]["look"] == 42
    for x in r["looks"]:
        assert x["veredicto_look"]["ok"], x["veredicto_look"]
        assert x["blob"]["tabla_igual"] and x["blob"]["t_igual"]
        assert x["isp"]["implementada"] is True and x["isp"]["bytes_no_cero"] > 1000
    assert r["tiempos"]["total_s"] < F.TOPE_S
    assert json.loads((tmp_path / "run" / "film-rapido.json").read_text())["ok"] is True


def test_con_sin_cerrojo_tambien_se_sustituye_el_de_arranca_paquete(tmp_path, monkeypatch):
    """El fallo del 11-12-2026: con `--sin-cerrojo` el `bloqueo()` interno seguía tomando `/tmp/emu.lock`.

    El humo ya lo tiene, así que el arranque esperaba 3600 s y el punto 6 se quedó 653 s en rojo.  Con el
    arreglo, `corre()` sustituye el `bloqueo()` de `arranca_paquete` en los **dos** modos.
    """
    original = AP.bloqueo
    visto = {}

    def falso(paquete, carpeta, **kw):
        visto["bloqueo"] = AP.bloqueo
        return {"ok": False, "motivo": "a propósito", "pasos": {"espera": {"ok": False}}, "tiempos": {}}

    monkeypatch.setattr(AP, "arranca", falso)
    r = F.corre(RAIZ / "build/cfw-of/film-of/pkg-4.35", tmp_path / "run", sin_cerrojo=True)
    assert r["ok"] is False and "no llegó a estar viva" in (r.get("motivo") or "")
    assert visto["bloqueo"] is not original               # durante el arranque estaba sustituido
    assert AP.bloqueo is original                         # y al salir, restaurado
    assert (tmp_path / "run" / "film-rapido.json").is_file()


def test_la_curva_t_se_relee_si_la_primera_lectura_coge_la_anterior():
    """`lee_isp_film` lee la T antes del cambio al look de prueba: una primera lectura `False` no es un fallo si la
    relectura (con el look ya puesto) da la curva del blob."""
    assert F.acepta_curva_t(True, None) == (True, False)
    assert F.acepta_curva_t(None, None) == (None, False)          # el look no lleva T: no aplica
    assert F.acepta_curva_t(False, {"igual_al_blob": True, "n": 1024}) == (True, True)
    assert F.acepta_curva_t(False, {"igual_al_blob": False, "n": 1024}) == (False, True)
    assert F.acepta_curva_t(False, {"error": "sin sesión"}) == (False, True)
