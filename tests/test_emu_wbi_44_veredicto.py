"""EMU-WBI-100 tema 44 — criterio 3 cerrado: veredicto sin diferencias sueltas y pila leída de `orden.txt`.

Solo lectura de ficheros del PC: no arranca QEMU ni toca la cámara.

1. `audita_wbi.pila_maquina()` lee `scripts/emu/maquina/orden.txt` (el mismo orden que aplica `montar.sh`) y no la
   lista alfabética, que rompía `134-anillo-boottime-cargador` (2/5 hunks) y `138-seguimiento-upm` (1/11).
2. Un `*.patch` que está en el directorio y no en `orden.txt` —o un nombre de la lista sin fichero, o repetido— es
   un fallo del veredicto, igual que en `montar.sh` y en `tests/test_emu_wbi_25_integracion.py`.
3. Las tres diferencias del 4.20 que son el fallo CAM-418 se explican con su motivo a la vista y los patrones no
   explican nada más.
4. La matriz no pisa columnas cuando un estado es más largo que el ancho fijo.
5. Código de salida: 0 solo si no queda ninguna casilla en `DIF` **y** la pila aplica entera.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts/wbi"))
import audita_wbi as A  # type: ignore[import-not-found]

MAQUINA = ROOT / "scripts/emu/maquina"


def _orden_esperado() -> list[str]:
    return [ln.strip() for ln in (MAQUINA / "orden.txt").read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def test_la_pila_se_lee_de_orden_txt_y_no_del_orden_alfabetico():
    """El orden lo dicta `orden.txt`: `12`, `17` y `15` van antes que `116` aunque alfabéticamente no lo estén."""
    pila = A.pila_maquina()
    assert pila["lista"] == "orden.txt" and pila["orden"] == _orden_esperado()
    assert pila["orden"][0] == "01-loader3-escalera-wbi.patch"
    assert pila["orden"] != sorted(pila["orden"]), "orden.txt no puede ser el alfabético: es el que rompía 134/138"
    assert pila["orden"].index("15-upm-boot-factor.patch") < pila["orden"].index("116-pmic.patch")
    assert pila["huerfanos"] == [n for n in pila["huerfanos"] if n not in pila["orden"]]
    assert pila["faltan"] == [] and pila["repetidos"] == [], (pila["faltan"], pila["repetidos"])


def test_un_parche_que_no_esta_en_orden_txt_es_un_fallo(tmp_path):
    """Lo que `montar.sh` aborta y el test del tema 25 comprueba: fuera de la lista, nada entra en la pila."""
    (tmp_path / "01-base.patch").write_text("", encoding="utf-8")
    (tmp_path / "12-otro.patch").write_text("", encoding="utf-8")
    (tmp_path / "138-huerfano.patch").write_text("", encoding="utf-8")
    (tmp_path / "orden.txt").write_text("# comentario\n01-base.patch\n12-otro.patch\n12-otro.patch\n99-fantasma.patch\n",
                                      encoding="utf-8")
    pila = A.pila_maquina(tmp_path)
    assert pila["orden"] == ["01-base.patch", "12-otro.patch", "12-otro.patch", "99-fantasma.patch"]
    assert pila["huerfanos"] == ["138-huerfano.patch"]
    assert pila["repetidos"] == ["12-otro.patch"] and pila["faltan"] == ["99-fantasma.patch"]


@pytest.mark.skipif(not (ROOT / "references/external/a6k-emulator/.git").exists(),
                    reason="falta el clon de a6k-emulator")
def test_la_pila_aplica_entera_en_el_orden_de_la_lista():
    """La comprobación acumulada sigue el orden de `orden.txt` (no el alfabético) y no deja hunks rechazados."""
    maquina = A.parches_maquina()
    if maquina["commit"] is None:
        pytest.skip("no está el clon de a6k-emulator")
    assert [p["parche"] for p in maquina["parches"]] == _orden_esperado()
    assert maquina["rechazados"] == []
    fallan = [p for p in maquina["parches"] if not p["aplica"]]
    assert fallan == [], fallan
    # 134 y 138 eran los que caían por aplicar en orden alfabético: con la lista, aplican.
    for nombre in ("134-anillo-boottime-cargador.patch", "139-trama-sonda.patch"):
        assert next(p for p in maquina["parches"] if p["parche"] == nombre)["aplica"]


def test_el_fallo_cam418_del_4_20_se_explica_y_no_se_lleva_nada_mas():
    """Las dos familias que SON el fallo (cadena 0/5 y UDIF start/end) con su motivo a la vista; el resto, no."""
    cadena = ("cadena CAM-418 completa=False (0/5 pasos, factores []) y la cámara hace True")
    e = A.explica("4.20", "boottime (emulador)", cadena, A.ESPERADAS)
    assert e is not None and "ESTE ES EL FALLO" in e["motivo"] and "CAM-418" in e["motivo"]
    for otra in ("cadena CAM-418 completa=False (1/5 pasos, factores ['0x7']) y la cámara hace True",
                 "arranca=False y la cámara hace True",
                 "cadena CAM-418 completa=True (5/5 pasos, factores ['0x13', '0x1d']) y la cámara hace True"):
        assert A.explica("4.20", "boottime (emulador)", otra, A.ESPERADAS) is None, otra

    for udif in ("solo cámara: 5× UDIF: resume start: b-252", "solo cámara: 5× UDIF: resume end: b-252"):
        e = A.explica("4.20", "klog", udif, A.ESPERADAS)
        # MEDIDO: no es el fallo, es una vuelta del anillo (la cámara trae 2 reanudaciones y el emulador 1)
        assert e is not None and "NO es el fallo" in e["motivo"] and "WARMBOOT" in e["motivo"], udif
    for otra in ("solo cámara: 5× UDIF: resume start: b-253", "solo cámara: 1× UDIF: firmware b-252",
                 "solo emulador: 5× UDIF: resume start: b-252"):
        assert A.explica("4.20", "klog", otra, A.ESPERADAS) is None, otra
    # Y el registro es del 4.20: no tapa las mismas líneas en otra versión.
    assert A.explica("4.19", "klog", "solo cámara: 5× UDIF: resume start: b-252", A.ESPERADAS) is None


def test_la_matriz_no_pisa_las_columnas_largas():
    """`SIN-CONTRAPARTE` es más largo que el ancho fijo de antes: la columna siguiente tiene que seguir alineada."""
    filas = [{"version": "4.11", "comprobacion": "emulador", "estado": "SIN-CONTRAPARTE", "no_explicadas": [],
              "explicadas": [], "nota": ""},
             {"version": "4.11", "comprobacion": "estático", "estado": "OK", "no_explicadas": [], "explicadas": [],
              "nota": ""},
             {"version": "4.20", "comprobacion": "emulador", "estado": "ESPERADA", "no_explicadas": [],
              "explicadas": ["x"], "nota": ""},
             {"version": "4.20", "comprobacion": "estático", "estado": "DIF", "no_explicadas": ["y"],
              "explicadas": [], "nota": ""}]
    lineas = A.matriz({"filas": filas}).splitlines()
    cabecera, emulador, estatico = lineas[0], lineas[1], lineas[2]
    fin_411 = cabecera.index("4.11") + len("4.11")       # las dos columnas acaban donde acaba su cabecera
    fin_420 = cabecera.index("4.20") + len("4.20")
    assert fin_420 - fin_411 > len("SIN-CONTRAPARTE"), "la columna tiene que caber el estado más largo (15)"
    for linea, (antes, despues) in ((emulador, ("SIN-CONTRAPARTE", "ESPERADA")), (estatico, ("OK", "DIF"))):
        assert linea.rindex(antes) + len(antes) == fin_411, linea
        assert linea.rindex(despues) + len(despues) == fin_420, linea
    for linea in lineas[1:]:
        assert len(linea) == len(cabecera), f"fila de ancho distinto: {linea!r}"


def _args(tmp_path: Path) -> argparse.Namespace:
    return argparse.Namespace(veredicto=True, emulador=None, versiones="", esperadas=None, json=tmp_path / "v.json")


def _informe(n_dif: int) -> dict:
    filas = [{"version": "4.20", "comprobacion": "estático", "estado": "DIF" if n_dif else "OK",
              "no_explicadas": ["x"] if n_dif else [], "explicadas": [], "nota": ""}]
    return {"filas": filas, "no_explicadas": n_dif, "pendientes": ["x"] if n_dif else [],
            "veredicto": "HAY DIFERENCIAS NO EXPLICADAS" if n_dif else "SIN DIFERENCIAS NO EXPLICADAS"}


def _maquina(huerfanos: list[str], resultado: str = "aplican limpios") -> dict:
    return {"commit": A.COMMIT_MAQUINA, "esperado": A.COMMIT_MAQUINA, "resultado": resultado,
            "parches": [{"parche": "01-loader3-escalera-wbi.patch", "aplica": True, "error": ""}],
            "rechazados": [], "orden": ["01-loader3-escalera-wbi.patch"], "huerfanos": huerfanos, "faltan": [],
            "repetidos": [], "carpeta": str(MAQUINA), "lista": "orden.txt"}


def test_codigo_de_salida_0_solo_sin_diferencias_y_con_la_pila_entera(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(A, "parches_maquina", lambda *a, **k: _maquina([]))
    monkeypatch.setattr(A, "verificacion", lambda *a, **k: _informe(0))
    assert A.veredicto(_args(tmp_path)) == 0
    salida = capsys.readouterr().out
    assert "SIN DIFERENCIAS NO EXPLICADAS" in salida and "orden.txt" in salida

    monkeypatch.setattr(A, "verificacion", lambda *a, **k: _informe(1))
    assert A.veredicto(_args(tmp_path)) == 1
    assert "DIF  [4.20] estático: x" in capsys.readouterr().out


def test_codigo_de_salida_1_si_un_parche_no_esta_en_orden_txt(tmp_path, monkeypatch, capsys):
    """Un huérfano (o una pila que no aplica) tumba el veredicto aunque no queden diferencias: lo dice y sale 1."""
    monkeypatch.setattr(A, "parches_maquina", lambda *a, **k: _maquina(["138-huerfano.patch"],
                                                                     "revisar (commit o parches)"))
    monkeypatch.setattr(A, "verificacion", lambda *a, **k: _informe(0))
    assert A.veredicto(_args(tmp_path)) == 1
    assert "138-huerfano.patch" in capsys.readouterr().out
    assert (tmp_path / "v.json").is_file()
