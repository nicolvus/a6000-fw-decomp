"""El inventario de MMIO sin modelar es completo, dice quién lee y está clasificado (D-06, T-C).

Medido el 08-12-2026 con la pila hasta `202` y el perfil «cámara en uso»: el invitado hace 807 324
accesos sin decodificar sólo en el arranque (21 336 direcciones distintas), 423 972 en el menú y
75 201 en la foto.  De las **961** direcciones que el invitado **lee**, **358 se leen como 0 y no se
escriben nunca** (estado puro), **161 se leen como 0 después de escribir 0** y el resto son *eco* o
sólo escritura.

Este test vigila tres cosas:

* el **instrumento** (`195` para el inventario, `202` para el veneno por bloques: sin él no se puede
  decir qué bloque decide la conducta ni correr una tanda sin armar la trampa de MMIO);
* que el **inventario** de `analysis/emu-mmio-d06/inventario.json` cuadre consigo mismo y que sus
  números sean los que dice la ficha (si alguien cambia el modelo y aparecen registros nuevos leídos
  como 0 en el arranque, el recuento deja de cuadrar y hay que volver a medir);
* que **cada dirección leída como 0 esté clasificada** en `analysis/emu-mmio-d06/clase-c.json`, dentro
  de un bloque medido con el veneno.  Una dirección nueva (o un registro que deje de ser eco) no cae
  en ningún bloque y el test falla: es la guardia contra «aparecen nuevas de clase (c) en el arranque».
  Y si alguna se clasifica como (c), tiene que estar **modelada con dato de la cámara** (y el valor
  estar en `sony_a6000.c`) o **pedida a la cámara** con un `C-xx` que exista en
  `docs/emu/PENDIENTES-CAMARA.md`.  Nada de modelar a ciegas.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MAQ = RAIZ / "scripts/emu/maquina"
MEDIDAS = RAIZ / "analysis/emu-mmio-d06"
INVENTARIO = MEDIDAS / "inventario.json"
CLASES = MEDIDAS / "clase-c.json"
PARCHE = MAQ / "212-opd-orden-y-regfile-veneno-por-rangos.patch"   # el veneno por bloque (antes 202 en cfw/emu-fidelidad)

# lo que la ficha dice del inventario; si esto cambia, hay que volver a medir y actualizar los dos
DIRECCIONES = 23677
LEIDAS = 961
LEE_CERO_SIN_ESCRIBIR = 358
LEE_CERO_TRAS_ESCRIBIR = 161
SOLO_ESCRITURA = 22716
LEE_CERO_CON_LECTOR = 331


def _orden() -> list[str]:
    return [x.strip() for x in (MAQ / "orden.txt").read_text().splitlines()
            if x.strip() and not x.startswith("#")]


def _inventario() -> dict:
    return json.loads(INVENTARIO.read_text())


def _clases() -> dict:
    return json.loads(CLASES.read_text())


def _en_rango(pa: str, spec: str) -> bool:
    """`0x…-0x…[,0x…-0x…]`: el mismo formato que `A6K_REGFILE_VENENO`."""
    a = int(pa, 16)
    for trozo in spec.split(","):
        ini, _, fin = trozo.partition("-")
        if int(ini, 16) <= a <= int(fin or ini, 16):
            return True
    return False


# ---------------------------------------------------------------- el instrumento


def test_los_dos_parches_estan_en_la_pila_y_en_orden():
    orden = _orden()
    assert PARCHE.is_file(), PARCHE
    assert PARCHE.name in orden
    assert orden.index("195-mmio-inventario.patch") < orden.index(PARCHE.name)


def test_el_veneno_por_bloque_no_necesita_la_trampa_y_sigue_valiendo_para_todos():
    texto = PARCHE.read_text()
    assert "A6K_REGFILE_VENENO=1" in texto                  # el «todos» del 195 no cambia
    assert "rf_veneno_carga" in texto and "rf_veneno(w, &veneno)" in texto
    assert "!crudo && s->vigila && getenv" in texto          # así estaba, y ya no
    # el veneno es del registro-basura: un registro escrito sigue devolviendo lo escrito
    assert "if (!crudo) {" in texto and "uint32_t veneno;" in texto


def test_el_veneno_solo_actua_con_la_variable_puesta():
    """Sin `A6K_REGFILE_VENENO` el invitado no puede notar el parche."""
    texto = PARCHE.read_text()
    assert 'getenv("A6K_REGFILE_VENENO")' in texto
    assert "!spec || !*spec" in texto                        # vacío = no se envenena nada


# ---------------------------------------------------------------- el inventario


def test_el_inventario_cuadra_y_es_el_que_dice_la_ficha():
    inv = _inventario()
    r = inv["recuento"]
    assert r["direcciones"] == DIRECCIONES
    assert r["leidas"] == LEIDAS
    assert r["lee_cero_sin_escribir"] == LEE_CERO_SIN_ESCRIBIR
    assert r["lee_cero_tras_escribir"] == LEE_CERO_TRAS_ESCRIBIR
    assert r["solo_escritura"] == SOLO_ESCRITURA
    assert (r["lee_cero_sin_escribir"] + r["lee_cero_tras_escribir"]
            + r["lee_valor_no_cero"] == r["leidas"])
    assert r["leidas"] + r["solo_escritura"] == r["direcciones"]
    cero = inv["lee_cero_sin_escribir"]
    assert len(cero) == LEE_CERO_SIN_ESCRIBIR
    for pa, d in cero.items():
        assert d["rd"] > 0, pa
    # la traza anota una pareja (pa,pc) por registro-basura y su tabla es de 4 096: 27 de las 358 se
    # quedan sin lector anotado (el resto de su tabla ya estaba llena).  El resto lo tiene.
    con_lector = [pa for pa, d in cero.items() if d["lector_pc"]]
    assert len(con_lector) == LEE_CERO_CON_LECTOR


def test_la_corrida_del_inventario_dice_lo_que_se_leyo_y_quien():
    """`runs/d06-traza-2` no separa ventanas por traza (la «ui» acaba en el mismo byte que el
    arranque: no hubo ni una pareja nueva), así que el JSON guarda el total y el lector de cada una."""
    inv = _inventario()
    v = inv["ventanas"]
    assert "todas" in v
    assert v["todas"]["pares_pa_pc"] > 8000
    assert len(inv["direcciones"]) == LEIDAS          # sólo las leídas; el resto está en el recuento


# ---------------------------------------------------------------- la clasificación


def test_cada_direccion_leida_como_cero_cae_en_un_bloque_medido():
    """La guardia: un registro nuevo leído como 0 en el arranque no cae en ningún bloque y falla."""
    inv, cl = _inventario(), _clases()
    grupos = cl["grupos_probados"]
    for pa in inv["lee_cero_sin_escribir"]:
        cubierto = [g["nombre"] for g in grupos if _en_rango(pa, g["rango"])]
        assert len(cubierto) == 1, f"{pa} está en {cubierto} (tiene que estar en un bloque, y sólo uno)"


def test_los_bloques_suman_las_direcciones_leidas_como_cero_sin_escritura():
    """Ni una de menos (quedaría sin clasificar) ni una de más: 214 + 40 + 40 + 28 + 36 = 358."""
    cl = _clases()
    assert sum(g["n"] for g in cl["grupos_probados"]) == LEE_CERO_SIN_ESCRIBIR
    dentro = set()
    for g in cl["grupos_probados"]:
        dentro |= {pa for pa in _inventario()["lee_cero_sin_escribir"] if _en_rango(pa, g["rango"])}
    assert len(dentro) == LEE_CERO_SIN_ESCRIBIR


def test_cada_bloque_dice_su_clase_y_la_clase_b_lleva_las_cuatro_cifras():
    """Clase (b) no se supone: pantalla, klog, ulog y foto de la corrida con el bloque envenenado."""
    for g in _clases()["grupos_probados"]:
        assert g["clase"] in ("b", "c"), g
        assert g["corrida"].startswith("runs/"), g
        for k in ("n", "pantalla_s", "foto_s", "klog", "ulog"):
            assert k in g, (g["nombre"], k)
        if g["clase"] == "b":
            assert g["foto_s"] is not None, g          # clase (b) exige foto: si no, no prueba nada


def test_lo_de_clase_c_tiene_dato_de_la_camara_o_peticion_abierta():
    texto = (RAIZ / "docs/emu/PENDIENTES-CAMARA.md").read_text()
    modelo = (RAIZ / "scripts/emu/maquina").glob("*.patch")
    fuente = "\n".join(p.read_text() for p in modelo)
    for c in _clases()["clase_c"]:
        assert "prueba" in c and "lector_pc" in c, c
        if "modelo" in c:
            assert c["modelo"]["valor"].lower().lstrip("0x") in fuente.lower(), c
        else:
            assert re.search(rf"### {c['peticion']}\.", texto), c


def test_la_conjuncion_global_esta_medida_y_fechada():
    """El veneno de todas a la vez sí rompe el disparo; sin corrida y sin cifras no es un hecho."""
    conj = _clases()["conjuncion"]
    assert conj["corrida"].startswith("runs/")
    assert conj["pantalla_s"] and conj["pantalla_s"] < 30      # arranca igual
    assert conj["foto_s"] is None                              # y no dispara
    assert conj["n"] >= len(_clases()["grupos_probados"])
