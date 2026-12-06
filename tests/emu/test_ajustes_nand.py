"""Escritura de un ajuste del CFW en el `Backup.bin` (sin cámara, sin QEMU).

Lo que se prueba es la parte que puede corromper un Backup: que se toque **solo** el byte del ajuste,
que el tamaño cuadre y que `Data_CalChecksum` (0x20..0x23, suma de los bytes con ese campo a cero) quede
recalculado. El fichero del modelo se lee y se escribe con mtools sobre la FAT de `/setting`
(`ajustes_nand.lee`/`escribe`), pero eso necesita una NAND y va aparte.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu")]

ajustes = pytest.importorskip("ajustes_nand")
camara = pytest.importorskip("camara")

PA = 0x82EC0000
COOKIE = 0xAAAAAAAA


def _backup(propiedades: list[tuple[int, bytes]]) -> bytes:
    """BK4 mínimo: un subsistema con las propiedades dadas, en el mismo orden."""
    ns, np_ = 1, len(propiedades)
    doff = 0x100 + 6 * ns + 6 * np_
    datos = bytearray(doff)
    struct.pack_into("<3I", datos, 0, PA, COOKIE, 0)
    datos[0xC:0x10] = b"BK4\x00"
    struct.pack_into("<5I", datos, 0x10, ns, np_, doff, 0, 0)
    struct.pack_into("<HI", datos, 0x100, np_, 0)          # subsistema 0: N propiedades desde la 0
    cuerpo = bytearray()
    for i, (pid, valor) in enumerate(propiedades):
        assert i == pid                        # id = (0 << 16) | i
        off = doff + len(cuerpo)
        struct.pack_into("<HI", datos, 0x100 + 6 * ns + 6 * i, 0, (len(valor) << 24) | off)
        cuerpo += valor
    datos += cuerpo
    struct.pack_into("<2I", datos, 0x18, doff, len(cuerpo))
    struct.pack_into("<I", datos, 0x20, 0)
    struct.pack_into("<I", datos, 0x20, sum(datos[:doff + len(cuerpo)]) & 0xFFFFFFFF)
    return bytes(datos)


def test_pon_cambia_solo_el_valor_y_recalcula_el_checksum() -> None:
    antes = _backup([(0, b"\x00"), (1, b"\x02"), (2, b"\x07\x08")])
    despues = ajustes.pon_backup(antes, 0, b"\x06")
    b_antes, b_despues = camara.Backup(antes), camara.Backup(despues)
    assert b_despues.get(0) == b"\x06"
    assert b_despues.get(1) == b"\x02" and b_despues.get(2) == b"\x07\x08"
    assert b_despues.suma() == struct.unpack_from("<I", despues, 0x20)[0] == b_antes.suma() + 6
    distintos = [i for i in range(len(antes)) if antes[i] != despues[i]]
    assert len(distintos) <= 5, distintos      # el valor + el campo del checksum


def test_pon_rechaza_tamanos_que_no_cuadran_y_ids_inexistentes() -> None:
    datos = _backup([(0, b"\x00"), (1, b"\x07\x08")])
    with pytest.raises(ValueError, match="mide 1 B"):
        ajustes.pon_backup(datos, 0, b"\x06\x06")
    with pytest.raises(KeyError):
        ajustes.pon_backup(datos, 9, b"\x00")


def test_pon_en_ram_rechaza_lo_que_no_cuadra_sin_tocar_la_camara(monkeypatch) -> None:
    """`camara.pon_en_ram` valida id y tamaño contra el Backup **antes** de abrir el gdbstub.

    Así, un id que no existe o un valor del tamaño equivocado no llega a escribir nada en la cámara: se
    devuelve `ok: False` con el motivo. Lo que no se prueba aquí es la escritura real (necesita QEMU con
    `-gdb`): medido el 06-12, `Qqemu.PhyMemMode:1` + `M` dejan el byte en la copia de RAM (se lee `06`
    con `pmemsave`), pero la cámara **no sobrevive** al desenganche del gdbstub (D-26).
    """
    datos = _backup([(0, b"\x00"), (1, b"\x07\x08")])

    class Falsa:
        dir = Path("/tmp")

        def __init__(self) -> None:
            self.cont = 0

        def memoria(self, pa, n):
            return datos[0:n] if pa == PA else datos[0x100:0x100 + n]

        def hmp(self, *_a):
            self.cont += 1
            return ""

    f = Falsa()
    assert camara.pon_en_ram(f, 9, b"\x00")["ok"] is False                # id inexistente
    assert camara.pon_en_ram(f, 0, b"\x06\x06")["ok"] is False            # no es de 1 B
    assert f.cont == 0, "no se tocó la cámara"


def test_pon_en_ram_manda_la_orden_del_modelo_y_comprueba_la_lectura() -> None:
    """La orden es `qom-set /machine backup PID=VALOR` y el resultado se lee de la RAM.

    Medido el 06-12 en `runs/efecto-qom`: con esa orden el selector de Picture Profile pasa de `00` a
    `06`, la cámara sigue disparando y el JPEG cambia (`DSC03046.JPG` ≠ `DSC03047.JPG`), que es lo que
    el gdbstub no conseguía sin atascar al invitado (D-26).
    """
    datos = bytearray(_backup([(0, b"\x00"), (1, b"\x07")]))

    class Falsa:
        def __init__(self) -> None:
            self.ordenes: list[str] = []

        def memoria(self, pa, n):
            return bytes(datos[:n]) if pa == PA else bytes(datos[0x100:0x100 + n])

        def hmp(self, orden):
            self.ordenes.append(orden)
            datos[_off_del_dato(0)] = 0x06            # el modelo escribe en la RAM
            return "(qemu)"

    f = Falsa()
    r = camara.pon_en_ram(f, 0, b"\x06")
    assert f.ordenes == ["qom-set /machine backup 0=06"], f.ordenes
    assert r["ok"] is True and r["antes"] == "00" and r["despues"] == "06"


def _off_del_dato(indice: int) -> int:
    """Offset del dato de la propiedad `indice` dentro del Backup sintético de `_backup()`."""
    ns = 1
    return 0x100 + 6 * ns + 6 * 2 + indice       # cabecera + subsistema + tabla de propiedades

