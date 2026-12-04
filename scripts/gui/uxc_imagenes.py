"""G110/F4 — Imágenes de `image_*.uxc` (A6000 3.21): leer, codificar y sustituir iconos propios **en su sitio**.

Método vigente (F4/ICON-1, copiado de `omicron-emulator` `cfw/a7rv-menu/replace/tools/uxd.py`): los iconos propios **no añaden registros**. Se
sobrescribe el flujo de un registro que ya existe (mismo id, misma ranura, mismas w/h) y solo se actualiza su campo de longitud; los bytes que
sobran del flujo viejo se quedan donde estaban porque el lector acota por el campo de longitud. El fichero **no cambia de tamaño** y la tabla de
índice, el orden de los descriptores, los 90 registros C8 (nine-patch) y los desplazamientos quedan intactos. Así el `ResourceManager` de
`libObj.so` ve exactamente la misma base de datos que la de Sony y solo cambian los píxeles (CAM-394: reescribir el `.uxc` con registros nuevos
acababa en `assert ResourceManager.cpp(954)` en QEMU y en bucle al pulsar Fn en cámara).

Formato (VERIFICADO: las 38 de `image_Fn_Menu_169.uxc` y las 658+4 de `image_cmn_169.uxc` con tamaño de salida exacto se decodifican):
  * cabecera 16 B; cuenta de ranuras = u32 +12 & 0x1fff; id de la ranura i = primer id + i (0xc000 en `image_cmn`, deducido de cualquier registro); tabla u16 por ranura (índice en palabras desde
    `base` = 0x10 + 2·cuenta, 0xffff = vacía); registro de 20 B en `base + 4·t`: u16 id, u16 0x1a05, u32 formato (0xc0…), u16 ancho, u16 alto,
    u32 tamaño, u32 desplazamiento. Los de formato 0xc8… miden 40 B y llevan tamaño y desplazamiento en +32 y +36.
  * **Los datos están en `base + 4·t + 4 + desplazamiento`**: relativo al propio registro (G104 lo tomaba relativo a `base + 4` y solo acertaba con el
    primero; por eso sus iconos ISO no salían).
  * Datos = registros LZPT (`0xF0` LZ77 / `0x0F` almacenado, los del LDEC por hardware, `/dev/ldec`) de ≤ 4096 B de salida; salida = RGBA4444 (u16 LE,
    R en los 4 bits altos). Formato `0xc0…` (las 5 947 de `image_cmn_169`): filas lineales de ancho redondeado a 16. Formato `0xe0…` (las 38 de
    `image_Fn_Menu_169`, las de la A7S): mosaico Morton 8×8 con ancho y alto redondeados a 8.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from e25_27 import tpzl

VACIA, REG, SELLO, FORMATO = 0xFFFF, 20, 0x1A05, 0xC000_0000
RES_IMAGEN = 0x0205_0000


def _indice(d: bytes) -> tuple[int, int, int, list[int]]:
    n = struct.unpack_from("<I", d, 12)[0] & 0x1FFF
    base, tab = 0x10 + 2 * n, list(struct.unpack_from(f"<{n}H", d, 0x10))
    i = next(i for i, t in enumerate(tab) if t != VACIA)
    return n, base, struct.unpack_from("<H", d, base + 4 * tab[i])[0] - i, tab


def inflate(s: bytes) -> bytes:
    """Registros LZPT seguidos hasta el primero que no es `0xF0`/`0x0F` (relleno)."""
    out, i = bytearray(), 0
    while i < len(s) and s[i] in (0xF0, 0x0F):
        seg, i = tpzl._inflate_segment(s, i)
        out += seg
    return bytes(out)


def morton(w: int, h: int) -> np.ndarray:
    """Desplazamiento en píxeles de (y, x) en una textura en mosaico 8×8 de Morton (`gpu_raster.tile_index`)."""
    y, x = np.mgrid[0:h, 0:w]
    m = (x & 1) | (y & 1) << 1 | (x & 2) << 1 | (y & 2) << 2 | (x & 4) << 2 | (y & 4) << 3
    return ((y >> 3) * (w >> 3) + (x >> 3)) * 64 + m


def registros(d: bytes) -> dict[int, tuple[tuple, int]]:
    """{id: (registro, posición de los datos)} de las imágenes con datos."""
    _, base, _, tab = _indice(d)
    out = {}
    for t in tab:
        if t == VACIA:
            continue
        r = struct.unpack_from("<HHIHHII", d, base + 4 * t)
        if r[2] >> 24 in (0xC0, 0xE0):
            out[r[0]] = (r, base + 4 * t + 4 + r[6])
    return out


def decodifica(d: bytes, rid: int) -> np.ndarray:
    """RGBA u8 (alto, ancho, 4) de la imagen `rid`."""
    r, p = registros(d)[rid]
    w, h = r[3], r[4]
    px = np.frombuffer(inflate(d[p:p + r[5]]), "<u2")
    if r[2] >> 24 == 0xE0:
        w8, h8 = (w + 7) // 8 * 8, (h + 7) // 8 * 8
        assert len(px) == w8 * h8, (hex(rid), len(px), w8, h8)
        v = px[morton(w8, h8)][:h, :w]
    else:
        w16 = (w + 15) // 16 * 16
        assert len(px) == w16 * h, (hex(rid), len(px), w16, h)
        v = px.reshape(h, w16)[:, :w]
    return np.stack([(v >> s) & 15 for s in (12, 8, 4, 0)], -1).astype(np.uint8) * 17


def codifica(rgba: np.ndarray) -> bytes:
    """RGBA u8 (alto, ancho, 4) → datos LZPT del formato `0xc0` (filas de ancho redondeado a 16; registros LZ77 de 4096 B de salida, como Sony)."""
    h, w = rgba.shape[:2]
    a = np.zeros((h, (w + 15) // 16 * 16, 4), np.uint16)
    a[:, :w] = (rgba.astype(np.uint16) + 8) // 17
    raw = (a[..., 0] << 12 | a[..., 1] << 8 | a[..., 2] << 4 | a[..., 3]).astype("<u2").tobytes()
    return b"".join(tpzl.encode_lz(raw[i:i + tpzl.RECORD]) for i in range(0, len(raw), tpzl.RECORD))


def bloques(s: bytes) -> list[dict]:
    """Bloques LZPT de un flujo de registro: `{tipo, salida, consumido, grupos8, terminador_bit, resto_bits, distancias}`.

    Es el mismo esquema que descomprime el LDEC (y `tpzl._inflate_segment`), pero token a token para poder comprobar la forma: cada bloque no final
    tiene que dar exactamente 4096 B y el byte de flags no puede llevar bits puestos por encima del terminador (cero en los 39 295 bloques de Sony).
    """
    out, pos = [], 0
    while pos < len(s) and s[pos] in (0xF0, 0x0F):
        ini, tipo = pos, s[pos]
        pos += 1
        if tipo == 0x0F:
            datos, pos = tpzl._inflate_segment(s, ini)
            out.append({"tipo": tipo, "salida": len(datos), "consumido": pos - ini, "grupos8": 0, "terminador_bit": None,
                        "resto_bits": 0, "distancias": []})
            continue
        salida, grupos8, term, distancias = 0, 0, None, []
        while True:
            flags = s[pos]
            pos += 1
            if flags == 0:
                grupos8 += 1
                pos += 8
                salida += 8
                continue
            for bit in range(8):
                if not (flags >> bit) & 1:
                    pos += 1
                    salida += 1
                    continue
                a, c = s[pos], s[pos + 1]
                pos += 2
                d = ((a & 15) << 8) | c
                if d == 0:
                    term = bit
                    break
                assert d <= salida, (f"distancia {d} > salida {salida}")
                distancias.append(d)
                salida += tpzl._LENGTHS[a >> 4]
            if term is not None:
                break
        out.append({"tipo": tipo, "salida": salida, "consumido": pos - ini, "grupos8": grupos8, "terminador_bit": term,
                    "resto_bits": s[pos - 1] & ~((1 << (term + 1)) - 1), "distancias": distancias})
    return out


def esqueleto(nuevo: bytes, sony: bytes) -> list[str]:
    """Problemas si `nuevo` **no** es una sustitución en su sitio del `sony` de fábrica (lista vacía = solo cambian píxeles).

    Es la comprobación que habilita a un `.uxc` de imágenes a viajar en un paquete (CAM-394): mismo tamaño, misma cabecera y tabla de índice,
    mismos registros en el mismo sitio con el mismo formato y tamaño, longitudes nuevas ≤ viejas, ningún byte cambiado fuera de los flujos y de su
    campo de longitud, los 90 nine-patch C8 byte a byte y los flujos tocados con la forma de Sony (`conformidad`).
    """
    if len(nuevo) != len(sony):
        return [f"tamaño {len(nuevo)} B ≠ {len(sony)} B del de Sony"]
    n, base, _, tabla = _indice(sony)
    if _indice(nuevo)[:2] != (n, base) or nuevo[:base] != sony[:base]:
        return ["cabecera o tabla de índice distintas de las de Sony"]
    regs, otros = registros(sony), registros(nuevo)
    if sorted(regs) != sorted(otros):
        return ["el conjunto de registros de imagen no es el de Sony"]
    problemas, tocados = [], []
    mascara = np.zeros(len(sony), bool)
    for rid, (r, p) in regs.items():                                   # descriptores (20 B) y flujos de las imágenes 0xc0/0xe0
        ini = p - 4 - r[6]
        mascara[ini + 12:ini + 16] = True                              # campo de longitud
        mascara[p:p + r[5]] = True
        r2, p2 = otros[rid]
        if (r2[0], r2[2:5], p2) != (r[0], r[2:5], p) or sony[ini:ini + 12] != nuevo[ini:ini + 12] or sony[ini + 16:ini + 20] != nuevo[ini + 16:ini + 20]:
            problemas.append(f"{rid:#06x}: cambia el descriptor (formato, tamaño, posición u otro campo)")
            continue
        if r2[5] > r[5]:
            problemas.append(f"{rid:#06x}: longitud {r2[5]} B > {r[5]} B de Sony")
        if r2[5] != r[5] and nuevo[p + r2[5]:p + r[5]] != sony[p + r2[5]:p + r[5]]:
            problemas.append(f"{rid:#06x}: cambian los bytes del flujo viejo por detrás del nuevo")
        if nuevo[p:p + r2[5]] != sony[p:p + r2[5]]:
            tocados.append(rid)
    for t in tabla:                                                    # nine-patch C8: descriptor de 40 B y su flujo, intactos
        if t == VACIA:
            continue
        pos = base + 4 * t
        if sony[pos + 7] == 0xC8:
            size, offset = struct.unpack_from("<II", sony, pos + 32)
            ini = pos + 4 + offset
            mascara[pos:pos + 40] = True
            mascara[ini:ini + size] = True
            if nuevo[pos:pos + 40] != sony[pos:pos + 40] or nuevo[ini:ini + size] != sony[ini:ini + size]:
                problemas.append(f"C8 {sony[pos:pos + 2].hex()}: tocado")
    fuera = np.nonzero((np.frombuffer(nuevo, np.uint8) != np.frombuffer(sony, np.uint8)) & ~mascara)[0]
    if fuera.size:
        problemas.append(f"{fuera.size} bytes cambiados fuera de los flujos ({int(fuera[0]):#x}…)")
    return problemas + conformidad(nuevo, tocados)


def conformidad(d: bytes, ids=None) -> list[str]:
    """Problemas de forma de los registros de imagen (lista vacía = todo como Sony). `ids` = subconjunto; por defecto, todos.

    Comprueba lo que la reseña de `omicron-emulator` (`REVIEW-a7rv6.md` §3) exige a un `.uxc` tocado: etiqueta por bloque, referencias dentro del
    bloque, cada bloque no final de exactamente 4096 B, salida = ancho redondeado a 16 × alto × 2, bytes consumidos = longitud del descriptor,
    terminador presente y bits de flags por encima del terminador a cero.
    """
    problemas, regs = [], registros(d)
    for rid in sorted(regs if ids is None else set(ids)):
        r, p = regs[rid]
        w, h, largo, formato = r[3], r[4], r[5], r[2] >> 24
        if formato == 0xE0:
            esperado = ((w + 7) // 8 * 8) * ((h + 7) // 8 * 8) * 2
        elif formato == 0xC0:
            esperado = ((w + 15) // 16 * 16) * h * 2
        else:
            continue
        flujo = d[p:p + largo]
        if flujo[:1] not in (b"\xf0", b"\x0f"):
            problemas.append(f"{rid:#06x}: el flujo no empieza por 0xF0/0x0F")
            continue
        bl = bloques(flujo)
        if any(b["salida"] != tpzl.RECORD for b in bl[:-1]):
            problemas.append(f"{rid:#06x}: bloque no final distinto de 4096 B")
        if any(b["tipo"] == 0xF0 and (b["terminador_bit"] is None or b["resto_bits"]) for b in bl):
            problemas.append(f"{rid:#06x}: terminador ausente o bits de flags de más")
        if sum(b["consumido"] for b in bl) != largo:
            problemas.append(f"{rid:#06x}: consume {sum(b['consumido'] for b in bl)} B de {largo}")
        if sum(b["salida"] for b in bl) != esperado:
            problemas.append(f"{rid:#06x}: da {sum(b['salida'] for b in bl)} B, esperado {esperado}")
    return problemas


def reemplaza(d: bytes, pares: list[tuple[int, np.ndarray]]) -> bytes:
    """Igual que `_escribe` pero codificando las imágenes (el camino de una sola imagen)."""
    return _escribe(d, [(rid, img, codifica(img)) for rid, img in pares])


def _escribe(d: bytes, pares: list[tuple[int, np.ndarray, bytes]]) -> bytes:
    """Sustituye **en su sitio** el flujo de imágenes que ya existen en `d` (`[(id, RGBA, flujo)]`). Devuelve el fichero nuevo.

    No añade ni quita registros: tabla de índice, descriptores (salvo el campo de longitud), orden, desplazamientos y tamaño del fichero quedan
    igual. El flujo nuevo no puede ser mayor que el viejo (el LDEC lee exactamente la longitud del descriptor; los bytes que sobran no se leen) y
    el registro tiene que ser del formato `0xc0` y del mismo ancho y alto que la imagen.
    """
    e = bytearray(d)
    regs = registros(d)
    for rid, img, datos in pares:
        if rid not in regs:
            raise ValueError(f"{rid:#06x} no es una imagen de este fichero")
        r, p = regs[rid]
        if r[2] >> 24 != 0xC0:
            raise ValueError(f"{rid:#06x}: formato {r[2]:#x}, solo se sustituyen los 0xc0")
        if (r[3], r[4]) != (img.shape[1], img.shape[0]):
            raise ValueError(f"{rid:#06x}: {r[3]}x{r[4]} y la imagen es {img.shape[1]}x{img.shape[0]}")
        if len(datos) > r[5]:
            raise ValueError(f"{rid:#06x}: el flujo nuevo ({len(datos)} B) no cabe en el viejo ({r[5]} B)")
        e[p:p + len(datos)] = datos
        struct.pack_into("<I", e, p - 4 - r[6] + 12, len(datos))
    nuevo = bytes(e)
    for rid, img, _ in pares:                                # lo escrito se lee igual que la imagen (RGBA4444, ±8 por canal)
        if np.abs(decodifica(nuevo, rid).astype(int) - img.astype(int)).max() > 8:
            raise AssertionError(f"{rid:#06x}: lo leído no es la imagen que se escribió")
    return nuevo


def reemplaza_iconos(d: bytes, imagenes: list[np.ndarray], ocupadas=frozenset()) -> tuple[bytes, list[int]]:
    """Pone `imagenes` encima de imágenes de Sony **que nadie referencia** y devuelve `(fichero, [id de cada imagen])`.

    Candidatas: registros `0xc0` del mismo tamaño que la imagen, con flujo igual o mayor que el nuevo y con el id fuera de `ocupadas` (los ids que
    alguna biblioteca referencia como recurso `0x0205`). Reparto por mejor ajuste (la imagen de flujo más largo en la ranura más justa que le
    quepa) para no gastar las ranuras grandes. No se inventa ningún id: los nodos apuntan a ids de Sony ya presentes en la base de datos.
    """
    regs, usados, ids = registros(d), set(), []
    huecos = {rid: r[5] for rid, (r, _) in regs.items() if r[2] >> 24 == 0xC0 and rid not in ocupadas}
    flujos = [(k, img, codifica(img)) for k, img in enumerate(imagenes)]
    pares: list[tuple[int, np.ndarray, bytes]] = []
    for k, img, datos in sorted(flujos, key=lambda t: -len(t[2])):
        largo, h, w = len(datos), *img.shape[:2]
        libres = [(capacidad, rid) for rid, capacidad in huecos.items()
                  if rid not in usados and regs[rid][0][3] == w and regs[rid][0][4] == h and capacidad >= largo]
        if not libres:
            raise ValueError(f"no queda ninguna imagen de {img.shape[1]}x{img.shape[0]} con {largo} B libres para el icono {k}")
        rid = min(libres)[1]                 # mejor ajuste: la ranura más justa que quepa
        usados.add(rid)
        pares.append((rid, img, datos))
        ids.append((k, rid))
    nuevo = _escribe(d, pares)
    problemas = conformidad(nuevo, [rid for _, rid in ids])
    if problemas:
        raise AssertionError("; ".join(problemas[:5]))
    return nuevo, [rid for _, rid in sorted(ids)]


def anade(d: bytes, imagenes: list[np.ndarray], ocupadas=frozenset()) -> tuple[bytes, list[int]]:
    """Nombre histórico (lo llama `build_cfw_film.iconos_fn`): desde F4/ICON-1 **sustituye en su sitio**, no añade registros.

    Es `reemplaza_iconos`. El método que añadía ranuras y reconstruía el fichero sigue disponible como `crece` solo para reproducir CAM-394.
    """
    return reemplaza_iconos(d, imagenes, ocupadas)


def crece(d: bytes, imagenes: list[np.ndarray], ocupadas=frozenset()) -> tuple[bytes, list[int]]:
    """MÉTODO ANTIGUO (CAM-394, no usar en builds): añade `imagenes` en ranuras libres y reconstruye el fichero entero.

    Se conserva para reproducir el fallo en las pruebas: cambia el tamaño del fichero, escribe registros nuevos y mueve todos los datos.
    """
    n, base, primero, tab = _indice(d)
    libres = [primero + i for i in range(n - 1, -1, -1) if tab[i] == VACIA and primero + i not in ocupadas]
    assert len(libres) >= len(imagenes), "no hay ranuras libres"
    regs = sorted((primero + i, base + 4 * t) for i, t in enumerate(tab) if t != VACIA)
    largo = {rid: 2 * REG if d[p + 7] == 0xC8 else REG for rid, p in regs}
    inicio = {rid: p + 4 + struct.unpack_from("<I", d, p + largo[rid] - 4)[0]
              for rid, p in regs if d[p + 7] in (0xC0, 0xC8, 0xE0)}
    orden = sorted(inicio, key=inicio.__getitem__)
    assert orden == sorted(inicio), "los datos de origen no van en orden de id"
    trozo = {a: d[inicio[a]:inicio[b] if b else len(d)] for a, b in zip(orden, [*orden[1:], None])}
    entradas = {rid: (bytearray(d[p:p + largo[rid]]), trozo.get(rid)) for rid, p in regs}
    ids = []
    for img, rid in zip(imagenes, libres):
        datos = codifica(img)
        entradas[rid] = (bytearray(struct.pack("<HHIHHII", rid, SELLO, FORMATO, img.shape[1], img.shape[0], len(datos), 0)),
                         datos + b"\0" * (-len(datos) % 4))
        ids.append(rid)
    fin_regs = sum(len(r) for r, _ in entradas.values())
    assert fin_regs // 4 <= 0xFFFF and (base + fin_regs) % 4 == 0
    tabla, zona_r, zona_d = bytearray(d[:base]), bytearray(), bytearray()
    for rid in sorted(entradas):
        reg, bloque = entradas[rid]
        struct.pack_into("<H", tabla, 0x10 + 2 * (rid - primero), len(zona_r) // 4)
        if bloque is not None:
            struct.pack_into("<I", reg, len(reg) - 4, fin_regs + len(zona_d) - len(zona_r) - 4)
            zona_d += bloque
        zona_r += reg
    return bytes(tabla + zona_r + zona_d), ids
