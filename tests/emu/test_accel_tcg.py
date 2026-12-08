"""`-accel tcg,thread=…` en el arnés: el reparto de hilos del anfitrión es una variable medida.

`run.sh` no pasa `-accel`, así que QEMU arranca TCG en su defecto (`thread=multi`) y la máquina
`sony-a6000` declara `default_cpus = 4`: **cuatro hilos del anfitrión** ejecutan las cuatro vCPU a
la vez.  D-37/EMU-FID-LIRO-OOPS dejó el oops de `liro-kliro_99` reducido a una carrera entre dos
tareas del invitado (el relleno de parámetros del imager y el *callback* de la conversión), y esa
carrera la puede decidir el anfitrión: el mismo invitado con los vCPU de uno en uno
(`thread=single`) es la prueba de si el disparador es el paralelismo de MTTCG o el modelo.

Estas pruebas fijan la palanca: `Sesion(accel="single")` tiene que acabar en un `-accel` real,
`tiempos_arranque` y `arranques_perfil` tienen que poder pasarla, y —lo que importa para no medir
dos veces lo mismo— sin pedirla el arnés **no** añade ningún `-accel` (la línea de órdenes de las
corridas de antes se reproduce igual).

La primera prueba falla antes del cambio (`Sesion` no tenía `accel`).
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import completa


def test_sesion_sabe_pedir_un_reparto_de_hilos_de_tcg():
    firma = inspect.signature(completa.Sesion.__init__)
    assert "accel" in firma.parameters
    assert firma.parameters["accel"].default is None       # sin él, la línea de siempre
    fuente = inspect.getsource(completa.Sesion.__init__)
    assert "accel_tcg(accel)" in fuente                 # el `-accel` sale de la palanca


def test_el_reparto_se_traduce_en_un_accel_de_verdad():
    """`single`/`multi` son los dos valores de QEMU; cualquier otra cosa no se inventa."""
    assert completa.accel_tcg("single") == ("-accel", "tcg,thread=single")
    assert completa.accel_tcg("multi") == ("-accel", "tcg,thread=multi")
    assert completa.accel_tcg(None) == ()              # el defecto de QEMU, sin tocarlo
    assert completa.accel_tcg("") == ()


def test_los_dos_medidores_del_perfil_aceptan_el_reparto():
    for f in (completa.arranques_perfil, completa.tiempos_arranque):
        assert "accel" in inspect.signature(f).parameters, f.__name__
    assert "accel=accel" in inspect.getsource(completa.arranques_perfil)
    assert "accel=accel" in inspect.getsource(completa.tiempos_arranque)


def test_run_sh_no_pasa_accel_y_por_eso_la_palanca_manda():
    """Si `run.sh` algún día pasara `-accel`, el `extra` de la sesión dejaría de ser la verdad."""
    run = completa.E / "run.sh"
    if not run.is_file():
        return                                          # árbol sin montar: nada que comprobar
    assert "-accel" not in run.read_text()
