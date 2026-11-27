import hashlib
import os
from pathlib import Path

import pytest

from scripts.gui.harness import wbi_loader3, wbi_writer


@pytest.fixture(scope="module")
def firmware() -> tuple[bytes, bytes]:
    loader, kernel = os.environ.get("A6000_WBI_BOOTLOADER"), os.environ.get("A6000_WBI_KERNEL")
    if loader is None or kernel is None:
        pytest.skip("requiere A6000_WBI_BOOTLOADER y A6000_WBI_KERNEL locales")
    return wbi_loader3.extract_loader(Path(loader).read_bytes()), Path(kernel).read_bytes()


def test_kernel_writes_fresh_wbi_and_loader_restores_same_pages(firmware: tuple[bytes, bytes]) -> None:
    loader, kernel = firmware
    pages = wbi_writer.probe_pages(kernel)
    created = wbi_writer.create_image(kernel, pages, 2)
    assert created.rc == 0
    assert created.reboot
    assert [(w.sector, w.count, w.magic) for w in created.writes] == [
        (0, 512, "invl"), (512, 512, None), (0, 1, "WBI0"),
    ]
    pre = wbi_loader3.probe(loader, created.image)
    assert pre["handoff_entered"] == 0x800523B4
    assert pre["restored_sha256"] == hashlib.sha256(b"".join(pages.values())).hexdigest()

    finished = wbi_writer.finalize_image(kernel, created.image)
    assert [(w.sector, w.count, w.magic) for w in finished.writes] == [(0, 1, "WBI1")]
    assert finished.image[512:] == created.image[512:]
    post = wbi_loader3.probe(loader, finished.image)
    assert post["handoff_entered"] == 0x800523BC
    assert post["restored_sha256"] == pre["restored_sha256"]


@pytest.mark.parametrize(("state", "cut", "magic"), [(0, None, b"prof"), (4, None, b"invl"), (2, 1, b"invl"), (2, 2, b"invl")])
def test_profile_unexpected_state_and_interrupted_write_stay_cold(
    firmware: tuple[bytes, bytes], state: int, cut: int | None, magic: bytes,
) -> None:
    loader, kernel = firmware
    result = wbi_writer.create_image(kernel, wbi_writer.probe_pages(kernel), state, cut_after=cut)
    assert result.interrupted == (cut is not None)
    assert result.image[:4] == magic
    assert wbi_loader3.probe(loader, result.image)["decision"] == "cold_candidate"


def test_regeneration_preserves_tail_and_replaces_invalidated_header(firmware: tuple[bytes, bytes]) -> None:
    loader, kernel = firmware
    pages = wbi_writer.probe_pages(kernel)
    prior = wbi_writer.finalize_image(kernel, wbi_writer.create_image(kernel, pages, 2).image).image
    dropped = bytes(512) + prior[512:] + b"unaffected tail"
    assert wbi_loader3.probe(loader, dropped)["decision"] == "cold_candidate"

    regenerated = wbi_writer.create_image(kernel, pages, 2, prior=dropped)
    assert regenerated.image[-15:] == b"unaffected tail"
    assert wbi_loader3.probe(loader, regenerated.image)["handoff_entered"] == 0x800523B4


def test_cut_before_first_write_leaves_previous_image_intact(firmware: tuple[bytes, bytes]) -> None:
    loader, kernel = firmware
    pages = wbi_writer.probe_pages(kernel)
    prior = wbi_writer.finalize_image(kernel, wbi_writer.create_image(kernel, pages, 2).image).image
    interrupted = wbi_writer.create_image(kernel, pages, 2, prior=prior, cut_after=0)
    assert interrupted.image == prior
    assert not interrupted.writes
    assert wbi_loader3.probe(loader, interrupted.image)["handoff_entered"] == 0x800523BC


def test_generated_wbi_runs_kernel_resume_until_soc_register(firmware: tuple[bytes, bytes]) -> None:
    loader, kernel = firmware
    created = wbi_writer.create_image(kernel, wbi_writer.probe_pages(kernel), 2)
    finished = wbi_writer.finalize_image(kernel, created.image)
    result = wbi_loader3.probe(loader, finished.image, resume_steps=5000)
    resume = result["resume_probe"]
    assert resume["instructions_reached"] > 1000
    assert resume["next_pc"] == 0x8004FBFC
    assert resume["memory_fault"]["address"] == 0xF8002100
