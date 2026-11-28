"""Restore the Sony A6000 AVC allocation sizes in the archived 2013 DMM map."""

import argparse
import hashlib
import struct
from pathlib import Path

ORIGINAL_SHA256 = "1f9275747212f2eed7b5aa41ce4af8348c18e2a4b7201a71e5665b195dee8715"


def patch(data: bytes) -> bytes:
    if hashlib.sha256(data).hexdigest() != ORIGINAL_SHA256:
        raise ValueError("El SHA-256 no corresponde al mapa DMM 2013-11-18 de la A6000")

    repaired = bytearray(data)
    # Each of the seven 48 MiB parent layouts gives Sony's 10 MiB to pool 0x14.
    for offset in range(0xE724, 0xEA6D, 0x8C):
        struct.pack_into("<I", repaired, offset, 0xA00000)
    # ZimaAvcDecCreateInstance checks this size per instance, not per pair.
    for offset in (0xEDC8, 0xEDDC):
        struct.pack_into("<I", repaired, offset, 0xAF000)
    return bytes(repaired)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        repaired = patch(args.source.read_bytes())
        with args.destination.open("xb") as output:
            output.write(repaired)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{hashlib.sha256(repaired).hexdigest()}  {args.destination}")


if __name__ == "__main__":
    main()
