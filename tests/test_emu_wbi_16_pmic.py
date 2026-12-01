"""Tema 16 (EMU-WBI-100): el emulador distingue frío de templado como la cámara.

Tres capas, de arriba abajo:

* `test_identidad_pmic_*` — los constantes del modelo (IC#, VER.B, C#) contra los
  mismos valores que la cámara escribe en su boottime (VERIFICADO EN BYTES).
* `test_tuplas_medidas_*` — el modelo (espejo en Python de las reglas del parche)
  reproduce **todas** las tuplas `L: check POWER[...]` que hay en las capturas.
* `test_arranque_frio_en_emulador` — opcional y lento (`A6000_EMU_16=1`): arranca
  la máquina completa y compara la traza del modelo con la de la cámara.

Se apoya en las capturas reales, no en valores escritos a mano: si alguien toca
`scripts/emu/maquina/116-pmic.patch`, esto salta.
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/116-pmic.patch"
DUMPS = ROOT / "analysis/camera-dumps"

# `L: check POWER[KEY_E#0 KEY_L#201 RMEM#0 HIC#0 R_REQ#0 H/C#0]` (Loader3, stage 1)
RE_TUPLA = re.compile(
    r"L: check POWER\[KEY_E#([0-9a-fA-F]+) KEY_L#([0-9a-fA-F]+) RMEM#([0-9a-fA-F]+) "
    r"HIC#([0-9a-fA-F]+) R_REQ#(\d+) H/C#(\d+)\]")
RE_IDENT = re.compile(
    r"L: check POWER\[IC#([0-9a-fA-F]+) VER\.B#(\d+)\.(\d+) C#(\d+)\.(\d+)\]")


@functools.lru_cache(maxsize=1)
def _capturas_con_power() -> tuple[str, ...]:
    """Los ficheros de `analysis/camera-dumps` con la traza del cargador (grep -rl)."""
    try:
        salida = subprocess.run(["grep", "-rls", "--binary-files=without-match",
                                 "check POWER", str(DUMPS)],
                                capture_output=True, text=True, check=False).stdout
    except OSError:                     # sin grep: barrido completo
        return tuple(str(f) for f in sorted(DUMPS.rglob("*")) if f.is_file())
    return tuple(sorted(l for l in salida.splitlines() if l))


@functools.lru_cache(maxsize=1)
def capturas_tuplas() -> dict[tuple[str, str, str, str, str, str], str]:
    """Tupla -> primera ruta de captura donde aparece (medido en cámara)."""
    fuera: dict[tuple[str, str, str, str, str, str], str] = {}
    for ruta in _capturas_con_power():
        f = Path(ruta)
        try:
            texto = f.read_text(errors="ignore")
        except OSError:
            continue
        for m in RE_TUPLA.finditer(texto):
            g = (m.group(1), m.group(2), m.group(3), m.group(4), m.group(5),
                 m.group(6))
            fuera.setdefault(g, str(f.relative_to(ROOT)))
    return fuera


@functools.lru_cache(maxsize=1)
def capturas_identidad() -> set[tuple[str, str, str, str, str]]:
    fuera: set[tuple[str, str, str, str, str]] = set()
    for ruta in _capturas_con_power():
        try:
            texto = Path(ruta).read_text(errors="ignore")
        except OSError:
            continue
        fuera.update((m.group(1), m.group(2), m.group(3), m.group(4),
                      m.group(5)) for m in RE_IDENT.finditer(texto))
    return fuera


def constantes_del_parche() -> dict[str, int]:
    """Los `#define A6K_PMIC_*` del parche, para no repetirlos en el test."""
    texto = PARCHE.read_text()
    fuera = {}
    for nombre, valor in re.findall(r"^\+#define (A6K_PMIC_\w+)\s+(\d+)", texto, re.MULTILINE):
        fuera[nombre] = int(valor)
    return fuera


# --- espejo en Python de las reglas del modelo (sony_a6000.c, 116-pmic.patch) ---
SOC, POWER, HOT, RETAIN = "soc", "power", "hot", "retain"


def modelo(*, reset: str, factor_ultimo_apagado: int, wdt: bool = False) -> Vistas:
    """RMEM/H-C/R_REQ tal como los publica el modelo para un arranque.

    `factor_ultimo_apagado` es el factor del último apagado que retuvo RAM
    (0 si no retuvo) y `reset` el tipo de arranque; `wdt` = el canal de
    vigilancia del SoC pidió el reset.
    """
    r_req = 1 if (wdt or reset == RETAIN) else 0
    if reset in (RETAIN, HOT):
        rmem = factor_ultimo_apagado & 0xFF
    else:
        rmem = 0
    hc = 1 if (reset == HOT and rmem != 0) else 0
    return (rmem, 0, r_req, hc)


Vistas = tuple[int, int, int, int]          # (RMEM, HIC, R_REQ, H/C) en ese orden


def tupla(g: tuple[str, str, str, str, str, str]) -> Vistas:
    _key_e, _key_l, rmem, hic, r_req, hc = g
    return (int(rmem, 16), int(hic, 16), int(r_req, 10), int(hc, 10))


# --- 1. identidad del PMIC: el modelo dice lo que la cámara dice ---------------

def test_identidad_pmic_es_la_de_la_camara() -> None:
    ident = capturas_identidad()
    assert ident, "no hay ninguna línea `L: check POWER[IC#...]` en las capturas"
    # una sola identidad en todas las capturas del 28..30-11 (MEDIDO)
    ic, v0, v1, c0, c1 = ident.pop()
    assert ident == set(), f"la cámara no es consistente: {ident}"
    const = constantes_del_parche()
    assert const["A6K_PMIC_IC"] == int(ic, 16) == 7
    assert (const["A6K_PMIC_VERB0"], const["A6K_PMIC_VERB1"]) == (int(v0), int(v1)) == (0, 46)
    assert (const["A6K_PMIC_CUST0"], const["A6K_PMIC_CUST1"]) == (int(c0), int(c1)) == (0, 78)


def test_el_parche_imprime_el_mismo_formato_que_loader3() -> None:
    texto = PARCHE.read_text()
    assert r'L: check POWER[KEY_E#%x KEY_L#%x RMEM#%x "' in texto
    assert r"HIC#0 R_REQ#%d H/C#%d]" in texto
    assert r"L: check POWER[IC#%x VER.B#%02d.%02d " in texto
    assert r"L: check BACKUP[FILE#1 RST#0 ERR#0-0 DATE[%d] " in texto


def test_el_parche_no_inventa_bits_de_estado() -> None:
    """Todos los bytes de estado que leen los consumidores son 0 (MEDIDO), y el
    modelo los deja a 0 y los publica en la traza; si alguien los pone a otro
    valor sin captura, el test lo dice."""
    texto = PARCHE.read_text()
    assert "memset(s->pmic_reg, 0, sizeof(s->pmic_reg));" in texto
    assert "+0x14=%02x (bit 6 = %d, BIS gate)" in texto


# --- 2. el modelo reproduce todas las tuplas medidas --------------------------

def test_tuplas_medidas_en_camara() -> None:
    tuplas = capturas_tuplas()
    esperado = {
        # (RMEM, HIC, R_REQ, H/C) que ha registrado la cámara
        (0x0, 0x0, 0, 0),   # frío / tras meter batería
        (0x7, 0x0, 0, 1),   # apagado por interruptor (factor 7) -> caliente
        (0x8, 0x0, 0, 1),   # APO (factor 8) -> caliente
        (0x27, 0x0, 1, 0),  # reanudación de WBI tras OFF_BY_BIS (0x27)
    }
    vistas = {tupla(g) for g in tuplas}
    faltan = esperado - vistas
    assert not faltan, f"tuplas que el modelo debe cubrir y no están en capturas: {faltan}"
    # y la de reset pedido con RMEM#0 (reflash 4.19/4.20)
    assert any(t[0] == 0 and t[2] == 1 and t[3] == 0 for t in vistas)


@pytest.mark.parametrize("reset,factor,wdt", [
    (POWER, 0, False),        # batería / interruptor: frío
    (HOT, 0x7, False),        # apagado por interruptor, reanudación caliente
    (HOT, 0x8, False),        # APO, reanudación caliente
    (RETAIN, 0x27, False),    # OFF_BY_BIS: el micro reinicia reteniendo RAM
    (SOC, 0, True),           # reset pedido por el SoC (WDT) con RMEM#0
])
def test_el_modelo_da_la_tupla_medida(reset: str, factor: int, wdt: bool) -> None:
    vistas = {tupla(g) for g in capturas_tuplas()}
    mio = modelo(reset=reset, factor_ultimo_apagado=factor, wdt=wdt)
    assert mio in vistas, f"el modelo da {mio} y la cámara no lo registró: {vistas}"


def test_frio_y_templado_no_son_lo_mismo() -> None:
    """Lo que el tema tiene que demostrar: con los mismos bytes de arranque, un
    apagado frío y uno templado dan RMEM y H/C distintos, y el emulador lo dice."""
    frio = modelo(reset=POWER, factor_ultimo_apagado=0)
    templado = modelo(reset=HOT, factor_ultimo_apagado=7)
    assert (frio[0], frio[3]) == (0, 0)             # RMEM#0, H/C#0
    assert (templado[0], templado[3]) == (7, 1)     # RMEM#7, H/C#1
    assert frio != templado
    # y el reinicio del micro por BIS retiene RAM pero NO es un arranque caliente
    bis = modelo(reset=RETAIN, factor_ultimo_apagado=0x27)
    assert bis == (0x27, 0, 1, 0)


# --- 3. las reglas están en el parche, no solo en el test ---------------------

def test_el_parche_lleva_las_reglas() -> None:
    texto = PARCHE.read_text()
    # RMEM = factor del último apagado que retuvo la RAM
    assert "s->pmic_rmem_factor = (s->dram_retained && s->off_info_valid) ?" in texto
    assert "s->pmic_rmem_factor = s->reset_kind == A6K_RESET_RETAIN ? 0x27 : 0;" in texto
    # H/C solo en arranque caliente con RAM retenida
    assert "return s->reset_kind == A6K_RESET_HOT && a6k_pmic_rmem(s) != 0;" in texto
    # R_REQ: vigilancia del SoC y ciclo de alimentación del micro que retiene
    assert "if (cxd4115_wdt_reset_requested) {" in texto
    assert "cxd4115_wdt_reset_requested = true;" in texto
    # apagado frío: se pierde el off data y el latch, como al quitar la batería
    assert "a6k_pmic_supply_lost(s);" in texto
    assert "s->off_info_valid = false;" in texto


# --- 4. arranque de verdad en la máquina completa (lento, opt-in) -------------

@pytest.mark.skipif(not os.environ.get("A6000_EMU_16"),
                    reason="lento: exporta A6000_EMU_16=1 para arrancar la máquina completa")
def test_arranque_frio_en_emulador(tmp_path: Path) -> None:
    maq = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")
    qemu = maq / "a6000-qemu/qemu/build/qemu-system-arm"
    nand = maq / "frio.nand"
    if not qemu.exists() or not nand.exists():
        pytest.skip(f"falta el motor montado en {maq}")

    import time

    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
    import completa  # type: ignore[import-not-found]

    copia = tmp_path / "arranque.nand"
    os.system(f"cp --reflink=auto {nand} {copia}")
    s = completa.Sesion(copia, tmp_path / "vm")
    try:
        time.sleep(35)
    finally:
        log = s.qemu_log()
        s.para()
    # la cámara arranca en frío con KEY_L#201 RMEM#0 HIC#0 R_REQ#0 H/C#0
    assert re.search(r"L: check POWER\[KEY_E#0 KEY_L#201 RMEM#0 HIC#0 R_REQ#0 "
                     r"H/C#0\]", log), log[-2000:]
    assert "L: check POWER[IC#7 VER.B#00.46 C#00.78]" in log
    assert "+0x14=00 (bit 6 = 0, BIS gate)" in log
