"""La serie de Focus Bracket en QEMU (`scripts/g57/serie_435.py`), sin arrancar la máquina.

Lo que se fija aquí es lo que no puede cambiar sin volver a medir:

* la secuencia del asistente de primera vez, tal como se midió tecla a tecla
  (`build/emu435/nav{,2}/nav.json`): si alguien la toca, este test lo dice;
* que la máquina se arranca **con objetivo** (`lens=ekit`): sin él el modelo no tiene objetivo y no
  hay tramas del bus cuerpo→objetivo que contar (`qemu/hw/arm/sony_a6000.c`, el `a6k-lens` solo se
  crea con `lens=ekit`);
* que la celda de la cueva se lee de la RAM por la **firma** de la cueva y por el **patrón**
  `[tomas, N, impactos, fines]`, con un doble de `Sesion` (sin QEMU).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/g57")]

serie = pytest.importorskip("serie_435")


def test_el_asistente_es_la_secuencia_medida():
    """Diez pulsaciones con los milisegundos medidos: Intro necesita 600 ms en este modelo."""
    assert serie.ASISTENTE == (("ret", 600), ("ret", 600), ("down", 300), ("ret", 600), ("up", 300),
                               ("ret", 600), ("down", 300), ("down", 300), ("ret", 600), ("ret", 600))


def test_la_celda_y_la_cueva_son_las_del_parche():
    """La celda que se busca es la del `.bss` y la firma se lee del desplazamiento de la cueva."""
    assert serie.CELDA == 0x10E2C20
    assert serie.CUEVA == 0x264ED8            # `focus_bracket_serie.CAVE`
    assert serie.FIRMA >= 32


def test_la_maquina_lleva_objetivo_y_reloj_persistente():
    """El arranque de la serie pide objetivo y conserva reloj y memoria del sub-micro."""
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    assert "lens=ekit" in fuente
    assert "rtc-persist=" in fuente and "submicro-mem=" in fuente
    assert '"enable=a6k_lens_frame"' in fuente     # la traza que da las tramas 0x1D


class _Doble:
    """`Sesion` mínima: un diccionario de trozos de DDR."""

    def __init__(self, trozos: dict[int, bytes]) -> None:
        self.trozos = trozos
        self.sd = None

    def memoria(self, pa: int, n: int) -> bytes:
        for base, datos in self.trozos.items():
            if base <= pa and pa + n <= base + len(datos):
                return datos[pa - base:pa - base + n]
        raise AssertionError(f"sin datos en {pa:#x} +{n:#x}")


def _diario():
    class D:
        def __init__(self) -> None:
            self.lineas: list[dict] = []

        def __call__(self, **kw):
            self.lineas.append(kw)

    return D()


@pytest.mark.parametrize("celda,esperado", [
    ((0, 3, 1, 3), (0, 3, 1, 3)),      # serie terminada
    ((1, 3, 1, 2), (1, 3, 1, 2)),      # en mitad
])
def test_busca_celda_por_firma_y_por_patron(tmp_path, celda, esperado):
    """Con la cueva en su sitio, la celda se lee en `base + CELDA` y también sale por el patrón."""
    firma = (RAIZ / "build/cfw435/stage/files/lib/libObj.so")
    if not firma.is_file():
        pytest.skip("falta el libObj de la 4.35 (build/cfw435/stage/files)")
    # el trozo tiene que cubrir la cueva y la celda de esa misma copia: la celda está
    # `CELDA - CUEVA` = 0xA5A030 bytes por encima de la cueva (fin del `.bss` del módulo).
    off_cueva = 0x1000
    largo = off_cueva + (serie.CELDA - serie.CUEVA) + 0x1000
    datos = bytearray(largo)
    cueva = firma.read_bytes()[serie.CUEVA:serie.CUEVA + serie.FIRMA]
    base_pa = 0x80000000
    datos[off_cueva:off_cueva + serie.FIRMA] = cueva
    off_celda = off_cueva - serie.CUEVA + serie.CELDA
    datos[off_celda:off_celda + 16] = struct.pack("<4I", *celda)
    doble = _Doble({base_pa: bytes(datos)})
    r = serie.busca_celda(doble, _diario(), desde=base_pa, hasta=base_pa + largo, trozo=largo)
    assert r["copias"], "no encontró la copia por firma"
    copia = r["copias"][0]
    assert copia["pa_cueva"] == base_pa + off_cueva
    assert (copia["tomas"], copia["n"], copia["impactos"], copia["fines"]) == esperado
    assert copia["parece_celda"] is True
    assert any(tuple(p[k] for k in ("tomas", "n", "impactos", "fines")) == esperado
               for p in r["patron"])


def test_busca_celda_no_inventa_celdas():
    """Sin la firma no hay copias; el patrón solo cuenta lo que cumple las condiciones."""
    doble = _Doble({0x80000000: bytes(0x4000)})
    r = serie.busca_celda(doble, _diario(), desde=0x80000000, hasta=0x80004000, trozo=0x4000)
    assert r == {"copias": [], "patron": []}
