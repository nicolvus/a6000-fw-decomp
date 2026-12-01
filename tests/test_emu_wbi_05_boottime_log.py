"""Tema 05 (EMU-WBI-100): el parche 15-upm-boot-factor.patch — traza del anillo de boottime.

Comprueba que el parche está, que describe lo que dice (interruptor `A6K_BOOTTIME_LOG` y el sondeo
del anillo 0x20000@0x834C0000) y que aplica limpio sobre el árbol de QEMU del arnés cuando está montado.
"""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARCHE = ROOT / "scripts/emu/maquina/15-upm-boot-factor.patch"
MAQ = Path(os.environ.get("A6000_COMPLETO") or
           Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "a6000-emu/completo") / "a6000-qemu"
SONY = "qemu/hw/arm/sony_a6000.c"


def test_el_parche_existe_y_es_solo_lectura_del_anfitrion():
    texto = PARCHE.read_text()
    assert "--- a/" + SONY in texto and "+++ b/" + SONY in texto
    assert "A6K_BOOTTIME_LOG" in texto                    # interruptor del anfitrión
    assert "0x834C0000" in texto and "0x20000" in texto  # el anillo que cabecea la cmdline
    assert "address_space_read" in texto                 # solo lee
    assert "address_space_write" not in texto            # nunca escribe en el invitado
    assert "a6k_boottime_poll" in texto


def test_el_parche_aplica_limpio_sobre_el_arbol_del_arnes():
    if not (MAQ / SONY).is_file():
        return                                            # sin árbol montado: nada que comprobar
    r = subprocess.run(["patch", "-p1", "--dry-run", "--forward", "-s"],
                       check=False, cwd=MAQ, stdin=PARCHE.open(), capture_output=True, text=True)
    if r.returncode == 0:
        return
    # ya aplicado (el árbol puede venir de otra sesión): el inverso tiene que aplicar
    rev = subprocess.run(["patch", "-p1", "--dry-run", "-R", "-s"],
                         check=False, cwd=MAQ, stdin=PARCHE.open(), capture_output=True, text=True)
    assert rev.returncode == 0, f"no aplica ni al revés:\n{r.stdout}\n{r.stderr}"
