#!/usr/bin/env python3
"""Sonda de solo lectura del USB de la cámara: ¿qué funciones presenta al PC?

Carril U paso U2 (docs/PENDIENTES.md). Lee sysfs y nada más: no abre el dispositivo, no
envía peticiones, no escribe en la cámara. Sirve para decidir, con la cámara conectada:

- si aparece la función vendor SENSER (054c:0336) y con qué endpoints (camino B, U4);
- si aparece alguna interfaz de clase vídeo (0x0e), que sería UVC nativo (camino A, U3);
- qué interfaces expone el modo actual (MTP/PTP, almacenamiento, ADB...).

Uso:
    scripts/usb_video_probe.py                # sysfs real
    scripts/usb_video_probe.py --json         # salida legible por máquina
    scripts/usb_video_probe.py --sysfs-root DIR   # árbol falso (tests)

Formato de sysfs: los campos de descriptor se leen en hexadecimal (así los imprime el
kernel, p. ej. ``81`` para el endpoint 0x81) salvo ``wMaxPacketSize``, que va en decimal;
``_num`` acepta ambas formas por si cambia.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

SONY_VID = 0x054C
SENSER_PID = 0x0336
PC_REMOTE_PID = 0x0641
VIDEO_CLASS = 0x0E
PTP_CLASS = 0x06  # bInterfaceClass 6 + subclass 1 + protocol 1 = PTP (Image Transfer)


@dataclass
class Endpoint:
    address: int
    attributes: int
    max_packet: int

    @property
    def kind(self) -> str:
        return {0: "control", 1: "isoc", 2: "bulk", 3: "interrupt"}.get(
            self.attributes & 0x03, "?")

    @property
    def direction(self) -> str:
        return "in" if self.address & 0x80 else "out"


@dataclass
class Interface:
    number: int
    cls: int
    subclass: int
    protocol: int
    endpoints: list[Endpoint] = field(default_factory=list)


@dataclass
class Device:
    vid: int
    pid: int
    bus: int
    devnum: int
    product: str
    interfaces: list[Interface] = field(default_factory=list)


def _num(text: str, base: int = 16) -> int:
    """Convierte un atributo de sysfs; acepta decimal o hexadecimal."""
    text = text.strip()
    for b in (base, 10, 16):
        try:
            return int(text, b)
        except ValueError:
            continue
    raise ValueError(f"no es un número: {text!r}")


def _read(path: Path, default: str = "") -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return default


def _read_int(path: Path, base: int = 16, default: int = 0) -> int:
    text = _read(path)
    return _num(text, base) if text else default


def read_interface(path: Path) -> Interface:
    iface = Interface(
        number=_read_int(path / "bInterfaceNumber"),
        cls=_read_int(path / "bInterfaceClass"),
        subclass=_read_int(path / "bInterfaceSubClass"),
        protocol=_read_int(path / "bInterfaceProtocol"),
    )
    for entry in sorted(path.iterdir()):
        if not entry.is_dir() or not entry.name.startswith("ep_"):
            continue
        iface.endpoints.append(Endpoint(
            address=_read_int(entry / "bEndpointAddress"),
            attributes=_read_int(entry / "bmAttributes"),
            max_packet=_read_int(entry / "wMaxPacketSize", base=10),
        ))
    return iface


def read_device(path: Path) -> Device:
    dev = Device(
        vid=_read_int(path / "idVendor"),
        pid=_read_int(path / "idProduct"),
        bus=_read_int(path / "busnum", base=10),
        devnum=_read_int(path / "devnum", base=10),
        product=_read(path / "product"),
    )
    for entry in sorted(path.iterdir()):
        # En sysfs las interfaces cuelgan del dispositivo como "<bus>-<port>:<cfg>.<if>".
        if entry.is_dir() and ":" in entry.name:
            dev.interfaces.append(read_interface(entry))
    return dev


def scan(root: Path) -> list[Device]:
    """Dispositivos USB enumerados bajo ``root`` (``/sys/bus/usb/devices``)."""
    devices = []
    for entry in sorted(root.iterdir()):
        if entry.is_dir() and (entry / "idVendor").is_file():
            devices.append(read_device(entry))
    return devices


def findings(dev: Device) -> list[str]:
    """Qué implica cada dispositivo para el carril U (una línea por hallazgo)."""
    out = [f"{dev.vid:04x}:{dev.pid:04x}  bus {dev.bus} dev {dev.devnum}  {dev.product}"]
    classes = {iface.cls for iface in dev.interfaces}
    if dev.vid == SONY_VID and dev.pid == SENSER_PID:
        out.append("  SENSER: función vendor de streaming de Sony presente (camino B/U4)")
    if dev.vid == SONY_VID and dev.pid == PC_REMOTE_PID:
        out.append("  modo PC Remote (PTP) presente: comprobar si además sale SENSER")
    if VIDEO_CLASS in classes:
        out.append("  UVC nativo: hay interfaz de clase vídeo (camino A ya resuelto por Sony)")
    for iface in dev.interfaces:
        eps = ", ".join(f"0x{ep.address:02x} {ep.kind} {ep.direction} {ep.max_packet}B"
                        for ep in iface.endpoints)
        detail = f"clase 0x{iface.cls:02x}/0x{iface.subclass:02x}/0x{iface.protocol:02x}"
        if iface.cls == PTP_CLASS and iface.subclass == 1 and iface.protocol == 1:
            detail += " (PTP)"
        out.append(f"  if{iface.number} {detail}" + (f": {eps}" if eps else ""))
    if not dev.interfaces:
        out.append("  sin interfaces visibles: repetir como root o con la cámara desbloqueada")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sysfs-root", default="/sys/bus/usb/devices", type=Path)
    ap.add_argument("--json", action="store_true", help="salida legible por máquina")
    args = ap.parse_args(argv)

    if not args.sysfs_root.is_dir():
        print(f"no existe {args.sysfs_root}", file=sys.stderr)
        return 2
    devices = scan(args.sysfs_root)
    if args.json:
        print(json.dumps({
            "devices": [
                {
                    "vid": f"{d.vid:04x}", "pid": f"{d.pid:04x}",
                    "bus": d.bus, "devnum": d.devnum, "product": d.product,
                    "senser": d.vid == SONY_VID and d.pid == SENSER_PID,
                    "uvc": any(i.cls == VIDEO_CLASS for i in d.interfaces),
                    "interfaces": [
                        {
                            "number": i.number,
                            "class": f"{i.cls:02x}", "subclass": f"{i.subclass:02x}",
                            "protocol": f"{i.protocol:02x}",
                            "endpoints": [
                                {"address": f"{e.address:02x}", "type": e.kind,
                                 "direction": e.direction, "max_packet": e.max_packet}
                                for e in i.endpoints
                            ],
                        }
                        for i in d.interfaces
                    ],
                }
                for d in devices
            ],
        }, indent=2, ensure_ascii=False))
        return 0

    for dev in devices:
        print("\n".join(findings(dev)))
    senser = any(d.vid == SONY_VID and d.pid == SENSER_PID for d in devices)
    uvc = any(i.cls == VIDEO_CLASS for d in devices for i in d.interfaces)
    print(f"\nresumen: SENSER={'sí' if senser else 'no'}  UVC={'sí' if uvc else 'no'}"
          f"  dispositivos={len(devices)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
