"""Tema 56: la espera de `thread_resume` es de tick y el trabajo inflado es MMIO del PL310.

Comprobaciones estáticas (sin QEMU) sobre la evidencia en disco:
  * la cámara 4.20 hace `entry_resume`→`liro resume complete` en 13,15 ms (kl.txt del volcado);
  * el arnés tarda ~90-100 ms en las corridas guardadas (klog.txt del árbol, si existe);
  * la sonda 157 emite sus marcas por el motor de traza (no por `info_report`), enciende la traza
    MMIO desde el disparo del klog y no crea temporizador si falta `A6K_R56_INST`.

Evidencia del emulador: `$A6000_EMU_T56` (por defecto `~/.cache/a6000-emu/ag56/t56`). Si no existe,
los casos que la necesitan se saltan: el test sigue valiendo en cualquier clon.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
KLOG_CAMARA = RAIZ / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/kl.txt"
PARCHE = RAIZ / "scripts/emu/maquina/experimental/157-sonda-orden-temporal.patch"
INFORME = RAIZ / "reports/emu-wbi-100/tema-56-temporizacion.md"
EVIDENCIA = Path(os.environ.get("A6000_EMU_T56", "~/.cache/a6000-emu/ag56/t56")).expanduser()


def _lineas(path: Path) -> list[str]:
    return path.read_text(errors="replace").splitlines()


def _instante(lineas: list[str], aguja: str) -> float:
    for ln in lineas:
        if aguja in ln:
            m = re.search(r"\[\s*(\d+\.\d+)\]", ln)
            assert m, f"sin marca de tiempo en {ln!r}"
            return float(m.group(1))
    raise AssertionError(f"no aparece {aguja!r}")


def _tramo(carpeta: Path) -> float:
    kl = _lineas(carpeta / "klog.txt")
    return 1000 * (_instante(kl, "liro resume complete") - _instante(kl, "entry_resume"))


def test_camara_4_20_reanuda_liro_en_13_ms() -> None:
    kl = _lineas(KLOG_CAMARA)
    ms = 1000 * (_instante(kl, "liro resume complete") - _instante(kl, "entry_resume"))
    assert 13.0 <= ms <= 13.3, ms


@pytest.mark.parametrize("nombre", ["a420", "o420"])
def test_arnes_sigue_en_90_100_ms(nombre: str) -> None:
    carpeta = EVIDENCIA / nombre
    if not (carpeta / "klog.txt").is_file():
        pytest.skip(f"sin evidencia de {nombre} en {EVIDENCIA}")
    ms = _tramo(carpeta)
    assert 85.0 <= ms <= 105.0, f"{nombre}: {ms:.1f} ms"


def test_traza_mmio_dominada_por_la_ventana_de_cache() -> None:
    traza = EVIDENCIA / "o420/vm/qemu.log"
    if not traza.is_file():
        pytest.skip(f"sin traza en {traza}")
    cuentas: dict[tuple[str, str], int] = {}
    with traza.open(errors="replace") as f:
        for ln in f:
            m = re.search(r"memory_region_ops_(read|write) .*addr (0x[0-9a-f]+).*name '([^']*)'", ln)
            if m:
                cuentas[(m.group(3), m.group(2))] = cuentas.get((m.group(3), m.group(2)), 0) + 1
    total = sum(cuentas.values())
    assert total > 100_000, total
    cache = sum(n for (region, addr), n in cuentas.items() if region == "l2x0_cc")
    assert cache / total > 0.9, cache / total
    # el sub-micro, el CAIF, el PMIC y la NAND no aparecen en la ventana del resume
    for region in ("cxd90014-submicro", "a6k-caif", "pmic", "nand", "nand-reg"):
        assert cuentas.get((region, "cualquiera"), 0) == 0


def test_parche_sonda_157() -> None:
    texto = PARCHE.read_text()
    assert "a6k157_marca" in texto and "a6k157_irq" in texto and "a6k157_klog" in texto
    # las marcas van por el motor de traza: es lo que las hace ordenables con los accesos MMIO
    assert "trace_a6k157_marca(" in texto
    assert 'a6k157_marca(int64_t us' in texto                  # declarado en hw/arm/trace-events
    assert 'A6K_R56_INST' in texto and "return;" in texto       # sin la variable no hay temporizador
    assert 'trace_event_set_state_dynamic' in texto            # el disparo enciende la traza MMIO
    assert 'info_report(' not in texto                         # no se usa el sumidero que se desordena
    assert "address_space_read" in texto                       # el anillo klog se lee por el espacio


def test_informe_declara_lo_no_medido() -> None:
    texto = INFORME.read_text()
    assert "13,15" in texto and "90,95" in texto
    assert "no se ha medido" in texto.lower() or "NO medido" in texto
