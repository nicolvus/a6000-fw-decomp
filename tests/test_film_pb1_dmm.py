"""Regression for the Zima AVC allocation in the archived A6000 DMM map."""

import struct
from pathlib import Path

import pytest

from scripts.e25_27.fatimg import Fat16
from scripts.gui.patch_dmm_playback import patch

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def archived_map() -> bytes:
    image = ROOT / "analysis/camera-dumps/nand-20261020/dev_nflasha2.bin"
    if not image.is_file():
        pytest.skip("archived NAND image unavailable")
    return Fat16.parse(image.read_bytes()).read("DMMCON~1.BIN")


def test_restore_sony_playback_sizes(archived_map: bytes) -> None:
    repaired = patch(archived_map)
    old = struct.unpack(f"<{len(archived_map) // 4}I", archived_map)
    new = struct.unpack(f"<{len(repaired) // 4}I", repaired)
    sizes = {
        (old[i - 1], value, new[i])
        for i, value in enumerate(old)
        if value != new[i]
    }
    assert sizes == {(0x10C, 0x70800, 0xAF000), (0x14, 0x800000, 0xA00000)}
    assert sum(a != b for a, b in zip(old, new, strict=True)) == 9

    def end_of_group(data: bytes, offset: int, base: int) -> int:
        end = base
        while True:
            _, alignment, extent, size, _ = struct.unpack_from("<5I", data, offset)
            if extent == 0xFFFFFFFF:
                return end - base
            end = (end + (1 << alignment) - 1) & -(1 << alignment)
            end += size
            offset += 20

    # The child group retains all 23 records and fits for any 128-byte
    # alignment of the parent, including the 8 KiB-aligned children.
    for base in range(0, 0x2000, 0x80):
        assert end_of_group(archived_map, 0xEC68, base) <= 0x800000
        assert end_of_group(repaired, 0xEC68, base) <= 0xA00000

    # Each alternative parent also retains its 32 MiB movie pool (0x1F4).
    for offset in range(0xE704, 0xEA4D, 0x8C):
        for base in range(0, 0x2000, 0x80):
            assert end_of_group(repaired, offset, base) <= 0x3000000


def test_unknown_map_is_rejected() -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        patch(bytes(97544))
