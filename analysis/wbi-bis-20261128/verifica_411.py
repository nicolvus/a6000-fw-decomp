"""Verifica el tar 4.11 y modela la selección BIS a partir de los literales de Loader3."""

import io
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "references/pmca"), str(ROOT / "scripts")]
from e25_27 import sums, tarball
from e25_27.tpzl import TpzlImage
from pmca.backup import BackupFile

BASE = ROOT / "build/wbi_propio/candidato-sellada-410/firmware.tar"
CANDIDATO = ROOT / "build/wbi_propio/candidato-bis-411/firmware.tar"
VOLCADOS = ROOT / "analysis/camera-dumps"
LOADER = VOLCADOS / "updater-20261020-175427/bootloader.bin"
PART = "0700_part_image/dev/"
SUM = "0701_part_image_sum/part_image.sum"
PRESET = "0110_backup/SYSMUSASHI-DSLR/DM_UUD3/CX77500_ALLLANG.bin"


def propiedad(raw: bytes) -> bytes:
    return bytes(BackupFile(io.BytesIO(raw)).getProperty(0x510027).data)


def main() -> None:
    base, bis = (tarball.parse(p.read_bytes())[0] for p in (BASE, CANDIDATO))
    assert [e.name for e in base] == [e.name for e in bis]
    cambios = [a.name for a, b in zip(base, bis, strict=True) if a.data != b.data]
    assert set(cambios) == {PART + "nflasha5", PART + "nflasha15", SUM}
    assert [e.typeflag for e in base] == [e.typeflag for e in bis]
    antes, despues = ({e.name: e.data for e in tar} for tar in (base, bis))
    guardado, bloque = (tar[PART + "nflasha5"] for tar in (antes, despues))
    assert bloque == (b"invl" + guardado[4:44]).ljust(0x40000, b"\0")
    for dev in ("nflasha5", "nflasha15"):
        assert sums.verify(despues[SUM].decode("ascii"), "dev/" + dev, despues[PART + dev])
    ext2_viejo, ext2_nuevo = (TpzlImage.parse(tar[PART + "nflasha15"]).decompressed()
                             for tar in (antes, despues))
    assert len(ext2_viejo) == len(ext2_nuevo)
    difs = [i for i, (a, b) in enumerate(zip(ext2_viejo, ext2_nuevo, strict=True)) if a != b]
    off = difs[0]
    assert difs == list(range(off, off + 4))
    assert ext2_viejo[off:off + 4].hex() == "01207047"
    assert ext2_nuevo[off:off + 4].hex() == "064b80b5"
    print(f"Miembros distintos: {', '.join(cambios)}. Ext2: solo cuatro bytes desde {off:#x}.")
    print(f"nflasha5: {len(bloque):#x} bytes, CRC-32 {sums.crc32(bloque):08x}.")

    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "usr.img"
        img.write_bytes(ext2_nuevo)
        cmd = ["debugfs", "-R"]
        upm = subprocess.check_output([*cmd, "cat /kmod/upm.ko", str(img)], stderr=subprocess.PIPE)
        obj = subprocess.check_output([*cmd, "cat /lib/libObj.so", str(img)], stderr=subprocess.PIPE)
    assert upm[0x34 + 0xCAA0:0x34 + 0xCAB0].hex() == "0c0052e31200001a0230a0e3183087e5"
    assert obj[0x805966:0x80596C].hex() == "7b69022b21d1"
    print("Modo 12: upm publica AppBootBis=2 y SendEventInitData omite el reenvío inicial de teclas.")

    loader = LOADER.read_bytes()

    def lee(va: int, n: int) -> bytes:
        off = va - 0xC01F0000 + 0x22800
        return loader[off:off + n]

    invl, prof = (lee(va, 4) for va in (0xC01F2DB4, 0xC01F2DBC))
    assert (invl, prof) == (b"invl", b"prof")
    assert int.from_bytes(lee(0xC01F2888, 4), "little") + 0xF == 0x510027
    assert lee(0xC01F1E56, 10).hex() == "00f0e2fc08b10c2065e1"
    assert lee(0xC01F0C94, 12).hex() == "01f087ff08b1344600e04446"
    props = Counter(propiedad(p.read_bytes()) for p in VOLCADOS.rglob("backup_mem.bin"))
    preset = propiedad(despues[PRESET])
    assert props and props == {b"\x01": sum(props.values())} and preset == b"\x01"

    def seleccion(firma: bytes, backup: int, pmic: int) -> str:
        if backup and pmic == 0 and firma in (invl, prof):
            return "BIS 1st, frío" if firma == invl else "BIS 2nd, reanuda"
        return "sigue selección normal"

    for firma, bk, pm in ((bloque[:4], preset[0], 0), (prof, 1, 0), (b"WBI1", 1, 0),
                          (bytes(4), 1, 0), (invl, 0, 0), (invl, 1, 1)):
        print(f"{firma!r}, Backup={bk}, PMIC={pm}: {seleccion(firma, bk, pm)}")
    assert seleccion(bloque[:4], preset[0], 0) == "BIS 1st, frío"
    print(f"Backup 0x510027 = 1 en Sony y {sum(props.values())} volcados históricos.")


if __name__ == "__main__":
    main()
