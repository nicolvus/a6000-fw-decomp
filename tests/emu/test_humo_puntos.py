"""Los veredictos del humo (`humo.py`), con datos de mentira: qué convierte un punto en verde o rojo.

Por qué: el humo pasó a tener cinco puntos con veredicto propio y la diferencia entre «un pulso, una
toma» y «la serie de 3 se quedó sin verificar» no puede depender de leer un log a ojo.  Estas pruebas
fijan las reglas sin arrancar QEMU (los bloques de verdad están en `humo.py` y se lanzan a mano).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
GUION = RAIZ / "scripts/emu_pruebas/humo.py"


def modulo():
    sys.path.insert(0, str(RAIZ / "scripts/emu_pruebas"))
    spec = importlib.util.spec_from_file_location("humo", GUION)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


REF = {n: v["pl_74"] for n, v in json.loads((RAIZ / "scripts/emu_pruebas/humo-referencia.json").read_text())["puntos"].items()}


def filas_buenas() -> list[dict]:
    return [{"punto": f"humo-{n}", "pl_74": v, "arranque": "snapshot"} for n, v in REF.items()]


def test_minss_verde_con_la_referencia() -> None:
    v = modulo().veredicto_minss(filas_buenas())
    assert v["ok"] is True and not v["malos"]


def test_minss_rojo_si_un_punto_no_se_midio() -> None:
    filas = filas_buenas()
    filas[0] = {**filas[0], "pl_74": None, "error": "snapshot no listo: no llegó Backup en RAM en 240 s"}
    v = modulo().veredicto_minss(filas)
    assert v["ok"] is False and v["malos"] == ["clara-off"]


def test_minss_rojo_si_el_valor_no_es_el_de_la_referencia() -> None:
    filas = filas_buenas()
    filas[1]["pl_74"] += 256
    v = modulo().veredicto_minss(filas)
    assert v["ok"] is False and v["malos"] == ["clara-125"]


def test_modo_verde_sin_p(tmp_path: Path) -> None:
    log = tmp_path / "barrido.log"
    log.write_text("   0.00 arranque: 120.0 s, 9 acciones, cada 0.35 s\n"
                   "   1.20 icono 7bee -> 001-0001.2-7beebe13.png OCR=A\n"
                   "  22.10 icono 1111 -> 002-0022.1-11111111.png OCR=B\n"
                   " 120.00 fin: 343 capturas, 2 estados del icono\n")
    v = modulo().veredicto_modo({"capturas": 343, "estados": 2}, log)
    assert v["ok"] is True and v["detalle"]["estados_P"] == 0 and v["detalle"]["estados_A"] == 1


def test_modo_rojo_si_aparece_una_p(tmp_path: Path) -> None:
    log = tmp_path / "barrido.log"
    log.write_text("   1.20 icono 7bee -> 001-0001.2-7beebe13.png OCR=A\n"
                   "  30.40 icono abcd -> 002-0030.4-abcdef12.png OCR=P\n")
    v = modulo().veredicto_modo({"capturas": 300, "estados": 2}, log)
    assert v["ok"] is False


def test_modo_rojo_sin_capturas() -> None:
    v = modulo().veredicto_modo({"capturas": 0, "estados": 0}, Path("/no/existe.log"))
    assert v["ok"] is False


def serie(**kw) -> dict:
    base = {"disparos": {"s2req": 2, "exp_ready": 2}, "n_jpegs": 2, "tramas_1d": [],
            "ajustes_antes_del_disparo": {"0x107020E": "01", "0x107020F": "02"}}
    base.update(kw)
    return base


def test_focus_verde_con_dos_pulsos_y_dos_tomas() -> None:
    v = modulo().veredicto_focus(serie(), 2)
    assert v["ok"] is True
    assert v["detalle"]["serie_de_3"] == "NO_VERIFICADO"
    assert "0x7A0020" in v["detalle"]["orden_solo_lectura"] and "0x9502" in v["detalle"]["orden_solo_lectura"]


def test_focus_rojo_si_un_pulso_da_dos_tomas() -> None:
    v = modulo().veredicto_focus(serie(disparos={"s2req": 2, "exp_ready": 2}, n_jpegs=3), 2)
    assert v["ok"] is False


def frias(n=3, **kw) -> dict:
    filas = [{"n": i, "ld3": ["LD3: Load Image WBI1 MODE#11 (RMEM lost): 1006 sections"],
              "escalera": [], "re_sella": False, "apaga": True} for i in range(1, n + 1)]
    for f in filas:
        f.update(kw)
    return {"arranques": filas}


def test_escalera_verde_con_tres_frios_directos() -> None:
    v = modulo().veredicto_escalera(frias(), 3)
    assert v["ok"] is True and not v["malos"]


def test_escalera_rojo_si_repite_la_escalera() -> None:
    v = modulo().veredicto_escalera(frias(escalera=["prof MODE#12"]), 3)
    assert v["ok"] is False and v["malos"] == [1, 2, 3]


def test_escalera_rojo_si_el_interruptor_no_apaga() -> None:
    v = modulo().veredicto_escalera(frias(apaga=False), 3)
    assert v["ok"] is False


def test_escalera_rojo_si_faltan_arranques() -> None:
    assert modulo().veredicto_escalera(frias(2), 3)["ok"] is False


def test_film_verde_con_cero_diferencias_y_todas_las_etiquetas() -> None:
    v = modulo().veredicto_film({"diferencias": 0, "filas": 41, "sha256_so": "45412dd8"},
                                {"ok": True, "faltan": [], "filas": []})
    assert v["ok"] is True


def test_film_rojo_con_una_diferencia() -> None:
    v = modulo().veredicto_film({"diferencias": 1, "filas": 41}, {"ok": True, "faltan": [], "filas": []})
    assert v["ok"] is False


def test_film_rojo_si_falta_una_etiqueta() -> None:
    v = modulo().veredicto_film({"diferencias": 0, "filas": 41}, {"ok": False, "faltan": ["Focus Bracket"],
                                                                  "filas": []})
    assert v["ok"] is False


def test_las_etiquetas_salen_de_los_modulos_que_las_generan() -> None:
    """`etiquetas_menu` no repite literales: las filas del CFW se leen de quien las construye."""
    sys.path[:0] = [str(RAIZ / "scripts/lut")]
    spec = importlib.util.spec_from_file_location("etiquetas_menu", RAIZ / "scripts/lut/etiquetas_menu.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    textos = {e["fila"]: e["texto"] for e in m.etiquetas()}
    assert textos == {"Film": "Film Simulation", "Picture Profile": "Picture Profile", "CFW": "CFW",
                      "Focus Bracket": "Focus Bracket", "Focus Br. paso": "Focus Br. paso",
                      "Min.SS": "Vel. mín. A"}


# --------------------------------------------------------------------------- punto 6: Film en la emulada
def res_film_emu(propio_ok=True, of_ok=True, identidad=True, paquete_ok=True, **kw) -> dict:
    """Un `film-rapido.json` de mentira, con la forma que deja `film_rapido.py`."""
    looks = [{"papel": "propio", "look": 1, "nombre": "kodak_ektachrome_100",
              "blob": {"igual": True, "solo_el_n_looks": False, "n_difs": 0, "sha256": "aa"},
              "isp": {"modelo_igual": True, "bytes_no_cero": 1202}, "segundos": 30.1,
              "veredicto_look": {"ok": propio_ok}},
             {"papel": "of", "look": 42, "nombre": "of_cc_200",
              "blob": {"igual": False, "solo_el_n_looks": True, "n_difs": 1, "sha256": "bb"},
              "isp": {"modelo_igual": True, "bytes_no_cero": 1205}, "segundos": 29.4,
              "veredicto_look": {"ok": of_ok}}]
    r = {"ok": bool(propio_ok and of_ok and paquete_ok), "looks": looks, "tope_s": 300,
         "tiempos": {"arranque_s": 27.1, "medidas_s": 61.2, "total_s": 88.3},
         "arranque": {"viva": True, "cfw": {"version": "4.35", "usr_igual": identidad, "looks_en_blob": 70},
                      "fila_film": identidad, "blob_arranque": {"look": 1, "cabecera": "46494c4d"}}}
    r.update(kw)
    return r


def test_el_punto_6_va_despues_de_los_cinco_y_la_referencia_no_se_toca() -> None:
    """El humo tiene 6 bloques y `humo-referencia.json` sigue con los 6 puntos de `pl_74` de los bloques 1-5."""
    m = modulo()
    claves = [c for c in m.REF["puntos"]]
    assert len(claves) == 6 and "nand" in m.REF and set(claves) == {
        "clara-off", "clara-125", "clara-1000", "tenue-off", "tenue-125", "tenue-1000"}
    assert "film_emu" not in json.dumps(m.REF)
    fuente = (RAIZ / "scripts/emu_pruebas/humo.py").read_text()
    assert '"film_emu"' in fuente and fuente.index('"film_emu"') > fuente.index('"film"')
    assert '("film", "5. Film/PP por bytes' in fuente


def test_film_emu_verde_con_los_dos_looks_y_la_identidad_del_cfw() -> None:
    v = modulo().veredicto_film_emu(res_film_emu())
    assert v["ok"] is True and v["malos"] == []
    assert v["detalle"]["cfw"]["usr_igual"] is True and v["detalle"]["identidad_cfw"] is True
    assert v["detalle"]["looks"]["of"]["solo_el_byte_6"] is True      # 70 en el blob, 69 en el catálogo
    assert "propio 1 (kodak_ektachrome_100)" in v["veredicto"] and "of 42 (of_cc_200)" in v["veredicto"]


def test_film_emu_rojo_si_un_look_no_da_el_blob_del_modelo() -> None:
    v = modulo().veredicto_film_emu(res_film_emu(of_ok=False))
    assert v["ok"] is False and v["malos"] == ["of"]


def test_film_emu_rojo_si_el_usr_de_la_nand_no_es_el_del_paquete() -> None:
    """Viva pero con otro `/usr`: mediría Film sobre otro firmware, así que no puede estar en verde."""
    v = modulo().veredicto_film_emu(res_film_emu(identidad=False))
    assert v["ok"] is False and "identidad_cfw" in v["malos"] and v["detalle"]["identidad_cfw"] is False


def test_film_emu_rojo_sin_looks() -> None:
    v = modulo().veredicto_film_emu({"ok": False, "motivo": "la cámara no llegó a estar viva", "looks": [],
                                     "tiempos": {}, "arranque": {}})
    assert v["ok"] is False and v["malos"] == ["identidad_cfw", "propio", "of"]


def test_el_bloque_6_lanza_film_rapido_con_el_paquete_el_catalogo_y_sin_cerrojo(tmp_path, monkeypatch) -> None:
    """El bloque no reimplementa nada: llama a `film_rapido.py` con el paquete, la NAND, el npz y el catálogo."""
    m = modulo()
    visto = {}

    class R:
        returncode = 0
        stdout = '{"ok": true}'
        stderr = ""

    def falso(orden, **kw):
        visto["orden"] = orden
        visto["kw"] = kw
        json.dump(res_film_emu(), (tmp_path / "film-rapido" / "film-rapido.json").open("w"))
        return R()

    (tmp_path / "film-rapido").mkdir()
    monkeypatch.setattr(m.subprocess, "run", falso)
    monkeypatch.setattr(m, "_limpia_sin_qemu", lambda: True)
    v = m.bloque_film_emu(tmp_path, {"A6000_COMPLETO": "/tmp/motor"})
    orden = visto["orden"]
    assert orden[1].endswith("film_rapido.py") and "--sin-cerrojo" in orden
    assert str(m.PAQUETE_FILM) in orden and str(m.NAND_FILM) in orden and str(m.CATALOGO_FILM) in orden
    assert "--looks" in orden and "--catalogo" in orden and str(m.LOOKS_FILM) in orden
    assert visto["kw"]["env"]["A6000_COMPLETO"] == "/tmp/motor"
    assert v["ok"] is True and (tmp_path / "film-rapido.log").is_file()
    assert v["evidencia"][0].endswith("film-rapido.json")


def test_el_bloque_6_no_mide_si_hay_otra_qemu_viva(tmp_path, monkeypatch) -> None:
    m = modulo()
    monkeypatch.setattr(m, "_limpia_sin_qemu", lambda: False)
    v = m.bloque_film_emu(tmp_path, {})
    assert v["ok"] is False and "QEMU viva" in v["veredicto"]


def test_el_bloque_6_dice_qué_falta_si_no_está_el_paquete(tmp_path, monkeypatch) -> None:
    m = modulo()
    monkeypatch.setattr(m, "_limpia_sin_qemu", lambda: True)
    monkeypatch.setattr(m, "PAQUETE_FILM", tmp_path / "no-hay")
    v = m.bloque_film_emu(tmp_path, {})
    assert v["ok"] is False and "falta el paquete" in v["veredicto"]
