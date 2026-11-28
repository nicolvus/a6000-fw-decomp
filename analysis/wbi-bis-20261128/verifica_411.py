"""Verifica el tar 4.11 y modela la selección BIS a partir de los literales de Loader3."""

import io
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from struct import unpack_from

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
SONY_LIB = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked" / (PART + "nflasha15_unpacked_unpacked/lib")


def propiedad_id(raw: bytes, ident: int) -> bytes:
    return bytes(BackupFile(io.BytesIO(raw)).getProperty(ident).data)


def propiedad(raw: bytes) -> bytes:
    return propiedad_id(raw, 0x510027)


def verifica_enganche_bis(vista: bytes) -> None:
    """Comprueba que la vista se engancha a los modelos y que ProductAction llega a su slot."""
    assert vista[0x16B8A8:0x16B8AC] == bytes.fromhex("7af79aeb")  # setLayoutManagementInformation
    assert unpack_from("<I", vista, 0x16B8CC)[0] == 0x7BBE3EEF  # id de layout de la vista
    assert vista[0x16B8B8:0x16B8BC] == bytes.fromhex("7df742e9")  # EventFilter::attachEventId("@M001", 1, 1)
    assert vista[0x16B8C8:0x16B8CC] == bytes.fromhex("7df794b9")  # b.w PLT AttachModelPrepareAndTreeComp("@M0DC", 2)
    assert vista[0x38FB3F:0x38FB45] == b"@M001\0"
    assert vista[0x395A44:0x395A4A] == b"@M0DC\0"
    assert vista[0x198444:0x198450].hex() == "036880b500afd3f8f0309847"
    print("ViewSnapShotBoot: layout 0x7bbe3eef, EventFilter @M001(1,1) y "
          "AttachModelPrepareAndTreeComp(@M0DC,2); ProductAction → slot +0xF0.")


def verifica_maquina_bis(vista: bytes, vptr: int) -> None:
    """La acción 4 la dispara la propia vista, sin tecla ni temporizador: estado 1 + evento 2 (@M0DC preparado)."""
    original = (SONY_LIB / "viewUnified2.so").read_bytes()
    for inicio, fin in ((0xEE1B4, 0xEE1C4), (0x16B894, 0x16C00C)):
        assert vista[inicio:fin] == original[inicio:fin], hex(inicio)
    assert unpack_from("<I", vista, vptr - 0x8000 + 0xE4)[0] == 0x16BF45  # slot de la máquina de estados
    assert vista[0x16BF64:0x16BF69] == bytes.fromhex("03081f303b")  # tbb por estado [this+4] (0..4)
    # Estado 0 + 0x11012001 (evento de openView) -> estado 1, acción 3.
    assert unpack_from("<I", vista, 0x16C008)[0] == 0x11012001
    assert vista[0x16BF6A:0x16BF74] == bytes.fromhex("274b9e4249d101231ee0")
    assert vista[0x16BFB2:0x16BFB8] == bytes.fromhex("2b60023319e0")  # str r3,[r5]; adds r3,#2 -> acción 3
    # Estado 1 + evento 2 -> acción 4 (apagado OFF_BY_BIS).
    assert vista[0x16BF74:0x16BF7E] == bytes.fromhex("012e02d0022e43d10fe0")
    assert vista[0x16BF9E:0x16BFA2] == bytes.fromhex("042324e0") and vista[0x16BFEC:0x16BFF0] == bytes.fromhex("c8f80030")
    # Acción 3 = requestModel("@T100") + ActivateModelPrepare(true, 2): arma el evento 2 de @M0DC.
    assert vista[0x16BC72 + 2 * vista[0x16BC72 + 3]:][:4] == bytes.fromhex("2046bde8")  # índice 3 -> 0x16bc9e
    assert vista[0x395A50:0x395A56] == b"@T100\0" and vista[0x16BBA4:0x16BBA6] == b"\x02\x21"
    assert vista[0xEE1BA:0xEE1BC] == b"\x01\x21"
    print("ViewSnapShotBoot: openView -> estado 1 + requestModel(@T100) + ActivateModelPrepare(2); "
          "@M0DC preparado (evento 2) -> acción 4 -> OFF_BY_BIS, sin tecla ni temporizador.")


def verifica_scalarboot(arranque: bytes) -> None:
    """ViewScalarboot::Action(0) abre view/SNAP_SHOT_BOOT salvo que Backup 0x01070a4d valga 1 (entonces view/ROOT)."""
    original = (SONY_LIB / "viewUnified8.so").read_bytes()
    assert arranque == original  # el CFW no toca viewUnified8.so
    assert arranque[0x15AC2:0x15ADA].hex() == "012980b500af07d0022909d000290bd1bde88040fff7b5bf"  # acción 0 -> 0x15a44
    assert unpack_from("<I", arranque, 0x15A88)[0] == 0x01070A4D  # Bkup_Read(0x01070a4d, &b)
    assert arranque[0x15A64:0x15A6A].hex() == "fb79012b03d1"  # ldrb; cmp #1; bne -> SNAP_SHOT_BOOT
    # add r1,pc en 0x15a6e / 0x15a76: pc = +4.
    assert arranque[0x15A72 + unpack_from("<I", arranque, 0x15A90)[0]:][:10] == b"view/ROOT\0"
    assert arranque[0x15A7A + unpack_from("<I", arranque, 0x15A94)[0]:][:20] == b"view/SNAP_SHOT_BOOT\0"
    bk = {propiedad_id(p.read_bytes(), 0x01070A4D) for p in VOLCADOS.rglob("backup_mem.bin")}
    assert bk == {b"\x00"}, bk
    print("ViewScalarboot acción 0: Backup 0x01070a4d = 0 en los volcados -> abre view/SNAP_SHOT_BOOT (no view/ROOT).")


def verifica_apagado_bis(obj: bytes, vista: bytes) -> None:
    """Comprueba la petición nativa de la vista y su traducción al mensaje UPM."""
    for nombre, actual, rangos in (
        ("viewUnified2.so", vista, ((0xEB60C, 0xEB61C), (0x16BA10, 0x16BCC8),
                                   (0x21A72C, 0x243618), (0x38FB3F, 0x38FB45), (0x395A50, 0x395A69))),
        ("libObj.so", obj, ((0x12106E, 0x1210A8), (0x41ACD4, 0x41AD28), (0x41B330, 0x41B3AC),
                          (0x63C79C, 0x63C8EC), (0x63DD90, 0x63DE98), (0x63EC90, 0x63ED50),
                          (0x7F0B0C, 0x7F0B78), (0xFCC1A0, 0xFCC350))),
    ):
        original = (SONY_LIB / nombre).read_bytes()
        for inicio, fin in rangos:
            assert actual[inicio:fin] == original[inicio:fin], (nombre, hex(inicio), hex(fin))

    # El constructor toma la vtable del GOT. PT_LOAD RW: VA - 0x8000.
    got = 0x16BA22 + unpack_from("<I", vista, 0x16BA44)[0]
    entrada = got + unpack_from("<I", vista, 0x16BA48)[0]
    vtable = unpack_from("<I", vista, entrada - 0x8000)[0]
    vptr = vtable + 8  # el constructor guarda en [objeto] la vtable de la base + 8
    assert unpack_from("<I", vista, vptr - 0x8000 + 0xF0)[0] == 0x16BC65  # Action(int)
    assert 0x16BC72 + 2 * vista[0x16BC72 + 4] == 0x16BC8A  # despachador de ViewSnapShotBoot
    valores = tuple(vista[a] for a in (0x16BBCE, 0x16BBDC, 0x16BBEA))  # movs r1, #imm
    assert valores == (0x21, 3, 1)
    assert vista[0x38FB3F:0x38FB45] == b"@M001\0" and vista[0x16BC2C:0x16BC2E] == b"\x02\x22"
    assert 0x63ECA0 + 2 * unpack_from("<H", obj, 0x63ECA0 + 2 * 0xB)[0] == 0x63ED44
    fila = unpack_from("<3I", obj, 0xFCC32C)  # PT_LOAD RW: VA 0xfd432c → offset 0xfcc32c
    factor, enum, texto = fila
    assert enum == valores[0] and obj[texto:texto + 11] == b"OFF_BY_BIS\0"
    assert obj[0x63C810:0x63C814] == bytes.fromhex("032915d0")  # tipo 3 -> 0x63c840
    verifica_maquina_bis(vista, vptr)
    assert obj[0x63C8A6:0x63C8A8] == bytes.fromhex("1cd0")  # código 1 -> 0x63c8e2
    motivo, codigo = obj[0x63C840], obj[0x63C8E2]
    assert (factor, motivo, codigo) == (0x27, 0x1C, 0x20)
    print("ViewSnapShotBoot: @M001 req 2, params 0x105/0x106/0x107 = 0x21/3/1"
          " → ActionReqPowerOff → UPM 0x920141/0x27/0x1c/0x20. Ruta igual a Sony.")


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
        vista = subprocess.check_output([*cmd, "cat /lib/viewUnified2.so", str(img)], stderr=subprocess.PIPE)
        arranque = subprocess.check_output([*cmd, "cat /lib/viewUnified8.so", str(img)], stderr=subprocess.PIPE)
    assert upm[0x34 + 0xCAA0:0x34 + 0xCAB0].hex() == "0c0052e31200001a0230a0e3183087e5"
    assert obj[0x805966:0x80596C].hex() == "7b69022b21d1"
    print("Modo 12: upm publica AppBootBis=2 y SendEventInitData omite el reenvío inicial de teclas.")
    verifica_enganche_bis(vista)
    verifica_apagado_bis(obj, vista)
    verifica_scalarboot(arranque)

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
