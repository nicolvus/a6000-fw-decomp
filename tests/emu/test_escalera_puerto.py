"""Dos escaleras a la vez no pueden compartir el puerto del cable USB virtual (D-35).

El modelo escucha el cable en `usb-socket=127.0.0.1:PUERTO` y `pmca-console.py` se conecta a ese
puerto; el puerto estaba fijo en 7643, así que **dos corridas en paralelo no pueden funcionar**: la
segunda máquina no consigue su cable y la corrida muere sin sellar (medido el 08-12 lanzando las ocho
escaleras de dos en dos: la primera tanda perdió una corrida nada más arrancar, con el `vm/qemu.log`
cortado en el `power-on`).

`completa.escalera` elige un puerto libre si no se le pasa uno, y `--puerto` queda para forzarlo.
"""
from __future__ import annotations

import socket
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

import completa as K


def test_puerto_libre_se_puede_abrir():
    puerto = K.puerto_libre()
    assert isinstance(puerto, int) and 1024 < puerto < 65536
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", puerto))       # nadie lo ocupa
    finally:
        s.close()


def test_dos_puertos_libres_no_son_el_mismo_siempre():
    """No se garantiza que difieran, pero el reparto no puede ser una constante."""
    assert len({K.puerto_libre() for _ in range(5)}) > 1


def test_escalera_no_comparte_puerto():
    """`escalera` pide un puerto libre cuando no se le pasa uno, y el CLI deja forzarlo."""
    fuente = (RAIZ / "scripts/emu/completa.py").read_text(encoding="utf-8")
    assert "puerto or puerto_libre()" in fuente
    assert 'a.add_argument("--puerto"' in fuente
    assert "puerto: int | None = None" in fuente
