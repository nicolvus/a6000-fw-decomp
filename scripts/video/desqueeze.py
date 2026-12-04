"""De-squeeze de los clips OpenGate 1920×1080 en la cámara: compila y ejecuta `desqueeze`.

El binario es `userland/desqueeze.c` (C puro, sin libjpeg ni nada): añade el box
`pasp` (hSpacing:vSpacing = 27:32 → SAR 0,84375 → DAR 3:2) dentro del
`VisualSampleEntry` de vídeo y no toca un byte de los samples. Se compila con zig
para `arm-linux-musleabihf` (Cortex-A5, estático) y se prueba con qemu-arm.

En la cámara: `LUT/desqueeze` (este binario) + `LUT/desqueeze.sh`, y por telnet
`sh /android/mnt/sdcard/LUT/desqueeze.sh` — igual que `LUT/lutdcim.sh`.

Compilar: necesita zig (`zig` del PATH o ~/.local/opt/zig-*). `python3 desqueeze.py`
deja `build/desqueeze/desqueeze`.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(__file__).parent / "userland/desqueeze.c"
SALIDA = ROOT / "build/desqueeze/desqueeze"
CPU = "cortex_a5-neon-d32"          # la CPU de la cámara (VFPv4-D16, sin NEON)


def _zig() -> str | None:
    cand = [os.environ.get("DESQ_ZIG"), shutil.which("zig"), *sorted(glob.glob(os.path.expanduser("~/.local/opt/zig-*/zig")))]
    return next((c for c in cand if c and Path(c).exists()), None)


def disponible() -> bool:
    return bool(_zig()) and bool(shutil.which("qemu-arm"))


def compila(destino: Path = SALIDA) -> Path:
    zig = _zig()
    if not zig:
        raise FileNotFoundError("falta zig (DESQ_ZIG o ~/.local/opt/zig-*)")
    destino.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([zig, "cc", "-target", "arm-linux-musleabihf", f"-mcpu={CPU}", "-O2", "-static", "-s",
                    "-Wall", "-Wextra", "-Werror", str(SRC), "-o", str(destino)], check=True)
    return destino


def ejecuta(archivo: Path, restaurar: bool = False, binario: Path = SALIDA) -> subprocess.CompletedProcess:
    """El binario ARM real bajo qemu-arm (en la cámara es el mismo fichero, sin qemu)."""
    return subprocess.run(["qemu-arm", str(binario), *(("-r",) if restaurar else ()), str(archivo)],
                          capture_output=True, text=True, check=False)


def main() -> int:
    if not _zig():
        print("falta zig (DESQ_ZIG o ~/.local/opt/zig-*)")
        return 1
    b = compila()
    print(f"{b}: {b.stat().st_size} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
