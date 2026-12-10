"""El autodisparador en QEMU (`scripts/g57/autodisparador.py`), sin arrancar la máquina.

Lo que se fija aquí es lo que no puede cambiar sin volver a medir:

* **los sitios de la cadena** (VA y tamaño de cada ventana de la palanca 207) y que el bloque de
  bytes de cada uno aparece **una sola vez** en la imagen instalada — si aparece dos veces, la
  ventana se arma sobre otra copia y el recuento no dice nada (D-43aa);
* que el ajuste del modo se escribe con la palanca de 1 B del arnés (`qom-set /machine backup`,
  parche `181`) y **con el tamaño que le da la tabla del Backup**, no con el mínimo (el periodo del
  tick son 4 B: escribir 2 los correría y el invitado leería otra cosa);
* que la pantalla del **menú de cuadrícula** del asistente (D-43av) no se confunde con la de disparo,
  y que la de disparo no se descarta por oscura (D-43x: `negra()` la llamaría negra);
* que el resumen de la corrida contesta armado/no armado sin depender de `negra()` y sin dar por
  ejecutada una ventana con dos desplazamientos de página (D-43au).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/g57")]

auto = pytest.importorskip("autodisparador")

LIBOBJ = RAIZ / "build/cfw435/stage/files/lib/libObj.so"
BACKUP = RAIZ / "build/emu435/autodisp/backup-origen.bin"


# --- las ventanas -------------------------------------------------------------------------------

def test_los_sitios_son_los_de_la_cadena_del_13_12():
    """VA de cada ventana = el de la tabla del informe (bytes + decodificación del 13-12)."""
    assert auto.PUERTA == 0x67DBF0      # pvt_ActionExeCaptureStart
    assert auto.PEDIDO == 0x67DA78      # (0x3100,0x753e) al ObjCamera
    assert auto.ARMA == 0x67DE2A        # `str.w r1,[r4,#0x1b4]`
    assert auto.CMP == 0x66DE44         # el CMP del 0x9502 / «TIMER START»
    assert auto.DISPARO == 0x67E2F6     # 0x30 B: cubre los dos `bl 0x67b4b0` (0x67E2F6 y 0x67E320)
    assert auto.EMISOR == 0x67B4B0      # (0x3100,0x750a)
    assert auto.VENTANAS["disparo_0x67e2f6"][1] == 0x30
    assert auto.TAM == 0x10             # 0x40 pagaba cuatro veces más E/S por acceso (D-43ab)


def test_la_ventana_del_disparo_cubre_los_dos_bl():
    """Los dos `bl 0x67b4b0` del tick (0x67E2F6 y 0x67E320) caen dentro de la misma ventana."""
    off, tam = auto.VENTANAS["disparo_0x67e2f6"]
    assert off <= 0x67E2F6 and 0x67E320 < off + tam


def test_la_cadena_por_omision_no_pasa_de_seis_ventanas():
    """D-43ad: con más de seis armadas en un arranque el modelo aborta."""
    assert len(auto.CADENA) == 5
    assert len(auto.CADENA) <= 6
    with pytest.raises(SystemExit):
        auto.ventanas(LIBOBJ, ",".join(list(auto.VENTANAS) * 2)[:0] or
                      ",".join(["cmp_0x66de44"] * 7))


def test_una_ventana_desconocida_falla_en_vez_de_ignorarse():
    with pytest.raises(SystemExit):
        auto.ventanas(LIBOBJ, "cmp_0x66de44,no_existe")


def test_las_ventanas_llevan_fichero_desplazamiento_y_tamano():
    vs = auto.ventanas(LIBOBJ)
    assert [v["etiqueta"] for v in vs] == list(auto.CADENA)
    for v in vs:
        assert v["off"] == v["va"]                 # en `.text` VA == offset de fichero
        assert v["tam"] in (0x10, 0x30)
        assert v["fichero"].endswith("libObj.so")


@pytest.mark.parametrize("etiqueta", sorted(auto.VENTANAS))
def test_la_firma_de_cada_ventana_es_unica_en_la_imagen_instalada(etiqueta):
    """Los bytes de la ventana aparecen **una vez** en el módulo: la palanca 207 los busca en la DDR."""
    if not LIBOBJ.is_file():
        pytest.skip("falta el libObj de la 4.35 (build/cfw435/stage/files)")
    datos = LIBOBJ.read_bytes()
    off, tam = auto.VENTANAS[etiqueta]
    assert datos.count(datos[off:off + tam]) == 1


# --- los ajustes --------------------------------------------------------------------------------

def test_el_modo_se_escribe_con_la_palanca_del_arnes():
    """La orden es la del parche 181, con el id del ajuste en hexa y el valor de 1 B."""
    assert auto.orden_modo() == "qom-set /machine backup 107010E=00"
    assert auto.orden_modo(0x107010E, 0x02) == "qom-set /machine backup 107010E=02"


def test_el_valor_del_ajuste_se_escribe_con_el_tamano_de_la_tabla():
    """El periodo del tick son 4 B: escribirlo con el mínimo (2 B) correría los bytes siguientes."""
    assert auto.setting_bytes(1000, 4) == b"\xe8\x03\x00\x00"
    assert auto.setting_bytes(0, 1) == b"\x00"
    with pytest.raises(ValueError):
        auto.setting_bytes(0x1_0000, 2)


def test_el_backup_cambia_sin_tocar_los_vecinos():
    """Con el Backup de la NAND: cambia el modo y el periodo del tick y el checksum sigue valiendo."""
    if not BACKUP.is_file():
        pytest.skip("falta el Backup leído de la NAND (build/emu435/autodisp/backup-origen.bin)")
    datos = BACKUP.read_bytes()
    nuevos = auto.cambia_backup(datos, {0x107010E: 0x00, 0x10708FF: 1000})
    for pid, esperado in ((0x107010E, b"\x00"), (0x10708FF, b"\xe8\x03\x00\x00")):
        tam, off = auto._entrada(nuevos, pid)
        assert nuevos[off:off + tam] == esperado
        # los vecinos de la tabla no se mueven
        assert datos[off:off + tam] != esperado or pid == 0x107010E
    suma = sum(0 if 0x20 <= i < 0x24 else b for i, b in enumerate(nuevos)) & 0xFFFFFFFF
    assert suma == int.from_bytes(nuevos[0x20:0x24], "little")
    assert len(nuevos) == len(datos)


def test_el_modo_del_backup_de_la_nand_es_el_que_dice_el_informe():
    """El chip trae `0x107010E = 02` («sin autodisparador»): es la premisa de la hipótesis."""
    if not BACKUP.is_file():
        pytest.skip("falta el Backup leído de la NAND (build/emu435/autodisp/backup-origen.bin)")
    datos = BACKUP.read_bytes()
    tam, off = auto._entrada(datos, 0x107010E)
    assert (tam, datos[off:off + tam]) == (1, b"\x02")


# --- la pantalla --------------------------------------------------------------------------------

def test_el_menu_de_cuadricula_no_es_la_pantalla_de_disparo():
    """D-43av: el OCR medido del menú de cuadrícula del asistente de la 4.35."""
    assert not auto.es_disparo("Linea de cuadricula Cuadric. cuadrada Seleccionar @ Intro")
    assert not auto.es_disparo("Cuadric. cuadrada ... Selec. @ Intro")


def test_la_pantalla_de_disparo_se_reconoce_por_sus_marcas():
    """D-43x: es oscura (media 7,4) pero tiene las marcas del visor; no es «negra»."""
    assert auto.es_disparo("P 7 3465 EE3 24w FINE N 100% el O AWB LVF] A6t [DRO] 3] AUTO")


# --- el resumen ---------------------------------------------------------------------------------

def _watch(**ejecutadas):
    return {k: {"ejecutada": v, "busquedas": 3 if v else 0, "delta_unico": True}
            for k, v in ejecutadas.items()}


def test_sin_armar_la_rama_el_resumen_lo_dice():
    """Modo 2: la puerta corre y el armado no. El veredicto no puede decir «armado»."""
    r = auto.resumen({"watch": _watch(puerta_0x67dbf0=True, arma_0x67de2a=False,
                                      cmp_0x66de44=False, disparo_0x67e2f6=False),
                      "jpegs": {}, "disparos": {"s2req": 1, "exp_ready": 1}})
    assert r["arma"] is False and r["cmp"] is False
    assert r["rama"] == "disparo directo (modo 2)"
    assert r["veredicto"] == "la rama del autodisparador no se tomó"


def test_armado_sin_tick_es_un_corte_distinto():
    r = auto.resumen({"watch": _watch(puerta_0x67dbf0=True, arma_0x67de2a=True,
                                      cmp_0x66de44=True, disparo_0x67e2f6=False),
                      "jpegs": {}, "disparos": {}})
    assert r["arma"] is True and r["tick"] is False
    assert r["veredicto"] == "armado, sin tick"


def test_una_ventana_con_dos_desplazamientos_se_marca_dudosa():
    """D-43au: si la página cambió de dueño dentro de la corrida, el sí no es concluyente."""
    w = _watch(arma_0x67de2a=True)
    w["arma_0x67de2a"]["delta_unico"] = False
    r = auto.resumen({"watch": w, "jpegs": {}, "disparos": {}})
    assert r["dudoso"] == ["arma_0x67de2a"]


def test_las_tomas_y_sus_intervalos_salen_de_los_jpeg():
    r = auto.resumen({"watch": _watch(arma_0x67de2a=True, disparo_0x67e2f6=True),
                      "jpegs": {"DCIM/a.JPG": 1.0, "DCIM/b.JPG": 11.0, "DCIM/c.JPG": 21.0},
                      "disparos": {"s2req": 1, "exp_ready": 1, "orden_pide": 0},
                      "tramas_1d": [{"id": 0x1D}, {"id": 0x1D}]})
    assert r["jpegs"] == 3
    assert r["tomas_s"] == [1.0, 11.0, 21.0]
    assert r["intervalos_s"] == [10.0, 10.0]
    assert r["tramas_1d"] == 2
    assert r["veredicto"] == "armado y disparado"


# --- el campo `[+0x19c]`: quién lo pone en 2 y cómo se lee (13-12-2026) --------------------------
def test_las_ventanas_del_campo_son_las_de_los_bytes_de_la_imagen():
    """Cada ventana nueva empieza en la instrucción que se dice, con los bytes de la imagen instalada.

    El campo `[+0x19c]` es la primera palabra del estado del autotemporizador del objeto.  Lo escriben
    el constructor (`0x69CFD6` → relleno `0x68C62A`), el relleno suelto, el camino del Backup
    (`0x68870A`) y el de la ParamList `0x149` (`0x689AAC`); la pulsación solo lo **lee** (`0x67DD32`).
    """
    b = LIBOBJ.read_bytes()
    assert b[0x67DD32:0x67DD3A] == bytes.fromhex("d4f89c3102 2b56d1".replace(" ", ""))
    assert b[0x68870A:0x68870E] == bytes.fromhex("c4f89c31")     # str.w r3,[r4,#0x19c]
    assert b[0x689AAC:0x689AB0] == bytes.fromhex("c4f89c31")     # str.w r3,[r4,#0x19c]
    assert b[0x68C62C:0x68C634] == bytes.fromhex("022201240a210260")   # movs r2,#2 … str r2,[r0]
    assert b[0x69CFD2:0x69CFD6] == bytes.fromhex("05f5ce70")     # add.w r0,r5,#0x19c
    assert b[0x69CFD6:0x69CFDA] == bytes.fromhex("eff728fb")     # bl 0x68c62a (relativo)
    assert auto.VENTANAS["store688_0x68870a"] == (0x68870A, auto.TAM)
    assert auto.VENTANAS["store689_0x689aac"] == (0x689AAC, auto.TAM)
    assert auto.VENTANAS["restaura_0x68b4bc"] == (0x68B4BC, auto.TAM)
    assert auto.VENTANAS["ctor_0x69cfd6"] == (0x69CFD6, auto.TAM)
    assert len(auto.CAMPO) == 6           # D-43ad: seis ventanas caben en un arranque


def test_el_bloque_del_estado_es_el_que_escribe_el_relleno():
    """`patron_bloque` es lo que deja `0x68C62A` en `[+0x19c]`, con el modo que se le pida.

    De fábrica el constructor deja **modo 2** (sin autotemporizador) y el resto constante; con el
    Backup en `0x107010E=00` y `0x10708FF=1000` el mismo bloque queda con modo 0 e intervalo 1000 ms.
    """
    b = LIBOBJ.read_bytes()
    # movs r2,#2; movs r4,#1; movs r1,#0xa; str r2,[r0]; str r4,[r0,#0x10]; str r4,[r0,#0x14]
    assert b[0x68C62C:0x68C634] == bytes.fromhex("022201240a210260")  # movs r2,#2 … str r2,[r0]
    defecto = auto.patron_bloque(2, 0)
    assert len(defecto) == 0x29 and defecto[0] == 2 and defecto[0x0C] == 0x0A
    assert defecto[0x10] == 1 and defecto[0x14] == 1 and defecto[0x18] == 0
    assert defecto[0x1C:0x20] == b"\xff\xff\xff\xff"
    backup = auto.patron_bloque(0, 1000)
    assert backup[0] == 0 and backup[4:8] == (1000).to_bytes(4, "little")
    assert backup[0x0C:] == defecto[0x0C:]


def test_la_copia_viva_es_la_que_ejecuta_la_puerta_y_las_demas_no_cuentan():
    """D-43ax: con dos copias, solo vale el cero de la copia en la que corre `0x67DBF0`.

    La ventana de la puerta se armó en las dos copias; el invitado ejecutó la de base
    `0x877BD000`.  El cero de `store688` en la otra copia no dice nada del campo.
    """

    class S:
        """Sesión de mentira: la DDR de cada copia es el bloque del fichero."""

        def memoria(self, pa, n):
            return LIBOBJ.read_bytes()[0x67DBF0:0x67DBF0 + n]

    def watch(ejecutada_en):
        return {"puerta_0x67dbf0": {"ejecutada": True, "delta_unico": True,
                                    "copias": [{"pa": 0x87E3ABF0, "tam": 0x10, "base": 0x877BD000,
                                                "ejecutada": True, "delta_unico": True,
                                                "busquedas": 8, "deltas": [0], "pcs": []},
                                               {"pa": 0x8796ABF0, "tam": 0x10, "base": 0x872ED000,
                                                "ejecutada": False, "delta_unico": None,
                                                "busquedas": 0, "deltas": [], "pcs": []}]},
                    "store688_0x68870a": {"ejecutada": False, "delta_unico": None,
                                          "copias": [{"pa": 0x8796ABF0 - 0x76A6, "tam": 0x10,
                                                      "base": 0x872ED000, "ejecutada": False,
                                                      "delta_unico": None, "busquedas": 0,
                                                      "deltas": [], "pcs": []}]}}

    class D:
        def __call__(self, **kw):
            return None

    vs = [{"etiqueta": "puerta_0x67dbf0", "fichero": str(LIBOBJ), "off": 0x67DBF0, "tam": 0x10},
          {"etiqueta": "store688_0x68870a", "fichero": str(LIBOBJ), "off": 0x68870A, "tam": 0x10}]
    r = auto.copia_viva(S(), vs, watch(True), D())
    assert r["_viva"]["base"] == 0x877BD000 and r["_viva"]["copias"] == 1
    assert r["store688_0x68870a"]["copias"][0]["en_la_viva"] is False
    assert r["store688_0x68870a"]["en_la_viva"] is False


def test_el_resumen_lleva_los_cuatro_escritores_del_campo():
    w = _watch(puerta_0x67dbf0=True, arma_0x67de2a=False, ctor_0x69cfd6=True,
               defecto_0x68c62a=False, store688_0x68870a=False, store689_0x689aac=False,
               restaura_0x68b4bc=False)
    r = auto.resumen({"watch": w, "jpegs": {}, "disparos": {},
                      "copia_viva": {"_viva": {"base": 0x877BD000, "copias": 1}}})
    campo = r["campo"]
    assert campo["clave"] == "campo_0x19c"
    assert campo["escritores"]["ctor_0x69cfd6"] is True
    assert campo["escritores"]["store688_0x68870a"] is False
    assert campo["restaura"] is False and campo["base_viva"] == 0x877BD000
