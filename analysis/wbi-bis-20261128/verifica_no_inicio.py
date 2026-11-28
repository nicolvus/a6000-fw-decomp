"""Verifica estáticamente por qué la WBI del 4.10 no arranca y qué cambia el 4.11.

Lee la WBI sellada del 4.10 (partes de la cámara) y la WBI de fábrica de Sony, y compara
los cuatro bytes que Loader3 usa para elegir BIS y el estado SSBI del kernel. No toca la cámara.
"""

from __future__ import annotations

import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/wbi"), str(ROOT / "scripts")]

from snapram import Ram  # type: ignore[import-not-found]

SONY = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha5"
CAM410 = ROOT / "analysis/camera-dumps/20261128-wbi1-sellada"
CABECERA_411 = ROOT / "build/wbi_propio/candidato-bis-411/package-4.11"


def wbi410(tmp: Path) -> Path:
    partes = sorted(CAM410.glob("part*.bin"))
    assert partes, f"faltan las partes de {CAM410}"
    destino = tmp / "wbi410.bin"
    destino.write_bytes(b"".join(p.read_bytes() for p in partes))
    return destino


def estado(r: Ram) -> tuple[int, int, int, bytes]:
    return (r.u(0x400523A0), r.u(0x4037E3C0), r.u(0x4037E3C4), r.header[:4])


def main() -> None:
    with tempfile.TemporaryDirectory() as t:
        r410 = Ram(wbi410(Path(t)))
    rsony = Ram(SONY)
    e410, esony = estado(r410), estado(rsony)
    print(f"4.10 cámara: cabecera={e410[3]!r} stat=0x{e410[0]:x} resmode=0x{e410[1]:x} state=0x{e410[2]:x}")
    print(f"Sony 3.21:  cabecera={esony[3]!r} stat=0x{esony[0]:x} resmode=0x{esony[1]:x} state=0x{esony[2]:x}")
    assert e410 == (0, 0, 0, b"WBI1"), e410
    assert esony == (2, 2, 2, b"WBI1"), esony

    with tarfile.open(CABECERA_411.parent / "firmware.tar", "r:") as tar:
        bloque = tar.extractfile("0700_part_image/dev/nflasha5").read()  # type: ignore[union-attr]
    assert bloque[:4] == b"invl" and len(bloque) == 0x40000, (bloque[:4], len(bloque))
    print("4.11: nflasha5 = invl (BIS 1st) en 0x40000 B → la escalera del kernel debe escribir WBI1 con stat=2/state=2.")


if __name__ == "__main__":
    main()
