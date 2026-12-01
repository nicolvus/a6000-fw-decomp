"""Tema 15: la WBI1 sellada en el PC frente a la sellada por la cámara, página a página y con la causa.

El objetivo fuerte del caso EMU-WBI-100 es que el emulador selle la misma WBI1 que la cámara con el mismo
`firmware.tar`.  Este verificador (a) comprueba el formato de los registros LZPT tal como los escribe la
cámara, (b) fija el modelo del compresor que implementa `scripts/emu/maquina/115-escalera-compresor.patch` y
(c) cuando están los dos volcados —la WBI1 que selló la cámara con el 4.11 y la que selló el PC con el mismo
tar— enumera todas las diferencias y las clasifica por causa.

Datos (fuera del repo; si faltan, las pruebas que los usan se saltan):

  * cámara: `analysis/camera-dumps/20261128-411-wbi1/part00.bin … part07.bin` (volcado por R48, `SHA256SUMS`).
  * PC: el volcado de la escalera sellada en el emulador, por defecto
    `~/.cache/a6000-emu/completo/arnes/rtc411/nflasha5.bin` (escalera del 4.11 con `rtc-lost=on`).
    `A6000_WBI_CAMARA` y `A6000_WBI_PC` permiten apuntar a otra pareja; también sirve cualquier `nflasha5.bin`.

Hechos medidos que este fichero usa (informe `reports/emu-wbi-100/tema-15-escalera.md`): un registro por
página de 4096 B de salida, cerrado con el token longitud 0 / distancia 0; 16 códigos de longitud 3…16, 32,
64; la distancia cabe en 12 bits; la longitud codificada es el mayor código que no pasa de la coincidencia
real.  El DSP comprime **bloques enteros** (`1 << blkbits`, y blkbits 15/16/17 según `cmpr_deflate_start`), así
que la sección lleva `ceil(olen / bsz) * bsz / 4096` registros —los que sobran son páginas de RAM libre,
que salen a cero— y `rlen` se redondea al sector de 512 B (`RU_SECTOR_SIZE` en `wbi_cmpr.c`) con ceros detrás.
"""
from __future__ import annotations

import hashlib
import os
import re
import struct
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CABECERA = 0x40000
PAGINA = 4096
SECTOR = 0x200
LARGOS = (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 32, 64)
# Parámetros del modelo (115-escalera-compresor.patch: CMPR_INDEX / CMPR_GOOD / CMPR_CHAIN).
INDICE, BUENO, CADENA = 10, 8, 512
# Modelo anterior (01-loader3-escalera-wbi.patch): voraz, 64 candidatos por cubo, sin filtrar colisiones.
VIEJO_INTENTOS = 64
DUMP_CAMARA = Path(os.environ.get("A6000_WBI_CAMARA", ROOT / "analysis/camera-dumps/20261128-411-wbi1"))
DUMP_PC = Path(os.environ.get("A6000_WBI_PC", "~/.cache/a6000-emu/completo/arnes/rtc411/nflasha5.bin")).expanduser()


# ------------------------------------------------------------------ lectura
def wbi_camara(carpeta: Path = DUMP_CAMARA) -> bytes:
    """Concatena los ocho trozos del volcado de nflasha5 verificando SHA256SUMS y recorta la WBI."""
    sumas = {n: h for h, n in (ln.split() for ln in (carpeta / "SHA256SUMS").read_text().splitlines() if ln.strip())}
    datos = []
    for nombre in sorted(sumas):
        trozo = (carpeta / nombre).read_bytes()
        assert hashlib.sha256(trozo).hexdigest() == sumas[nombre], nombre
        datos.append(trozo)
    crudo = b"".join(datos)
    nsec, rd = struct.unpack_from("<I", crudo, 4)[0], struct.unpack_from("<I", crudo, 24)[0]
    return crudo[:CABECERA + rd + 32 * nsec]


def tabla(wbi: bytes) -> dict:
    """Cabecera, descriptores de sección y cargas de una WBI (`struct wb_header` + `struct wb_section`)."""
    firma, nsec, flag, vector, dver, sector, rd, _ks, _kn, kc, od = struct.unpack_from("<4s10I", wbi, 0)
    off, secciones = CABECERA, []
    for i in range(nsec):
        e = struct.unpack_from("<8I", wbi, CABECERA + rd + 32 * i)
        secciones.append({"addr": e[0], "rlen": e[1], "cksum": e[2], "flag": e[3], "olen": e[4],
                          "virt": e[5], "tipo": e[6], "meta": e[7], "datos": wbi[off:off + e[1]]})
        off += e[1]
    return {"firma": firma, "secciones": secciones, "vector": vector, "sector": sector, "rd": rd,
            "od": od, "kc": kc, "flag": flag, "dver": dver, "largo": len(wbi)}


# ------------------------------------------------------------------ códec LZPT
def descomprime_registro(b: bytes, pos: int, marcas: list | None = None) -> tuple[bytes, int, dict]:
    """Decodifica un registro LZPT (`0xF0` LZ77 o `0x0F` almacenado).

    Devuelve (salida, posición siguiente, resumen).  Si se pasa `marcas` se anotan los tokens, uno a uno;
    sin él solo se cuentan (42 000 registros con sus tokens no caben en memoria).
    """
    tipo, pos = b[pos], pos + 1
    if tipo == 0x0F:
        n = struct.unpack_from("<H", b, pos + 1)[0]
        if marcas is not None:
            marcas.append(("almacenado", n))
        return b[pos + 3:pos + 3 + n], pos + 3 + n, {"tipo": 0x0F, "tokens": 1, "dist": 0, "largos": set()}
    salida = bytearray()
    tokens = dist_max = 0
    largos: set[int] = set()
    while True:
        flags, pos = b[pos], pos + 1
        if flags == 0:                       # grupo de ocho literales
            salida += b[pos:pos + 8]
            if marcas is not None:
                marcas.append(("ocho", len(salida)))
            pos += 8
            tokens += 8
            continue
        for bit in range(8):
            if not (flags >> bit) & 1:
                salida.append(b[pos])
                if marcas is not None:
                    marcas.append(("literal", len(salida)))
                pos += 1
                tokens += 1
                continue
            b0, b1 = b[pos], b[pos + 1]
            pos += 2
            largo, dist = LARGOS[b0 >> 4], ((b0 & 0x0F) << 8) | b1
            if dist == 0:                    # terminador: longitud índice 0 / distancia 0
                if marcas is not None:
                    marcas.append(("fin", len(salida)))
                return bytes(salida), pos, {"tipo": 0xF0, "tokens": tokens, "dist": dist_max, "largos": largos}
            if marcas is not None:
                marcas.append(("coincidencia", len(salida), largo, dist))
            if dist > len(salida):
                raise ValueError(f"distancia {dist} mayor que la salida {len(salida)}")
            base = len(salida) - dist
            for i in range(largo):
                salida.append(salida[base + i])
            tokens += 1
            dist_max = max(dist_max, dist)
            largos.add(largo)


def registros(seccion: dict) -> list[dict]:
    """Registros de una sección: uno por página de 4096 B de salida, con su resumen de tokens."""
    salida, pos, lista = 0, 0, []
    while salida < seccion["olen"]:
        datos, fin, resumen = descomprime_registro(seccion["datos"], pos)
        lista.append({"datos": datos, "crudo": seccion["datos"][pos:fin], **resumen})
        salida += len(datos)
        pos = fin
    return lista


# ------------------------------------------------------------------ modelo del compresor
def codifica_registro(pagina: bytes, indice: int = INDICE, bueno: int = BUENO, cadena: int = CADENA) -> bytes:
    """Modelo del compresor del parche 115, en Python, para poder medirlo contra la cámara.

    Índice de 4096 cubos sobre tres bytes con cadena por posición (se insertan *todas* las posiciones), se
    descartan las colisiones comparando los tres bytes, se examinan como mucho `indice` candidatos de más
    cercano a más lejano y se corta en cuanto uno llega a `bueno` bytes; gana el más largo y, a igualdad, el
    más cercano.  La longitud se cuantiza al mayor código de `LARGOS` que no pase de la coincidencia.
    """
    n = len(pagina)
    cabeza, previo = [-1] * 4096, [-1] * n
    items: list[tuple[int, bytes]] = []
    i = 0
    while i < n:
        mejor, distancia, limite = 0, 0, min(64, n - i)
        if i + 3 <= n:
            h = (pagina[i] << 4 ^ pagina[i + 1] << 2 ^ pagina[i + 2]) & 4095
            cand, paseos, vistos = cabeza[h], cadena, 0
            while cand >= 0 and i - cand <= 4095 and paseos and vistos < indice:
                paseos -= 1
                if pagina[cand:cand + 3] != pagina[i:i + 3]:
                    cand = previo[cand]
                    continue
                vistos += 1
                k = 0
                while k < limite and pagina[cand + k] == pagina[i + k]:
                    k += 1
                if k > mejor:
                    mejor, distancia = k, i - cand
                if k >= bueno:
                    break
                cand = previo[cand]
        if mejor >= 3:
            largo = max(x for x in LARGOS if x <= mejor)
            items.append((1, bytes([(LARGOS.index(largo) << 4) | (distancia >> 8), distancia & 0xFF])))
            paso = largo
        else:
            items.append((0, pagina[i:i + 1]))
            paso = 1
        for k in range(paso):
            if i + k + 3 <= n:
                h = (pagina[i + k] << 4 ^ pagina[i + k + 1] << 2 ^ pagina[i + k + 2]) & 4095
                previo[i + k] = cabeza[h]
                cabeza[h] = i + k
        i += paso
    items.append((1, b"\x00\x00"))
    salida = bytearray([0xF0])
    for g in range(0, len(items), 8):
        grupo = items[g:g + 8]
        salida.append(sum(1 << b for b, it in enumerate(grupo) if it[0]))
        for it in grupo:
            salida += it[1]
    return bytes(salida)


def codifica_antiguo(pagina: bytes, intentos: int = VIEJO_INTENTOS) -> bytes:
    """Modelo anterior (parche 01): voraz y sin filtrar colisiones, 64 intentos por cubo."""
    n = len(pagina)
    cabeza, previo = [-1] * 4096, [-1] * n
    items: list[tuple[int, bytes]] = []
    i = 0
    while i < n:
        mejor, distancia, limite = 0, 0, min(64, n - i)
        if i + 3 <= n:
            h = (pagina[i] << 4 ^ pagina[i + 1] << 2 ^ pagina[i + 2]) & 4095
            cand, paseos = cabeza[h], intentos
            while cand >= 0 and i - cand <= 4095 and paseos:
                paseos -= 1
                k = 0
                while k < limite and pagina[cand + k] == pagina[i + k]:
                    k += 1
                if k > mejor:
                    mejor, distancia = k, i - cand
                    if k == limite:
                        break
                cand = previo[cand]
        if mejor >= 3:
            largo = max(x for x in LARGOS if x <= mejor)
            items.append((1, bytes([(LARGOS.index(largo) << 4) | (distancia >> 8), distancia & 0xFF])))
            paso = largo
        else:
            items.append((0, pagina[i:i + 1]))
            paso = 1
        for k in range(paso):
            if i + k + 3 <= n:
                h = (pagina[i + k] << 4 ^ pagina[i + k + 1] << 2 ^ pagina[i + k + 2]) & 4095
                previo[i + k] = cabeza[h]
                cabeza[h] = i + k
        i += paso
    items.append((1, b"\x00\x00"))
    salida = bytearray([0xF0])
    for g in range(0, len(items), 8):
        grupo = items[g:g + 8]
        salida.append(sum(1 << b for b, it in enumerate(grupo) if it[0]))
        for it in grupo:
            salida += it[1]
    return bytes(salida)


def codifica_pagina(pagina: bytes) -> bytes:
    """Lo que escribe el modelo para una página: el registro LZ, o el almacenado si no sale más corto."""
    lz = codifica_registro(pagina)
    if len(lz) <= len(pagina) + 4:
        return lz
    return b"\x0f\x00" + struct.pack("<H", len(pagina)) + pagina


def registros_todos(seccion: dict) -> tuple[list[dict], bytes]:
    """Todos los registros de la sección, relleno por bloque incluido, y la cola del sector."""
    datos, pos, lista = seccion["datos"], 0, []
    while pos < len(datos):
        try:
            pagina, fin, resumen = descomprime_registro(datos, pos)
        except (ValueError, IndexError, struct.error):
            break
        if fin > len(datos):
            break
        lista.append({"datos": pagina, "crudo": datos[pos:fin], **resumen})
        pos = fin
    return lista, datos[pos:]


@lru_cache(maxsize=4)
def analiza(ruta: str) -> dict:
    """Tabla de una WBI con los registros ya decodificados (cacheado: son 42 000 registros)."""
    camino = Path(ruta)
    w = tabla(wbi_camara(camino) if camino.is_dir() else camino.read_bytes())
    for seccion in w["secciones"]:
        todos, cola = registros_todos(seccion)
        necesarios = seccion["olen"] // PAGINA
        seccion["relleno"] = [r["datos"] for r in todos]
        seccion["registros"] = todos[:necesarios]
        seccion["cola_total"] = cola
    return w


def _camara() -> dict:
    return analiza(str(DUMP_CAMARA))


def _pc() -> dict:
    return analiza(str(DUMP_PC))


# ------------------------------------------------------------------ comparación
def clasifica(a: dict, b: dict) -> dict:
    """Enumera las diferencias entre las dos WBI y las clasifica por causa."""
    causas: dict[str, int] = {}
    detalle: list[tuple[str, str]] = []

    def anota(causa: str, dato: str):
        causas[causa] = causas.get(causa, 0) + 1
        detalle.append((causa, dato))

    for campo in ("firma", "vector", "sector", "rd", "od", "kc", "flag", "dver"):
        if a[campo] != b[campo]:
            anota(f"cabecera: {campo}", f"{a[campo]} -> {b[campo]}")
    por_pa_a = {s["addr"]: s for s in a["secciones"]}
    por_pa_b = {s["addr"]: s for s in b["secciones"]}
    for pa in sorted(set(por_pa_a) - set(por_pa_b)):
        anota("sección sólo en la cámara", f"{pa:#010x} ({por_pa_a[pa]['olen'] // PAGINA} páginas)")
    for pa in sorted(set(por_pa_b) - set(por_pa_a)):
        anota("sección sólo en el PC", f"{pa:#010x} ({por_pa_b[pa]['olen'] // PAGINA} páginas)")
    comparables = mismo_contenido = identicos = 0
    for pa in sorted(set(por_pa_a) & set(por_pa_b)):
        sa, sb = por_pa_a[pa], por_pa_b[pa]
        if sa["olen"] != sb["olen"]:
            anota("mismo PA con otro tamaño (qué páginas se guardan)",
                  f"{pa:#010x}: {sa['olen'] // PAGINA} vs {sb['olen'] // PAGINA} páginas")
            continue
        comparables += 1
        ra, rb = sa["registros"], sb["registros"]
        if [r["datos"] for r in ra] != [r["datos"] for r in rb]:
            paginas = sum(1 for x, y in zip(ra, rb) if x["datos"] != y["datos"])
            anota("mismo PA y tamaño, contenido de RAM distinto", f"{pa:#010x}: {paginas} páginas")
            continue
        mismo_contenido += 1
        if [r["crudo"] for r in ra] != [r["crudo"] for r in rb]:
            paginas = sum(1 for x, y in zip(ra, rb) if x["crudo"] != y["crudo"])
            anota("mismo contenido, bytes del compresor distintos", f"{pa:#010x}: {paginas} registros")
        else:
            identicos += 1
        relleno_a, relleno_b = len(sa["relleno"]), len(sb["relleno"])
        if (sa["rlen"], sa["cola_total"]) != (sb["rlen"], sb["cola_total"]):
            anota("relleno del bloque y cola del sector distintos",
                  f"{pa:#010x}: {relleno_a} vs {relleno_b} registros, cola {len(sa['cola_total'])} "
                  f"vs {len(sb['cola_total'])} B")
    return {"causas": causas, "detalle": detalle, "secciones_camara": len(a["secciones"]),
            "secciones_pc": len(b["secciones"]), "comparables": comparables,
            "mismo_contenido": mismo_contenido, "registros_iguales": identicos,
            "cabecera_camara": {k: a[k] for k in ("firma", "rd", "od", "vector")},
            "cabecera_pc": {k: b[k] for k in ("firma", "rd", "od", "vector")}}


def _paginas_comparables(a: dict, b: dict, tope: int = 0) -> list[tuple[int, bytes, bytes]]:
    """Páginas con el mismo contenido en las dos WBI: (PA de la sección, contenido, registro del PC)."""
    por_pa = {s["addr"]: s for s in b["secciones"]}
    fuera: list[tuple[int, bytes, bytes]] = []
    for seccion in a["secciones"]:
        otra = por_pa.get(seccion["addr"])
        if otra is None or otra["olen"] != seccion["olen"]:
            continue
        for ra, rb in zip(seccion["registros"], otra["registros"]):
            if ra["datos"] == rb["datos"]:
                fuera.append((seccion["addr"], ra["datos"], rb["crudo"]))
                if tope and len(fuera) >= tope:
                    return fuera
    return fuera


def _hay_camara() -> bool:
    return (DUMP_CAMARA / "SHA256SUMS").is_file() and len(list(DUMP_CAMARA.glob("part*.bin"))) == 8


def _hay_pc() -> bool:
    return DUMP_PC.is_file() and DUMP_PC.stat().st_size > CABECERA


# ------------------------------------------------------------------ pruebas
def test_la_wbi_de_la_camara_cumple_el_formato_de_los_registros():
    """Formato de la WBI1 de la cámara: cabecera, tabla, registros y relleno de bloque, todo verificado."""
    if not _hay_camara():
        pytest.skip("falta el volcado de la cámara (analysis/camera-dumps/20261128-411-wbi1)")
    w = _camara()
    assert w["firma"] == b"WBI1" and w["vector"] == 0x800523BC, "no es una WBI1 sellada (_ssboot)"
    assert w["largo"] == CABECERA + w["rd"] + 32 * len(w["secciones"]), "r_data/sectores no cuadran"
    assert w["rd"] == sum(s["rlen"] for s in w["secciones"])
    assert w["od"] == sum(s["olen"] for s in w["secciones"])
    for s in w["secciones"]:
        assert s["rlen"] % SECTOR == 0, "rlen no está redondeado al sector (RU_SECTOR_SIZE)"
        assert s["olen"] % PAGINA == 0, "una sección no es un número entero de páginas"
        assert 1 <= s["olen"] // PAGINA <= 224, "más páginas que maxnr_page_per_section (224)"
        meta = 0x0F0F0F0F
        for x in (s["addr"], s["rlen"], s["cksum"], s["flag"], s["olen"], s["virt"], s["tipo"]):
            meta ^= x
        assert meta == s["meta"], f"meta_cksum de {s['addr']:#x}"
        assert s["flag"] == 0, "el kernel escribe flag = 0 (wbi_cmpr.c:996)"
        assert s["virt"] == s["addr"] - 0x40000000 or s["virt"] >> 28 == 0xC, "virt ni lowmem ni vmalloc"
        assert len(s["registros"]) == s["olen"] // PAGINA, "no hay un registro por página"
        # el DSP comprime bloques enteros: ceil(olen / bsz) * bsz / 4096 registros
        bits = 15 if s["olen"] <= 32 * 1024 else 16 if s["olen"] <= 64 * 1024 else 17
        bsz = 1 << bits
        assert len(s["relleno"]) == -(-s["olen"] // bsz) * (bsz // PAGINA), (
            f"{s['addr']:#x}: {len(s['relleno'])} registros; con bloques de {bsz} B salen "
            f"{-(-s['olen'] // bsz) * (bsz // PAGINA)}")
        for pagina in s["relleno"][s["olen"] // PAGINA:]:      # lo que sobra es RAM libre: a cero
            assert pagina == bytes(PAGINA), f"{s['addr']:#x}: el relleno del bloque no está a cero"
        assert not s["cola_total"] or set(s["cola_total"]) == {0}, "la cola del sector no está a cero"
        for registro in s["registros"]:
            assert len(registro["datos"]) == PAGINA
            assert registro["tipo"] in (0xF0, 0x0F)
            assert registro["dist"] <= 4095 and registro["largos"] <= set(LARGOS)
    assert sum(len(s["relleno"]) for s in w["secciones"]) == 42496 + 4272, "páginas con relleno"


def test_el_campo_pad_de_la_tabla_es_memoria_sin_escribir():
    """`__pad[1]` del descriptor (palabra 7 de la tabla) no lo escribe el kernel y va dentro del meta_cksum."""
    if not _hay_camara():
        pytest.skip("falta el volcado de la cámara")
    w = _camara()
    valores = [s["tipo"] for s in w["secciones"]]
    assert len(set(valores)) > 20, "si fuese un campo con sentido tendría pocos valores distintos"
    assert any(v > 0xFFFF for v in valores), "no parece basura: no hay valores del tamaño de una dirección"
    if not _hay_pc():
        return
    otro = {s["addr"]: s["tipo"] for s in _pc()["secciones"]}
    comunes = [s for s in w["secciones"] if s["addr"] in otro]
    iguales = sum(1 for s in comunes if otro[s["addr"]] == s["tipo"])
    assert comunes and iguales < len(comunes) / 2, (
        f"el campo coincide en {iguales}/{len(comunes)}: ¿lo está escribiendo alguien?")


def test_el_log_del_sellado_cuenta_las_mismas_secciones_que_la_tabla():
    """La propia WBI guarda el klog con `count_sections_p2:970, 42496, ...`: tiene que cuadrar con la tabla."""
    if not _hay_camara():
        pytest.skip("falta el volcado de la cámara")
    w = _camara()
    zona = b"".join(p for s in w["secciones"] for i, p in enumerate(s["relleno"])
                    if 0x80390000 <= s["addr"] + i * PAGINA < 0x803A0000)
    assert b"Suspending console(s)" in zona, "la WBI sellada no guarda el aviso de consola suspendida"
    trozo = re.search(rb"count_sections_p2:(\d+), (\d+), ([0-9a-f]+)\(", zona)
    assert trozo, "la WBI sellada no guarda la línea count_sections_p2"
    secciones, paginas, tamano = int(trozo.group(1)), int(trozo.group(2)), int(trozo.group(3), 16)
    assert secciones == len(w["secciones"]), f"{trozo.group(0)!r} no cuadra con la tabla"
    assert paginas == w["od"] // PAGINA, f"{trozo.group(0)!r}: páginas distintas de o_data_size/4096"
    # calc_o_image_size(): cabecera y tabla redondeadas al sector, más o_data_size
    assert tamano == SECTOR + -(-32 * secciones // SECTOR) * SECTOR + w["od"], (
        f"{trozo.group(0)!r}: no es calc_o_image_size()")


def test_el_modelo_del_compresor_es_el_del_parche():
    """El registro decodifica exacto, cabe en el búfer de 4112 B por página y usa los códigos de longitud."""
    rng = 0x12345678
    muestras = [b"\0" * PAGINA, b"\xff" * PAGINA, bytes(range(256)) * 16,
                bytes((i * 7 + (i >> 3)) & 0xFF for i in range(PAGINA)), (b"WBI1" * 1024)[:PAGINA]]
    for _ in range(12):                     # páginas mezcladas, deterministas
        trozo = bytearray()
        while len(trozo) < PAGINA:
            rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
            if rng & 1:
                trozo += bytes([(rng >> 8) & 0xFF]) * (1 + (rng >> 16) % 40)
            else:
                trozo += bytes((rng >> (8 * k)) & 0xFF for k in range(4))
        muestras.append(bytes(trozo[:PAGINA]))
    for pagina in muestras:
        registro = codifica_pagina(pagina)
        assert len(registro) <= PAGINA + 16, "el registro pasa del búfer de 4112 B por página"
        marcas: list = []
        vuelta, fin, _resumen = descomprime_registro(registro, 0, marcas)
        assert vuelta == pagina and fin == len(registro)
        if registro[0] == 0xF0:
            assert marcas[-1][0] == "fin", "falta el terminador (longitud 0 / distancia 0)"
            assert all(m[2] in LARGOS for m in marcas if m[0] == "coincidencia")
    aleatoria = bytes((i * 173 + (i * i >> 5)) & 0xFF for i in range(PAGINA))
    assert codifica_pagina(aleatoria)[0] == 0x0F, "lo incompresible tiene que salir almacenado"


def test_el_parche_115_lleva_los_parametros_medidos():
    """El modelo de Python y el C del parche no pueden separarse: mismos topes, tabla y relleno."""
    parche = (ROOT / "scripts/emu/maquina/115-escalera-compresor.patch").read_text()
    assert "#define CMPR_INDEX      10" in parche, "CMPR_INDEX (index_len de cmpr_parg) tiene que ser 10"
    assert "#define CMPR_GOOD       8" in parche, "el corte medido es a 8 bytes"
    assert f"#define CMPR_CHAIN      {CADENA}" in parche
    linea = next(ln for ln in parche.splitlines() if "cmpr_lens[16] =" in ln)
    tabla_c = linea.split("{")[1].split("}")[0]
    assert tuple(int(x) for x in tabla_c.replace(" ", "").split(",") if x) == LARGOS
    assert "memcmp(in + cand, in + i, 3)" in parche, "las colisiones del índice no cuentan como candidatos"
    assert "0xF0" in parche and "0x0F" in parche
    assert "size_t tapado = (size_t)nblk * bsz" in parche, "el DSP comprime bloques enteros"
    assert "p < (b + 1) * bsz" in parche, "el bucle tiene que recorrer el bloque completo"


def test_identifica_el_modelo_con_el_que_se_sello_el_pc(capsys):
    """Con el mismo contenido, ¿con qué modelo de los dos salió el registro del PC?

    Medido: el sellado del 4.11 se hizo con el modelo del parche 01; este test lo deja escrito para que un
    sellado nuevo con el 115 se note.
    """
    if not (_hay_camara() and _hay_pc()):
        pytest.skip("faltan la WBI de la cámara o la sellada en el PC")
    paginas = _paginas_comparables(_camara(), _pc(), tope=150)
    if not paginas:
        pytest.skip("no hay páginas con el mismo contenido en las dos WBI")
    nuevo = sum(1 for _pa, contenido, crudo in paginas if codifica_pagina(contenido) == crudo)
    viejo = sum(1 for _pa, contenido, crudo in paginas if codifica_antiguo(contenido) == crudo)
    with capsys.disabled():
        print(f"\npáginas con el mismo contenido (muestra): {len(paginas)}; "
              f"modelo 115: {nuevo} ({100 * nuevo / len(paginas):.1f} %); "
              f"modelo 01: {viejo} ({100 * viejo / len(paginas):.1f} %)")
    assert max(nuevo, viejo) >= len(paginas) // 2, "el sellado del PC no sale de ninguno de los dos modelos"


def test_compara_la_wbi_del_pc_con_la_de_la_camara(capsys):
    """El objetivo: qué páginas difieren y por qué (detalle por pantalla con -s)."""
    if not (_hay_camara() and _hay_pc()):
        pytest.skip("faltan la WBI de la cámara o la sellada en el PC")
    r = clasifica(_camara(), _pc())
    with capsys.disabled():
        print("\nWBI cámara:", r["cabecera_camara"], r["secciones_camara"], "secciones")
        print("WBI PC    :", r["cabecera_pc"], r["secciones_pc"], "secciones")
        print("mismo PA:", r["comparables"], "| mismo contenido:", r["mismo_contenido"],
              "| registro idéntico:", r["registros_iguales"])
        for causa, n in sorted(r["causas"].items(), key=lambda x: -x[1]):
            print(f"  {n:5d}  {causa}")
        for causa, dato in r["detalle"][:15]:
            print(f"         · {causa}: {dato}")
    assert r["secciones_camara"] and r["secciones_pc"]
    assert r["causas"].get("mismo contenido, bytes del compresor distintos", 0) <= r["mismo_contenido"]


if __name__ == "__main__":                    # informe completo, sin pytest
    if not (_hay_camara() and _hay_pc()):
        sys.exit(f"faltan datos: cámara={_hay_camara()} pc={_hay_pc()}")
    res = clasifica(_camara(), _pc())
    print("cámara:", res["cabecera_camara"], res["secciones_camara"], "secciones")
    print("PC    :", res["cabecera_pc"], res["secciones_pc"], "secciones")
    print("mismo PA:", res["comparables"], "| mismo contenido:", res["mismo_contenido"],
          "| registro idéntico:", res["registros_iguales"])
    for causa, n in sorted(res["causas"].items(), key=lambda x: -x[1]):
        print(f"{n:6d}  {causa}")
    for causa, dato in res["detalle"][:40]:
        print(f"        · {causa}: {dato}")
