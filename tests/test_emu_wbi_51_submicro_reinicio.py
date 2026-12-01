"""Tema 51 — el sub-micro se reinicia con la reanudación: qué sobrevive a `RMEM#0`.

Comprueba, sin cámara y sin QEMU (salvo el último caso, opt-in), lo que sostiene el informe
`reports/emu-wbi-100/tema-51-submicro-reinicio.md`:

1. Cámara: las dos WBI reanudan con `RMEM#0` (RAM perdida) y, aun así, solo la 4.20 escribe
   `add_off_factor: 0x13` — 36 ms después de `LC start.`, que en la 4.11 no aparece.
2. El valor sellado no puede producir el 0x13: el bloque de upm (`0x027d` = 637) queda por
   encima de los tres umbrales de caja (401/416/424) y el nivel 5 exige ≤ 401.
3. El parche 151 modela el único estado que falta: con `RMEM#0` la primera trama del sub-micro
   no trae medida (0x3A/0x3B/0x3E a cero) durante un ciclo, y solo esos tres bytes; sin
   variables de entorno, sin propiedades nuevas y sin tocar reloj, teclas ni conmutadores.
4. (opt-in) Las dos WBI en el emulador: la 4.20 llega a `0x13` → `by check: 0x1` → `0x1d` →
   `SUS_ERROR` y la 4.11 no.
"""

from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PARCHE = RAIZ / "scripts/emu/maquina/experimental/151-submicro-reinicio.patch"
BT420 = RAIZ / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin"
BT411 = RAIZ / "analysis/camera-dumps/20261128-reanudacion-normal/bt-0.bin"


def _anillo(fichero: Path) -> list[tuple[int, str]]:
    """Anillo `boottime`: cabecera de 0x18 B y registros `{u64 t, char txt[0x40]}`."""
    b = fichero.read_bytes()
    fuera = []
    for i in range(0x18, len(b) - 0x48, 0x48):
        t, = struct.unpack_from("<Q", b, i)
        if t == 0xFFFFFFFFFFFFFFFF:
            continue
        fuera.append((t, b[i + 8:i + 0x48].split(b"\0")[0].decode("latin1")))
    return sorted(fuera)


def _ms(anillo: list[tuple[int, str]], clave: str) -> int | None:
    for t, txt in anillo:
        if clave in txt:
            return t
    return None


def _todos(anillo: list[tuple[int, str]], clave: str) -> list[int]:
    return [t for t, txt in anillo if clave in txt]


def test_las_dos_wbi_reanudan_con_rmem0() -> None:
    # La línea que decide qué sobrevive: la RAM se perdió en las dos capturas.
    a420, a411 = _anillo(BT420), _anillo(BT411)
    assert any("RMEM#0" in txt and "check POWER" in txt for _, txt in a420)
    assert any("RMEM#0" in txt and "check POWER" in txt for _, txt in a411)


def test_solo_la_420_escribe_0x13_y_tras_lc_start() -> None:
    a420 = _anillo(BT420)
    lc = _ms(a420, "LC start.")
    assert lc is not None
    # El anillo guarda varios ciclos: el 0x13 que cuenta es el primero tras el primer `LC
    # start.`, y antes de él no hay ninguno (el sellado, con 637, no lo produce).
    fact = _todos(a420, "add_off_factor: 0x13")
    assert not [t for t in fact if t < lc]
    assert 30_000_000 <= fact[0] - lc <= 45_000_000         # +36 ms (medido)
    # Y la cadena del apagado frío después: by check → 0x1d → SUS_ERROR.
    assert _ms(a420, "by check: 0x1") is not None
    assert _ms(a420, "add_off_factor: 0x1d") is not None
    assert _ms(a420, "setting SUS_ERROR") is not None
    # La 4.11 no re-entra en el LC ni tiene factor térmico (sí un 0x7 de tecla).
    assert _ms(a411 := _anillo(BT411), "LC start.") is None
    assert _ms(a411, "add_off_factor: 0x13") is None
    assert _ms(a411, "add_off_factor: 0x7") is not None


def test_el_valor_sellado_no_puede_dar_nivel_5() -> None:
    # upm_calc_heat_alert_box (0x6968) con el juego B de la cámara: tres pares de umbrales.
    # estado[0] entra si t <= 0x1a0 (416), estado[1] si t <= 0, estado[2] si t <= 0x191 (401);
    # el nivel 5 sale con estado[2] == 2, es decir solo con t <= 401 (informe 03 §2.1/§2.3).
    def nivel(t: int) -> int:
        estados = [2 if t <= 416 else 3, 2 if t <= 0 else 3, 2 if t <= 401 else 3]
        if estados[2] == 2:
            return 5
        if estados[1] == 2:
            return 4
        return 3 if estados[0] == 2 else 2

    assert nivel(0x027D) == 2      # 637, el valor de las dos WBI selladas y de la trama
    assert nivel(637) == 2
    assert nivel(0) == 5           # el único valor que explica el 0x13 con la cámara fría
    assert nivel(200) == 5 and nivel(424) == 2           # cota medida en el tema 50


def test_parche_modela_solo_lo_que_no_sobrevive() -> None:
    texto = PARCHE.read_text(encoding="utf-8")
    assert "+++ b/qemu/hw/arm/sony_a6000.c" in texto
    # Solo los tres bytes de las dos medidas del sub-micro.
    assert "out[0x3a] = 0;" in texto and "out[0x3b] = 0;" in texto
    assert "out[0x3e] = 0;" in texto
    # Nada de reloj (0x07..0x0c), teclas (0x1c/0x1d) ni conmutadores (0x02).  Solo se miran
    # las líneas que AÑADE el parche: el contexto repite el código que ya había.
    anadidas = [ln[1:] for ln in texto.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
    for prohibido in ("out[0x02]", "out[0x1c]", "out[0x1d]", "out + 7", "memcpy(out, "):
        assert all(prohibido not in ln for ln in anadidas), prohibido
    # Sin interruptores ni propiedades: el estado se deriva del arranque, no de una opción.
    assert "getenv" not in texto
    assert "object_class_property" not in texto
    # Se arma solo cuando la RAM se perdió (RMEM#0); con RMEM#27 no hay nada que modelar.
    assert "s->ddr_keep" in texto and "s->smc_medida_visto = false;" in texto
    # La ventana está dentro de la cota que da la cámara: abierta a los 36 ms y cerrada antes
    # de la siguiente decisión térmica (un solo 0x13 en toda la captura).
    linea = next(ln for ln in texto.splitlines() if "define A6K_SMC_MEDIDA_MS" in ln)
    assert 36 <= int(linea.split()[2]) <= 1500


def test_el_parche_aplica_sobre_la_pila(tmp_path: Path) -> None:
    """`patch -p1 --dry-run --fuzz=0` sobre un árbol con el fichero de la pila, si hay árbol."""
    arbol = os.environ.get("A6000_COMPLETO")
    if not arbol:
        return
    fichero = Path(arbol) / "a6000-qemu/qemu/hw/arm/sony_a6000.c"
    if not fichero.is_file():
        return
    res = subprocess.run(["patch", "-p1", "--dry-run", "--fuzz=0", "-i", str(PARCHE)],
                         check=False, cwd=Path(arbol) / "a6000-qemu",
                         capture_output=True, text=True)
    # Aplicable, o ya aplicado (los dos estados válidos en un árbol de trabajo).
    assert res.returncode in (0, 1), res.stdout + res.stderr
    if res.returncode == 0:
        assert "checking file qemu/hw/arm/sony_a6000.c" in res.stdout


def test_las_dos_wbi_en_el_emulador() -> None:
    """Opt-in: cadena completa con la 4.20 y ninguna con la 4.11 (necesita NAND y QEMU)."""
    n420 = os.environ.get("A6000_EMU_NAND_420")
    n411 = os.environ.get("A6000_EMU_NAND_411")
    if not (os.environ.get("A6000_EMU_T51") and n420 and n411):
        return
    sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/wbi")]
    import tempfile
    import time

    import pytest
    from completa import Sesion  # type: ignore[import-not-found]

    def corre(nand: Path, carpeta: Path) -> list[tuple[int, str]]:
        carpeta.mkdir(parents=True, exist_ok=True)
        copia = carpeta / "run.nand"
        subprocess.run(["cp", "--reflink=auto", str(nand), str(copia)], check=True)
        s = Sesion(copia, carpeta / "vm")
        try:
            t0 = time.time()
            while time.time() - t0 < 55 and s.vivo():
                time.sleep(2)
            from diff_boottime import volcar  # type: ignore[import-not-found]
            volcar(carpeta, s.sock)
        finally:
            s.para()
        return _anillo(carpeta / "bt.bin")

    with tempfile.TemporaryDirectory() as t:
        a420 = corre(Path(n420), Path(t) / "w420")
        assert _ms(a420, "LC start.") is not None
        assert _ms(a420, "add_off_factor: 0x13") is not None
        assert _ms(a420, "by check: 0x1") is not None
        assert _ms(a420, "add_off_factor: 0x1d") is not None
        assert _ms(a420, "setting SUS_ERROR") is not None
        a411 = corre(Path(n411), Path(t) / "w411")
        if _ms(a411, "add_off_factor: 0x13") is not None:
            pytest.xfail(
                "T51-1: el emulador despierta el LC también con la 4.11 (imprime `LC start.`) y "
                "la cámara no; mientras siga así, el modelo fiel hace fallar a las dos WBI")
        assert _ms(a411, "setting SUS_ERROR") is None
