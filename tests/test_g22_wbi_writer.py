import hashlib
import os
from pathlib import Path

import pytest

from scripts.gui.harness import wbi_loader3, wbi_suspend, wbi_writer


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


def test_soc_mmio_moves_generated_image_to_missing_suspend_frame(firmware: tuple[bytes, bytes]) -> None:
    loader, kernel = firmware
    created = wbi_writer.create_image(kernel, wbi_writer.probe_pages(kernel), 2)
    result = wbi_loader3.probe(loader, created.image, resume_steps=5000, soc_mmio=True)
    resume = result["resume_probe"]
    assert resume["next_pc"] == 0x8005240C
    assert resume["memory_fault"]["address"] == 0
    assert [(a["operation"], a["value"]) for a in resume["soc_accesses"] if a["address"] == 0xF800277C] == [
        ("write", 0xFF), ("read", 0xFF), ("read", 0),
    ]


def test_stock_resume_returns_to_native_kernel_after_explicit_mmu_bridge(firmware: tuple[bytes, bytes]) -> None:
    stock = os.environ.get("A6000_WBI_STOCK")
    if stock is None:
        pytest.skip("requiere A6000_WBI_STOCK local")
    loader, _kernel = firmware
    image = Path(stock).read_bytes()
    trace = wbi_loader3.probe(loader, image, resume_steps=5000, soc_mmio=True)["resume_probe"]
    assert trace["next_pc"] == 0x80052484
    assert trace["mmu_bridge"] is None
    assert trace["stop_reason"] == "Unhandled CPU exception (UC_ERR_EXCEPTION)"
    assert [(a["operation"], a["address"], a["value"]) for a in trace["soc_accesses"][-3:]] == [
        ("write", 0xF800000C, 0xFFFF), ("read", 0xF8000000, 0), ("write", 0xF8000000, 1),
    ]

    advanced = wbi_loader3.probe(loader, image, resume_steps=10_000, soc_mmio=True, mmu_bridge=True)["resume_probe"]
    assert advanced["mmu_bridge"]["identity_descriptor"] == 0x80011452
    assert advanced["kernel_resume"]["return_pc"] == 0x40052234
    assert advanced["instructions_reached"] == 10_000
    assert advanced["memory_fault"] is None
    assert advanced["stop_reason"] == "instruction_limit"

    writes = [(a["address"], a["value"]) for a in advanced["soc_accesses"] if a["operation"] == "write"]
    assert (0xF2915044, 0x10) in writes
    assert [(addr, value) for addr, value in writes if addr == 0xF8000634] == [
        (0xF8000634, 0x12345678), (0xF8000634, 0x87654321),
    ]
    assert [value for addr, value in writes if addr == 0xF2403100] == [0, 0x1031]
    assert [value for addr, value in writes if 0xF8001100 <= addr < 0xF8001120] == [
        0xFFFF, 0, 0x1000, 0x20000000, 0xFA3C0002, 0xE0000403, 0xFF, 0xC0000300,
    ]
    assert [(addr, value) for addr, value in writes if addr in (0xF8001000, 0xF8000104, 0xF8000100)] == [
        (0xF8001000, 1), (0xF8000104, 0xF0), (0xF8000100, 1),
    ]
    assert writes.index((0xF8000100, 1)) < writes.index((0xF2403000, 0x1102))
    assert advanced["soc_state"]["gic_distributor_enabled"]
    assert advanced["soc_state"]["gic_priority_mask"] == 0xF0
    assert advanced["soc_state"]["timer_control"] == [0x1102, 0x1031]


def test_kernel_suspend_frame_is_written_restored_and_returns_to_caller(firmware: tuple[bytes, bytes]) -> None:
    loader, kernel = firmware
    result = wbi_suspend.cycle(loader, kernel)
    assert result["writer_entry"] == 0x4037BF10
    assert result["saved_stack_physical"] == 0x807EDFA0
    assert result["writer_rc"] == 0
    assert result["writes"][-1]["magic"] == "WBI0"
    assert result["loader"]["restored_sha256"] == result["captured_sha256"]
    resume = result["loader"]["resume_probe"]
    assert resume["mmu_bridge"] is None
    assert resume["memory_fault"] is None
    assert resume["next_pc"] == wbi_suspend.CALLER + 4
    assert resume["kernel_resume"] == {
        "virtual_entry": 0x400524A0,
        "expected_return": wbi_suspend.CALLER,
        "return_pc": wbi_suspend.CALLER,
        "return_r0": 0,
    }


def test_soc_does_not_fabricate_reads_outside_its_register_model() -> None:
    import struct

    from unicorn import UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.unicorn_py3.arch.arm import UcAArch32

    from scripts.gui.harness.wbi_resume_soc import ResumeSoc

    uc = UcAArch32(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x1000, 4096)
    # ldr r0,[pc]; ldr r1,[r0]; address of the unmodeled CACHE_TYPE register.
    uc.mem_write(0x1000, struct.pack("<3I", 0xE59F0000, 0xE5901000, 0xF8002004))
    soc = ResumeSoc(uc)
    uc.emu_start(0x1000, 0x1008, count=2)
    assert soc.unsupported == {"operation": "read", "address": 0xF8002004, "size": 4, "value": 0}
    assert not soc.accesses


def test_stock_resume_cpu1_acknowledges_and_goes_online(firmware: tuple[bytes, bytes]) -> None:
    stock = os.environ.get("A6000_WBI_STOCK")
    if stock is None:
        pytest.skip("requiere A6000_WBI_STOCK local")
    loader, _kernel = firmware
    result = wbi_loader3.probe(
        loader, Path(stock).read_bytes(), resume_steps=1_000_000,
        soc_mmio=True, mmu_bridge=True, smp_resume=True,
    )["resume_probe"]
    assert result["stop_reason"] == "cpu0_wait_for_interrupt"
    assert result["next_pc"] == 0x40049E9C
    assert result["smp_error"] is None
    assert result["unsupported_soc_access"] is None
    assert result["smp"]["sgi"] == 0x00020001
    assert result["smp"]["pen_release_before"] == 1
    assert result["smp"]["irq_ack"] == result["smp"]["irq_eoi"] == 1
    assert result["smp"]["pen_release_after"] == -1
    assert result["smp"]["primary_boot_secondary_rc"] == 0
    assert result["smp"]["cpu_online_mask"] & 3 == 3
    assert result["smp"]["reschedule_irq"] == {
        "sgi": 0x00020003,
        "vector": 0xFFFF0018,
        "vector_page_physical": 0x80033000,
        "ack": 3,
        "eoi": 3,
        "return_pc": 0x40283A08,
        "cpsr_restored": 0x20000053,
    }
    assert result["smp"]["cpu1_timer_control"] == [0x1102, 0x1031, 0x1102]
    assert result["smp"]["cpu1_timer_compare"] == [10000, 0, 10000]
    assert result["smp"]["reschedule_irq_after_tick"] == {
        **result["smp"]["reschedule_irq"],
        "return_pc": 0x40283A10,
        "cpsr_restored": 0x60000053,
    }
