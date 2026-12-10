"""`cmdline_maquina()`: la línea de órdenes del modelo, para poder depurar el suspenso.

El núcleo de la cámara corta el registro en `Suspending console(s)` salvo que su línea de órdenes
traiga `no_console_suspend`; con el token, la cadena `UDIF: suspend start/end: <dispositivo>` entera
sale en el anillo y se puede ver **cuál** falla (D-17). `Sesion(cmdline_extra="no_console_suspend")`
lo hace sin tocar el modelo, pero necesita la línea de órdenes completa: esta prueba fija que se lee
bien de la fuente, que es la parte que se puede romper sin que nadie se entere.
"""
from __future__ import annotations

import pytest

pytest.importorskip("completa")


def test_la_cmdline_del_modelo_lleva_las_palabras_que_el_nucleo_necesita():
    import completa as C

    cmd = C.cmdline_maquina()
    assert "pm.sus_error=0x80021060" in cmd          # donde el núcleo marca el error de suspensión
    assert "pm.resume=0x80021054" in cmd
    assert "console=" in cmd
    assert "\n" not in cmd and cmd.count("  ") == 0


def test_no_se_cuela_el_punto_y_coma_del_fuente():
    """El trozo se corta en el `;` de la declaración: si no, se colaría código C como si fuera cmdline."""
    import completa as C

    assert "static" not in C.cmdline_maquina()
    assert ";" not in C.cmdline_maquina()
