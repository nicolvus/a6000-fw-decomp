"""E26-R90-DFE: mapa y nombres del DFE CXD90027GF contrastados con bytes."""

import hashlib
import struct
from pathlib import Path

import pytest
from capstone import CS_ARCH_ARM, CS_MODE_ARM, Cs

ROOT = Path(__file__).resolve().parents[1]
DFE = ROOT / (
    "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/"
    "dev/nflasha15_unpacked_unpacked/dfe/dfe.bin"
)
AVCAM = ROOT / (
    "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/"
    "dev/nflasha3_unpacked_unpacked/av-cam.bin"
)
NAMES = ROOT / "analysis/dfe/dfe-names.txt"
GHIDRA = ROOT / "reports/evidence/e26-r90-dfe/ghidra-names.json"
BASE = 0x01000000
SHA256 = "fc4e314db24a72d584bd8795bd8f1144b003c97c390cb143d09b840b38bf9fcd"
BLOCKS = (
    0x01010000,  # ZPD
    0x01080020,  # SSG
    0x010A0108,  # DFECAM0
    0x010A800C,  # DFECAM1
    0x010B0000,  # DFECAM2
    0x010B8000,  # DFECAM3
    0x010C7000,  # DFECAM4
    0x010CF000,  # DFECAM5
    0x010F0000,  # DFELINK
)


@pytest.fixture(scope="module")
def dfe() -> bytes:
    if not DFE.is_file():
        pytest.skip("dfe.bin no disponible")
    return DFE.read_bytes()


def test_hash_and_load_base(dfe: bytes) -> None:
    assert len(dfe) == 0x10000
    assert hashlib.sha256(dfe).hexdigest() == SHA256
    # Vector 0: LDR PC,[PC,#0x18] -> literal en 0x20 = reset handler 0x01005870.
    assert dfe[:4] == bytes.fromhex("18f09fe5")
    assert struct.unpack_from("<I", dfe, 0x20)[0] == 0x01005870


def test_names_are_arm_functions(dfe: bytes) -> None:
    rows = [
        line.split("\t")
        for line in NAMES.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    assert len(rows) == 83
    addresses = [int(address, 16) for address, _ in rows]
    assert len(set(addresses)) == 83
    assert len({name for _, name in rows}) == 83
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    for address, _ in rows:
        value = int(address, 16)
        offset = value - BASE
        assert 0 <= offset < len(dfe) - 4
        assert list(md.disasm(dfe[offset : offset + 4], value)), hex(value)


def test_block_literals_and_diagnostic_strings(dfe: bytes) -> None:
    for block in BLOCKS:
        assert struct.pack("<I", block) in dfe, hex(block)
    for text in (
        b"Hello Regulus: apl_zpd_af_det",
        b">>> ICache: Enable",
        b">>> DCache: Enable",
        b"Simulation Finished",
        b"ZPD",
        b"DFECAM",
        b"DFELINK",
    ):
        assert text in dfe, text


def test_log_buffer_pointer(dfe: bytes) -> None:
    # dfe_puts_emit carga el literal 0x01005ce4 -> 0x0102D000 (búfer de log).
    assert struct.unpack_from("<I", dfe, 0x5CE4)[0] == 0x0102D000


def test_embedded_copy_in_avcam(dfe: bytes) -> None:
    if not AVCAM.is_file():
        pytest.skip("av-cam.bin no disponible")
    avcam = AVCAM.read_bytes()
    assert avcam[0xA67F00 : 0xA67F00 + len(dfe)] == dfe


def test_ghidra_applied_all_names() -> None:
    if not GHIDRA.is_file():
        pytest.skip("evidencia de Ghidra no disponible")
    import json

    result = json.loads(GHIDRA.read_text(encoding="utf-8"))
    assert result == {"sha256": SHA256, "applied": 83, "created": 1, "missing": 0}
