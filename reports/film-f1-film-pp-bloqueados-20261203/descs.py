"""Volcado de la tabla de descriptores D (viewUnified2.so) de los pids «solo respaldo» nativos y de los nuestros."""
import struct
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut")]
import build_cfw_completo as C

D = 0x4457D4
PAL = 19
ORIG = C.DEV_A / C.USR / "lib/viewUnified2.so"
ELEM = 0x3A5E1C


def main(d: bytes, pids) -> None:
    print("fichero:", len(d))
    for pid in pids:
        va = struct.unpack_from("<I", d, D + 4 * pid)[0]
        cl = struct.unpack_from("<I", d, ELEM + 4 * pid)[0]
        if va == 0:
            print(f"pid {pid:#04x}: descriptor 0 (clase {cl:#x})")
            continue
        w = struct.unpack_from(f"<{PAL}I", d, va)
        print(f"pid {pid:#04x}: desc {va:#x} clase {cl:#x}")
        print("   " + " ".join(f"{i}:{x:#x}" for i, x in enumerate(w)))


if __name__ == "__main__":
    d = ORIG.read_bytes()
    main(d, [0x1C, 0x12, 0x46, 0x55, 0x2E, 0x31, 0x39, 0x3F, 0xE9, 0xEA])
