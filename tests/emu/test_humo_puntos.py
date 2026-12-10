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
