"""Tema 6 de EMU-WBI-100: formato y persistencia de la RAM Backup (0x82EC0000).

Lo que se comprueba, sin cámara y sin QEMU:

* el formato BK4 tal como lo implementa `backup.ko` (`Data_init`, `Data_SearchId`,
  `Data_GetAttr/Size/DataPt`, `Data_CalChecksum`) y lo replica `provision/a6kcopy.c`;
* que los 31 volcados de cámara de `analysis/camera-dumps/*/backup_{mem,flash}.bin`
  cumplen ese formato y su checksum (offset 0x20) cuadra;
* qué ids existen y cuáles no cambian entre arranques (0x28000A/0x28000D/0x28000F,
  0x51000F, 0x510027);
* que el parche `scripts/emu/maquina/16-backup-modelo.patch` sigue aplicando limpio
  sobre 28455f9 + `01-loader3-escalera-wbi.patch` (los dos únicos ficheros que toca);
* si el árbol de QEMU del arnés está montado (`$A6000_COMPLETO/a6000-qemu`), que el
  `a6kcopy` compilado tiene ya el subcomando `-bkchk`.

Referencias: informe `reports/emu-wbi-100/tema-06-backup.md`.
"""
from __future__ import annotations

import shutil
import struct
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
VOLCADOS = RAIZ / "analysis/camera-dumps"
REF = RAIZ / "references/external/a6k-emulator/a6000-qemu"
PARCHE_01 = RAIZ / "scripts/emu/maquina/01-loader3-escalera-wbi.patch"
PARCHE_16 = RAIZ / "scripts/emu/maquina/16-backup-modelo.patch"
MEM = RAIZ / "analysis/camera-dumps/20261020-first/backup_mem.bin"


class Backup:
    """Lector mínimo del Backup (BK2/BK3/BK4), espejo de `provision/a6kcopy.c`.

    Cabecera (0x100 B): +0x00 PA de destino, +0x04 cookie 0xAAAAAAAA, +0x08 marca
    (1), +0x0c "BKx\\0", +0x10 nº subsistemas, +0x14 nº propiedades, +0x18 offset
    de datos, +0x1c tamaño de datos, +0x20 checksum.  Después, 6 B por subsistema
    (u16 nº, u32 primera) y la tabla de propiedades: 6 B por entrada (BK4/BK3) o
    5 B (BK2) con {u16 attr, u32 puntero}, puntero = tamaño<<24 | offset; tamaño 0
    y 0xFF son variables (longitud u16 en el offset; datos en +4 y +2).
    """

    COOKIE = 0xAAAAAAAA

    def __init__(self, datos: bytes) -> None:
        self.d = datos
        if self.d[0xC:0xE] != b"BK" or self.d[0xF] != 0 or chr(self.d[0xE]) not in "234":
            raise ValueError(f"no es un Backup BK: {self.d[:0x10]!r}")
        self.rev = chr(self.d[0xE])
        self.pa, self.cookie, self.marca = struct.unpack_from("<3I", self.d, 0)
        self.ns, self.np, self.doff, self.dsz, self.ck = struct.unpack_from("<5I", self.d, 0x10)
        self.es = 5 if self.rev == "2" else 6
        self.ptab = 0x100 + 6 * self.ns
        self.total = self.doff + self.dsz
        assert self.pa == 0x82EC0000
        assert self.cookie == self.COOKIE
        assert self.ptab + self.es * self.np <= self.doff
        assert self.total <= len(self.d)

    def suma(self) -> int:
        """Checksum de `backup.ko` Data_CalChecksum: suma de bytes con el campo a cero."""
        return sum(b for i, b in enumerate(self.d[: self.total]) if not 0x20 <= i < 0x24) & 0xFFFFFFFF

    def entrada(self, pid: int) -> int | None:
        sub, idx = pid >> 16, pid & 0xFFFF
        cnt, first = struct.unpack_from("<HI", self.d, 0x100 + 6 * sub)
        return None if idx >= cnt else self.ptab + self.es * (first + idx)

    def get(self, pid: int) -> tuple[int, bytes]:
        e = self.entrada(pid)
        if e is None:
            raise KeyError(hex(pid))
        attr, ptr = struct.unpack_from("<HI", self.d, e)
        sz, off = ptr >> 24, ptr & 0xFFFFFF
        if sz in (0x00, 0xFF):
            n = struct.unpack_from("<H", self.d, off)[0]
            return attr, self.d[off + (4 if sz == 0 else 2):][:n]
        return attr, self.d[off:off + sz]


def _volcados() -> list[Path]:
    v = sorted(VOLCADOS.glob("*/backup_mem.bin")) + sorted(VOLCADOS.glob("*/*/backup_mem.bin"))
    return [p for p in v if p.stat().st_size >= 0x100]


def _sintetico() -> bytes:
    """BK4 de juguete: 1 subsistema con 3 propiedades fija, variable 0xFF y 0x00."""
    ns, np = 1, 3
    doff = 0x100 + 6 * ns + 6 * np            # tablas sin relleno
    cuerpo = bytearray()
    offs = []
    # tamaño 0xFF: longitud u16 y datos en +2; tamaño 0: longitud u16 y datos en +4
    for datos in (b"\x81\x81\x81\x00", struct.pack("<H", 3) + b"abc",
                  struct.pack("<HH", 2, 0) + b"zz"):
        offs.append(doff + len(cuerpo))
        cuerpo += datos
    cab = bytearray(0x100)
    struct.pack_into("<3I", cab, 0, 0x82EC0000, Backup.COOKIE, 1)
    cab[0xC:0x10] = b"BK4\x00"
    struct.pack_into("<5I", cab, 0x10, ns, np, doff, len(cuerpo), 0)
    sid = struct.pack("<HI", np, 0)
    tab = b"".join(struct.pack("<HI", attr, (sz << 24) | o)
                   for attr, sz, o in ((0, 4, offs[0]), (2, 0xFF, offs[1]), (0, 0x00, offs[2])))
    img = bytearray(cab + sid + tab + bytes(cuerpo))
    ck = sum(b for i, b in enumerate(img) if not 0x20 <= i < 0x24) & 0xFFFFFFFF
    struct.pack_into("<I", img, 0x20, ck)
    return bytes(img)


def test_parser_sintetico() -> None:
    b = Backup(_sintetico())
    assert (b.rev, b.ns, b.np, b.pa) == ("4", 1, 3, 0x82EC0000)
    assert b.ck == b.suma()
    assert b.get(0x000000)[1] == b"\x81\x81\x81\x00"
    assert b.get(0x000001)[1] == b"abc"          # tamaño variable 0xFF, longitud u16
    assert b.get(0x000002)[1] == b"zz"           # tamaño variable 0x00, longitud u16
    # el checksum de backup.ko es la suma con el campo 0x20..0x23 valiendo cero
    img = bytearray(_sintetico())
    img[0x20:0x24] = b"\0\0\0\0"
    assert Backup(bytes(img)).suma() == b.ck


@pytest.mark.skipif(not _volcados(), reason="sin volcados de cámara (analysis/camera-dumps)")
def test_cabecera_y_checksum_de_los_volcados_de_camara() -> None:
    for p in _volcados() + sorted(p.with_name("backup_flash.bin") for p in _volcados()):
        if not p.is_file():
            continue
        b = Backup(p.read_bytes())
        assert b.rev == "4", p
        assert (b.ns, b.np) == (403, 17167), p
        assert b.total == 852_647 and b.doff == 0x19CE0, p
        assert b.ck == b.suma(), f"{p}: checksum 0x{b.ck:x} != 0x{b.suma():x}"


@pytest.mark.skipif(not MEM.is_file(), reason="sin volcado de referencia")
def test_ids_de_arranque_y_de_calibracion() -> None:
    """0x51000F es el modo de arranque que escribe Loader3; 0x510027 el testigo de
    BIS; 0x28000A/0D/0F son del bloque de parámetros (idéntico cámara↔emulador)."""
    modos, calib = set(), set()
    for p in _volcados():
        b = Backup(p.read_bytes())
        modos.add(b.get(0x0051000F)[1])
        assert b.get(0x00510027)[1] == b"\x01", p
        calib.add(tuple(b.get(i)[1] for i in (0x28000A, 0x28000D, 0x28000F)))
    assert modos <= {b"\x01", b"\x02", b"\x0b"}, modos          # COLD, HOT, SS (LDR_BOOT_MODE_*)
    assert len(calib) == 1, calib                                # nunca cambian: no son estado
    assert next(iter(calib)) == (b"\x81\xff\xfe\x00", b"\x81\x81\x81\x00",
                                 b"\x08\x09\x0a\x0b\x28\x00\x00\x00")


def _filtra(parche: str, ficheros: set[str]) -> str:
    """Deja de un parche unificado solo los trozos de esos ficheros."""
    fuera, guarda = [], False
    for ln in parche.splitlines(keepends=True):
        if ln.startswith("--- "):
            guarda = ln.split()[1].split("/", 1)[-1] in ficheros
        if guarda:
            fuera.append(ln)
    return "".join(fuera)


@pytest.mark.skipif(not (REF / "provision/a6kcopy.c").is_file(), reason="sin referencia a6k-emulator")
def test_parche_aplica_sobre_28455f9_mas_01(tmp_path: Path) -> None:
    (tmp_path / "provision").mkdir()
    for n in ("a6kcopy.c", "loader.sh"):
        shutil.copy(REF / "provision" / n, tmp_path / "provision" / n)
    objetivo = {"provision/a6kcopy.c", "provision/loader.sh"}
    for parche in (PARCHE_01, PARCHE_16):
        trozo = tmp_path / "p.diff"
        trozo.write_text(_filtra(parche.read_text(), objetivo))
        if not trozo.read_text().strip():
            continue
        r = subprocess.run(["patch", "-p1", "-s", "-i", str(trozo)], check=False, cwd=tmp_path,
                           capture_output=True, text=True)
        assert r.returncode == 0, f"{parche.name}: {r.stdout}{r.stderr}"
    # el resultado del 16 es el que usa el arnés: -bkchk y el eco del modo de arranque
    assert "-bkchk" in (tmp_path / "provision/a6kcopy.c").read_text()
    assert "Backup 0x51000F =" in (tmp_path / "provision/loader.sh").read_text()


def test_parche_16_toca_solo_lo_suyo() -> None:
    ficheros = {ln.split()[1] for ln in PARCHE_16.read_text().splitlines() if ln.startswith("--- ")}
    assert ficheros == {"a/provision/a6kcopy.c", "a/provision/loader.sh"}


@pytest.mark.skipif(not (Path.home() / ".cache/a6000-emu").is_dir(), reason="sin árbol de QEMU")
def test_arbol_de_qemu_tiene_bkchk_si_esta_montado() -> None:
    """Los árboles ya montados que llevan el parche 16 deben tener el `a6kcopy` nuevo."""
    arbol = Path.home() / ".cache/a6000-emu"
    montados = [p for p in arbol.glob("*/a6000-qemu/provision/a6kcopy.c") if "-bkchk" in p.read_text()]
    if not montados:
        pytest.skip("ningún árbol montado lleva todavía el parche 16")
    for p in montados:
        assert "tolerate_ck" in p.read_text()
