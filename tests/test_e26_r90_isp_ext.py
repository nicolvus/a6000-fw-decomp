"""E26-R90-ISP-EXT: gamma y matriz del ISP de la A6000 3.21 verificados en av-cam.bin."""

import hashlib
import struct
from pathlib import Path

import pytest
from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

ROOT = Path(__file__).resolve().parents[1]
AVCAM = ROOT / (
    "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/"
    "dev/nflasha3_unpacked_unpacked/av-cam.bin"
)
BASE = 0x43541000
MD5 = "ef2e3003ddad7185b5398cb76287c5aa"
GAMMA = 0x43B67414
GAMMA_WRAPPER = 0x43B6747C
MATRIX = 0x43B675E0
MATRIX_READER = 0x43B6768A
MATRIX_LEAVES = tuple(range(0x43B67504, 0x43B675D5, 0x1A))
WRAPPER_CALLERS = (
    0x438535A4,
    0x43853634,
    0x438536B4,
    0x4385493E,
    0x43854CAC,
    0x43854FA8,
    0x4386B1D0,
)
MATRIX_CALLERS = (0x4381D864, 0x43B05068)


@pytest.fixture(scope="module")
def avcam() -> bytes:
    if not AVCAM.is_file():
        pytest.skip("av-cam.bin no disponible")
    data = AVCAM.read_bytes()
    assert hashlib.md5(data).hexdigest() == MD5
    return data


def _disasm(data: bytes, address: int, size: int = 8):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    return list(md.disasm(data[address - BASE : address - BASE + size], address))


def _callers(data: bytes, target: int) -> list[int]:
    """BL Thumb-2 cuyo destino es target, validado con Capstone."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    found = []
    for offset in range(0, len(data) - 4, 2):
        if struct.unpack_from("<H", data, offset)[0] & 0xF800 != 0xF000:
            continue
        address = BASE + offset
        ins = list(md.disasm(data[offset : offset + 4], address))
        if not ins or ins[0].mnemonic != "bl" or not ins[0].operands:
            continue
        if abs(ins[0].operands[0].imm - target) <= 1:
            found.append(address)
    return found


def test_gamma_writer_points_to_isp_sram(avcam: bytes) -> None:
    ins = _disasm(avcam, GAMMA, 0x10)
    assert [(i.mnemonic, i.op_str) for i in ins[:3]] == [
        ("add.w", "r0, r0, #0x15000"),
        ("mov.w", "r2, #0x180"),
        ("add.w", "r0, r0, #0x300"),
    ]
    assert ins[3].mnemonic == "b.w" and ins[3].operands[0].imm == 0x43B7F878
    # 0x15000 + 0x300 = +0x15300, 96 x u32 (0x180 B).
    assert avcam[GAMMA - BASE : GAMMA - BASE + 8] == bytes.fromhex("00f5a8304ff4c072")


def test_gamma_wrapper_has_seven_callers(avcam: bytes) -> None:
    assert _callers(avcam, GAMMA_WRAPPER) == list(WRAPPER_CALLERS)
    # El único llamador de la hoja gamma es el envoltorio.
    assert _callers(avcam, GAMMA) == [0x43B67488]


def test_matrix_setter_writes_q10_3x3(avcam: bytes) -> None:
    assert avcam[MATRIX - BASE : MATRIX - BASE + 4] == bytes.fromhex("70b50c46")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    for index, leaf in enumerate(MATRIX_LEAVES):
        ins = list(md.disasm(avcam[leaf - BASE : leaf - BASE + 10], leaf))
        assert ins[0].mnemonic == "add.w" and ins[0].op_str == "r0, r0, #0x15400"
        assert ins[1].mnemonic == "add.w"
        assert ins[1].op_str == f"r0, r0, #{0x10C + 4 * index:#x}"
        assert ins[2].mnemonic == "str" and ins[2].op_str == "r1, [r0]"
    assert _callers(avcam, MATRIX) == list(MATRIX_CALLERS)


def test_matrix_reader_and_leaf_count(avcam: bytes) -> None:
    ins = _disasm(avcam, MATRIX_READER, 4)
    assert ins[0].mnemonic == "push" and ins[1].op_str == "r5, r1"
    assert len(MATRIX_LEAVES) == 9
    assert _callers(avcam, MATRIX_READER) == [
        0x4382A8BE,
        0x4382A934,
        0x4382A9AA,
        0x43B05510,
    ]
