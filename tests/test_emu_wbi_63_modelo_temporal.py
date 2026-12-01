"""Tema 63: modelo temporal del resume de liro (tick de 10 ms frente a MMIO del PL310).

Comprobaciones sin QEMU sobre la evidencia que SÍ está en este repo:
  * las tres corridas guardadas (temas 21/31/34) dan `entry_resume` proporcional al coste de un
    memcpy del invitado (`cp_backup`), con un término invariante pequeño: la espera cuantizada
    no puede ser de decenas de milisegundos;
  * la aritmética del tick (10,000 ms medidos, dos fuentes desfasadas 5,768 ms) no alcanza a
    explicar el exceso de 76,6 ms con el mismo binario y la misma HZ;
  * la predicción del informe (entry_resume baja a ~11 ms, envolvente [0,3; 16,5]) sale del
    modelo y cumple el criterio del tema 56 (<= 20 ms) en todas las ramas menos la descartada.

No necesita firmware, NAND ni volcados de cámara: los números de la cámara son los que cita el
tema 56 y aquí se tratan como cota (el `kl.txt` original no está en este repo).
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
MODELO = RAIZ / "analysis/emu-wbi-100/tema-63/modelo.py"
INFORME = RAIZ / "reports/emu-wbi-100/tema-63-modelo-temporal.md"

CORRIDAS = {
    "tema-31": RAIZ / "analysis/emu-wbi-100/tema-31/klog-final.txt",
    "tema-21": RAIZ / "analysis/emu-wbi-100/tema-21/emulador-20261130-419-corregido/klog.txt",
    "tema-34": RAIZ / "analysis/emu-wbi-100/tema-34/klog.txt",
}


def _modulo():
    spec = importlib.util.spec_from_file_location("modelo63", MODELO)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tramo(ruta: Path) -> tuple[float, float]:
    t = ruta.read_text(errors="replace")
    cp = float(re.search(r"\[\s*([0-9.]+)\] cp_backup", t).group(1))
    er = float(re.search(r"\[\s*([0-9.]+)\] \[LIRO\]: entry_resume", t).group(1))
    fin = float(re.search(r"\[\s*([0-9.]+)\] \[LIRO\]: liro resume complete", t).group(1))
    return 1000 * (er - cp), 1000 * (fin - er)


@pytest.fixture(scope="module")
def mod():
    if not MODELO.is_file():
        pytest.skip(f"falta {MODELO}")
    return _modulo()


def test_las_tres_corridas_estan_en_disco() -> None:
    for nombre, ruta in CORRIDAS.items():
        assert ruta.is_file(), f"falta {nombre}: {ruta}"


def test_entry_resume_es_proporcional_al_coste_del_invitado() -> None:
    """El ratio entry_resume/cp_backup se mantiene aunque el host vaya 3x más lento."""
    ratios = []
    for ruta in CORRIDAS.values():
        cp, er = _tramo(ruta)
        ratios.append(er / cp)
    assert all(30.0 <= r <= 40.0 for r in ratios), ratios
    assert max(ratios) - min(ratios) < 0.2 * sum(ratios) / len(ratios), ratios


def test_el_termino_invariante_no_puede_ser_la_espera_de_47_ms(mod) -> None:
    """Un término fijo de 47,3 ms empeora el ajuste frente a uno pequeño (SCR)."""
    assert mod.SCR_FIJO["47,3"] > 2 * mod.SCR_FIJO["ajuste"]


def test_el_tick_solo_no_alcanza(mod) -> None:
    """E/10 ms = 7,7 cuantos; la cámara entera son 1,3 cuantos: el código tendría que diferir."""
    assert 7.5 <= mod.CUANTOS_EXCESO <= 7.8
    assert mod.CUANTOS_CAMARA < 1.5
    assert mod.DORMIDO < 0.70 * mod.EXCESO       # lo dormido medido no cubre el exceso
    assert mod.TRABAJO > 0.25 * mod.EXCESO


def test_prediccion_baja_de_20_ms_en_todas_las_ramas_vivas(mod) -> None:
    for etiqueta, (lo, hi) in mod.RAMAS.items():
        assert 0.0 < lo <= hi, (etiqueta, lo, hi)
    for etiqueta in ("A", "B", "C"):
        assert mod.RAMAS[etiqueta][1] <= 20.0, (etiqueta, mod.RAMAS[etiqueta])
    assert mod.RAMAS["D"][0] > 20.0              # la rama descartada sí lo incumple
    assert 8.0 <= mod.CENTRAL <= 13.0            # estimación central del informe


def test_el_informe_declara_prediccion_e_intervalo() -> None:
    texto = INFORME.read_text(errors="replace")
    assert "Predicción" in texto or "predicción" in texto
    for aguja in ("11 ms", "16,5", "µs", "10,000 ms"):
        assert aguja in texto, aguja
