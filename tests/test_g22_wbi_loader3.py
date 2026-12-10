import hashlib
import os
import struct
from pathlib import Path

import pytest

from scripts.gui.harness import wbi_loader3


@pytest.fixture(scope="module")
def loader() -> bytes:
    dump = os.environ.get("A6000_WBI_BOOTLOADER")
    if dump is None:
        pytest.skip("requiere el volcado local A6000_WBI_BOOTLOADER")
    return wbi_loader3.extract_loader(Path(dump).read_bytes())


def image(magic: bytes = b"WBI1", *, vector: int = 0x80021000, bad_meta: bool = False) -> bytes:
    page = bytes(range(256)) * 16
    payload = b"\x0f\x00\x00\x10" + page
    payload = payload.ljust(0x1200, b"\0")
    header = struct.pack("<4s10I", magic, 1, 9, vector, 0x20060224, 512, len(payload), 0, 0, 0x0F0F0F0F, len(page))
    row = (0x80021000, len(payload), 0x0F0F0F0F, 0, len(page), 0, 0)
    checksum = 0x0F0F0F0F
    for value in row:
        checksum ^= value
    return header.ljust(0x40000, b"\0") + payload + struct.pack("<8I", *row, checksum ^ int(bad_meta))


@pytest.mark.parametrize("data", [b"", image(b"prof"), image(b"invl"), image(b"\0" * 4)])
def test_loader3_declines_warm_magic(loader: bytes, data: bytes) -> None:
    result = wbi_loader3.probe(loader, data)
    assert result["decision"] == "cold_candidate"
    assert result["restored_bytes"] == 0


@pytest.mark.parametrize("magic", [b"WBI1", b"WBI0"])
def test_loader3_restores_native_section_and_attempts_handoff(loader: bytes, magic: bytes) -> None:
    result = wbi_loader3.probe(loader, image(magic))
    assert result["decision"] == "handoff_attempted"
    assert result["handoff_vector"] == 0x80021000
    assert result["handoff_entered"] == 0x80021000
    assert result["resume_instruction_bytes"] == "00010203"
    assert result["restored_bytes"] == 4096
    assert result["sections_restored"] == 1
    assert result["restored_sha256"] == hashlib.sha256(bytes(range(256)) * 16).hexdigest()


def test_loader3_rejects_corrupted_descriptor(loader: bytes) -> None:
    result = wbi_loader3.probe(loader, image(bad_meta=True))
    assert result["decision"] == "load_rejected"
    assert result["loader_rc"] == -1005
    assert result["restored_bytes"] == 0


@pytest.mark.parametrize(("vector", "decision"), [(0, "null_vector"), (0x80021002, "handoff_attempted")])
def test_loader3_vector_branch(loader: bytes, vector: int, decision: str) -> None:
    result = wbi_loader3.probe(loader, image(vector=vector))
    assert result["decision"] == decision
    assert result["unaligned_vector"] is bool(vector & 3)


def test_loader3_rejects_inconsistent_total(loader: bytes) -> None:
    data = bytearray(image())
    size, = struct.unpack_from("<I", data, 0x18)
    struct.pack_into("<I", data, 0x18, size + 512)
    table = 0x40000 + size
    data[table:table] = bytes(512)
    result = wbi_loader3.probe(loader, bytes(data))
    assert result["decision"] == "load_rejected"
    assert result["loader_rc"] == -1006


def test_loader3_propagates_software_ldec_failure(loader: bytes) -> None:
    data = bytearray(image())
    data[0x40000] = 0
    result = wbi_loader3.probe(loader, bytes(data))
    assert result["decision"] == "load_rejected"
    assert result["sections_restored"] == 0
    assert result["software_ldec_error"] is not None
