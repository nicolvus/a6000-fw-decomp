#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Camera-free NAND image for the sony-a6000 emulator (not part of
# voxivoid/a6000-qemu, which the scripts around it come from).
"""Build a logical NAND image from the official updater only, no camera dump.

    tools/mknand_synth.py state/synth.bin [--fw DIR] [--wbi DIR] [--region CX77500_UC2]
    ./provision.sh state/synth.bin state/synth.nand
    python3 tools/inputs.py init --nand state/synth.nand --fw firmware
    ./run.sh

The partition table, the partition images, the factory-default Backup.bin and
the setting and lens files come from your copy of Sony's updater (--fw, default
$A6K_FW or firmware/). /setting/DmmConfig.bin (the dmm.ko memory map) and
/setting/ulogio.bin (osal_ulogio setting data) are not in the updater as files;
they are rebuilt from what dmm.ko and osal_ulogio.ko hold in the updater's
factory warm-boot image (--wbi, default data/wbi from tools/mkdata.py). The
per-unit data a real camera holds (calibration, updater core, personal data) is
left out. The output holds Sony data: keep it local. The FAT volumes are
formatted here with the camera's geometry (see geometry()); mkfs.vfat is not needed.
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from pathlib import Path

EMULATOR = Path(__file__).resolve().parent.parent
TREE = "unpacked/firmware.tar_unpacked"
TABLE_MAGIC = b"82461.00"
SECTOR = 512                    # mount.conf: 512-byte sectors
CLUSTER_SECTORS = 32            # mount.conf: 16 KiB clusters
ROOT_ENTRIES = 512              # mkdosfs default, same as the camera


def partitions(tree: Path) -> list[tuple[int, int, int, int]]:
    """(start, size, type, flags) rows of partinf.conf, in partition order."""
    text = (tree / "0300_partconf/partinf.conf").read_text(encoding="latin-1")
    rows = [line.strip() for line in text.splitlines()]
    return [tuple(int(value, 0) for value in row.split(","))
            for row in rows if row and not row.startswith("#")]


# Palabras 0x0c..0x1c del sector 0 de la NAND de la cámara, medidas en
# analysis/camera-dumps/nand-20261020/dev_nflasha.bin (0x0c) y repetidas en
# nand-20261105-total/dev_nflasha.bin (misma cámara, tres semanas después): no
# cambian con el uso, así que son del formateo.  No son un CRC de las filas
# (crc32 de 0x20..0x200 = 0x29b42216) ni de la tabla entera (0x3cfe8014): su
# significado es INFERENCIA abierta (ver informe tema 27), pero reproducirlas
# hace el sector 0 idéntico al de la cámara byte a byte.
TABLE_HEADER = (0x040CDA9C, 0x00000000, 0x0404A4F0, 0x00000001)

# Bloques malos de fábrica de la NAND de la cámara: son los seis primeros, y son
# los mismos que MuMin se reserva (nand.ko .rodata+0x10 = u16 0,1,2,3,4,5).  La
# lista está en la eSRAM de la cámara, PA 0xC0000C00, en dos lecturas SWD de
# sesiones distintas: analysis/camera-dumps/20261103-swd-nflasha0-clave/
# sram_c0000000_64k.bin +0xC00 y 20261108-swd-344a/esram-0xc0000000.bin +0xC00 =
# `00 00 01 00 02 00 03 00 04 00 05 00 ff ff`, y el número de entradas (6) está
# en la SRAM del ARM7, offset 0x3F0C (regiones-20261020/arm7sram_0x0_0x4000.bin
# = `... c0 0c 00 c0 06 00 00 00`).  No hay ningún otro bloque marcado en el área
# de usuario (0x0c..0x7ff): MuMin los censa al montar y no encuentra marcas.
BAD_BLOCKS = (0, 1, 2, 3, 4, 5)


def table_sector(rows: list[tuple[int, int, int, int]]) -> bytes:
    sector = bytearray(512)
    sector[:8] = TABLE_MAGIC
    struct.pack_into("<I", sector, 8, len(rows))
    struct.pack_into("<4I", sector, 0x0C, *TABLE_HEADER)
    for index, row in enumerate(rows):
        struct.pack_into("<4I", sector, 0x20 + 16 * index, *row)
    return bytes(sector)


class Fat:
    """Add files to a freshly formatted FAT12/16 volume (long names kept)."""

    def __init__(self, image: bytearray):
        self.image = image
        bps, spc, reserved, fats, roots, total16 = struct.unpack_from("<HBHBHH", image, 11)
        fat_sectors = struct.unpack_from("<H", image, 22)[0]
        total = total16 or struct.unpack_from("<I", image, 32)[0]
        self.cluster = bps * spc
        self.fat_offsets = [(reserved + i * fat_sectors) * bps for i in range(fats)]
        root = (reserved + fats * fat_sectors) * bps
        self.root = [(root, roots * 32)]
        self.data = root + roots * 32
        self.bits = 12 if (total - self.data // bps) // spc < 4085 else 16
        self.next = 2
        self.serial = 0

    def _link(self, cluster: int, value: int) -> None:
        for base in self.fat_offsets:
            if self.bits == 16:
                struct.pack_into("<H", self.image, base + 2 * cluster, value & 0xFFFF)
                continue
            at = base + cluster * 3 // 2
            old = struct.unpack_from("<H", self.image, at)[0]
            new = (old & 0x000F) | (value & 0xFFF) << 4 if cluster & 1 \
                else (old & 0xF000) | (value & 0xFFF)
            struct.pack_into("<H", self.image, at, new)

    def _allocate(self, data: bytes) -> int:
        count = max(1, -(-len(data) // self.cluster))
        first = self.next
        self.next += count
        start = self.data + (first - 2) * self.cluster
        if start + count * self.cluster > len(self.image):
            raise ValueError("partition full")
        self.image[start:start + len(data)] = data
        for cluster in range(first, first + count):
            self._link(cluster, 0xFFFF if cluster == first + count - 1 else cluster + 1)
        return first

    def _slot(self, directory: list[tuple[int, int]], count: int) -> int:
        for offset, size in directory:
            run = 0
            for at in range(offset, offset + size, 32):
                run = run + 1 if self.image[at] == 0 else 0
                if run == count:
                    return at - 32 * (count - 1)
        raise ValueError("directory full")

    def _entry(self, directory, name: str, attribute: int, cluster: int, size: int) -> None:
        self.serial += 1
        short = f"F{self.serial:05d}~1BIN".encode()
        checksum = 0
        for byte in short:
            checksum = (((checksum & 1) << 7) + (checksum >> 1) + byte) & 0xFF
        units = name.encode("utf-16-le")
        if len(units) % 26:
            units += b"\0\0"
        units += b"\xff" * (-len(units) % 26)
        pieces = [units[i:i + 26] for i in range(0, len(units), 26)]
        at = self._slot(directory, len(pieces) + 1)
        for order in range(len(pieces), 0, -1):
            piece = pieces[order - 1]
            flag = order | (0x40 if order == len(pieces) else 0)
            self.image[at:at + 32] = (bytes([flag]) + piece[:10] + bytes([0x0F, 0, checksum])
                                      + piece[10:22] + b"\0\0" + piece[22:])
            at += 32
        self.image[at:at + 32] = struct.pack("<11sB10xHHHI", short, attribute,
                                             0, 0x21, cluster, size)

    def add_file(self, name: str, data: bytes, directory=None) -> None:
        cluster = self._allocate(data) if data else 0
        self._entry(directory or self.root, name, 0x20, cluster, len(data))

    def add_dir(self, name: str) -> list[tuple[int, int]]:
        cluster = self._allocate(bytes(self.cluster))
        start = self.data + (cluster - 2) * self.cluster
        for slot, (dots, target) in enumerate(((b".", cluster), (b"..", 0))):
            self.image[start + 32 * slot:start + 32 * slot + 32] = struct.pack(
                "<11sB10xHHHI", dots.ljust(11), 0x10, 0, 0x21, target, 0)
        self._entry(self.root, name, 0x10, cluster, 0)
        return [(start, self.cluster)]


def geometry(size: int) -> tuple[int, int, int]:
    """(fat sectors, clusters, bits) of the volume Sony's mkdosfs makes in `size` bytes.

    Measured on the camera's four vfat partitions (analysis/camera-dumps/nand-20261020):
    nflasha2 13,6 MB -> 830 clusters, 3 FAT sectors; nflasha10 5 MB -> 318, 1;
    nflasha11 6 MB -> 382, 2; nflasha18 20 MB -> 1278, 4.  All of them: 512-byte
    sectors, 32-sector (16 KiB) clusters, 1 reserved sector, 1 FAT, 512 root
    entries, media 0xF8.  mkfs.vfat on this host instead picks a 32-sector FAT
    for nflasha2 and leaves 828 clusters, so the free space (and therefore where
    an ENOSPC such as the 0x1043 in docs/runbook-setting-llena.md lands) differs
    from the camera's.
    """
    total = size // SECTOR
    fat_sectors = 0
    while True:
        clusters = (total - 1 - ROOT_ENTRIES * 32 // SECTOR - fat_sectors) // CLUSTER_SECTORS
        bits = 12 if clusters + 2 < 4085 else 16
        need = -(-(clusters + 2) * bits // 8 // SECTOR)
        if need == fat_sectors:
            return fat_sectors, clusters, bits
        fat_sectors = need


def blank_fat(size: int) -> Fat:
    """Format a FAT12/16 volume with the camera's geometry (no mkfs.vfat needed)."""
    fat_sectors, clusters, bits = geometry(size)
    image = bytearray(size)
    total = size // SECTOR
    image[0:3] = b"\xeb\x3c\x90"
    image[3:11] = b"mkdosfs\x00"
    struct.pack_into("<HBHBHH", image, 11, SECTOR, CLUSTER_SECTORS, 1, 1, ROOT_ENTRIES,
                     total if total < 0x10000 else 0)
    image[21] = 0xF8
    struct.pack_into("<H", image, 22, fat_sectors)
    struct.pack_into("<HH", image, 24, 63, 255)          # sectors/track, heads
    struct.pack_into("<I", image, 28, 0)                 # hidden sectors
    if total >= 0x10000:
        struct.pack_into("<I", image, 32, total)
    image[36] = 0x80
    image[38] = 0x29
    struct.pack_into("<I", image, 39, 0x000000A6)        # serial 0000-00A6 (a6k-synth)
    image[43:54] = b"NO NAME    "
    image[54:62] = b"FAT12   " if bits == 12 else b"FAT16   "
    image[510:512] = b"\x55\xaa"
    fat = Fat(image)
    for cluster, value in ((0, 0xFF8 if bits == 12 else 0xFFF8),
                           (1, 0xFFF if bits == 12 else 0xFFFF)):
        fat._link(cluster, value)
    assert fat.bits == bits and (len(image) // SECTOR - 1 - ROOT_ENTRIES * 32 // SECTOR
                                 - fat_sectors) // CLUSTER_SECTORS >= clusters
    return fat


def vfat_files(dump: Path, subdirs: bool = False) -> dict[str, bytes]:
    """{"nombre": datos} de una imagen de la cámara (con "dir/nombre" si `subdirs`).

    Long names are rebuilt from the LFN slots, like the guest sees them; the
    short-only entries fall back to BASE.EXT.  The subdirectories matter: the
    camera's /setting keeps the updater's version in `updater/dat4` (2 B), and
    that file is what docs/STATE.md uses to lower the installed version.
    """
    return fat_files(dump.read_bytes(), subdirs=subdirs)


def fat_files(image: bytes, base: int = 0, meta: dict[str, bytes] | None = None,
              subdirs: bool = True) -> dict[str, bytes]:
    """Recorre un volumen FAT12/16 que empieza en `base` y devuelve {"ruta": datos}.

    `meta`, si se pasa, recibe la entrada de directorio de 32 B de cada fichero.
    """
    bps, spc, reserved, fats, roots, total16 = struct.unpack_from("<HBHBHH", image, base + 11)
    fat_sectors = struct.unpack_from("<H", image, base + 22)[0]
    root = base + (reserved + fats * fat_sectors) * bps
    data = root + roots * 32
    clusters = ((total16 or struct.unpack_from("<I", image, base + 32)[0]) - (data - base) // bps) // spc
    bits = 12 if clusters + 2 < 4085 else 16
    fat_at = base + reserved * bps

    def next_of(cluster: int) -> int:
        if bits == 16:
            return struct.unpack_from("<H", image, fat_at + 2 * cluster)[0]
        at = fat_at + cluster * 3 // 2
        word = struct.unpack_from("<H", image, at)[0]
        return (word >> 4) if cluster & 1 else (word & 0xFFF)

    def blob_of(cluster: int) -> bytes:
        blob = bytearray()
        while cluster and cluster < 0xFFF8:
            start = data + (cluster - 2) * bps * spc
            blob += image[start:start + bps * spc]
            cluster = next_of(cluster)
        return bytes(blob)

    files: dict[str, bytes] = {}

    def walk(directory: bytes, prefix: str) -> None:
        long_name = ""
        for at in range(0, len(directory) - 31, 32):
            entry = directory[at:at + 32]
            if not entry[0] or entry[0] == 0xE5:
                continue
            if entry[11] == 0x0F:                                 # LFN slot
                piece = entry[1:11] + entry[14:26] + entry[28:32]
                long_name = piece.decode("utf-16-le", "replace").split("\0")[0] + long_name
                continue
            name = long_name or (entry[0:8].decode("latin-1").rstrip() + "." +
                                 entry[8:11].decode("latin-1").rstrip()).rstrip(".")
            long_name = ""
            if entry[11] & 0x08:                                  # volume label
                continue
            cluster = struct.unpack_from("<H", entry, 26)[0] | \
                struct.unpack_from("<H", entry, 20)[0] << 16
            if entry[11] & 0x10:                                  # directory
                if entry[0] != 0x2E and subdirs:
                    walk(blob_of(cluster), prefix + name + "/")
                continue
            size = struct.unpack_from("<I", entry, 28)[0]
            files[prefix + name] = blob_of(cluster)[:size]
            if meta is not None:
                meta[prefix + name] = bytes(entry)

    walk(image[root:root + roots * 32], "")
    return files




class Wbi:
    """Kernel virtual memory of the updater's warm-boot image (tools/mkdata.py output)."""

    TTB = 0x80034000

    def __init__(self, directory: Path):
        self.ram = (directory / "ram.bin").read_bytes()
        self.sections = [tuple(int(field, 16) for field in line.split())
                         for line in (directory / "map.tsv").read_text().splitlines() if line]

    def _physical(self, address: int, length: int) -> bytes:
        for offset, base, _, size in self.sections:
            if base <= address and address + length <= base + size:
                start = offset + address - base
                return self.ram[start:start + length]
        raise ValueError(f"PA {address:#x} not in the WBI")

    def _translate(self, va: int) -> int:
        """ARMv7 short-descriptor walk through the snapshot's page tables."""
        l1 = struct.unpack("<I", self._physical(self.TTB + (va >> 20) * 4, 4))[0]
        if l1 & 3 == 2:
            return (l1 & 0xFFF00000) | (va & 0xFFFFF)
        if l1 & 3 == 1:
            l2 = struct.unpack("<I", self._physical((l1 & 0xFFFFFC00) + ((va >> 12) & 0xFF) * 4, 4))[0]
            if l2 & 2:
                return (l2 & 0xFFFFF000) | (va & 0xFFF)
            if l2 & 3 == 1:
                return (l2 & 0xFFFF0000) | (va & 0xFFFF)
        raise ValueError(f"VA {va:#x} not mapped in the WBI")

    def read(self, va: int, length: int) -> bytes:
        out = bytearray()
        while length:
            step = min(length, 0x1000 - (va & 0xFFF))
            out += self._physical(self._translate(va), step)
            va += step
            length -= step
        return bytes(out)


# dmm.ko (firmware 3.21) keeps the tables it parsed from /setting/DmmConfig.bin
# in its .bss, which sits at this VA in the factory WBI. Offsets are from
# dmm_ext_tbl_Init, dmm_unit_tbl_Init and dmm_config_SetVerInfo.
DMM_BSS = 0x3F0F4078
DMM_EXT_TABLES = ((0x78620, 0x78120), (0x84EC0, 0x786C0))   # (80 B groups, 20 B entries)
DMM_UNITS, DMM_UNIT_IDS, DMM_VERSION = 0x539E8, 0x509E8, 0x30FFA
END = 0xFFFFFFFF


def dmm_config(wbi: Wbi) -> bytes:
    """Serialize dmm's in-memory tables back into the DmmConfig.bin file format.

    The file is the record stream dmm reads in order: two group tables (80-byte
    group headers, each followed by 20-byte entries ending in one whose word 2 is
    -1, the table ending in a header whose word 2 is -1), the unit table (8-byte
    records each followed by u32 ids ending in -1, ending in a record whose
    word 0 is -1) and a 32-byte version string. dmm overwrites header word 0 and
    unit word 1 with pointers; the file holds 0 there.
    """
    words = lambda data: list(struct.unpack(f"<{len(data) // 4}I", data))
    pack = lambda values: struct.pack(f"<{len(values)}I", *values)
    out = bytearray()
    for groups, entries in DMM_EXT_TABLES:
        group, entry = DMM_BSS + groups, DMM_BSS + entries
        while True:
            header = words(wbi.read(group, 80))
            group += 80
            header[0] = 0
            out += pack(header)
            if header[2] == END:
                break
            while True:
                record = wbi.read(entry, 20)
                entry += 20
                out += record
                if words(record)[2] == END:
                    break
    unit, ids = DMM_BSS + DMM_UNITS, DMM_BSS + DMM_UNIT_IDS
    while True:
        record = words(wbi.read(unit, 8))
        unit += 8
        record[1] = 0
        out += pack(record)
        if record[0] == END:
            break
        while True:
            value = wbi.read(ids, 4)
            ids += 4
            out += value
            if words(value)[0] == END:
                break
    version = wbi.read(DMM_BSS + DMM_VERSION, 32)
    if not version.startswith(b"for "):
        raise ValueError("WBI has no dmm config tables at the 3.21 address")
    return bytes(out + version)


def ulogio_config(wbi: Wbi) -> bytes:
    """/setting/ulogio.bin: the osal_ulogio setting data, kept verbatim in the WBI.

    A chain of <u32 length, 4-byte tag, data> records starting with the LGNM
    (log name) record and ending before a zero length. Without the file the
    first request of dmm.ko at load returns no shared area and the kernel oopses.
    """
    found = []
    at = wbi.ram.find(b"LGNM")
    while at >= 0:
        start = at - 4
        position, length = start, None
        while start >= 0 and position + 4 <= len(wbi.ram):
            length = struct.unpack_from("<I", wbi.ram, position)[0]
            if not 8 <= length <= 0x1000:
                break
            position += length
        if position > start and length == 0:
            found.append(wbi.ram[start:position])
        at = wbi.ram.find(b"LGNM", at + 1)
    if len(found) != 1:
        raise ValueError(f"WBI: expected one ulogio setting block, found {len(found)}")
    return found[0]


def setting_partition(tree: Path, size: int, region: str, wbi: Wbi,
                     dump: Path | None = None) -> tuple[bytes, list[str]]:
    """nflasha2 (/setting).  `dump` (a camera dev_nflasha2.bin) supplies the per-unit
    files the updater does not ship, so the free space is the camera's."""
    matches = sorted((tree / "0110_backup").rglob(f"{region}.bin"))
    if not matches:
        raise ValueError(f"no default Backup for region {region}")
    backup = matches[0].read_bytes()
    fat = blank_fat(size)
    fat.add_file("Backup.bin", backup)
    fat.add_file("Backup.bak", backup)
    fat.add_file("DmmConfig.bin", dmm_config(wbi))
    fat.add_file("ulogio.bin", ulogio_config(wbi))
    dirs = {"appfw_infra", "gps", "mode", "updater"}
    for path in sorted((tree / "0800_appli/setting").iterdir()):
        if path.is_file():       # directories here are fwtool unpack output
            fat.add_file(path.name, path.read_bytes())
    notes = []
    slots = {name: fat.add_dir(name) for name in sorted(dirs)}
    if dump is not None:
        shipped = {path.name.lower() for path in (tree / "0800_appli/setting").iterdir()
                   if path.is_file()} | {"backup.bin", "backup.bak", "dmmconfig.bin", "ulogio.bin"}
        for name, data in sorted(vfat_files(dump, subdirs=True).items()):
            parent, _, base = name.rpartition("/")
            if not parent and name.lower() in shipped:
                continue
            if parent.lower() in slots:
                fat.add_file(base, data, slots[parent.lower()])
                notes.append(name)
            elif parent:
                notes.append(f"{name}: su directorio no lo trae el actualizador, no se copia")
            else:
                fat.add_file(name, data)
                notes.append(name)
    return bytes(fat.image), notes


# --------------------------------------------------- nflasha23 (PMBP): PMHOME
#
# /dev/nflasha23 is the 1 MiB "Customer Group / PMBP" partition and it is NOT a
# vfat: the camera's (analysis/camera-dumps/nand-20261020/dev_nflasha23.bin) is a
# PMHOME container = [512-byte header with one partition entry][FAT12 volume of
# 2047 sectors], and the updater fills it from 0650_prfile/PMBP (FOR_MAC.URL,
# FOR_WIN.URL, INFO/, LICENSE/).  Everything below is read off that dump: the
# geometry (1 KiB clusters, 2 FATs of 3 sectors, 512 root entries, serial 0, no
# OEM name), the volume label, the dates the writer leaves (2011-01-01 in files,
# 1980-01-01 in directories), the ASCII order in which the files are laid out
# and the 0xFF the rest of the partition keeps.  The camera later adds
# INFO/REGISTERURL (its own serial number): that file is per-unit and only comes
# in with --pmbp-dump, never from the updater.

PMBP_TREE = "0650_prfile/PMBP"
PMBP_SECTOR = 512
PMBP_CLUSTER = 1024                 # 2 sectores por cluster
PMBP_RESERVED = 1
PMBP_FATS = 2
PMBP_FAT_SECTORS = 3
PMBP_ROOT_ENTRIES = 512
PMBP_LABEL = b"PMHOME\x00set "      # 11 B, tal cual (el nombre va tras el NUL)
PMBP_DATE_FILE = 0x3E21             # 2011-01-01: fecha de los ficheros
PMBP_DATE_DIR = 0x0021              # 1980-01-01: fecha de los directorios


def pmbp_header() -> bytes:
    """512-byte header of the container: one MBR-style entry plus 0x55aa.

    Measured: bytes 0x1c0..0x1cb are `02 00 01 20 20 00 01 00 00 00 ff 07` and
    the rest of the sector is zero.  The entry declares 2047 sectors (= 1 MiB
    minus this sector); its CHS fields (02/00/01, 20/00/01) and the type 0x20
    are Sony's, not a standard disk's -- copied verbatim, meaning not decoded.
    """
    sector = bytearray(PMBP_SECTOR)
    sector[0x1C0] = 0x02
    sector[0x1C2] = 0x01
    sector[0x1C3] = 0x20
    sector[0x1C4] = 0x20
    sector[0x1C6] = 0x01
    sector[0x1CA] = 0xFF
    sector[0x1CB] = 0x07
    sector[0x1FE:0x200] = b"\x55\xaa"
    return bytes(sector)


def pmbp_bpb(total: int) -> bytes:
    """Boot sector of the inner volume (PrFILE2's, not mkdosfs's: no OEM, serial 0)."""
    sector = bytearray(PMBP_SECTOR)
    sector[0] = 0xE9                                  # e9 00 00, como la cámara
    struct.pack_into("<HBHBHH", sector, 11, PMBP_SECTOR, PMBP_CLUSTER // PMBP_SECTOR,
                     PMBP_RESERVED, PMBP_FATS, PMBP_ROOT_ENTRIES, total)
    sector[21] = 0xF8                                 # media
    struct.pack_into("<H", sector, 22, PMBP_FAT_SECTORS)
    struct.pack_into("<HH", sector, 24, 63, 255)      # pistas, cabezas
    struct.pack_into("<I", sector, 28, 1)             # hidden sectors = 1
    sector[36] = 0x80                                 # unidad
    sector[38] = 0x29                                 # firma extendida
    struct.pack_into("<I", sector, 39, 0)             # serial 0000-0000
    sector[43:54] = b"NO NAME    "
    sector[54:62] = b"FAT12   "
    sector[510:512] = b"\x55\xaa"
    return bytes(sector)


def pmbp_name(name: str) -> bytes:
    """11-byte 8.3 field as the container's writer stores it (upper case, no LFN)."""
    upper = name.upper()
    stem, _, suffix = upper.rpartition(".")
    if stem and len(stem) <= 8 and 0 < len(suffix) <= 3:
        return (stem.ljust(8) + suffix.ljust(3)).encode("ascii")
    if len(upper) <= 11:
        return upper.ljust(11).encode("ascii")
    raise ValueError(f"{name}: no cabe en un nombre 8.3 del contenedor PMHOME")


class Pmhome:
    """Container writer: header + FAT12 volume, byte for byte like the camera's."""

    def __init__(self, size: int):
        if size % PMBP_SECTOR:
            raise ValueError("el tamaño de nflasha23 debe ser múltiplo de 512")
        self.img = bytearray(b"\xff" * size)                   # NAND borrada
        self.img[0:PMBP_SECTOR] = pmbp_header()
        self.vol = PMBP_SECTOR
        self.img[self.vol:self.vol + PMBP_SECTOR] = pmbp_bpb(size // PMBP_SECTOR - 1)
        self.fat = self.vol + PMBP_RESERVED * PMBP_SECTOR
        self.root = self.fat + PMBP_FATS * PMBP_FAT_SECTORS * PMBP_SECTOR
        self.data = self.root + PMBP_ROOT_ENTRIES * 32
        self.img[self.fat:self.data] = bytes(self.data - self.fat)   # FAT y raíz a cero
        for cluster, value in ((0, 0xFF8), (1, 0xFFF)):
            self._link(cluster, value)
        self.next = 2

    def _link(self, cluster: int, value: int) -> None:
        for copy in range(PMBP_FATS):
            at = self.fat + copy * PMBP_FAT_SECTORS * PMBP_SECTOR + cluster * 3 // 2
            word = struct.unpack_from("<H", self.img, at)[0]
            new = (word & 0x000F) | (value & 0xFFF) << 4 if cluster & 1 \
                else (word & 0xF000) | (value & 0xFFF)
            struct.pack_into("<H", self.img, at, new)

    def allocate(self, count: int, data: bytes = b"") -> int:
        """Chain `count` clusters, write `data` (no padding) and return the first one."""
        if not count:
            return 0
        first = self.next
        self.next += count
        if self.data + (self.next - 2) * PMBP_CLUSTER > len(self.img):
            raise ValueError("nflasha23 llena")
        start = self.data + (first - 2) * PMBP_CLUSTER
        self.img[start:start + len(data)] = data
        for cluster in range(first, first + count):
            self._link(cluster, 0xFFF if cluster == first + count - 1 else cluster + 1)
        return first

    def at(self, cluster: int) -> int:
        return self.data + (cluster - 2) * PMBP_CLUSTER

    def entry(self, where: int, name: bytes, attribute: int, cluster: int,
              size: int, date: int) -> None:
        entry = bytearray(32)
        entry[0:11] = name
        entry[11] = attribute
        struct.pack_into("<H", entry, 16, date)              # crtDate
        if attribute & 0x10:                                 # los directorios llevan
            struct.pack_into("<H", entry, 18, date)          # también LstAccDate
        struct.pack_into("<H", entry, 20, (cluster >> 16) & 0xFFFF)
        struct.pack_into("<H", entry, 24, date)              # wrtDate
        struct.pack_into("<H", entry, 26, cluster & 0xFFFF)
        struct.pack_into("<I", entry, 28, size)
        self.img[where:where + 32] = bytes(entry)

    def entry_like(self, where: int, template: bytes, name: bytes, cluster: int,
                   size: int) -> None:
        """Copia una entrada de la cámara (atributo y fechas) y le fija nombre/cluster/tamaño."""
        entry = bytearray(template[:32])
        entry[0:11] = name
        struct.pack_into("<H", entry, 20, (cluster >> 16) & 0xFFFF)
        struct.pack_into("<H", entry, 26, cluster & 0xFFFF)
        struct.pack_into("<I", entry, 28, size)
        self.img[where:where + 32] = bytes(entry)

    def dir_entry(self, where: int, name: str, parent: int) -> tuple[int, int]:
        """Add a directory entry: returns (data offset, cluster) of its 1 KiB block."""
        cluster = self.allocate(1, bytes(PMBP_CLUSTER))    # el bloque va a cero
        self.entry(where, pmbp_name(name), 0x10, cluster, 0, PMBP_DATE_DIR)
        inner = self.at(cluster)
        self.entry(inner, b".".ljust(11), 0x10, cluster, 0, PMBP_DATE_DIR)
        self.entry(inner + 32, b"..".ljust(11), 0x10, parent, 0, PMBP_DATE_DIR)
        return inner, cluster


def pmbp_write(container: Pmhome, directory: Path, inner: int, parent: int,
               slot: int = 2) -> int:
    """Write `directory`'s entries in `inner` from `slot` (root starts at 1: the label)."""
    for child in sorted(directory.iterdir(), key=lambda path: path.name):
        where = inner + 32 * slot
        slot += 1
        if child.is_dir():
            sub, cluster = container.dir_entry(where, child.name, parent)
            pmbp_write(container, child, sub, cluster)
        else:
            data = child.read_bytes()
            cluster = container.allocate(-(-len(data) // PMBP_CLUSTER), data) if data else 0
            container.entry(where, pmbp_name(child.name), 0x00, cluster, len(data),
                            PMBP_DATE_FILE)
    return slot


def pmbp_find(container: Pmhome, name: str) -> int:
    """Offset of the data block of the root directory called `name`, or 0."""
    wanted = pmbp_name(name)
    for slot in range(PMBP_ROOT_ENTRIES):
        where = container.root + 32 * slot
        entry = bytes(container.img[where:where + 32])
        if entry[0] == 0:
            break
        if entry[0:11] == wanted and entry[11] & 0x10:
            return container.at(struct.unpack_from("<H", entry, 26)[0])
    return 0


def pmbp_files(tree: Path) -> dict[str, bytes]:
    """{"ruta/relativa": datos} del árbol 0650_prfile/PMBP que trae el actualizador."""
    root = tree / PMBP_TREE
    return {"/".join(path.relative_to(root).parts): path.read_bytes()
            for path in root.rglob("*") if path.is_file()}


def pmhome_files(dump: Path, meta: dict[str, bytes] | None = None) -> dict[str, bytes]:
    """{"ruta": datos} de un dev_nflasha23.bin de la cámara (contenedor PMHOME).

    With `meta` it also reports each entry's attribute and creation date, which for
    the camera's INFO/REGISTERURL are 0x01 (read-only) and 2020: copying the file
    copies its entry too, so the container stays byte-identical.
    """
    image = dump.read_bytes()
    if image[PMBP_SECTOR:PMBP_SECTOR + 3] != b"\xe9\x00\x00":
        raise ValueError(f"{dump}: no es un contenedor PMHOME "
                         f"(0x{PMBP_SECTOR:x} no es un VBR)")
    return fat_files(image, PMBP_SECTOR, meta)


def pmbp_partition(tree: Path, size: int, dump: Path | None = None) -> tuple[bytes, list[str]]:
    """nflasha23 del actualizador (más los ficheros por unidad de `dump`, si hay)."""
    container = Pmhome(size)
    container.entry(container.root, PMBP_LABEL, 0x08, 0, 0, 0)
    pmbp_write(container, tree / PMBP_TREE, container.root, 0, 1)
    notes: list[str] = []
    if dump is not None:
        shipped = {name.lower() for name in pmbp_files(tree)}
        attrs: dict[str, bytes] = {}
        for name, data in sorted(pmhome_files(dump, attrs).items()):
            if name.lower() in shipped:                 # ya lo trae el actualizador
                continue
            parent, _, base = name.rpartition("/")
            inner = pmbp_find(container, parent) if parent else container.root
            if not inner:
                notes.append(f"{name}: su directorio no está en el actualizador, no se copia")
                continue
            slot = 0
            while container.img[inner + 32 * slot] or container.img[inner + 32 * slot + 11]:
                slot += 1
            cluster = container.allocate(-(-len(data) // PMBP_CLUSTER), data) if data else 0
            where = inner + 32 * slot
            if name in attrs:                            # entrada de la cámara, tal cual
                container.entry_like(where, attrs[name], pmbp_name(base), cluster, len(data))
            else:
                container.entry(where, pmbp_name(base), 0x00, cluster, len(data),
                                PMBP_DATE_FILE)
            notes.append(name)
    return bytes(container.img), notes


def setting_usage(image: bytes) -> tuple[int, int, int]:
    """(clusters, used, free) of a /setting image, from its FAT (the guest's own view)."""
    bps, spc, reserved, fats, roots, total16 = struct.unpack_from("<HBHBHH", image, 11)
    fat_sectors = struct.unpack_from("<H", image, 22)[0]
    data = (reserved + fats * fat_sectors) * bps + roots * 32
    clusters = ((total16 or struct.unpack_from("<I", image, 32)[0]) - data // bps) // spc
    fat_at = reserved * bps
    if clusters + 2 < 4085:                                 # FAT12
        used = 0
        for cluster in range(2, clusters + 2):
            at = fat_at + cluster * 3 // 2
            word = struct.unpack_from("<H", image, at)[0]
            used += 1 if ((word >> 4) if cluster & 1 else (word & 0xFFF)) else 0
    else:                                                   # FAT16
        used = sum(1 for cluster in range(2, clusters + 2)
                   if struct.unpack_from("<H", image, fat_at + 2 * cluster)[0])
    return clusters, used, clusters - used


def default_region(tree: Path) -> str:
    last = (tree / "0110_backup/MainDest.txt").read_text(encoding="latin-1").split()[-1]
    return last.removesuffix(".bin")


def build(tree: Path, out: Path, region: str, wbi: Wbi,
          setting_dump: Path | None = None, pmbp_dump: Path | None = None) -> list[str]:
    """Write the whole /dev/nflasha image.  Returns the /setting accounting lines."""
    rows = partitions(tree)
    notes: list[str] = [
        (f"NAND: {len(BAD_BLOCKS)} bloques malos de fábrica {list(BAD_BLOCKS)}"
        " (marcas en el área extra, como la cámara; las escribe el modelo"
         " cxd90014-nand, ver scripts/emu/maquina/127-nand-huecos.patch)")]
    images = tree / "0700_part_image/dev"
    end = max(start + size for start, size, _, _ in rows)
    with out.open("wb") as stream:
        stream.truncate(end)
        stream.write(table_sector(rows))
        for number, (start, size, _, _) in enumerate(rows, 1):
            if not size:
                continue
            shipped = images / f"nflasha{number}"
            if shipped.is_file():
                data = shipped.read_bytes()
            elif number == 2:
                data, extras = setting_partition(tree, size, region, wbi, setting_dump)
                clusters, used, free = setting_usage(data)
                notes.append(f"/setting: {clusters} clusters de {SECTOR * CLUSTER_SECTORS} B,"
                             f" {used} usados, {free} libres")
                if setting_dump is not None:
                    notes.append("/setting: " + (", ".join(extras) if extras
                                                 else "sin ficheros por unidad que copiar"))
                else:
                    notes.append("/setting: FALTAN los ficheros por unidad de la cámara"
                                 " (facerec0-7, psd.bin, .hasp, .etools, updater/dat4):"
                                 " el hueco libre es mayor que el de la cámara")
            elif number == 23:
                # PMBP: contenedor PMHOME hecho con el árbol 0650_prfile/PMBP
                data, per_unit = pmbp_partition(tree, size, pmbp_dump)
                notes.append(f"nflasha23: contenedor PMHOME de {len(pmbp_files(tree))} ficheros"
                             " del actualizador" + (f" + {', '.join(per_unit)}" if per_unit
                                                    else " (sin los ficheros por unidad de la"
                                                         " cámara: INFO/REGISTERURL)"))
            elif number == 4:
                # MPR Flash Backup: records libmpr writes at run time.
                # endupdate.sh erases it (ud_lerase) after every update,
                # so erased flash is the state a new camera starts from.
                data = b"\xff" * size
            else:
                fat = blank_fat(size)
                if number == 10:
                    fat.add_file("config.spec",
                                 (tree / "0800_appli/tmp/config.spec").read_bytes())
                elif number == 18:
                    for path in sorted((tree / "0800_appli/lens").iterdir()):
                        fat.add_file(path.name, path.read_bytes())
                data = bytes(fat.image)
            if len(data) > size:
                raise ValueError(f"nflasha{number} image exceeds its partition")
            stream.seek(start)
            stream.write(data)
    return notes


def verifica(imagen: Path, dump: Path) -> tuple[list[str], bool]:
    """Compara la NAND sintética con un dev_nflasha.bin de la cámara en lo medido.

    Sector 0 (tabla de particiones), contabilidad de /setting y contenido de
    nflasha23 (ficheros y tamaños; los bytes sueltos que quedan dentro del último
    cluster de un fichero son historia de la cámara y no se reproducen).
    """
    ours, cam = imagen.read_bytes(), dump.read_bytes()
    lines, ok = [], True
    same = ours[:SECTOR] == cam[:SECTOR]
    distintos = sum(1 for i in range(SECTOR) if ours[i] != cam[i])
    lines.append(f"sector 0 (tabla de particiones): {'idéntico' if same else 'DIFIERE'}"
                 f" ({distintos} B distintos de {SECTOR})")
    ok &= same
    for start, size, name in ((0x00640000, 0x00D00000, "/setting"),
                              (0x1B9C0000, 0x00100000, "nflasha23 (PMBP)")):
        mine, theirs = ours[start:start + size], cam[start:start + size]
        if name == "/setting":
            a, b = setting_usage(mine), setting_usage(theirs)
            lines.append(f"{name}: clusters/usados/libres {a} frente a {b} de la cámara"
                         f" {'OK' if a == b else 'DIFIERE'}")
            ok &= a == b
            fa, fb = fat_files(mine), fat_files(theirs)
            faltan = sorted(set(fb) - set(fa))
            sobran = sorted(set(fa) - set(fb))
            otros = sorted(k for k in set(fa) & set(fb) if len(fa[k]) != len(fb[k]))
            # El actualizador trae first_ssboot y la cámara lo borra al arrancar por
            # primera vez: su cluster (1) es toda la diferencia de hueco libre.
            explicados = {"first_ssboot"}
            lines.append(f"{name}: ficheros {len(fa)} frente a {len(fb)};"
                         f" faltan {faltan or 'ninguno'};"
                         f" sobran {sobran or 'ninguno'}"
                         f"{' (explicado: lo trae el actualizador)' if set(sobran) <= explicados else ''};"
                         f" tamaño distinto {otros or 'ninguno'}"
                         f"{' (DmmConfig reconstruido del WBI, tema 14)' if otros == ['DmmConfig.bin'] else ''}")
            ok &= not faltan and set(sobran) <= explicados
            continue
        base = PMBP_SECTOR
        fa, fb = fat_files(mine, base), fat_files(theirs, base)
        faltan = sorted(set(fb) - set(fa))
        mismos = all(fa[key] == fb[key] for key in set(fa) & set(fb))
        diff = sum(1 for i in range(size) if mine[i] != theirs[i])
        lines.append(f"{name}: {len(fa)} ficheros frente a {len(fb)};"
                     f" contenido {'idéntico' if mismos else 'DIFIERE'};"
                     f" faltan {faltan or 'ninguno'}; {diff} B distintos de {size}"
                     " (los que quedan dentro del último cluster de un fichero son"
                     " restos de la historia de la cámara)")
        ok &= mismos and not faltan
    return lines, ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fw", type=Path,
                        default=Path(os.environ.get("A6K_FW") or EMULATOR / "firmware"),
                        help="unpacked updater (default: $A6K_FW or firmware/)")
    parser.add_argument("--wbi", type=Path, default=EMULATOR / "data/wbi",
                        help="warm-boot image from tools/mkdata.py (default: data/wbi)")
    parser.add_argument("--region", help="default Backup name (default: MainDest.txt)")
    parser.add_argument("--setting-dump", type=Path,
                        help="dev_nflasha2.bin de la cámara: copia en /setting los ficheros"
                             " por unidad que el actualizador no trae (mismo hueco libre)")
    parser.add_argument("--pmbp-dump", type=Path,
                        help="dev_nflasha23.bin de la cámara: copia en el contenedor los"
                             " ficheros por unidad que añade la cámara (INFO/REGISTERURL)")
    parser.add_argument("--verifica", type=Path,
                        help="dev_nflasha.bin de la cámara: comprueba, después de escribir,"
                             " que la imagen coincide en lo medido")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    tree = args.fw / TREE
    try:
        for line in build(tree, args.out, args.region or default_region(tree), Wbi(args.wbi),
                          args.setting_dump, args.pmbp_dump):
            print(f"mknand_synth: {line}")
        if args.verifica is not None:
            lines, ok = verifica(args.out, args.verifica)
            print("\n".join(f"mknand_synth: {line}" for line in lines))
            if not ok:
                print("mknand_synth: la imagen NO coincide en lo medido", file=sys.stderr)
                return 1
    except (OSError, ValueError) as error:
        print(f"mknand_synth: {error}", file=sys.stderr)
        return 1
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
