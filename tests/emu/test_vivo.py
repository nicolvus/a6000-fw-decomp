"""SA-0 — prueba viva del arnés: un QEMU de verdad, ~10 min.

No entra en la suite normal (cada arranque son ~150 s y 1 GiB de RAM); se lanza a mano:

```bash
A6000_EMU=1 pytest tests/emu/test_vivo.py -q
```

Comprueba lo que solo se puede ver con la cámara emulada: `bloqueo()` + `Camara` + `listo()`,
la navegación al menú Film con el valor en el Backup, la foto en la SD y Fn sin reinicio. Es la
misma prueba que `build/emu425/prueba_film.py` (aquí, con su PASS como aserción).
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("A6000_EMU") != "1",
    reason="prueba viva con QEMU (~10 min, 1 GiB): exporta A6000_EMU=1 para lanzarla")


def test_film_fn_y_foto_en_la_maquina_completa(tmp_path: Path) -> None:
    import prueba_film

    res = prueba_film.main(tmp_path / "film", con_sd=True, lente=False, fn=True)
    assert (tmp_path / "film" / "resultado.json").is_file()
    assert res["PASS"], res["comprobaciones"]


def test_el_aviso_de_fecha_se_cierra_con_menu_y_deja_navegar(tmp_path: Path) -> None:
    """SA-1b: en el aviso «Configuración área / Fecha/Hora», MENU hace de «Cancelar».

    Cerrarlo con «abajo» + «Intro» **entra** en «Ajuste fecha/hora» (sin Cancelar, donde «abajo» mueve la
    hora y la región) y el menú deja de navegar porque las teclas editan la fecha. Aquí se comprueba en
    la máquina completa: tras `listo()` no queda ni el aviso ni el ajuste, se pulsó «m», y el menú abre
    con renglones de verdad.
    """
    import camara as C
    import harness

    with harness.bloqueo(), harness.Camara(tmp_path / "aviso", lente=None) as c:
        teclas: list[str] = []
        original = c.sesion.tecla
        c.sesion.tecla = lambda k, ms=300: (teclas.append(k), original(k, ms))[1]
        c.listo()
        assert c.pantalla_ok is True, c.pantalla_final
        assert C.pagina_fecha(c.pantalla_final) is False, c.pantalla_final
        assert C.aviso_fecha(c.pantalla_final) is False, c.pantalla_final
        if c.avisos_fecha:                           # salió el aviso: se cerró con MENU
            assert "m" in teclas, teclas
        c.abre_menu()
        assert c.renglones(), "el menú no abre con renglones después de listo()"
        c.tecla("m")
