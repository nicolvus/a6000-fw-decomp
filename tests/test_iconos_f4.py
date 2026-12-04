"""F4/ICON-1 — iconos propios de Film y PP sustituyendo imágenes de Sony **en su sitio** (`uxc_imagenes`, método de `omicron-emulator`).

El fallo que se cierra (CAM-394): `--iconos` añadía 53 registros nuevos a `image_cmn_169.uxc` y reconstruía el fichero entero (más grande, con todos
los datos movidos). En QEMU, la 4.13 daba `assert ResourceManager.cpp(954)` en la primera vista; en cámara, la 3.94/3.96/3.99 (y el 4.24 al pulsar Fn)
se colgaban. La bisección `--iconos-nativos` (nodos con icono y `.uxc` de fábrica) pintaba bien: el problema era el `.uxc` reescrito.

Método vigente: no se inventa ningún id ni se mueve ningún byte de sitio. Se elige una imagen de Sony que ninguna biblioteca referencia, del mismo
tamaño (70×60) y con flujo igual o mayor, y se sobrescribe su flujo RGBA4444; solo cambia el campo de longitud del descriptor. Así el fichero
conserva tamaño, tabla de índice, orden de descriptores, desplazamientos y los 90 registros C8 (nine-patch) de Sony.

Regresión: la primera prueba (tamaño y esqueleto) **falla con el método antiguo** (`uxc_imagenes.crece`), que es lo que se ejecutaba antes.
"""
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts"), str(ROOT / "scripts/lut")]
import iconos_film as I
import iso_ui_recursos as R
import reempaqueta_cfw as RE
import uxc_imagenes as U

USR = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked"
UXC = USR / "share/app/image_cmn_169.uxc"
falta = pytest.mark.skipif(not UXC.is_file(), reason="falta el /usr de la 3.21 (firmware no versionado)")


# ------------------------------------------------------------------ fichero sintético (pruebas sin firmware)


def sintetico(imagenes, formato=U.FORMATO, ancho=None, alto=None) -> bytes:
    """Un `.uxc` mínimo válido con `imagenes` (RGBA) en ids 0xc000…, descriptores contiguos y datos en orden de id."""
    n = len(imagenes)
    base = 0x10 + 2 * n
    flujos = [U.codifica(img) for img in imagenes]
    tabla = b"".join(struct.pack("<H", 5 * k) for k in range(n))        # 20 B por descriptor = 5 palabras
    herederos, datos = bytearray(), bytearray()
    for k, (img, flujo) in enumerate(zip(imagenes, flujos)):
        inicio = base + 20 * n + len(datos)                            # datos tras los n descriptores
        herederos += struct.pack("<HHIHHII", 0xC000 + k, U.SELLO, formato, ancho or img.shape[1], alto or img.shape[0],
                                 len(flujo), inicio - (base + 20 * k + 4))
        datos += flujo + b"\0" * (-len(flujo) % 4)
    cabecera = b"uxd\x07" + bytes(4) + struct.pack("<HHI", 8, 0x2E, n)
    return bytes(cabecera + tabla + herederos + datos)


def test_sin_imagenes_devuelve_el_fichero_tal_cual():
    d = sintetico([np.zeros((16, 16, 4), np.uint8)])
    assert U.reemplaza(d, []) == d


def test_no_cabe_o_no_coincide_el_tamano_lanza():
    d = sintetico([np.zeros((16, 16, 4), np.uint8)], ancho=16, alto=16)
    ruido = np.arange(16 * 16 * 4, dtype=np.uint16).reshape(16, 16, 4).astype(np.uint8) * 37   # poco compresible
    with pytest.raises(ValueError, match="no cabe"):
        U.reemplaza(d, [(0xC000, ruido)])
    with pytest.raises(ValueError, match="y la imagen es"):
        U.reemplaza(d, [(0xC000, np.zeros((32, 32, 4), np.uint8))])
    c8 = sintetico([np.zeros((16, 16, 4), np.uint8)], formato=0xC8000000)
    with pytest.raises(ValueError, match="no es una imagen"):
        U.reemplaza(c8, [(0xC000, np.zeros((16, 16, 4), np.uint8))])   # los nine-patch C8 no se tocan


def test_en_su_sitio_conserva_tamano_y_solo_cambia_flujo_y_longitud():
    a = np.zeros((16, 16, 4), np.uint8)
    rayas = np.zeros((16, 16, 4), np.uint8)
    rayas[::2, :, :] = 255                                                 # comprime peor: deja sitio al icono siguiente
    d = sintetico([a, rayas])
    b = np.zeros((16, 16, 4), np.uint8)
    b[2:14, 6:10] = 255
    nuevo = U.reemplaza(d, [(0xC001, b)])
    assert len(nuevo) == len(d)
    r, p = U.registros(d)[0xC001]
    cambian = np.nonzero(np.frombuffer(nuevo, np.uint8) != np.frombuffer(d, np.uint8))[0]
    assert cambian.size and cambian.max() < p + r[5]
    assert cambian.min() >= p - 4 - r[6] and nuevo[:p - 4 - r[6]] == d[:p - 4 - r[6]]   # nada cambia antes del descriptor
    assert U.registros(nuevo)[0xC000] == U.registros(d)[0xC000]                # el vecino, intacto
    assert (U.decodifica(nuevo, 0xC001) == b).all()                            # 16×16 con valores 0/255: exacto en RGBA4444
    assert U.conformidad(nuevo, [0xC001]) == []


def test_el_metodo_antiguo_crecia_el_fichero():
    """Caracterización de CAM-394: `crece` cambia el tamaño y mueve bytes; `anade` ya no lo hace."""
    a = np.zeros((16, 16, 4), np.uint8)
    rayas = np.zeros((16, 16, 4), np.uint8)
    rayas[::2, :, :] = 255
    d2 = bytearray(sintetico([a, rayas]))
    struct.pack_into("<H", d2, 0x10 + 2 * 1, 0xFFFF)     # deja la ranura 1 vacía (cuenta 2)
    d2 = bytes(d2)
    crecido, ids = U.crece(d2, [a], frozenset())
    assert ids == [0xC001] and len(crecido) != len(d2)   # registros nuevos y fichero más grande: el método prohibido
    sitio, ids2 = U.anade(d2, [a[:16, :16]], frozenset())
    assert ids2 == [0xC000] and len(sitio) == len(d2)     # en su sitio: mismo tamaño


def test_la_aprobacion_del_emulador_es_lo_unico_que_relaja_reempaqueta():
    """`reempaqueta_cfw.uxc_para_paquete`: el veto de CAM-394 solo se relaja con sustitución en su sitio **y** SHA-256 aprobado."""
    a = np.zeros((16, 16, 4), np.uint8)
    rayas = np.zeros((16, 16, 4), np.uint8)
    rayas[::2, :, :] = 255
    sony = sintetico([a, rayas])
    sitio = U.reemplaza(sony, [(0xC001, np.zeros((16, 16, 4), np.uint8))])
    r, p = U.registros(sony)[0xC001]
    mutado = bytearray(sony)
    struct.pack_into("<H", mutado, p - 4 - r[6] + 8, 17)                                 # ancho 17 en el descriptor: ya no es de Sony
    RE.uxc_para_paquete(RE.UXC_ICONOS, sony, sony, {})                                   # igual al de Sony: pasa siempre
    with pytest.raises(ValueError, match="sustitución en su sitio"):
        RE.uxc_para_paquete(RE.UXC_ICONOS, sony, bytes(mutado), {})
    with pytest.raises(ValueError, match="sin la aprobación del emulador"):
        RE.uxc_para_paquete(RE.UXC_ICONOS, sony, sitio, {})
    import hashlib
    RE.uxc_para_paquete(RE.UXC_ICONOS, sony, sitio, {RE.UXC_ICONOS: {"sha256": hashlib.sha256(sitio).hexdigest()}})
    with pytest.raises(ValueError, match="solo el banco de iconos"):
        RE.uxc_para_paquete(RE.UXC_IMAGENES[1], sony, sitio, {RE.UXC_ICONOS: {"sha256": hashlib.sha256(sitio).hexdigest()}})


# ------------------------------------------------------------------ sobre el image_cmn_169.uxc real


@pytest.fixture(scope="module")
def corrida():
    """Una sola pasada de los 53 iconos (43 s de codificación) para todas las pruebas."""
    if not UXC.is_file():
        pytest.skip("falta el /usr de la 3.21")
    d = UXC.read_bytes()
    film, pp = I.carga()
    ocupadas = R.refs_recurso([USR], 0x205)
    nuevo, ids = U.anade(d, film + pp, ocupadas)
    return d, nuevo, ids, film + pp


@falta
def test_anade_no_cambia_el_tamano_ni_el_esqueleto(corrida):
    d, nuevo, ids, imgs = corrida
    assert len(nuevo) == len(d), "el .uxc no puede cambiar de tamaño (CAM-394)"
    n, base = U._indice(d)[:2]
    assert U._indice(nuevo)[:2] == (n, base) and nuevo[:base] == d[:base]          # cabecera y tabla de índice, igual
    regs, regs2 = U.registros(d), U.registros(nuevo)
    assert sorted(regs) == sorted(regs2) and len(regs) == 5947
    assert len(ids) == len(imgs) == 53 and len(set(ids)) == 53
    assert all(rid in regs for rid in ids) and all(regs2[rid][1] == regs[rid][1] for rid in regs)
    c8 = [(r, p) for r, p in regs.values() if r[2] >> 24 != 0xC0]
    assert len(c8) == 0                                                            # `registros` no ve los C8
    for rid, (r, p) in regs2.items():                                              # descriptores: solo la longitud
        ini = p - 4 - r[6]
        if rid not in ids:
            assert nuevo[ini:ini + 20] == d[ini:ini + 20]
            assert nuevo[p:p + r[5]] == d[p:p + r[5]]


@falta
def test_los_90_c8_y_lo_no_tocado_quedan_byte_a_byte(corrida):
    d, nuevo, _, _ = corrida
    base, tabla = U._indice(d)[1], U._indice(d)[3]
    c8 = 0
    for i, t in enumerate(tabla):
        if t == U.VACIA:
            continue
        pos = base + 4 * t
        if d[pos + 7] == 0xC8:
            size, offset = struct.unpack_from("<II", d, pos + 32)
            ini = pos + 4 + offset
            assert nuevo[pos:pos + 40] == d[pos:pos + 40]                           # descriptor C8 intacto
            assert nuevo[ini:ini + size] == d[ini:ini + size]                       # flujo C8 intacto
            c8 += 1
    assert c8 == 90


@falta
def test_solo_cambian_flujos_y_longitudes(corrida):
    d, nuevo, ids, _ = corrida
    mascara = np.zeros(len(d), bool)
    for rid in ids:
        r, p = U.registros(d)[rid]
        mascara[p - 4 - r[6] + 12:p - 4 - r[6] + 16] = True                         # campo de longitud
        mascara[p:p + r[5]] = True                                                  # flujo viejo (el nuevo es más corto)
    fuera = np.nonzero((np.frombuffer(d, np.uint8) != np.frombuffer(nuevo, np.uint8)) & ~mascara)[0]
    assert fuera.size == 0, f"{fuera.size} bytes cambiados fuera de los flujos ({fuera[:8]})"


@falta
def test_los_flujos_nuevos_conforman_como_los_de_sony(corrida):
    d, nuevo, ids, _ = corrida
    assert U.conformidad(nuevo, ids) == []
    assert U.conformidad(nuevo) == []                                              # los 5 947, incluidos los tocados
    assert U.conformidad(d, [0xC000, 0xC7A6, 0xDC97]) == []


@falta
def test_cada_icono_se_lee_igual_que_se_escribio(corrida):
    _, nuevo, ids, imgs = corrida
    for img, rid in zip(imgs, ids):
        assert np.abs(U.decodifica(nuevo, rid).astype(int) - img.astype(int)).max() <= 8


@falta
def test_los_ids_son_de_sony_y_ninguna_biblioteca_los_referencia(corrida):
    d, _, ids, _ = corrida
    referenciados = referencias(USR)
    assert not (set(ids) & referenciados), [hex(x) for x in sorted(set(ids) & referenciados)]
    regs = U.registros(d)
    assert all(regs[rid][0][3:5] == (70, 60) and regs[rid][0][2] == U.FORMATO for rid in ids)


def referencias(usr: Path) -> set[int]:
    """Ids de `image_cmn_169` que algún fichero de /usr menciona como `0x0205xxxx` (4 bytes, en cualquier alineación)."""
    out = set()
    for p in usr.rglob("*"):
        if not p.is_file() or p.name == "image_cmn_169.uxc":
            continue
        b = p.read_bytes()
        if len(b) < 4:
            continue
        a = np.frombuffer(b, np.uint8)
        v = (a[:-3].astype(np.uint32) | a[1:-2].astype(np.uint32) << 8
             | a[2:-1].astype(np.uint32) << 16 | a[3:].astype(np.uint32) << 24)
        out |= {int(x) - 0x02050000 for x in np.unique(v[(v >= 0x0205C000) & (v <= 0x0205FFFF)])}
    return out
