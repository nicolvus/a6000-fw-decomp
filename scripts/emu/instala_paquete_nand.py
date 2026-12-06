"""Aplica un `firmware.tar` de la cámara sobre un volcado NAND completo (`/dev/nflasha`), como el actualizador.

Escribe cada miembro `0700_part_image/dev/nflashaN` desde el principio de su partición (tabla `partinf.conf` del
propio paquete) y copia los ficheros de `0800_appli/setting/` en la FAT de `nflasha2` (`/setting`). El resto de cada
partición queda como en el volcado, igual que en la cámara: el miembro `nflasha5` de un paquete BIS solo escribe los
`0x40000` B de la cabecera `invl`. Darwin (núcleo del actualizador) no se toca.
El resultado se programa en la NAND emulada con `provision.sh` del emulador (`references/external/a6k-emulator`).
Con `--setting FICHERO...` copia además esos ficheros en `/setting` (el estado actual de la cámara, p. ej. el
`DmmConfig.bin` corregido que no viaja en el paquete).
Uso: .venv/bin/python scripts/emu/instala_paquete_nand.py <dev_nflasha.bin> <firmware.tar> <salida.bin> [--setting F...]
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from e25_27 import tarball

PD = "0700_part_image/dev/"
SETTING = "0800_appli/setting/"


def particiones(partinf: str) -> dict[str, tuple[int, int]]:
    """{nflashaN: (inicio, tamaño)} de `partinf.conf` (comentario con el nombre + línea `inicio,tamaño,...`)."""
    out, nombre = {}, None
    for ln in partinf.splitlines():
        if m := re.match(r"#\s*/dev/(nflasha\d+)", ln):
            nombre = m.group(1)
        elif nombre and (m := re.match(r"(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),", ln)):
            out[nombre] = (int(m.group(1), 16), int(m.group(2), 16))
            nombre = None
    return out


assert particiones("# /dev/nflasha5   60MB\n0x03B40000,0x03C00000,0x00000002,0xFFFFFFFF\n") == {
    "nflasha5": (0x3B40000, 0x3C00000)}


PARTINF_321 = Path(__file__).resolve().parents[2] / "firmware/extracted/fw321/firmware.tar_unpacked/0300_partconf/partinf.conf"


def instala(volcado: Path, tar: Path | None, salida: Path,
            extra: list[Path] | list[tuple[str, Path]] = ()) -> list[str]:
    """tar=None: solo los ficheros `extra` en /setting (la instalación la hace después el actualizador, por USB).

    Cada elemento de `extra` es un fichero (va a `/setting/<nombre>`) o una pareja `(ruta en /setting, fichero)`,
    que es lo que hace falta para `/setting/updater/mode`.
    """
    miembros = {e.name: e.data for e in tarball.parse(tar.read_bytes())[0]} if tar else {}
    partinf = miembros.get("0300_partconf/partinf.conf") or PARTINF_321.read_bytes()
    tabla = particiones(partinf.decode("latin1"))
    shutil.copyfile(volcado, salida)
    hecho = []
    with salida.open("r+b") as f:
        for nombre, datos in sorted(miembros.items()):
            if not nombre.startswith(PD) or not nombre[len(PD):] or "/" in nombre[len(PD):]:
                continue
            dev = nombre[len(PD):]
            inicio, tam = tabla[dev]
            if len(datos) > tam:
                raise ValueError(f"{dev}: {len(datos):#x} B no caben en {tam:#x} B")
            f.seek(inicio)
            f.write(datos)
            hecho.append(f"{dev} {len(datos):#x} B @ {inicio:#x}")
        ajustes = {n[len(SETTING):]: d for n, d in miembros.items()
                   if n.startswith(SETTING) and not n.endswith("/")}  # las carpetas ya existen en /setting
        for e in extra:
            nombre, ruta = e if isinstance(e, tuple) else (Path(e).name, e)
            ajustes[nombre] = Path(ruta).read_bytes()
        if ajustes:
            inicio, tam = tabla["nflasha2"]
            f.seek(inicio)
            fat = f.read(tam)
            with tempfile.TemporaryDirectory() as t:
                img = Path(t) / "setting.img"
                img.write_bytes(fat)
                for n, d in sorted(ajustes.items()):
                    (Path(t) / "st" / n).parent.mkdir(parents=True, exist_ok=True)
                    (Path(t) / "st" / n).write_bytes(d)
                    hecho.append(f"/setting/{n} {len(d)} B")
                # Un solo `mcopy -s`: crea las carpetas él mismo y no usa `mmd` (que se quedó
                # bloqueado para siempre en un `::/updater`, 05-12). DEVNULL + timeout para que
                # mtools nunca pare una escalera; MTOOLS_SKIP_CHECK evita sus preguntas.
                subprocess.run(["mcopy", "-o", "-s", "-i", str(img),
                                *[str(p) for p in sorted((Path(t) / "st").iterdir())], "::/"], check=True,
                               capture_output=True, stdin=subprocess.DEVNULL, timeout=120,
                               env=os.environ | {"MTOOLS_SKIP_CHECK": "1"})
                nuevo = img.read_bytes()
            assert len(nuevo) == tam
            f.seek(inicio)
            f.write(nuevo)
    return hecho


if __name__ == "__main__":
    args = sys.argv[1:]
    extra = [Path(a) for a in args[args.index("--setting") + 1:]] if "--setting" in args else []
    for linea in instala(Path(args[0]), Path(args[1]), Path(args[2]), extra):
        print(linea)
