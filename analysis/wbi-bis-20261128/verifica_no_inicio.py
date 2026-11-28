"""Verifica estáticamente por qué la WBI del 4.10 no arranca y qué cambia el 4.11.

Cadena completa, sin cámara:
- Loader3 lee 44 B (0x2c) de `nflasha5`, compara `invl`/`prof` y, con Backup 0x510027 != 0 y PMIC=0,
  elige el modo 12 (BIS 1st/2nd).
- El kernel escribe el peldaño OPTSSBI con `ssboot_setmode(2)`: state=2, resmode=2, imgmode=3.
- La WBI del 4.10 guarda 0/1/0/0/0 (stat/img/op/res/state; es el paso 0 con 5 B promovidos);
  la de Sony 2/3/0/2/2.
- El 4.11 lleva `invl` en un miembro de 0x40000 B cuyo CRC/tamaño declara `part_image.sum`.
"""

from __future__ import annotations

import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "scripts/wbi"),
    str(ROOT / "scripts"),
    str(ROOT / "references/pmca"),
]

from e25_27 import sums  # type: ignore[import-not-found]
from snapram import Ram  # type: ignore[import-not-found]

SONY = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5"
SONY_SUM = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0701_part_image_sum/part_image.sum"
CAM410 = ROOT / "analysis/camera-dumps/20261128-wbi1-sellada"
PASO0 = ROOT / "analysis/camera-dumps/20261128-paso0-prof"
CABECERA_411 = ROOT / "build/wbi_propio/candidato-bis-411/package-4.11"
LOADER = ROOT / "analysis/camera-dumps/updater-20261020-175427/bootloader.bin"
UPDATER_BODY = ROOT / "firmware/extracted/fw321/updater.img_unpacked/bodylib/libupdaterbody.so"
UPDATER_CRC = ROOT / "firmware/extracted/fw321/updater.img_unpacked/bin/uc_crc32sum.elf"
VMLINUX = (
    ROOT
    / "firmware/extracted/fw321/firmware.tar_unpacked"
    / "0700_part_image/dev/nflasha3_unpacked_unpacked/vmlinux.bin"
)
LOADER_BASE, LOADER_BIAS = 0xC01F0000, 0x22800
KERNEL_BASE = 0x40038000


def wbi410(tmp: Path) -> Path:
    partes = sorted(CAM410.glob("part*.bin"))
    assert partes, f"faltan las partes de {CAM410}"
    destino = tmp / "wbi410.bin"
    destino.write_bytes(b"".join(p.read_bytes() for p in partes))
    return destino


def wbi_paso0(tmp: Path) -> Path:
    partes = sorted(PASO0.glob("part*.bin"))
    assert partes, f"faltan las partes de {PASO0}"
    destino = tmp / "paso0.bin"
    destino.write_bytes(b"".join(p.read_bytes() for p in partes))
    return destino


def estado(r: Ram) -> tuple[int, int, int, int, int, bytes]:
    """stat, imgmode, opmode, resmode, state y firma de las dos WBI."""
    return (
        r.u(0x400523A0),
        r.u(0x4037E3B8),
        r.u(0x4037E3BC),
        r.u(0x4037E3C0),
        r.u(0x4037E3C4),
        r.header[:4],
    )


def lee(ruta: Path, base: int, va: int, n: int) -> bytes:
    return ruta.read_bytes()[va - base:va - base + n]


def loader(va: int, n: int) -> bytes:
    return lee(LOADER, LOADER_BASE - LOADER_BIAS, va, n)


def kernel(va: int, n: int) -> bytes:
    return lee(VMLINUX, KERNEL_BASE, va, n)


def main() -> None:
    with tempfile.TemporaryDirectory() as t:
        ruta410 = wbi410(Path(t))
        r410 = Ram(ruta410)
        crudo410 = ruta410.read_bytes()
        ruta0 = wbi_paso0(Path(t))
        crudo0 = ruta0.read_bytes()
    rsony = Ram(SONY)
    e410, esony = estado(r410), estado(rsony)
    print("WBI                         firma  stat imgmode resmode state")
    print(f"4.10 cámara (sellada)       {e410[5]!r}  {e410[0]}   {e410[1]}       {e410[3]}       {e410[4]}")
    print(f"Sony 3.21 (fábrica)         {esony[5]!r}  {esony[0]}   {esony[1]}       {esony[3]}       {esony[4]}")
    assert e410 == (0, 1, 0, 0, 0, b"WBI1"), e410
    assert esony == (2, 3, 0, 2, 2, b"WBI1"), esony

    # --- La WBI sellada del 4.10 es la foto del paso 0 con 5 B de cabecera ---
    difs = [i for i, (a, b) in enumerate(zip(crudo0, crudo410)) if a != b]
    assert difs == [0, 1, 2, 3, 0xC], difs
    assert crudo0[:4] == b"prof" and crudo410[:4] == b"WBI1"
    assert crudo0[0xC] == 0xA4 and crudo410[0xC] == 0xBC
    print("\n4.10 = paso 0 + 5 B: 'prof'→'WBI1' (0x0-0x3) y vector 0xa4→0xbc (0xc); payload idéntico.")

    # --- Loader3: cabecera de 44 B, invl/prof, Backup 0x510027, PMIC y modo 12 ---
    assert loader(0xC01F2B86, 2) == bytes.fromhex("8bb0")        # sub sp, #0x2c
    assert loader(0xC01F2B88, 2) == b"\x68\x46"                  # mov r0, sp
    assert loader(0xC01F2B8A, 4).hex() == "09f0c0f9"             # bl 0xc01fbf0e
    assert loader(0xC01FBF0E, 2) == bytes.fromhex("70b5")        # push {r4-r6,lr}
    assert loader(0xC01FBF14, 4).hex() == "adf5007d"             # sub.w sp, #0x200
    assert loader(0xC01FBF4E, 2) == bytes.fromhex("2c22")        # movs r2, #0x2c
    assert loader(0xC01FBF52, 4).hex() == "00f051f9"             # bl 0xc01fc1f8 (memcpy)
    assert loader(0xC01F2DB4, 4) == b"invl"
    assert loader(0xC01F2DBC, 4) == b"prof"
    assert loader(0xC01F2B94, 2) == bytes.fromhex("87a0")        # adr r0, 0xc01f2db4
    assert loader(0xC01F2BB6, 2) == bytes.fromhex("81a0")        # adr r0, 0xc01f2dbc
    assert loader(0xC01F2B84 + 2, 2) == bytes.fromhex("8bb0")
    assert loader(0xC01F2BA6 + 2, 2) == bytes.fromhex("8bb0")
    assert int.from_bytes(loader(0xC01F2888, 4), "little") + 0xF == 0x510027
    assert loader(0xC01F5648, 2) == bytes.fromhex("007d")        # ldrb r0,[r0,#0x14]
    assert loader(0xC01F564A, 4).hex() == "c0f38010"             # ubfx r0,r0,#6,#1
    assert loader(0xC01F1E56, 10).hex() == "00f0e2fc08b10c2065e1"
    assert loader(0xC01F0C8A, 4).hex() == "0c2802d0"             # cmp r0,#12 / beq 0xc01f0c94
    assert loader(0xC01F0C94, 12).hex() == "01f087ff08b1344600e04446"

    print("\nLoader3 (VA = offset - 0x22800 + 0xc01f0000):")
    print("  0xc01f2b84/0xc01f2ba6  sub sp,#0x2c; bl 0xc01fbf0e; comparación de 4 B con 'invl'/'prof'")
    print("  0xc01fbf4e/0xc01fbf78  movs r2,#0x2c; memcpy de 44 B (sector de 0x200 B)")
    print("  0xc01f281e             Backup 0x510027 != 0 y PMIC(bit 6)=0 -> BIS")
    print("  0xc01f1e56             bl 0xc01f281e; si 1 -> movs r0,#12 (LDR_BOOT_MODE_BIS)")

    # --- Kernel: ssboot_setmode(2) escribe state=2, resmode=2, imgmode=3 ---
    # vmlinux.bin: VA = offset + 0x40038000. Caso 2 de la tabla de 0x400935e4.
    assert kernel(0x40093680, 4) == bytes.fromhex("b0e13740")    # base 0x4037e1b0
    assert kernel(0x40093640, 0x14).hex() == (
        "0220a0e3" "142283e5" "102283e5" "012082e2" "080000ea"
    )
    assert kernel(0x40093678, 4) == bytes.fromhex("082283e5")    # str r2,[r3,#0x208] (imgmode=3)
    assert kernel(0x400523AC, 4) == bytes.fromhex("0210a0e3")    # _optimize: mov r1,#2
    assert kernel(0x400523C4, 12).hex() == "2c004fe2001080e5d3f021e3"
    assert kernel(0x40052290, 4) == bytes.fromhex("d30401eb")    # pm_enter: bl ssboot_setmode
    assert kernel(0x40052344, 0x14).hex() == (
        "0410a0e1" "34009fe5" "ace6ffeb" "0100a0e3" "dcffffeb"
    )
    assert kernel(0x402F6954, 4) == b"prof"
    assert kernel(0x402F7CF0, 4) == b"WBI1"
    assert kernel(0x40051F20, 0x10).hex() == "24009fe524109fe57ce8ffeb20009fe5"
    assert kernel(0x40051F2C, 12).hex() == "20009fe50430a0e3003084e5"  # stat=4

    print("\nKernel (vmlinux.bin, VA = offset + 0x40038000):")
    print("  0x400935e4 ssboot_setmode: caso 2 -> [0x4037e1b0+0x214]=2 [..+0x210]=2 [..+0x208]=3")
    print("  0x40052290 _cxd90014_pm_enter -> bl ssboot_setmode(stat) tras 'WARMBOOT'")
    print("  0x40052344 CREATE_OPTSSBI -> cxd_create_warmbootimage(_ssboot_pre); em_reboot(1)")
    print("  0x40051f20 pm_finish stat==3 -> cabecera 'WBI1' + _ssboot; stat=4")

    # --- 4.11: miembro corto, su cabecera y su línea del sum ---
    firmware = CABECERA_411.parent / "firmware.tar"
    with tarfile.open(firmware, "r:") as tar:
        miembro = tar.getmember("0700_part_image/dev/nflasha5")
        bloque = tar.extractfile(miembro).read()  # type: ignore[union-attr]
        nflasha15 = tar.extractfile("0700_part_image/dev/nflasha15").read()  # type: ignore[union-attr]
        sum411 = tar.extractfile("0701_part_image_sum/part_image.sum").read().decode("ascii")  # type: ignore[union-attr]
    assert miembro.size == 0x40000 and len(bloque) == 0x40000
    with open(firmware, "rb") as f:
        f.seek(miembro.offset)
        cabecera_tar = f.read(512)
    assert cabecera_tar[124:136] == b"00001000000\x00"  # octal 0o1000000
    assert bloque[:4] == b"invl" and len(bloque) >= 0x2C
    assert bloque[4:44] == crudo410[4:44]
    assert sums.verify(sum411, "dev/nflasha5", bloque)
    assert sums.verify(sum411, "dev/nflasha15", nflasha15)
    linea411 = next(x for x in sum411.splitlines() if x.split(",")[10] == "dev/nflasha5")

    sony_bytes = SONY.read_bytes()
    assert len(sony_bytes) == 0x2855780 and sums.crc32(sony_bytes) == 0x9CB10112
    assert sums.verify(SONY_SUM.read_text(), "dev/nflasha5", sony_bytes)
    print("\n4.11 (firmware.tar):")
    print(f"  nflasha5: {len(bloque):#x} B, cabecera {bloque[:4]!r}, CRC-32 {sums.crc32(bloque):08x}")
    print(f"  sum:      {linea411}")
    print(f"  Sony:     {len(sony_bytes):#x} B (partición), CRC-32 {sums.crc32(sony_bytes):08x}")

    # --- Actualizador: el tamaño escrito es el del miembro, no el de la partición ---
    so = UPDATER_BODY.read_bytes()
    assert so[0x10CC0:0x10CC4].hex() == "2de9f041"           # PartitionImageKeyTag::Extract
    assert so[0x10D34:0x10D3C].hex() == "a0f10a0206f10a01"   # nombre+10, longitud-10
    assert so[0x166CE:0x166D8] == b"part_image"              # prefijo que se recorta
    assert so[0xED8C:0xED90].hex() == "b0b50d46"             # PackedFileHeader::removeIndex
    assert so[0xEDC4:0xEDC8].hex() == "541d2046"             # skips the "0700_" prefix (5 chars)
    assert so[0x12BFC:0x12C00].hex() == "2de9f041"           # NewFirmwareImageFile::extractFile
    assert so[0x12C08:0x12C0A].hex() == "067d"               # ldrb r6,[r0,#0x14]
    assert so[0x12D00:0x12D0C].hex() == "2b69de6a0023fb6026eae676"  # st_size = [hdr+0x2c]
    assert so[0x12D2E:0x12D32].hex() == "fbf74ce9"           # FileHandler::WriteAll
    assert so[0x12D70:0x12D74].hex() == "faf786ed"           # PackedFirmwareBuffer::SkipBlock
    crc = UPDATER_CRC.read_bytes()
    assert crc[0x0A94:0x0A98].hex() == "2de9f047"            # CRC de fichero por bloques
    assert crc[0x0AB2:0x0AB6].hex() == "b4f5003f"            # cmp r4,#0x20000
    assert crc[0x0AEE:0x0AF0].hex() == "f643"                # mvns r6,r6 (xor final)
    assert crc[0x0AF2:0x0AF6].hex() == "caf80060"            # str.w r6,[sl]
    assert crc[0x1198:0x11BD].startswith(b"[CRC32SUM] -s : not check size mode")
    print("\nActualizador (libupdaterbody.so VA = offset; uc_crc32sum.elf VA = offset + 0x8000):")
    print("  0x10cc0 PartitionImageKeyTag::Extract: recorta 'part_image' y construye el fichero")
    print("  0x12ca4 extractImageFile: [hdr+0x2c]=st_size=0x40000; bucle read/write de 0x40000 B")
    print("  0x8a94  uc_crc32sum: CRC-32 por bloques de 0x20000 B; '-s' omite el tamaño")

    print("\nMás allá de 0x40000: el actualizador escribe solo st_size=0x40000 B desde el offset 0;")
    print("el resto de nflasha5 conserva la WBI anterior. Con 'invl' Loader3 no reanuda (0xc01f0c94 → frío).")


if __name__ == "__main__":
    main()
