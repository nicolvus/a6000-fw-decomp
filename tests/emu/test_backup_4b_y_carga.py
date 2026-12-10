"""Parche 211 — ajustes del Backup de 1/2/4/8 B y la copia de Loader3 en cada encendido (D-43az).

Dos huecos medidos el 13-12-2026 sobre la fila 15 de la matriz de fidelidad:

* la escritura del monitor (`181`) exigía `ptr >> 24 == 1`, así que el periodo del tick del
  autodisparador `0x010708FF`, que mide **4 B** (`reports/rea-autodisparador-20261213.md` §c), no se
  podía poner desde el modelo: `pon_en_ram` se negaba antes de mandar la orden;
* la copia de RAM del Backup la deja Loader3 en **cada** encendido, también en la reanudación
  caliente (`reports/emu-wbi-100/tema-06-backup.md` §4).  El arranque HOT del modelo salta `stage 1`
  y la DDR conserva la copia del encendido anterior; con `backup-carga=RUTA` el modelo la rehace.

Estas pruebas son estáticas (texto del parche y de `camara.py`) más una de `pon_en_ram` con una
imagen BK4 sintética: no arrancan QEMU.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MAQUINA = RAIZ / "scripts/emu/maquina"
PARCHE = MAQUINA / "211-backup-4b-y-carga.patch"
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import camara as C

# --------------------------------------------------------------------------- la pila

def _orden() -> list[str]:
    return [x.strip() for x in (MAQUINA / "orden.txt").read_text().splitlines()
            if x.strip() and not x.startswith("#")]


def test_el_parche_211_va_antes_del_212_y_solo_toca_la_maquina() -> None:
    assert PARCHE.is_file(), PARCHE
    orden = _orden()
    # el 212 (opd y regfile, 10-12-2026) recoge lo que el motor llevaba sin parche: no toca la máquina
    assert orden[-3:] == ["211-backup-4b-y-carga.patch", "212-opd-orden-y-regfile-veneno-por-rangos.patch",
                           "213-poke-memoria-invitado.patch"]
    assert orden.index("181-backup-escritura.patch") < orden.index(PARCHE.name)
    tocados = [l for l in PARCHE.read_text().splitlines() if l.startswith("+++ ")]
    assert tocados == ["+++ b/qemu/hw/arm/sony_a6000.c"], tocados


def test_la_escritura_comprueba_el_tamano_de_la_tabla() -> None:
    texto = PARCHE.read_text()
    assert "uint32_t off = ptr & 0xffffff, sz = ptr >> 24;" in texto
    assert "if (sz != n || off < doff || off + n > total) {" in texto
    assert "memcpy(p + off, v, n);" in texto
    assert "p + off, n);" in texto
    # el camino de 1 B del modo de arranque sigue existiendo y no cambia de forma
    assert "static bool a6k_backup_set_u8(uint32_t id, uint8_t v)" in texto
    assert "return a6k_backup_set(id, &v, 1);" in texto


def test_el_monitor_acepta_1_2_4_y_8_bytes() -> None:
    texto = PARCHE.read_text()
    assert 'if (nhex < 2 || nhex > 16 || nhex % 2 || strspn(eq + 1, "0123456789abcdefABCDEF") != nhex) {' \
        in texto
    assert "10708FF=000003e8" in texto            # el ejemplo del ajuste de 4 B
    assert "a6k_backup_set(pid, datos, (uint32_t)(nhex / 2))" in texto


def test_la_lectura_del_monitor_informa_la_copia() -> None:
    texto = PARCHE.read_text()
    assert 'return g_strdup("sin copia de RAM del Backup");' in texto
    assert '"BK%c pa=0x%08x ns=%u np=%u total=0x%x ck=0x%08x suma=0x%08x %s"' in texto


# --------------------------------------------------------------------------- la palanca

def test_backup_carga_esta_apagada_por_omision() -> None:
    texto = PARCHE.read_text()
    assert "char *backup_carga;" in texto
    assert "if (!s->backup_carga) {\n+        return false;\n+    }" in texto
    assert "s->backup_carga = v && *v ? g_strdup(v) : NULL;" in texto
    assert 'object_class_property_add_str(oc, "backup-carga"' in texto


def test_backup_carga_solo_en_los_dos_encendidos_y_antes_del_modo() -> None:
    """Se copia en el encendido en frío (tras perder la DDR) y en el caliente (antes de 0x51000F).

    El reset que entra en la imagen desde `stage 1` no la toca: allí el invitado acaba de escribir
    el modo de arranque con `a6kcopy -bkset` y recargar el fichero lo pisaría.
    """
    texto = PARCHE.read_text()
    i_frio = texto.index('info_report("sony-a6000: power-on (DDR and IRAM cleared)");')
    assert texto.index("a6k_backup_carga(s);", i_frio) > i_frio
    i_caliente = texto.index('info_report("sony-a6000: power-on, HOT resume (DDR kept) -> "')
    assert texto.index("a6k_backup_carga(s);") < i_caliente      # antes de fijar el modo (0x51000F)
    assert "a6k_backup_set_u8(0x0051000F, 2)" in texto
    # la PA sale de la palabra 0 del fichero, como Loader3, y no se recalcula nada
    assert "uint32_t pa = ldl_le_p(p);" in texto
    assert "address_space_write(as, pa, MEMTXATTRS_UNSPECIFIED, datos, n);" in texto
    assert "no se toca" in texto


# --------------------------------------------------------------------------- pon_en_ram

def _bk4(props: dict[int, bytes]) -> bytes:
    """Imagen BK4 mínima con la forma de backup.ko (véase tests/emu/test_camara.py)."""
    ns = max(p >> 16 for p in props) + 1
    filas: list[bytes | None] = []
    primera, cuenta = [0] * ns, [0] * ns
    for sub in range(ns):
        idxs = [pid & 0xFFFF for pid in props if pid >> 16 == sub]
        cuenta[sub] = (max(idxs) + 1) if idxs else 0
        primera[sub] = len(filas)
        filas += [props.get((sub << 16) | i) for i in range(cuenta[sub])]
    doff = 0x100 + 6 * ns + 6 * len(filas)
    cuerpo, entradas = bytearray(), bytearray()
    for d in filas:
        d = d if d is not None else b"\x00"
        entradas += struct.pack("<HI", 0x60, (len(d) << 24) | (doff + len(cuerpo)))
        cuerpo += d
    cab = bytearray(0x100)
    struct.pack_into("<3I", cab, 0, 0x82EC0000, 0xAAAAAAAA, 1)
    cab[0xC:0x10] = b"BK4\x00"
    struct.pack_into("<5I", cab, 0x10, ns, len(filas), doff, len(cuerpo), 0)
    subs = b"".join(struct.pack("<HI", cuenta[i], primera[i]) for i in range(ns))
    img = bytearray(cab + subs + entradas + bytes(cuerpo))
    struct.pack_into("<I", img, 0x20, sum(b for i, b in enumerate(img)
                                          if not 0x20 <= i < 0x24) & 0xFFFFFFFF)
    return bytes(img)


class SesionFalsa:
    """`memoria(pa, n)` de `completa.Sesion` y el monitor, que reescribe dentro de la imagen."""

    def __init__(self, imagen: bytes, base: int = 0x82EC0000) -> None:
        self.base, self.imagen, self.ordenes = base, bytearray(imagen), []

    def memoria(self, pa: int, n: int) -> bytes:
        off = pa - self.base
        assert 0 <= off < len(self.imagen), f"lectura fuera de la imagen: 0x{pa:x}+{n}"
        return bytes(self.imagen[off:off + n])

    def hmp(self, orden: str) -> str:
        """Aplica `qom-set /machine backup PID=VALOR` como el modelo: bytes + checksum."""
        self.ordenes.append(orden)
        _, _, args = orden.partition("/machine backup ")
        pid, _, valor = args.partition("=")
        datos = bytes.fromhex(valor)
        b = C.Backup(bytes(self.imagen))
        e = b.entrada(int(pid, 16))
        assert e is not None
        _, ptr = struct.unpack_from("<HI", self.imagen, e)
        off = ptr & 0xFFFFFF
        self.imagen[off:off + len(datos)] = datos
        struct.pack_into("<I", self.imagen, 0x20,
                         sum(x for i, x in enumerate(self.imagen[:b.total])
                             if not 0x20 <= i < 0x24) & 0xFFFFFFFF)
        return "(qemu)"


def test_pon_en_ram_escribe_los_cuatro_bytes_del_tick() -> None:
    img = _bk4({0x107010E: b"\x02", 0x10708FF: bytes.fromhex("00c8f291")})
    s = SesionFalsa(img)
    # los bytes van en orden de memoria, como en el fichero: e8 03 00 00 = 0x000003e8 ms
    r = C.pon_en_ram(s, 0x10708FF, bytes.fromhex("e8030000"))
    assert r["ok"], r
    assert r["antes"] == "00c8f291" and r["despues"] == "e8030000"
    assert s.ordenes == ["qom-set /machine backup 10708FF=e8030000"]
    assert C.backup(s, 0x10708FF) == bytes.fromhex("e8030000")


def test_pon_en_ram_rechaza_el_tamano_que_no_es_el_de_la_tabla() -> None:
    s = SesionFalsa(_bk4({0x107010E: b"\x02", 0x10708FF: b"\x00\x00\x00\x00"}))
    r = C.pon_en_ram(s, 0x10708FF, b"\x00")          # 1 B sobre un ajuste de 4 B
    assert not r["ok"] and "mide 4 B" in r["error"]
    assert s.ordenes == []
    r = C.pon_en_ram(s, 0x107010E, b"\x00\x00\x00")   # 3 B no es un tamaño del formato
    assert not r["ok"] and "tamaños admitidos" in r["error"]


def test_pon_en_ram_sigue_escribiendo_un_byte() -> None:
    s = SesionFalsa(_bk4({0x107010E: b"\x02"}))
    r = C.pon_en_ram(s, 0x107010E, b"\x00")
    assert r["ok"] and r["despues"] == "00"
    assert C.backup(s, 0x107010E) == b"\x00"
