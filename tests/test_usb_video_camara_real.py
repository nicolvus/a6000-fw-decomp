"""USB-V1: los hechos estáticos de la auditoría del vídeo por USB en cámara real.

Verifica, sobre el firmware 3.21 no versionado (`firmware/extracted/fw321`), lo que afirma
`docs/analysis/usb-video-camara-real.md`:

- la cámara tiene gadgetcore de Sony y funciones USB como módulos del kernel que se registran en él;
- la función de streaming es vendor (SENSER, `tty-ldisc-17`, `/dev/usb/sen`, tabla con VID:PID 054c:0336);
- no hay UVC, ni configfs/functionfs, en el firmware;
- los módulos se cargan desde `/usr/kmod` y no llevan `__versions` (sin `CONFIG_MODVERSIONS`);
- existe `/dev/stream2` con `mmap` como fuente de búferes de stream para userland.

Se omiten si falta el firmware extraído. No toca ninguna cámara. Informe:
`docs/analysis/usb-video-camara-real.md`.
"""

from __future__ import annotations

import re
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev"
ROOTFS = PART / "nflasha15_unpacked_unpacked"
LIBUSB = ROOTFS / "lib/libusb.so"
USBG_SEN = ROOTFS / "kmod/usbg_sen.ko"
KERNEL = PART / "nflasha3_unpacked_unpacked/vmlinux.bin"

pytestmark = pytest.mark.skipif(not (LIBUSB.exists() and USBG_SEN.exists()),
                                reason="Skipped: requiere el firmware 3.21 extraído (no versionado)")


def _strings(path: Path, n: int = 6) -> str:
    return subprocess.run(["strings", f"-n{n}", str(path)], capture_output=True,
                          text=True, errors="replace", check=False).stdout


def _elf_sections(path: Path) -> list[tuple[str, int, int, int]]:
    out = subprocess.run(["readelf", "-SW", str(path)], capture_output=True, text=True, check=False).stdout
    secs = []
    for line in out.splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)", line)
        if m:
            secs.append((m.group(1), int(m.group(3), 16), int(m.group(4), 16), int(m.group(5), 16)))
    return secs


# ---------------------------------------------------------------- gadgetcore

def test_funciones_usb_son_modulos_del_gadgetcore_de_sony():
    """`usbg_sen.ko` se registra en el gadgetcore de Sony, no en configfs ni en la API estándar."""
    out = subprocess.run(["nm", "-u", str(USBG_SEN)], capture_output=True, text=True, check=True).stdout
    for simbolo in ("usb_gadgetcore_register_driver", "usb_gadgetcore_unregister_driver",
                    "usb_gadgetcore_stop_other_driver", "usb_event_add_queue"):
        assert simbolo in out, simbolo
    for ajeno in ("functionfs", "libcomposite", "configfs", "usb_gadget_register_driver"):
        assert ajeno not in out, ajeno


def test_senser_es_vendor_con_nodo_ldisc_y_pid():
    """La función de streaming existente: descripción, `tty-ldisc-17`, `/dev/usb/sen` y VID:PID 054c:0336."""
    modinfo = subprocess.run(["readelf", "-p", ".modinfo", str(USBG_SEN)], capture_output=True,
                             text=True, check=True).stdout
    assert "USB ST function driver" in modinfo
    assert "alias=tty-ldisc-17" in modinfo

    lib = _strings(LIBUSB, 5)
    assert "/dev/usb/sen" in lib and "/dev/usb/gadgetcore" in lib and "/dev/usb/otgcore" in lib
    assert "sen_desc_tbl" in lib and "CUsbGadgetSen" in lib

    # la tabla sen_desc_tbl (56 B) lleva el VID:PID del cable en su palabra 8
    va = 0x19CC0
    img = LIBUSB.read_bytes()
    for nombre, addr, off, size in _elf_sections(LIBUSB):
        if addr <= va < addr + size:
            datos = img[off + va - addr: off + va - addr + 56]
            palabras = struct.unpack("<14I", datos)
            assert palabras[8] == 0x0336054C, hex(palabras[8])     # 054c:0336
            break
    else:
        pytest.fail("sen_desc_tbl no cae en ninguna sección")


def test_no_hay_uvc_ni_via_estandar_en_el_firmware():
    """Ni clase de vídeo en las librerías/binarios, ni módulos uvc/g_webcam, ni configfs/functionfs."""
    libbs = ROOTFS / "lib"
    bins = ROOTFS / "bin"
    for patron in ("VideoControl", "VideoStreaming"):
        hallados = [p.name for d in (libbs, bins) for p in d.iterdir()
                    if p.is_file() and patron in _strings(p, 5)]
        assert not hallados, (patron, hallados)
    for patron in ("functionfs", "libcomposite", "configfs"):
        hallados = [p.name for d in (libbs, bins) for p in d.iterdir()
                    if p.is_file() and patron in _strings(p, 5)]
        assert not hallados, (patron, hallados)
    modulos = [p.name for p in (ROOTFS / "kmod").iterdir()]
    assert not [m for m in modulos if "uvc" in m.lower() or "webcam" in m.lower()]


def test_modulos_sin_modversions_y_cargados_desde_usr_kmod():
    """Un módulo externo solo necesita el vermagic (no hay CRC de símbolos) y se carga desde `/usr/kmod`."""
    secciones = [s[0] for s in _elf_sections(USBG_SEN)]
    assert "__versions" not in secciones
    modinfo = subprocess.run(["readelf", "-p", ".modinfo", str(USBG_SEN)], capture_output=True,
                             text=True, check=True).stdout
    assert "vermagic=3.0.27_nl-rt106 SMP preempt mod_unload ARMv7" in modinfo
    assert "/usr/kmod/sd_mod.ko" in _strings(LIBUSB, 6)


def test_stream2_da_bufferes_a_userland():
    """`/dev/stream2` con `mmap` es la fuente de búferes de stream ya codificados para un emisor de userland."""
    assert "/dev/stream2" in _strings(ROOTFS / "lib/libmpr.so", 5)
    exportados = subprocess.run(["nm", str(ROOTFS / "kmod/stream2.ko")], capture_output=True,
                                text=True, check=False).stdout
    assert " t stream_mmap" in exportados and " t stream_ioctl" in exportados


def test_hallazgo_negativo_kernel_ilegible():
    """El núcleo de la cámara va comprimido/empaquetado: la auditoría no puede leerlo por cadenas (límite declarado)."""
    datos = KERNEL.read_bytes() if KERNEL.exists() else b""
    if not datos:
        pytest.skip("falta vmlinux.bin; el límite ya está declarado en el informe")
    assert not any(m in datos[:4096] for m in (b"\x1f\x8b\x08", b"\xfd7zXZ\x00"))
    assert b"configfs" not in datos and b"functionfs" not in datos
