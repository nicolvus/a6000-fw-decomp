#!/usr/bin/env python3
"""Guarda de sello: impide empaquetar una WBI1 (nflasha5) inconsistente o no declarada.

Solo lee ficheros del PC. No instala, no empaqueta, no toca la cámara, no lanza QEMU.

Uso (raíz del repo):
  python3 scripts/wbi/guarda_sello.py CANDIDATO [--base BASE] [--acta ACTA.json]
      [--nueva-acta BORRADOR.json] [--paquete DIR] [--paquete-base DIR] [--json SALIDA]
      [--vector 0x800523bc]

CANDIDATO es la WBI1 que se va a empaquetar como `0700_part_image/dev/nflasha5`: un fichero
(la WBI recortada o un volcado de RAM de 60 MiB que empieza por ella) o una carpeta con
`part00.bin … part07.bin`. BASE es la WBI1 del paquete del que se parte (p. ej. la del 4.20):
su delta se compara página a página. ACTA es el JSON que declara, con motivo, cada diferencia
permitida frente a BASE (`--nueva-acta` escribe un borrador para revisarlo a mano).

Qué comprueba (todas las reglas salen de ficheros de este repo, no de valores inventados):
  1. Contrato del miembro (`audita_cfw.py`, `tests/test_wbi_escalera.py`): firma `WBI1`,
     `resumeVector` = entrada `_ssboot` (`0x800523bc`), longitud = 0x40000 + dataSize + 32·nsec.
  2. Reglas de Loader3 (`escalera.valida_loader3`): sector 0x200, kernelChecksum 0x0f0f0f0f
     salvo flag&4, meta-checksum de cada sección, Σsize = dataSize, Σosize = oDataSize,
     vector alineado y no nulo. Más: version 0x20060224, flag&1 (comprimida), secciones
     alineadas a 4096 B, ordenadas y sin solaparse.
  3. Escalera SSBI leída de la propia imagen (lo mismo que `escalera.entradas`, sin capstone):
     las cuatro entradas `mov r1,#1..#4` + `b` común + `sub/adr r0,pc` + `str r1,[r0]`, que la
     entrada con stat 4 sea la del `resumeVector` y que el destino sea la palabra de estado.
  4. Contenido sellado que la cámara y el firmware comparten en las tres instantáneas medidas
     (`reports/emu-wbi-100/tema-43` §5 y el 3.21 de fábrica, VERIFICADO EN BYTES):
     `[0x800523a0]=2` (ssboot_stat), `[0x803946bc]=0` (pm_is_mem_alive), `[0x8037947c]=4` (pm).
     Direcciones en el espacio de la cabecera (VA de `Ram` + 0x40000000).
  5. Delta frente a BASE, a nivel de página de 4096 B y de campo de cabecera. Toda diferencia
     tiene que estar declarada en el acta con su motivo; y toda entrada del acta tiene que
     aparecer (un acta obsoleta también se rechaza). No se pueden declarar: `numSections`,
     el reparto/tamaño de secciones ni la ventana de la escalera (0x800523a0..0x800523cc).
  6. Paquete (`--paquete`): el miembro `nflasha5` es exactamente la WBI auditada y su línea de
     `0701_part_image_sum/part_image.sum` cuadra en CRC-32 y tamaño (formato de `e25_27/sums.py`).
     Con `--paquete-base` solo pueden cambiar `nflasha5` y `part_image.sum`.

Sale 0 si el sello es consistente y está declarado; 1 si hay cualquier inconsistencia (incluida
un acta que no casa); 2 si no se pudo auditar (fichero ilegible, imagen no descomprimible, acta
ilegible). Un 2 nunca es un aprobado.

Límite: esto no acredita comportamiento. Que la WBI sea coherente y el delta esté declarado no
demuestra que la cámara reanude sin apagarse; eso lo decide `audita_wbi.py` (0 fallos) y la
prueba en el emulador o en la cámara.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import json
import struct
import sys
import zlib
from pathlib import Path

CABECERA = 0x40000
SECTOR = 0x200
PAGINA = 4096
VERSION = 0x20060224          # fwtool/sony/wbi.py: wbiHeaderVersion
VECTOR_SSBOOT = 0x800523BC    # escalera: entrada _ssboot; medido en 3.21, 4.11 y 4.20
STAT = 0x800523A0             # ssboot_stat (VA Ram 0x400523a0)
VENTANA = (STAT, STAT + 0x2C)  # escalera + estado: no se sella (tema 43 §5)
CONTENIDO = {0x803946BC: 0, 0x8037947C: 4}  # pm_is_mem_alive, pm state (tema 43 §5)
CAMPOS = ("magic", "numSections", "flag", "resumeVector", "version", "sectorSize", "dataSize",
          "kernelStart", "kernelSize", "kernelChecksum", "oDataSize")
# Únicos campos de cabecera que un sellado puede cambiar (recomprimir cambia tamaño y checksums).
MUTABLES = ("flag", "dataSize", "kernelChecksum", "oDataSize")
PD = "0700_part_image/dev/"
SUMA = "0701_part_image_sum/part_image.sum"
SELLADOS = (PD + "nflasha5", SUMA)
ESQUEMA = "a6000.guarda-sello.v1"
LENGTHS = list(range(3, 17)) + [32, 64]


def sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def h32(v: int) -> str:
    return f"{v:#010x}"


def _inflate(bloque: bytes, pos: int) -> tuple[bytes, int]:
    """Un registro LZ77 (0x0f almacenado, 0xf0 comprimido); formato de fwtool/lz77 y e25_27."""
    if pos >= len(bloque):
        raise ValueError("registro LZ77 truncado")
    tipo = bloque[pos]
    pos += 1
    if tipo == 0x0F:
        if pos + 3 > len(bloque):
            raise ValueError("registro almacenado truncado")
        n = struct.unpack_from("<H", bloque, pos + 1)[0]
        pos += 3
        if pos + n > len(bloque):
            raise ValueError("registro almacenado truncado")
        return bloque[pos:pos + n], pos + n
    if tipo != 0xF0:
        raise ValueError(f"tipo LZ77 desconocido: {tipo:#x}")
    out = bytearray()
    while True:
        if pos >= len(bloque):
            raise ValueError("flujo LZ77 sin terminador")
        flags = bloque[pos]
        pos += 1
        if flags == 0:
            if pos + 8 > len(bloque):
                raise ValueError("grupo de 8 literales truncado")
            out += bloque[pos:pos + 8]
            pos += 8
            continue
        for bit in range(8):
            if not (flags >> bit) & 1:
                if pos >= len(bloque):
                    raise ValueError("literal truncado")
                out.append(bloque[pos])
                pos += 1
                continue
            if pos + 2 > len(bloque):
                raise ValueError("token de longitud/distancia truncado")
            b0, b1 = bloque[pos], bloque[pos + 1]
            pos += 2
            largo = LENGTHS[b0 >> 4]
            distancia = ((b0 & 0x0F) << 8) | b1
            if distancia == 0:
                return bytes(out), pos
            if distancia > len(out):
                raise ValueError(f"distancia {distancia} mayor que la salida {len(out)}")
            inicio = len(out) - distancia
            for i in range(largo):
                out.append(out[inicio + i])


def descomprime(carga: bytes, olen: int) -> bytes:
    out, pos = bytearray(), 0
    while len(out) < olen:
        trozo, pos = _inflate(carga, pos)
        out += trozo
    if len(out) != olen:
        raise ValueError(f"sección de {len(out)} B, esperado {olen} B")
    return bytes(out)


def secciones(d: bytes) -> list[list[int]]:
    nsec, rd = struct.unpack_from("<I", d, 4)[0], struct.unpack_from("<I", d, 24)[0]
    if nsec > 0x4000:
        raise ValueError(f"número de secciones absurdo: {nsec}")
    return [list(struct.unpack_from("<8I", d, CABECERA + rd + 32 * i)) for i in range(nsec)]


class Contenido:
    """RAM de la instantánea: secciones descomprimidas, direcciones del espacio de la cabecera."""

    def __init__(self, tramos: list[tuple[int, bytes]]):
        self.tramos = sorted(tramos)
        self.inicios = [a for a, _ in self.tramos]

    def read(self, a: int, n: int) -> bytes:
        i = bisect.bisect_right(self.inicios, a) - 1
        if i < 0:
            raise KeyError(f"{a:#x} fuera de toda sección")
        base, datos = self.tramos[i]
        if a + n > base + len(datos):
            raise KeyError(f"{a:#x}+{n} cruza el final de su sección ({base:#x}+{len(datos)})")
        return datos[a - base:a - base + n]

    def u32(self, a: int) -> int:
        return struct.unpack("<I", self.read(a, 4))[0]


def escalera(c: Contenido) -> dict[int, int]:
    """Decodifica las cuatro entradas SSBI sin capstone (patrón fijo medido en 3.21/4.11/4.20)."""
    base = STAT + 4
    palabras = struct.unpack("<8I", c.read(base, 32))
    mapa, destinos = {}, set()
    for i in range(4):
        mov, salto = palabras[2 * i], palabras[2 * i + 1]
        if mov & 0xFFFFF000 != 0xE3A01000:
            raise ValueError(f"entrada {i}: no es `mov r1,#stat` ({mov:#010x})")
        stat = mov & 0xFF
        if stat not in (1, 2, 3, 4):
            raise ValueError(f"entrada {i}: stat {stat} fuera de 1..4")
        if salto >> 24 != 0xEA:
            raise ValueError(f"entrada {i}: no es `b` ({salto:#010x})")
        rel = salto & 0xFFFFFF
        if rel & 0x800000:
            rel -= 0x1000000
        mapa[base + 8 * i] = stat
        destinos.add(base + 8 * i + 4 + 8 + rel * 4)  # pc de la `b` (base+8i+4) + 8
    if sorted(mapa.values()) != [1, 2, 3, 4]:
        raise ValueError(f"stats repetidos o fuera de orden: {sorted(mapa.values())}")
    if len(destinos) != 1:
        raise ValueError(f"las cuatro entradas no saltan al mismo bloque: {sorted(hex(x) for x in destinos)}")
    comun = destinos.pop()
    w0, w1 = struct.unpack("<2I", c.read(comun, 8))
    if w0 & 0xFFFFF000 == 0xE24F0000:      # sub r0, pc, #inm
        destino = comun + 8 - (w0 & 0xFF)
    elif w0 & 0xFFFFF000 == 0xE28F0000:    # adr r0, ...
        destino = comun + 8 + (w0 & 0xFF)
    else:
        raise ValueError(f"bloque común: no es `sub/adr r0,pc` ({w0:#010x})")
    if w1 != 0xE5801000 or destino != STAT:  # str r1,[r0]
        raise ValueError(f"el bloque común no escribe en {STAT:#x}: {w1:#010x} -> {destino:#x}")
    return mapa


def lee(ruta: Path) -> bytes:
    if ruta.is_dir():
        trozos = sorted(ruta.glob("part*.bin"))
        if [p.name for p in trozos] != [f"part{i:02d}.bin" for i in range(8)]:
            raise ValueError(f"{ruta}: se esperan part00.bin … part07.bin")
        return b"".join(p.read_bytes() for p in trozos)
    return ruta.read_bytes()


def analiza(d: bytes, vector: int) -> tuple[dict, list[str], list[dict]]:
    """Cabecera, tabla y Loader3. Devuelve (info, violaciones, secciones). No descomprime."""
    mal: list[str] = []
    if len(d) < CABECERA + 44:
        return {}, [f"imagen de {len(d)} B: no llega a la cabecera"], []
    campos = dict(zip(CAMPOS, struct.unpack_from("<4s10I", d, 0), strict=True))
    info = {k: (v.decode("latin1") if isinstance(v, bytes) else v) for k, v in campos.items()}
    if campos["magic"] != b"WBI1":
        mal.append(f"firma {campos['magic']!r}, se exige b'WBI1'")
    if campos["version"] != VERSION:
        mal.append(f"version {campos['version']:#x}, se exige {VERSION:#x}")
    if campos["sectorSize"] != SECTOR:
        mal.append(f"sectorSize {campos['sectorSize']:#x}, se exige {SECTOR:#x}")
    if not campos["flag"] & 1:
        mal.append(f"flag {campos['flag']:#x} sin el bit 1 (WBI comprimida)")
    if not campos["flag"] & 4 and campos["kernelChecksum"] != 0x0F0F0F0F:
        mal.append(f"kernelChecksum {campos['kernelChecksum']:#x} (flag sin el bit 4)")
    if campos["resumeVector"] != vector:
        mal.append(f"resumeVector {campos['resumeVector']:#x}, se exige {vector:#x} (_ssboot)")
    if not campos["resumeVector"] or campos["resumeVector"] % 4:
        mal.append(f"resumeVector {campos['resumeVector']:#x} desalineado o nulo")
    if not 0 < campos["numSections"] <= 0x4000:
        mal.append(f"numSections {campos['numSections']} fuera de rango")
        return info, mal, []
    exacto = CABECERA + campos["dataSize"] + 32 * campos["numSections"]
    if exacto != len(d):
        mal.append(f"longitud {len(d)} B ≠ 0x40000 + dataSize + 32·{campos['numSections']} = {exacto} B")
    try:
        tabla = secciones(d)
    except (struct.error, ValueError) as e:
        return info, mal + [f"tabla de secciones ilegible: {e}"], []
    suma_r = suma_o = 0
    lista = []
    for i, e in enumerate(tabla):
        addr, size, _cks, _flag, osize, _virt, _pad, meta = e
        acc = 0x0F0F0F0F
        for x in e[:7]:
            acc ^= x
        if acc != meta:
            mal.append(f"sección {i}: meta-checksum {meta:#x} ≠ {acc:#x}")
        if addr % PAGINA or osize % PAGINA or not osize:
            mal.append(f"sección {i}: {addr:#x}+{osize:#x} no alineada a página o vacía")
        suma_r += size
        suma_o += osize
        lista.append({"addr": h32(addr), "size": size, "osize": osize})
    # La tabla no va ordenada por dirección (medido en el 3.21 de fábrica): se ordena para el solape.
    fin = 0
    for i in sorted(range(len(tabla)), key=lambda k: tabla[k][0]):
        addr, osize = tabla[i][0], tabla[i][4]
        if addr < fin:
            mal.append(f"sección {i}: solapa con la anterior ({addr:#x} < {fin:#x})")
        fin = max(fin, addr + osize)
    if suma_r != campos["dataSize"]:
        mal.append(f"Σsize {suma_r} ≠ dataSize {campos['dataSize']}")
    if suma_o != campos["oDataSize"]:
        mal.append(f"Σosize {suma_o} ≠ oDataSize {campos['oDataSize']}")
    return info, mal, lista


def contenido(d: bytes, tabla: list[list[int]]) -> tuple[Contenido, str, list[str]]:
    """Descomprime todas las secciones; contraste con e25_27 si está disponible."""
    avisos: list[str] = []
    cargas, off = [], CABECERA
    for e in tabla:
        cargas.append(d[off:off + e[1]])
        off += e[1]
    tramos = [(e[0], descomprime(c, e[4])) for e, c in zip(tabla, cargas, strict=True)]
    modo = "local"
    try:
        spec = importlib.util.find_spec("e25_27.tpzl")
    except (ImportError, ValueError):
        spec = None
    if spec is not None:
        from e25_27.tpzl import _inflate_segment  # type: ignore[import-not-found]

        for i, (e, c) in enumerate(zip(tabla, cargas, strict=True)):
            ref, pos = bytearray(), 0
            while len(ref) < e[4]:
                trozo, pos = _inflate_segment(c, pos)
                ref += trozo
            if bytes(ref) != tramos[i][1]:
                raise ValueError(f"el descompresor local y e25_27 discrepan en la sección {i}")
        modo = "local + e25_27"
    else:
        avisos.append("e25_27 no importable: descompresión solo local (contrastada con fwtool en el informe)")
    return Contenido(tramos), modo, avisos


def diffs(cand: Contenido, base: Contenido, tabla_c: list[list[int]], tabla_b: list[list[int]],
          cab_c: dict, cab_b: dict) -> dict:
    """Diferencias (base → candidato) a nivel de página y de campo de cabecera."""
    salida: dict = {"cabecera": [], "secciones": [], "paginas": []}
    for k in CAMPOS:
        if cab_c[k] != cab_b[k]:
            salida["cabecera"].append({"campo": k, "antes": cab_b[k], "despues": cab_c[k]})
    if len(tabla_c) != len(tabla_b):
        salida["secciones"].append({"motivo": "cambia el número de secciones",
                                    "antes": len(tabla_b), "despues": len(tabla_c)})
    for i, (b, c) in enumerate(zip(tabla_b, tabla_c, strict=True)):
        if (b[0], b[4]) != (c[0], c[4]):
            salida["secciones"].append({"indice": i, "antes": f"{b[0]:#x}+{b[4]:#x}",
                                        "despues": f"{c[0]:#x}+{c[4]:#x}"})
    for i, (addr, datos) in enumerate(cand.tramos):
        b_addr, b_datos = base.tramos[i] if i < len(base.tramos) else (None, b"")
        if b_addr != addr or len(b_datos) != len(datos):
            continue  # ya está en "secciones"
        for off in range(0, len(datos), PAGINA):
            p, q = datos[off:off + PAGINA], b_datos[off:off + PAGINA]
            if p != q:
                salida["paginas"].append({"va": h32(addr + off), "antes": sha(q), "despues": sha(p)})
    return salida


def cuadra_acta(dif: dict, acta: dict) -> list[str]:
    """El acta declara exactamente las diferencias observadas, cada una con motivo."""
    mal: list[str] = []
    if acta.get("esquema") != ESQUEMA:
        mal.append(f"acta: esquema {acta.get('esquema')!r} ≠ {ESQUEMA!r}")
    declaradas = {(x.get("va"), x.get("antes"), x.get("despues")) for x in acta.get("paginas", [])}
    observadas = {(x["va"], x["antes"], x["despues"]) for x in dif["paginas"]}
    for va, antes, despues in sorted(observadas - declaradas):
        mal.append(f"página {va} sin declarar en el acta ({antes[:12]} → {despues[:12]})")
    for va, antes, despues in sorted(declaradas - observadas):
        mal.append(f"el acta declara la página {va} y esa página no cambia ({antes[:12]} → {despues[:12]})")
    for x in acta.get("paginas", []):
        try:
            va = int(str(x.get("va")), 16)
        except ValueError:
            mal.append(f"acta: página con va ilegible: {x.get('va')!r}")
            continue
        if va < VENTANA[1] and va + PAGINA > VENTANA[0]:
            mal.append(f"el acta intenta sellar la ventana de la escalera ({x['va']}): no es declarable")
        if not str(x.get("motivo", "")).strip() or "PENDIENTE" in str(x.get("motivo", "")):
            mal.append(f"el acta no justifica la página {x.get('va')}")
    campos = {x.get("campo"): x for x in acta.get("cabecera", [])}
    for x in dif["cabecera"]:
        d = campos.get(x["campo"])
        if d is None:
            mal.append(f"cabecera: campo {x['campo']} cambia sin declarar ({x['antes']} → {x['despues']})")
            continue
        if (d.get("antes"), d.get("despues")) != (x["antes"], x["despues"]):
            mal.append(f"cabecera: el acta no casa en {x['campo']} ({d.get('antes')} → {d.get('despues')}"
                       f" frente a {x['antes']} → {x['despues']})")
        if x["campo"] not in MUTABLES:
            mal.append(f"cabecera: {x['campo']} no es declarable (solo {', '.join(MUTABLES)})")
        if not str(d.get("motivo", "")).strip() or "PENDIENTE" in str(d.get("motivo", "")):
            mal.append(f"cabecera: el acta no justifica {x['campo']}")
    for nombre in campos.keys() - {x["campo"] for x in dif["cabecera"]}:
        mal.append(f"cabecera: el acta declara {nombre} y ese campo no cambia")
    mal += [f"sección: {x}" for x in dif["secciones"]]
    return mal


def revisa_paquete(paquete: Path, wbi: bytes, paquete_base: Path | None) -> list[str]:
    mal: list[str] = []
    miembro = paquete / (PD + "nflasha5")
    if not miembro.is_file():
        return [f"paquete: falta {PD}nflasha5"]
    leido = miembro.read_bytes()
    if leido != wbi:
        mal.append(f"paquete: {PD}nflasha5 no es la WBI auditada ({len(leido)} B frente a {len(wbi)} B)")
    sumas = paquete / SUMA
    if not sumas.is_file():
        return mal + [f"paquete: falta {SUMA}"]
    linea = next((ln for ln in sumas.read_text().splitlines()
                  if len(ln.split(",")) >= 11 and ln.split(",")[10] == "dev/nflasha5"), None)
    if linea is None:
        mal.append("paquete: part_image.sum sin la línea de dev/nflasha5")
    else:
        campos = linea.split(",")
        if campos[2] != f"{len(wbi):08x}":
            mal.append(f"paquete: part_image.sum da tamaño {campos[2]} y el miembro mide {len(wbi):08x}")
        if campos[1] != f"{zlib.crc32(wbi) & 0xFFFFFFFF:08x}":
            mal.append(f"paquete: part_image.sum da CRC-32 {campos[1]} y el miembro da "
                       f"{zlib.crc32(wbi) & 0xFFFFFFFF:08x}")
    if paquete_base is not None:
        def miembros(p: Path) -> dict[str, str]:
            return {str(f.relative_to(p)): sha(f.read_bytes())
                    for f in sorted(p.rglob("*")) if f.is_file()}
        a, b = miembros(paquete_base), miembros(paquete)
        for n in sorted(a.keys() - b.keys()):
            mal.append(f"paquete: desaparece {n} respecto del paquete base")
        for n in sorted(b.keys() - a.keys()):
            mal.append(f"paquete: aparece {n} respecto del paquete base")
        for n in sorted(a.keys() & b.keys()):
            if a[n] != b[n] and n not in SELLADOS:
                mal.append(f"paquete: cambia {n}, que no es del sello (solo {', '.join(SELLADOS)})")
    return mal


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("candidato", type=Path)
    p.add_argument("--base", type=Path, help="WBI1 del paquete del que se parte (4.20): su delta se declara")
    p.add_argument("--acta", type=Path, help="JSON con las diferencias permitidas y su motivo")
    p.add_argument("--nueva-acta", type=Path, help="escribe un borrador de acta con lo observado y sale 1")
    p.add_argument("--paquete", type=Path, help="carpeta del paquete a instalar (miembros del tar)")
    p.add_argument("--paquete-base", type=Path, help="carpeta del paquete del que se parte")
    p.add_argument("--json", type=Path, help="informe completo")
    p.add_argument("--vector", type=lambda x: int(x, 0), default=VECTOR_SSBOOT)
    args = p.parse_args()

    try:
        d = lee(args.candidato)
    except (OSError, ValueError) as e:
        print(f"NO AUDITABLE: {e}", file=sys.stderr)
        return 2
    if len(d) < CABECERA + 44:
        print(f"RECHAZADO: imagen de {len(d)} B, no llega a la cabecera")
        return 1
    nsec, rd = struct.unpack_from("<I", d, 4)[0], struct.unpack_from("<I", d, 24)[0]
    exacto = CABECERA + rd + 32 * nsec
    recortado = len(d) - exacto if 0 < nsec <= 0x4000 else 0
    if recortado > 0:
        d = d[:exacto]
    info, mal, lista = analiza(d, args.vector)
    informe: dict = {"esquema": ESQUEMA, "candidato": str(args.candidato), "sha256": sha(d),
                     "bytes": len(d), "cabecera": info, "secciones": lista,
                     "recortado_bytes": max(recortado, 0), "violaciones": list(mal)}
    if mal:
        informe["veredicto"] = "RECHAZADO"
        print(f"RECHAZADO {args.candidato}: {len(mal)} violaciones de cabecera")
        for x in mal:
            print("  ", x)
        if args.json:
            args.json.write_text(json.dumps(informe, indent=1, ensure_ascii=False))
        return 1
    try:
        tabla = secciones(d)
        c, modo, avisos = contenido(d, tabla)
    except (ValueError, KeyError, struct.error) as e:
        print(f"NO AUDITABLE: contenido: {e}", file=sys.stderr)
        return 2
    informe["descompresor"] = modo
    informe["avisos"] = avisos
    mal = []
    mapa: dict[int, int] = {}
    try:
        mapa = escalera(c)
        informe["escalera"] = {h32(k): v for k, v in mapa.items()}
    except (ValueError, KeyError) as e:
        mal.append(f"escalera SSBI: {e}")
    for a, v in CONTENIDO.items():
        try:
            leido = c.u32(a)
        except KeyError as e:
            mal.append(f"contenido: {e}")
            continue
        if leido != v:
            mal.append(f"contenido: [{a:#x}] = {leido:#x}, se exige {v:#x} (tema 43 §5)")
    if info["resumeVector"] not in mapa:
        mal.append(f"la escalera no tiene entrada en el resumeVector {info['resumeVector']:#x}")
    elif mapa[info["resumeVector"]] != 4:
        mal.append(f"el resumeVector {info['resumeVector']:#x} no es la entrada stat 4")
    if args.base is not None:
        try:
            b = lee(args.base)
            if len(b) < CABECERA + 44:
                raise ValueError(f"la base mide {len(b)} B")
            nsec_b, rd_b = struct.unpack_from("<I", b, 4)[0], struct.unpack_from("<I", b, 24)[0]
            b = b[:CABECERA + rd_b + 32 * nsec_b]
            info_b, mal_b, _ = analiza(b, args.vector)
            if mal_b:
                raise ValueError(f"la base no pasa la guarda: {mal_b[:3]}")
            tabla_b = secciones(b)
            cb, _, _ = contenido(b, tabla_b)
        except (OSError, ValueError, KeyError, struct.error) as e:
            print(f"NO AUDITABLE: base: {e}", file=sys.stderr)
            return 2
        dif = diffs(c, cb, tabla, tabla_b, info, info_b)
        informe["base"] = {"ruta": str(args.base), "sha256": sha(b), "bytes": len(b)}
        informe["diferencias"] = dif
        if args.acta is None:
            if dif["paginas"] or dif["cabecera"] or dif["secciones"]:
                mal.append(f"hay {len(dif['paginas'])} páginas y {len(dif['cabecera'])} campos de cabecera "
                           "distintos de la base sin acta que los declare")
        else:
            try:
                acta = json.loads(args.acta.read_text())
            except (OSError, json.JSONDecodeError) as e:
                print(f"NO AUDITABLE: acta: {e}", file=sys.stderr)
                return 2
            if acta.get("base_sha256") not in (None, sha(b)):
                mal.append(f"el acta es de otra base ({acta.get('base_sha256')} ≠ {sha(b)})")
            mal += cuadra_acta(dif, acta)
        if args.nueva_acta is not None:
            acta = {"esquema": ESQUEMA, "base_sha256": sha(b), "candidato_sha256": sha(d),
                    "base": str(args.base),
                    "paginas": [{**x, "motivo": "PENDIENTE: revisar"} for x in dif["paginas"]],
                    "cabecera": [{**x, "motivo": "PENDIENTE: revisar"} for x in dif["cabecera"]
                                 if x["campo"] in MUTABLES]}
            args.nueva_acta.write_text(json.dumps(acta, indent=1, ensure_ascii=False) + "\n")
            print(f"borrador de acta en {args.nueva_acta}: {len(acta['paginas'])} páginas, "
                  f"{len(acta['cabecera'])} campos — revísalo y pásalo con --acta")
            mal.append("borrador de acta escrito: no es un veredicto")
    elif args.acta is not None:
        print("NO AUDITABLE: --acta sin --base no se puede comprobar", file=sys.stderr)
        return 2
    if args.paquete is not None:
        mal += revisa_paquete(args.paquete, d, args.paquete_base)
        informe["paquete"] = str(args.paquete)
    elif args.paquete_base is not None:
        print("NO AUDITABLE: --paquete-base sin --paquete", file=sys.stderr)
        return 2
    informe["violaciones"] = mal
    informe["veredicto"] = "RECHAZADO" if mal else "OK"
    print(f"{informe['veredicto']} {args.candidato}: WBI1 {info['numSections']} secciones, "
          f"vector {info['resumeVector']:#x}, {len(d)} B, sha256 {informe['sha256'][:16]}… [{modo}]")
    if recortado > 0:
        print(f"  recortados {recortado} B de cola (volcado de RAM, no forman parte del miembro)")
    for x in mal:
        print("  ", x)
    if args.json:
        args.json.write_text(json.dumps(informe, indent=1, ensure_ascii=False))
    return 1 if mal else 0


if __name__ == "__main__":
    raise SystemExit(main())
