"""Mapa byte a byte de la partición WBI (`nflasha5`) en cada eslabón de la escalera y del empaquetado.

Lee la cabecera `struct wb_header` (44 B, `arch/arm/include/asm/mach/warmboot.h`), el relleno del bloque de
cabecera, la tabla de secciones y, cuando hay imagen, las palabras de estado SSBoot que viajan en la RAM
fotografiada. Fuentes: volcados de la cámara y miembros `dev/nflasha5` de los tar de los paquetes.
Uso (desde la raíz del repo): .venv/bin/python -I analysis/wbi-horneado-20261129/mapa_wbi.py
"""
import hashlib
import struct
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/wbi"), str(ROOT)]
import os

os.chdir(ROOT)  # snapram resuelve references/fwtool desde el cwd
from escalera import NOMBRE_STAT, STAT_VA, valida_loader3
from snapram import Missing, Ram

CAMPOS = ("fVersion", "sections", "flag", "resume_vector", "dVersion", "sector_size", "r_data_size",
          "kern_start", "kern_size", "kern_cksum", "o_data_size")
FLAGS = {1: "COMPRESS", 2: "NOT_KERNEL_RO", 4: "CKSUM", 8: "LZ77"}
VECTOR = {0x800523a4: "_profile→stat1", 0x800523ac: "_optimize→stat2", 0x800523b4: "_ssboot_pre→stat3",
          0x800523bc: "_ssboot→stat4"}
SSB = {"imgmode": 0x4037E3B8, "opmode": 0x4037E3BC, "resmode": 0x4037E3C0, "state": 0x4037E3C4}
CD = ROOT / "analysis/camera-dumps"
B = ROOT / "build/wbi_propio"
MIEMBRO = "0700_part_image/dev/nflasha5"

FUENTES = [
    ("Sony 3.21 (NAND 20-10)", CD / "nand-20261020/dev_nflasha5.bin"),
    ("captura 27-11 (Silent)", CD / "20261127-wbi-nflasha5/dev_nflasha5.bin"),
    ("paso 0 prof (28-11)", CD / "20261128-paso0-prof"),
    ("tar 4.10 sellada", B / "candidato-sellada-410/firmware.tar"),
    ("tar 4.11 BIS", B / "candidato-bis-411/firmware.tar"),
    ("cámara 4.11 WBI1 sellada", CD / "20261128-411-wbi1"),
    ("tar 4.12 --lista", B / "lista-412/firmware.tar"),
    ("cámara 4.12 WBI1", CD / "20261128-412-wbi1"),
    ("tar 4.13 BIS", B / "candidato-bis-413/firmware.tar"),
    ("tar 4.14 BIS", B / "candidato-bis-414/firmware.tar"),
]


def carga(p: Path) -> bytes | None:
    if not p.exists():
        return None
    if p.is_dir():
        partes = sorted(p.glob("part*.bin"))
        return b"".join(x.read_bytes() for x in partes) if partes else None
    if p.suffix == ".tar":
        with tarfile.open(p) as t:
            try:
                return t.extractfile(MIEMBRO).read()
            except KeyError:
                return None
    return p.read_bytes()


def cabecera(d: bytes) -> dict:
    v = struct.unpack("<4s10I", d[:44])
    return dict(zip(CAMPOS, v))


def ram(d: bytes) -> dict:
    if d[:4] not in (b"prof", b"WBI1", b"WBI0"):
        return {}
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(b"WBI1" + d[4:] if d[:4] == b"WBI0" else d)
        f.flush()
        try:
            r = Ram(Path(f.name))
        except Exception as e:  # noqa: BLE001
            return {"error": repr(e)}
        out = {}
        for nombre, va in [("stat", STAT_VA), *SSB.items(), ("memclr@0x800210e8", 0x400210E8)]:
            try:
                out[nombre] = r.u(va)
            except Missing:
                out[nombre] = None
        return out


def informe(nombre: str, d: bytes) -> None:
    h = cabecera(d)
    flags = "|".join(n for b, n in FLAGS.items() if h["flag"] & b) or "0"
    print(f"\n## {nombre}: {len(d):#x} B, sha256 {hashlib.sha256(d).hexdigest()[:16]}…")
    print("  " + " ".join(f"{d[i:i + 4].hex()}" for i in range(0, 44, 4)))
    for k in CAMPOS:
        v = h[k]
        extra = ""
        if k == "flag":
            extra = f" ({flags})"
        elif k == "resume_vector":
            extra = f" ({VECTOR.get(v, '?')})"
        print(f"  +{CAMPOS.index(k) * 4:#04x} {k:13} "
              f"{repr(v) if isinstance(v, bytes) else hex(v)}{extra}")
    resto = d[44:0x40000]
    print(f"  bloque 0x2c..0x3ffff: {'todo 0x00' if not resto.strip(bytes(1)) else 'NO vacío'}"
          f" (crc32 del bloque 0x40000 = {zlib.crc32(d[:0x40000]):08x})")
    if len(d) > 0x40000 and h["sections"]:
        _, err = valida_loader3(d)
        fin = 0x40000 + h["r_data_size"] + h["sections"] * 32
        print(f"  Loader3: {'OK' if not err else 'FALLA ' + '; '.join(err)}; datos 0x40000..{0x40000 + h['r_data_size']:#x},"
              f" tabla de secciones hasta {fin:#x}; resto de la partición {'0xFF' if not d[fin:].strip(b'\xff') else 'con datos'}")
        e = ram(d)
        if e:
            print("  RAM fotografiada: " + ", ".join(
                f"{k}={v}" + (f" ({NOMBRE_STAT.get(v, '?')})" if k == "stat" and v is not None else "")
                for k, v in e.items()))


def main() -> None:
    for nombre, p in FUENTES:
        d = carga(p)
        if d is None:
            print(f"\n## {nombre}: no disponible ({p.relative_to(ROOT)})")
            continue
        informe(nombre, d)


if __name__ == "__main__":
    main()
