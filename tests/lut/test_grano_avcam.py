"""FILM-16 — el motor de grano de `av-cam` (`scripts/lut/grano_avcam_patch.py`), medido y comprobado por bytes.

Cubre lo que el informe de F3 (`reports/grano-f3-avcam-20261204.md`) deja medido y lo que hay que vigilar para que no se estropee:

1. **fidelidad**: el motor Thumb-2 da el mismo byte que el modelo `plano` de `textura.py` (el gemelo de `textura.c` que este
   motor implementa; FILM-16 entrega el modelo `pelicula` por la SD, ver `reports/grano-f3-real-20261204.md`) con las tres
   intensidades y con las dos disposiciones de YC (plano `paso=1`, 4:2:2 entrelazado `paso=2`);
2. **no-op exacto**: con «Off» (índice 0) o un índice fuera de tabla el plano Y no cambia **ni un byte** y la cueva sale en 34
   instrucciones (no recorre la imagen);
3. **exactitud de las divisones**: la tabla de recíprocos que sustituye al `% (2a+1)` del C es exacta para todo `n < 256` y `a ≤ 26`,
   y `amp = grano·26·l·(255−l)/1625600` coincide con la fórmula del C en los 256 valores de `l` para las cuatro intensidades;
4. **bytes del paquete**: la ventana que escribe el parche (tabla + cueva + celda) cae en `ZONA_G18`, no solapa con nada de lo que
   convive con Film (Film, fb, ISO, NR, OpenGate, PP, LUT) ni toca ninguno de los ganchos (los cuatro `SITIOS_T` de Film y el del
   JPEG `0x438C6F68` siguen de fábrica: el parche **no engancha**, ver el docstring del módulo), y es idempotente;
5. **coste**: instrucciones por píxel medidas en Unicorn (el número que va al informe, con su extrapolación a 24 MP).

Uso: pytest tests/lut/test_grano_avcam.py -q
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut"), str(ROOT / "scripts/g57")]
import cfw_ajustes as cfw  # noqa: F401,I001  primero: cfw_ajustes → min_ss_patch → avcam_dinamico (orden de importación del worktree)
import avcam_dinamico as D
import film_patch
import film_userland as FU
import grano_avcam_patch as G
import lut_patch as L
import yc_handle_rea as YC

AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"


@pytest.fixture(scope="module")
def parcheado() -> tuple[bytes, bytes]:
    orig = AVCAM.read_bytes()
    return orig, G.apply_bytes(orig)


def _plano(w: int, h: int, paso: int = 1, stride: int | None = None) -> bytes:
    stride = stride or w * paso
    return bytes(bytearray((i * 7 + (i // stride) * 13) % 256 for i in range(stride * h)))


def _y(plano: bytes, w: int, h: int, paso: int = 1) -> bytes:
    stride = len(plano) // h
    return bytes(plano[y * stride + x * paso] for y in range(h) for x in range(w))


# ---------------------------------------------------------------- 1. fidelidad con el gemelo de la SD

@pytest.mark.parametrize("paso", (1, 2))
@pytest.mark.parametrize("indice,grano", (((1, 20), (2, 50), (3, 100))))
def test_el_motor_da_el_mismo_byte_que_textura_py(parcheado, indice, grano, paso):
    """Con la misma imagen en gris, el motor de av-cam y `textura.aplica` (lo que se midió con la SD) coinciden byte a byte."""
    _orig, p = parcheado
    w, h = 40, 9
    plano = _plano(w, h, paso)
    out, _n = G.emula(p, w, h, w * paso, paso=paso, indice=indice, y=plano)
    assert _y(out, w, h, paso) == G.referencia(_y(plano, w, h, paso), w, grano)


def test_la_amplitud_es_la_de_textura_c(parcheado):
    """`GRANO_MAX` 26 LSB con la intensidad 100 en medios tonos y nada en negro ni en blanco: la envolvente `l·(255−l)`."""
    amp = [G.GRANO_VAL[3] * G.GRANO_MAX * l * (255 - l) // G.DEN for l in range(256)]
    assert max(amp) == 26 and amp[0] == amp[255] == 0 and amp.index(26) in (127, 128)
    assert [G.GRANO_VAL[i] * G.GRANO_MAX * 127 * 128 // G.DEN for i in range(4)] == [0, 5, 13, 26]


# ---------------------------------------------------------------- 2. no-op exacto con grano Off

@pytest.mark.parametrize("indice", (0, 4, 7, 0xFF))
def test_grano_off_no_toca_un_byte_y_sale_por_la_puerta_de_atras(parcheado, indice):
    """«Off» (0) o un índice que la tabla no conoce: el plano sale idéntico y la cueva no llega a recorrer la imagen."""
    _orig, p = parcheado
    w, h = 64, 6
    plano = _plano(w, h)
    out, n = G.emula(p, w, h, w, paso=1, indice=indice, y=plano)
    assert out == plano
    assert n < 100, f"con grano Off la cueva gastó {n} instrucciones: ¿se ha recorrido la imagen?"


# ---------------------------------------------------------------- 3. las divisiones exactas

def test_la_tabla_de_reciprocos_es_exacta_para_todo_pixel():
    """`n % (2a+1) = (n·M(a)) >> 23`: comprobado exhaustivamente para los 256 valores de `n` y las 27 amplitudes posibles."""
    tabla = G.magia_modulo()
    malo = [(a, n) for a in range(G.GRANO_MAX + 1) for n in range(256)
            if (n * tabla[a]) >> G.SHIFT_MOD != n // (2 * a + 1)]
    assert not malo, malo[:5]


def test_la_division_de_la_envolvente_es_exacta():
    """`N/1625600 = (N·M) >> 34` para todos los N que produce la foto (las cuatro intensidades × los 256 valores de l)."""
    m, s = G.MAGICO_AMP, G.SHIFT_AMP
    valores = {g * G.GRANO_MAX * l * (255 - l) for g in G.GRANO_VAL for l in range(256)}
    malo = [(n, (n * m) >> s, n // G.DEN) for n in valores if (n * m) >> s != n // G.DEN]
    assert not malo, malo[:5]
    assert max(valores) * m < 1 << 64


# ---------------------------------------------------------------- 4. bytes del paquete

def test_la_ventana_cae_en_zona_g18_y_no_solapa_con_lo_que_convive_con_film(parcheado):
    """Tabla, cueva y celda dentro de `ZONA_G18`, y sin pisar Film, fb, ISO, NR, OpenGate ni las zonas de PP y de la LUT."""
    import build_cfw_film as F
    import focus_bracket_patch as FBK
    import iso_avcam_patch as ISO
    import nr_avcam_patch as NR
    import og_avcam_patch as OG
    import pp_tone_patch as PP

    orig, p = parcheado
    F._reubica_fb()                                  # las cuevas de fb, donde las pone la build
    base = D.BASE
    c, _ent = G.codigo()
    ventana = range(G.TABLA_GRANO - base, G.CELDA + 4 - base)
    assert ventana.start >= D.ZONA_G18[0] - base and ventana.stop <= D.ZONA_G18[1] - base
    assert G.CELDA - G.CUEVA > len(c), "la celda pisa el código"
    assert 0x43FB7981 < G.TABLA_GRANO, "la ventana empieza antes del final de la cueva de PP"

    otros = {
        "film": range(film_patch.CELDA - base, film_patch.CODIGO + len(film_patch.codigo()[0]) - base),
        "fb_paso": range(FBK.CAVE - base, FBK.CAVE_END - base),
        "fb_envoltorio": range(FBK.ENVOLTORIO - base, FBK.ENVOLTORIO_FIN - base),
        "fb_celda": range(FBK.CELDA - base, FBK.CELDA + 4 - base),
        "iso": range(ISO.CUEVA - base, ISO.TABLA_NUEVA + 4 * 48 - base),
        "nr": range(NR.CUEVA - base, NR.CUEVA + len(NR._cueva()) - base),
        "og_c2": range(OG.CUEVA_C2 - base, OG.CUEVA_C2 + 0x40 - base),
        "pp_w": range(PP.WCELL - base, PP.WCELL + 4 - base),      # PP: su cueva acaba en 0x43fb7981 y WCELL es de 4 B
        "lut": range(L.ZONA_T18[0] if hasattr(L, "ZONA_T18") else D.ZONA_L18[0], D.ZONA_L18[1]),
    }
    for nombre, r in otros.items():
        assert not (set(ventana) & set(r)), f"la ventana del grano se pisa con {nombre}"

    # fuera de su ventana el parche no toca un solo byte
    fuera = [i for i in range(len(orig)) if orig[i] != p[i] and i not in ventana]
    assert not fuera, [hex(base + i) for i in fuera[:8]]
    assert any(orig[i] != p[i] for i in ventana)


def test_no_pone_ningun_gancho(parcheado):
    """El parche instala el motor y **no** engancha: los cuatro sitios de la curva de Film y el del JPEG siguen de fábrica.

    Es la decisión del informe: no hay resolución verificada del plano Y en `0x438C6F68` (el YC va por handle) ni en
    `film_patch.SITIOS_T` (son la construcción de la curva de un fotograma, no un bucle por píxel).
    """
    orig, p = parcheado
    base = D.BASE
    for h in film_patch.SITIOS_T:
        assert p[h - base:h - base + 4] == orig[h - base:h - base + 4] == film_patch.bl(h, film_patch.F_PREP)
    assert p[0x438C6F68 - base:0x438C6F68 - base + 4] == orig[0x438C6F68 - base:0x438C6F68 - base + 4] == bytes.fromhex("fff7e2fe")


def test_es_idempotente_y_rechaza_una_zona_ocupada(parcheado):
    orig, p = parcheado
    assert G.apply_bytes(p) == p
    ocupado = bytearray(orig)
    ocupado[G.CUEVA - D.BASE] = 0x5A
    with pytest.raises(ValueError, match="no está a cero"):
        G.apply_bytes(bytes(ocupado))


def test_la_intensidad_sale_de_la_fila_grano_del_backup():
    """El canal es el id de Backup de la propia fila (0x107021A) y su tabla 0/20/50/100 es la del menú (`film_userland.GRANO`)."""
    c, _ = G.codigo()
    assert G.ID_GRANO == FU.ID_GRANO == 0x107021A
    assert G.GRANO_VAL == tuple(v for _, v in FU.GRANO) == (0, 20, 50, 100)
    assert G.tabla_bytes() == bytes(G.GRANO_VAL) and len(c) > 0


# ---------------------------------------------------------------- 5. coste medido

def test_coste_por_pixel(parcheado):
    """El coste medido con una fila de tamaño real (6000): el número que se extrapola a la foto de 24 MP en el informe."""
    _orig, p = parcheado
    w, h = 6000, 4
    plano = _plano(w, h)
    _out, n = G.emula(p, w, h, w, paso=1, indice=3, y=plano)
    coste = G.coste(n, w, h)
    assert 10 <= coste["por_pixel"] <= 30, coste
    assert coste["s_24mp"] < 0.8, coste          # 24 MP a 1 GHz; medido ~0,6 s


def test_el_grano_no_aparece_en_negro_ni_en_blanco(parcheado):
    """Extremos exactos: con Y = 0 o Y = 255 el motor no puede mover el píxel (envolvente nula), como en `textura.c`."""
    _orig, p = parcheado
    w, h = 32, 4
    plano = bytes(bytearray([0xFF] * (w // 2) + [0x00] * (w - w // 2)) * h)
    out, _n = G.emula(p, w, h, w, paso=1, indice=3, y=plano)
    assert out == plano


# ---------------------------------------------------------------- 6. el handle del YC: por qué NO hay gancho (05-12-2026)

def test_fun_43561604_no_decodifica_el_handle_es_un_slot_importado():
    """`FUN_43561604` es un `blx` a la casilla `+0x308` de una tabla **importada**: el handle pasa intacto.

    La cadena, leída de los bytes por `scripts/lut/yc_handle_rea.py`: literal + `add r3, pc` → GOT `0x4401EEE4` →
    `*(GOT)` = la cabecera del propio `av-cam` (`0x43541000`, magic `LIRO`) → `[+0x14]` = tabla `0x435410B4` →
    `[+0x308]` = `0x435413BC`. Ninguna de las 10 instrucciones toca `r0`: lo único que puede devolver el plano Y es la
    implementación que instale el cargador del módulo.
    """
    h = YC.hechos()
    assert h["base"] == hex(D.BASE) == "0x43541000"          # misma base que usa el resto de los parches
    assert h["magic"] == "ORIL"                              # cabecera del módulo, en el offset 0 del fichero
    assert h["cabecera"] == hex(YC.CABECERA) == "0x43541000"
    assert h["tabla_servicios"] == "0x435410b4"
    assert h["casilla_yc"] == "0x435413bc"


def test_la_casilla_del_yc_esta_a_cero_y_nadie_la_escribe_en_los_bytes():
    """La casilla del YC vale **cero** en el fichero y no hay ni un literal ni un `str` que la escriba.

    Si no está a cero y no hay quien la escriba en los 11,4 MB, se resuelve en carga: el dato que falta no está en
    `av-cam` (y por eso `apply_bytes` no instala gancho: escribir en un puntero supuesto congela la cámara).
    """
    h = YC.hechos()
    assert h["valor_yc_en_flash"] == 0
    assert h["literales_de_la_casilla"] == []                 # ni un 0x435413BC en todo el binario
    assert h["movw_movt"] == []                               # ni construida con movw/movt
    # la tabla de servicios no se puede cargar si no es por su único literal, la palabra +0x14 de la cabecera
    assert h["referencias_a_la_tabla"] == ["0x43541014"]
    assert h["thunks"] >= 60 and h["slots_a_cero"] == h["thunks"], h
    assert h["plano_y_resuelto"] is False


def test_el_mensaje_del_jpeg_lleva_el_handle_y_el_buffer_de_salida_pero_no_la_entrada():
    """Las 0x54 B que van al motor JPEG: handle en `+0`, búfer de **salida** en `+4`, y ningún puntero al plano YC."""
    m = YC.mensaje_jpeg()
    assert m["bytes"] == 0x54
    assert m["handle_en"] == 0x00 and m["salida_en"] == 0x04
    assert m["punteros_en_el_mensaje"] == [0x04]
    # los campos de 4 B son: salida, dos ceros, el tamaño máximo y las dos copias de ctx+0x4f06
    assert m["campos_de_4B"] == [0x04, 0x0C, 0x10, 0x14, 0x18, 0x1C]
    assert [c["msg_off"] for c in m["campos"]] == [0x00, 0x04, 0x08, 0x0C, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x21, 0x22]


def test_el_gancho_del_jpeg_es_el_de_fabrica_y_el_parche_no_lo_toca(parcheado):
    """Cierra el círculo con `apply_bytes`: el sitio del JPEG conserva `fff7e2fe` y el motor se instala sin tocar el sitio."""
    orig, p = parcheado
    m = YC.mensaje_jpeg(orig)
    assert m["bytes_del_gancho"] == YC.BYTES_JPEG == "fff7e2fe" and m["gancho_intacto"]
    base = D.BASE
    assert p[YC.SITIO_JPEG - base:YC.SITIO_JPEG - base + 4] == orig[YC.SITIO_JPEG - base:YC.SITIO_JPEG - base + 4]
    assert G.apply_bytes(p) == p                             # y sigue siendo idempotente con la decisión de no enganchar
