"""NAND en frío para la prueba del vigilante (G127): volcado de la cámara + el `nflasha15` del paquete 4.28.

Tres cambios y nada más:

1. `nflasha15` (/usr) = el del paquete (`build/cfw428-auto/...dat`), que lleva la línea del gancho.
   El resto de particiones (núcleo, av-cam, rootfs, /system) se quedan **las del volcado**: son las que
   arrancan.
2. `nflasha5[0:4] = "invl"` en vez de "WBI1": es lo que deja `ud_wbi_drop` en la instalación y hace que
   Loader3 no restaure la instantánea (sin esto, la cámara reanuda y `/sbin/init` no corre).
3. `/setting/Backup.bin`, propiedad `0x510027` = 0 (venía a 1): con 1, Loader3 elige MODE#0c (BIS 1st,
   camino del actualizador) y la cámara se reinicia a los 2 s y se queda en `mumin_setup_partition`;
   con 0 elige MODE#01, arranque en frío normal.

Uso: `python3 build/tmp/nand_frio.py` (deja `build/emu/frio/frio.nand`).
"""
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path("/home/nicolas/Documents/a6000/work/camara-integrado")
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu")]
import completa as K
from e25_27 import tarball
from instala_paquete_nand import PARTINF_321, particiones

DAT = ROOT / "build/cfw428-auto/package-4.28/firmware_packed.dat"
OUT = ROOT / "build/emu/frio/frio.nand"
TABLA = particiones(PARTINF_321.read_bytes().decode("latin1"))
sys.path.insert(0, str(ROOT / "build/tmp"))
from backup_bis import main as pon_bis


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    dump = K.busca_dump()
    assert dump, "falta el volcado"
    with tempfile.TemporaryDirectory(dir=ROOT / "build/tmp") as t:
        tmp = Path(t)
        m = {e.name: e.data for e in tarball.parse(K._tar(DAT, tmp).read_bytes())[0]}
        img = tmp / "frio.bin"
        shutil.copyfile(dump, img)
        with img.open("r+b") as f:
            for dev in ("nflasha15",):                       # solo /usr: el resto, el del volcado
                ini, tam = TABLA[dev]
                datos = m[f"0700_part_image/dev/{dev}"]
                assert len(datos) <= tam, (dev, hex(len(datos)), hex(tam))
                f.seek(ini)
                f.write(datos)
                print(f"{dev}: {len(datos):#x} B @ {ini:#x} (paquete)")
            ini5, _ = TABLA["nflasha5"]
            f.seek(ini5)
            print(f"nflasha5[0:4]: {f.read(4)!r} -> ", end="")
            f.seek(ini5)
            f.write(b"invl")
            f.seek(ini5)
            print(f"{f.read(4)!r}")
            ini2, tam2 = TABLA["nflasha2"]                   # /setting: el del volcado + Backup.bin con BIS a 0
            f.seek(ini2)
            fat = f.read(tam2)
        fatimg = tmp / "setting.img"
        fatimg.write_bytes(fat)
        copia = tmp / "Backup.bin"
        subprocess.run(["mcopy", "-i", str(fatimg), "::/Backup.bin", str(copia)], check=True)
        pon_bis(copia)
        subprocess.run(["mcopy", "-o", "-i", str(fatimg), str(copia), "::/Backup.bin"], check=True)
        nueva = fatimg.read_bytes()
        assert len(nueva) == len(fat)
        with img.open("r+b") as f:
            f.seek(ini2)
            f.write(nueva)
        subprocess.run(["./provision.sh", str(img), str(OUT)], cwd=K.E, check=True)
    print("nand:", OUT, OUT.stat().st_size, "B", hashlib.sha256(OUT.read_bytes()).hexdigest()[:16])


if __name__ == "__main__":
    main()
