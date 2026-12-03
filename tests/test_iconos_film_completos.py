"""Cada entrada de Film (Off + looks de `film_userland.orden`) tiene su icono; sin esto la lista de 42 filas indexa fuera de rango."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut"), str(ROOT / "scripts")]
import film_userland as FU
import iconos_film as I


def test_un_icono_por_entrada_de_film_y_abreviaturas_distintas():
    n = 1 + len(FU.orden())
    assert len(I.ABREV) == n == 1 + sum(len(x) for _, x in FU.FILAS)
    assert len(set(I.ABREV)) == n
    assert all((I.DIR / f"film_{k:02d}.png").is_file() for k in range(n))
    assert len(I.carga()[0]) == n
