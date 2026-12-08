"""Una fila de `DIVERGENCIAS.md`, un solo estado.

El registro tenía filas con dos estados a la vez: `D-37` decía «CERRADA» en la descripción y
`ABIERTA` en la columna, `D-18` decía «NO_DIVERGENCIA / CERRADA», `D-34` «CAUSA CERRADA, VALOR
PROVISIONAL» y `D-29` «CERRADA» mientras su pantalla negra tras la foto seguía sin medir. Una
fila con dos estados no se puede auditar: el lector no sabe si la divergencia está viva.

Estados válidos (los del encabezado del registro): `ABIERTA`, `ACOTADA`, `CERRADA`,
`NO_DIVERGENCIA`. La regla que se vigila aquí:

* la tabla tiene 7 columnas en todas las filas (un `|` suelto dentro de una celda rompe el registro);
* la columna **Estado** lleva exactamente uno de los cuatro;
* si la descripción empieza por un estado en negrita, es el mismo que el de la columna.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
REGISTRO = RAIZ / "docs/emu/DIVERGENCIAS.md"

ESTADOS = ("ABIERTA", "ACOTADA", "CERRADA", "NO_DIVERGENCIA")
_INICIO = re.compile(r"^\*\*(" + "|".join(ESTADOS) + r")\b")


def _filas() -> list[tuple[str, list[str]]]:
    filas = []
    for linea in REGISTRO.read_text(encoding="utf-8").splitlines():
        if not linea.startswith("| D-"):
            continue
        # los `|` dentro de un tramo de código van escapados (`\|`): no separan celdas
        celdas = [c.strip() for c in re.split(r"(?<!\\)\|", linea.strip().strip("|"))]
        filas.append((celdas[0], celdas))
    return filas


def _estados(celda: str) -> list[str]:
    return [e for e in ESTADOS if re.search(r"\b" + e + r"\b", celda)]


def test_cada_fila_tiene_un_solo_estado() -> None:
    filas = _filas()
    assert len(filas) > 30, f"la tabla tiene {len(filas)} filas: ¿se ha roto el formato?"
    malas = []
    for ident, celdas in filas:
        assert len(celdas) == 7, f"{ident}: {len(celdas)} columnas, se esperaban 7"
        estados = _estados(celdas[-1])
        if len(estados) != 1:
            malas.append(f"{ident}: {estados or 'ninguno'} en «{celdas[-1][:80]}»")
    assert not malas, "filas con estado ambiguo:\n  " + "\n  ".join(malas)


def test_la_descripcion_no_contradice_la_columna() -> None:
    malas = []
    for ident, celdas in filas_or_fail():
        m = _INICIO.match(celdas[2])
        if m and m.group(1) not in _estados(celdas[-1]):
            malas.append(f"{ident}: descripción «{m.group(1)}», columna «{celdas[-1][:60]}»")
    assert not malas, "descripción y estado no coinciden:\n  " + "\n  ".join(malas)


def filas_or_fail() -> list[tuple[str, list[str]]]:
    filas = _filas()
    assert filas, "no se ha leído ninguna fila"
    return filas
