#!/usr/bin/env python3
"""Valida por dentro el de-squeeze de un MP4 de la cámara (sin red, sin ffmpeg).

Comprueba lo que un reproductor no te dice: que las cajas encajan sin solapes ni
huecos, que `pasp` está dentro del `VisualSampleEntry` de vídeo con los valores
pedidos (27:32), que cada muestra (`stsz`/`stsc`) cae dentro de un `mdat` y que las
muestras de una pista no se pisan. Con `--antes` compara además **muestra a muestra**
que los bytes son los mismos que en el fichero original: eso demuestra que el
de-squeeze no ha recodificado nada.

Uso:
    valida_pasp.py ARCHIVO...                      # espera pasp 27:32
    valida_pasp.py --antes ORIGINAL ARCHIVO        # y compara muestras con ORIGINAL
    valida_pasp.py --sin-pasp ARCHIVO              # para el fichero restaurado con -r
    valida_pasp.py --espera 1:1 ARCHIVO            # otro SAR
"""
from __future__ import annotations

import argparse
import hashlib
import mmap
import struct
import sys
from itertools import pairwise
from pathlib import Path

VISUAL = {b"avc1", b"avc3", b"hvc1", b"hev1", b"mp4v"}
CONTENEDORES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf"}
FULL = {b"stsd": 8}                       # caja completa: versión/flags + entry_count
CABEZA_VISUAL = 78                        # SampleEntry (8) + VisualSampleEntry (70)


class Fallo(Exception):
    """Estructura imposible de recorrer."""


class Caja:
    __slots__ = ("cab", "off", "tam", "tipo")

    def __init__(self, tipo: bytes, off: int, tam: int, cab: int):
        self.tipo, self.off, self.tam, self.cab = tipo, off, tam, cab

    def __repr__(self) -> str:
        return f"{self.tipo.decode('latin-1')}@{self.off}+{self.tam}"


def cajas(datos, ini: int, fin: int):
    """Cajas hijas de [ini, fin), en orden y sin huecos."""
    pos = ini
    while pos < fin:
        if fin - pos < 8:
            raise Fallo(f"caja truncada en {pos}: quedan {fin - pos} B")
        tam, tipo = struct.unpack_from(">I4s", datos, pos)
        cab = 8
        if tam == 1:
            if fin - pos < 16:
                raise Fallo(f"largesize truncado en {pos}")
            (tam,) = struct.unpack_from(">Q", datos, pos + 8)
            cab = 16
        elif tam == 0:
            tam = fin - pos
        if tam < cab or pos + tam > fin:
            raise Fallo(f"{tipo!r} en {pos} mide {tam} B y no cabe en [.., {fin})")
        yield Caja(tipo, pos, tam, cab)
        pos += tam
    if pos != fin:
        raise Fallo(f"hueco: la última caja acaba en {pos} y el contenedor en {fin}")


def hijos(datos, caja: Caja):
    extra = FULL.get(caja.tipo, 0)
    if caja.tipo in VISUAL:
        extra = CABEZA_VISUAL
    return cajas(datos, caja.off + caja.cab + extra, caja.off + caja.tam)


def busca(datos, caja: Caja, tipo: bytes) -> Caja | None:
    return next((c for c in hijos(datos, caja) if c.tipo == tipo), None)


def entero(datos, off: int, ancho: int = 4) -> int:
    return int.from_bytes(datos[off:off + ancho], "big")


def revisa_arbol(datos, caja: Caja, problemas: list[str]) -> None:
    """Recorre contenedores y entradas de muestra: toda caja debe caber en su padre."""
    if caja.tipo in CONTENEDORES or caja.tipo in FULL or caja.tipo in VISUAL:
        try:
            for h in hijos(datos, caja):
                revisa_arbol(datos, h, problemas)
        except Fallo as e:
            problemas.append(f"{caja!r}: {e}")


def pista(datos, trak: Caja) -> tuple[str, Caja | None]:
    mdia = busca(datos, trak, b"mdia")
    if mdia is None:
        return "", None
    hdlr = busca(datos, mdia, b"hdlr")
    clase = datos[hdlr.off + hdlr.cab + 8:hdlr.off + hdlr.cab + 12].decode("latin-1") if hdlr else ""
    minf = busca(datos, mdia, b"minf")
    stbl = busca(datos, minf, b"stbl") if minf else None
    return clase, stbl


def muestras(datos, stbl: Caja) -> list[tuple[int, int]]:
    """(offset, tamaño) de cada muestra de la pista, a partir de stsz/stsc/stco(s)."""
    stsz = busca(datos, stbl, b"stsz")
    stsc = busca(datos, stbl, b"stsc")
    if stsz is None or stsc is None:
        raise Fallo("pista sin stsz/stsc")
    if busca(datos, stbl, b"stz2"):
        raise Fallo("stz2 no soportado")
    fijo = entero(datos, stsz.off + stsz.cab + 4)
    cuenta = entero(datos, stsz.off + stsz.cab + 8)
    p = stsz.off + stsz.cab + 12
    tamanos = [fijo] * cuenta if fijo else [entero(datos, p + 4 * i) for i in range(cuenta)]
    # stsc: (primer chunk 1-based, muestras por chunk, descripción) — se repite hasta el siguiente
    p = stsc.off + stsc.cab + 8                          # tras versión/flags y entry_count
    n = entero(datos, stsc.off + stsc.cab + 4)
    tramos = [struct.unpack_from(">III", datos, p + 12 * i) for i in range(n)]
    stco = busca(datos, stbl, b"stco")
    co64 = busca(datos, stbl, b"co64")
    if stco is None and co64 is None:
        raise Fallo("pista sin stco/co64")
    ancho, tabla = (8, co64) if co64 else (4, stco)
    p = tabla.off + tabla.cab + 8                        # tras versión/flags y entry_count
    chunks = [entero(datos, p + ancho * i, ancho) for i in range(entero(datos, tabla.off + tabla.cab + 4))]
    salida, i = [], 0
    for k, (primero, por_chunk, _) in enumerate(tramos):
        ultimo = tramos[k + 1][0] - 1 if k + 1 < len(tramos) else len(chunks)
        for c in range(primero - 1, ultimo):
            off = chunks[c]
            for _ in range(por_chunk):
                if i >= len(tamanos):
                    raise Fallo("stsc pide más muestras que stsz")
                salida.append((off, tamanos[i]))
                off += tamanos[i]
                i += 1
    if i != len(tamanos):
        raise Fallo(f"stsc cubre {i} muestras y stsz {len(tamanos)}")
    return salida


def mdats(datos) -> list[tuple[int, int]]:
    return [(c.off + c.cab, c.tam - c.cab) for c in cajas(datos, 0, len(datos)) if c.tipo == b"mdat"]


def dentro(rango: tuple[int, int], zonas: list[tuple[int, int]]) -> bool:
    ini, tam = rango
    return any(z <= ini and ini + tam <= z + zt for z, zt in zonas)


def solapes(rangos: list[tuple[int, int]]) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Pares (inicio, fin) que se pisan."""
    orden = sorted(rangos)
    return [(a, b) for a, b in pairwise(orden) if a[1] > b[0]]


def valida(ruta: Path, espera: tuple[int, int] | None, antes: Path | None) -> tuple[list[str], list[str]]:
    """Devuelve (problemas, resumen)."""
    problemas: list[str] = []
    resumen: list[str] = []
    with ruta.open("rb") as f:
        datos = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    try:
        try:
            raiz = list(cajas(datos, 0, len(datos)))
        except Fallo as e:
            return [f"nivel 0: {e}"], []
        for c in raiz:
            revisa_arbol(datos, c, problemas)
        zonas = mdats(datos)
        resumen.append("mdat " + ", ".join(f"[{o}, {o + t})" for o, t in zonas))
        # pasp del track de vídeo
        video = None
        for c in raiz:
            if c.tipo != b"moov":
                continue
            for t in hijos(datos, c):
                clase, stbl = pista(datos, t) if t.tipo == b"trak" else ("", None)
                if clase == "vide" and stbl is not None:
                    video = stbl
                    break
        if video is None:
            problemas.append("sin pista de vídeo (hdlr 'vide')")
            return problemas, resumen
        stsd = busca(datos, video, b"stsd")
        entradas = list(hijos(datos, stsd)) if stsd else []
        if not entradas or entradas[0].tipo not in VISUAL:
            problemas.append(f"stsd sin VisualSampleEntry de vídeo ({entradas[0].tipo if entradas else 'vacío'})")
            return problemas, resumen
        entrada = entradas[0]
        pasp = [c for c in hijos(datos, entrada) if c.tipo == b"pasp"]
        if espera is None:
            if pasp:
                problemas.append(f"{len(pasp)} pasp donde no debía quedar ninguno")
        elif len(pasp) != 1:
            problemas.append(f"{len(pasp)} cajas pasp en {entrada.tipo.decode()}; debe haber exactamente 1")
        else:
            c = pasp[0]
            h, v = entero(datos, c.off + 8), entero(datos, c.off + 12)
            if c.tam != 16:
                problemas.append(f"pasp de {c.tam} B (la norma dice 16)")
            if (h, v) != espera:
                problemas.append(f"pasp {h}:{v}, se esperaba {espera[0]}:{espera[1]}")
            else:
                ancho = entero(datos, entrada.off + entrada.cab + 24, 2)
                alto = entero(datos, entrada.off + entrada.cab + 26, 2)
                dar = f"{ancho * h / (alto * v):.4f}" if alto and v else "?"
                resumen.append(f"pasp {h}:{v} ({entrada.tipo.decode()}, {ancho}×{alto}, SAR {h / v:.5f}, DAR {dar})")
        # muestras: dentro de un mdat y sin solapes dentro de la pista
        todas: list[tuple[int, int]] = []
        for c in raiz:
            if c.tipo != b"moov":
                continue
            for t in hijos(datos, c):
                if t.tipo != b"trak":
                    continue
                clase, stbl = pista(datos, t)
                if stbl is None:
                    continue
                try:
                    m = muestras(datos, stbl)
                except Fallo as e:
                    problemas.append(f"pista {clase or '?'}: {e}")
                    continue
                if any(not dentro((off, tam), zonas) for off, tam in m):
                    malas = [f"{off}+{tam}" for off, tam in m if not dentro((off, tam), zonas)]
                    problemas.append(f"pista {clase or '?'}: {len(malas)} muestras fuera de todo mdat, p. ej. {malas[0]}")
                sobra = solapes([(off, off + tam) for off, tam in m])
                if sobra:
                    problemas.append(f"pista {clase or '?'}: {len(sobra)} solapes, p. ej. {sobra[0]}")
                todas.extend(m)
                resumen.append(f"pista {clase or '?'}: {len(m)} muestras")
        resumen.insert(0, f"{len(todas)} muestras en total")
        # mismo contenido que el original, muestra a muestra
        if antes is not None:
            with antes.open("rb") as f:
                a = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                a_raiz = list(cajas(a, 0, len(a)))
                a_muestras: list[tuple[int, int]] = []
                for c in a_raiz:
                    if c.tipo != b"moov":
                        continue
                    for t in hijos(a, c):
                        if t.tipo == b"trak":
                            _, stbl = pista(a, t)
                            if stbl is not None:
                                a_muestras.extend(muestras(a, stbl))
                if len(todas) != len(a_muestras):
                    problemas.append(f"{len(todas)} muestras ahora y {len(a_muestras)} antes")
                else:
                    distintos = [k for k, ((o1, t1), (o2, t2)) in enumerate(zip(todas, a_muestras))
                                 if t1 != t2 or datos[o1:o1 + t1] != a[o2:o2 + t2]]
                    if distintos:
                        problemas.append(f"{len(distintos)} muestras con bytes distintos del original "
                                         f"(la primera, la {distintos[0]})")
                    else:
                        resumen.append(f"las {len(todas)} muestras son byte a byte las mismas que en {antes.name}")
                h1, h2 = hashlib.sha256(), hashlib.sha256()
                for o, t in zonas:
                    h1.update(datos[o:o + t])
                for o, t in mdats(a):
                    h2.update(a[o:o + t])
                resumen.append(f"mdat sha256 {h1.hexdigest()[:16]}…" + (" (idéntico al original)" if h1.digest() == h2.digest() else ""))
                if h1.digest() != h2.digest():
                    problemas.append("el contenido del mdat ha cambiado")
            finally:
                a.close()
    finally:
        datos.close()
    return problemas, resumen


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--antes", type=Path, help="original con el que comparar muestra a muestra")
    ap.add_argument("--sin-pasp", action="store_true", help="el fichero debe quedar sin pasp (-r)")
    ap.add_argument("--espera", default="27:32", help="SAR esperado como h:v (por defecto 27:32)")
    ap.add_argument("ficheros", nargs="+", type=Path)
    a = ap.parse_args(argv)
    try:
        espera = None if a.sin_pasp else tuple(int(x) for x in a.espera.split(":"))
    except ValueError:
        ap.error(f"--espera debe ser h:v, no {a.espera!r}")
    mal = 0
    for ruta in a.ficheros:
        problemas, resumen = valida(ruta, espera, a.antes)
        print(f"{ruta}: {'BIEN' if not problemas else 'MAL'}")
        for linea in resumen:
            print(f"  · {linea}")
        for linea in problemas:
            print(f"  ! {linea}")
        mal += bool(problemas)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
