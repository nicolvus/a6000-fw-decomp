"""El inventario de MMIO sin modelar es completo y dice quién lee (D-06, parche 195).

Medido el 08-12-2026 con la pila hasta `194` y el perfil «cámara en uso»: el invitado hace 171 697
accesos sin decodificar sólo en el arranque (2 453 direcciones+operación distintas), 418 754 en la UI y
301 533 en la foto, y la traza de `estricto=trampa,trazas=…` sólo dejaba **135 líneas** porque las tablas
del instrumento estaban topadas (64 parejas (pa,pc) en la trampa y 32 por registro-basura).  Sin el
lector no se puede cerrar la ficha.  Este test vigila el instrumento, no la máquina: el parche 195 no
cambia nada de lo que ve el invitado.
"""
from __future__ import annotations

from pathlib import Path

MAQ = Path(__file__).resolve().parents[2] / "scripts/emu/maquina"
PARCHE = MAQ / "195-mmio-inventario.patch"


def _orden() -> list[str]:
    return [x.strip() for x in (MAQ / "orden.txt").read_text().splitlines()
            if x.strip() and not x.startswith("#")]


def test_el_parche_esta_en_la_pila_detras_de_194():
    assert PARCHE.is_file(), PARCHE
    orden = _orden()
    assert PARCHE.name in orden
    assert orden.index("194-snapshot-dispositivos.patch") < orden.index(PARCHE.name)


def test_las_tablas_del_instrumento_no_topan_el_inventario():
    """Con 64 y 32 parejas se perdían las direcciones que llegan después del arranque."""
    texto = PARCHE.read_text()
    assert "vig_top[4096]" in texto, "el registro-basura tiene que caber un arranque entero"
    assert "trampa_top[512]" in texto
    assert "#define RF_VIG_TOPE 1" in texto and "#define A6K_TRAMPA_TOPE 1" in texto
    anadidas = [ln for ln in texto.splitlines() if ln.startswith("+")]
    assert not any("% 4096 == 0" in ln for ln in anadidas), "una de cada 4096 no es un inventario"


def test_el_nombre_del_evento_y_su_formato_no_cambian():
    """Las evidencias anteriores (`runs/d06-*`) se leen con la misma línea."""
    texto = PARCHE.read_text()
    assert "ev=mmio_sin_mapear" not in texto      # el parche no toca la línea, sólo el tope
    assert "a6k_traza(\"mmio_sin_mapear\"" in texto


def test_el_inventario_es_solo_observacion():
    """Sin `estricto` no se crea ni la trampa ni el `vigila`: el invitado no puede notarlo."""
    texto = PARCHE.read_text()
    assert "estricto_modo != A6K_ESTRICTO_NO" not in texto
    assert "a6k_regfile_vigila = true" not in texto
