"""USB-U2: la sonda de solo lectura del USB interpreta sysfs como un `lsusb -v`.

Prueba offline de `scripts/usb_video_probe.py` sobre un árbol sysfs sintético: no requiere
cámara ni permisos. Comprueba la clasificación que decide los caminos del carril U
(`docs/PENDIENTES.md`): aparición de la función vendor SENSER (054c:0336), detección de una
interfaz de clase vídeo y lectura de endpoints.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "scripts/usb_video_probe.py"


def _load():
    module = sys.modules.get("usb_video_probe")
    if module is not None:
        return module
    spec = importlib.util.spec_from_file_location("usb_video_probe", PROBE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["usb_video_probe"] = module  # dataclasses necesita el módulo registrado
    spec.loader.exec_module(module)
    return module


def _write(path: Path, value: str) -> None:
    path.write_text(value + "\n", encoding="utf-8")


def _device(root: Path, name: str, vid: int, pid: int, product: str) -> Path:
    dev = root / name
    dev.mkdir(parents=True)
    _write(dev / "idVendor", f"{vid:04x}")
    _write(dev / "idProduct", f"{pid:04x}")
    _write(dev / "busnum", "1")
    _write(dev / "devnum", "7")
    _write(dev / "product", product)
    return dev


def _interface(dev: Path, name: str, number: int, cls: int, sub: int, proto: int) -> Path:
    iface = dev / name
    iface.mkdir()
    _write(iface / "bInterfaceNumber", f"{number:02x}")
    _write(iface / "bInterfaceClass", f"{cls:02x}")
    _write(iface / "bInterfaceSubClass", f"{sub:02x}")
    _write(iface / "bInterfaceProtocol", f"{proto:02x}")
    return iface


def _endpoint(iface: Path, address: int, attributes: int, max_packet: int) -> None:
    ep = iface / f"ep_{address:02x}"
    ep.mkdir()
    _write(ep / "bEndpointAddress", f"{address:02x}")
    _write(ep / "bmAttributes", f"{attributes:02x}")
    _write(ep / "wMaxPacketSize", str(max_packet))


def _senser_tree(root: Path) -> Path:
    """Cámara en modo con función vendor SENSER: 2 bulk, sin clase vídeo."""
    dev = _device(root, "1-1", 0x054C, 0x0336, "Sony A6000 SENSER")
    iface = _interface(dev, "1-1:1.0", 0, 0xFF, 0x00, 0x00)
    _endpoint(iface, 0x81, 0x02, 512)
    _endpoint(iface, 0x02, 0x02, 256)
    return dev


def test_senser_y_endpoints(tmp_path: Path) -> None:
    probe = _load()
    _senser_tree(tmp_path)
    devices = probe.scan(tmp_path)
    assert [(d.vid, d.pid) for d in devices] == [(0x054C, 0x0336)]
    iface = devices[0].interfaces[0]
    assert (iface.number, iface.cls) == (0, 0xFF)
    # sysfs los ordena por nombre de directorio (ep_02 antes que ep_81).
    assert sorted((ep.address, ep.kind, ep.direction, ep.max_packet) for ep in iface.endpoints) == [
        (0x02, "bulk", "out", 256),
        (0x81, "bulk", "in", 512),
    ]
    lines = "\n".join(probe.findings(devices[0]))
    assert "SENSER: función vendor de streaming" in lines
    assert "UVC nativo" not in lines


def test_uvc_y_ptp(tmp_path: Path) -> None:
    probe = _load()
    camera = _device(tmp_path, "1-2", 0x054C, 0x0641, "Sony A6000 PC Remote")
    ptp = _interface(camera, "1-2:1.0", 0, 0x06, 0x01, 0x01)
    _endpoint(ptp, 0x83, 0x03, 16)
    uvc = _interface(camera, "1-2:1.1", 1, 0x0E, 0x02, 0x00)
    _endpoint(uvc, 0x84, 0x03, 1024)

    devices = probe.scan(tmp_path)
    lines = "\n".join(probe.findings(devices[0]))
    assert "modo PC Remote (PTP)" in lines
    assert "(PTP)" in lines
    assert "UVC nativo" in lines
    assert "SENSER: función vendor" not in lines


def test_sysfs_incompleto_y_json(tmp_path: Path) -> None:
    probe = _load()
    dev = _device(tmp_path, "1-3", 0x054C, 0x047D, "")
    assert probe.scan(tmp_path)[0].interfaces == []
    assert "sin interfaces visibles" in "\n".join(probe.findings(probe.scan(tmp_path)[0]))
    (dev / "product").unlink()

    import contextlib
    import io

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        assert probe.main(["--sysfs-root", str(tmp_path), "--json"]) == 0
    payload = json.loads(buffer.getvalue())
    assert payload["devices"][0]["vid"] == "054c"
    assert payload["devices"][0]["interfaces"] == []
    assert payload["devices"][0]["senser"] is False
