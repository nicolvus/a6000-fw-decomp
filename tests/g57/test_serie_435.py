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


# --- la palanca en caliente (modelo 207) ------------------------------------------------------------------
# La pregunta que hay que poder responder con la serie: ¿el pulso entra en `pvt_ActionExeCaptureStart`
# (`libObj` 0x67DBF0) y llega a la cueva?  La palanca 207 arma el watchpoint de 199 **en el mismo
# arranque**, buscando la firma de la función en la DDR; su registro se atribuye a cada ventana por la
# línea «== armado en caliente firma=… pa=… ==» que deja el modelo al armarla (D-43aa/D-43w).


def test_la_orden_de_armado_es_la_de_la_propiedad_207():
    v = {"etiqueta": "puerta", "fichero": "/tmp/libObj.so", "off": 0x67DBF0, "tam": 0x40}
    assert serie.orden_arma(v, lecturas=96) == \
        "qom-set /machine watch-calida /tmp/libObj.so:0x67dbf0:0x40:96"


def test_las_ventanas_son_las_de_la_pregunta_y_sus_desplazamientos():
    """Puerta, sitios del disparo, cueva, `InfraInput` y la lectura del pin en `av-cam`."""
    vs = {v["etiqueta"]: v for v in serie.ventanas_arma(Path("/tmp/libObj.so"))}
    assert vs["puerta_0x67dbf0"]["off"] == 0x67DBF0
    assert vs["rama109_0x67dc30"]["off"] == 0x67DC30          # `movw r1,#0x109`, el getter y el `cbz`
    assert vs["rama265_0x67dc70"]["off"] == 0x67DC70          # rechazos 0x16F/0x174 y la lectura de 0x265
    assert vs["sitios_0x67dd50"]["off"] == 0x67DD40          # cubre 0x67DD50 y 0x67DD58
    assert vs["cueva_0x264ed8"]["off"] == serie.CUEVA
    assert vs["infra_0x806b24"]["off"] == 0x806B24           # libObj `InfraInput`, cola 0x7A0020
    assert vs["avcam_pin_0x1e9948"]["off"] == 0x1E9948       # VA 0x4372A758 − 0x43540E10
    assert len(vs) == 7
    assert all(v["tam"] == 0x40 for v in vs.values())


def test_analiza_watch_atribuye_por_la_pa_armada_y_cuenta_las_busquedas():
    """Una lectura con el PC dentro de la ventana es una **búsqueda de instrucción**: la función corrió."""
    texto = (
        "== armado en caliente firma=/l/libObj.so+0x67dbf0 pa=0x8ac26bf0 tam=0x40 lecturas=96 ==\n"
        "12 ms lectura   pa=0x8ac26bf0 tam=4 valor=0x0004e8b0 cpu=2 pc=0x0067dbf0\n"
        "13 ms lectura   pa=0x8ac26bf4 tam=4 valor=0xdeadbeef cpu=2 pc=0x0067dbf4\n"
        "40 ms lectura   pa=0x8ac26c10 tam=4 valor=0x00000000 cpu=2 pc=0x4017a8cc\n"
        "41 ms lectura   pa=0x8ac26c14 tam=4 valor=0x00000000 dispositivo=-1 pc=0x00000000\n"
        "== armado en caliente firma=/l/libObj.so+0x264ed8 pa=0x8c16ded8 tam=0x40 lecturas=96 ==\n"
        "50 ms escritura pa=0x8c16ded8 tam=4 valor=0x00000001 cpu=3 pc=0x00264ed8\n"
    )
    r = serie.analiza_watch(texto, serie.ventanas_arma(Path("/l/libObj.so")))
    p = r["puerta_0x67dbf0"]
    assert p["ventanas"] == [{"pa": 0x8AC26BF0, "tam": 0x40}]
    assert p["lecturas"] == 4 and p["busquedas"] == 2 and p["ejecutada"] is True
    assert p["delta"] == 0x8AC26BF0 - 0x67DBF0          # PA − VA constante dentro de la página
    assert r["cueva_0x264ed8"]["escrituras"] == 1 and r["cueva_0x264ed8"]["busquedas"] == 1
    assert r["cueva_0x264ed8"]["delta"] == 0x8C16DED8 - 0x264ED8   # página de 4 KiB: PA y VA comparten desplazamiento
    assert r["sitios_0x67dd50"]["lecturas"] == 0 and r["sitios_0x67dd50"]["ejecutada"] is False


def test_analiza_watch_sin_copia_residente_lo_dice_y_no_inventa():
    r = serie.analiza_watch("", serie.ventanas_arma(Path("/l/libObj.so")))
    assert all(v["ventanas"] == [] and v["ejecutada"] is False for v in r.values())


def test_la_espera_del_aviso_no_es_muda():
    """D-43q/D-43t: la espera del aviso late (medio disparo), o el invitado se apaga a los ~40 s.

    Medido en `build/emu435/palanca1`: la espera muda dejó el monitor negro 220 s y el `qemu.log`
    acabó en `sub-micro off data: factor 7, next 0x21 (off), warm` (apagado por inactividad).
    """
    fuente = (RAIZ / "scripts/g57/serie_435.py").read_text()
    trozo = fuente[fuente.index("def espera_aviso"):fuente.index("ASISTENTE =")]
    assert 's.tecla("s", 200)' in trozo
    assert "latido: bool = True" in trozo
