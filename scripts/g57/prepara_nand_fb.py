#!/usr/bin/env python3
"""G57 / F2 — NAND emulada con el paquete 4.28 de Focus Bracket *sellado por la escalera BIS*, como en la cámara.

Escribe las particiones del paquete sobre el volcado (como el actualizador), deja correr la escalera hasta `SSBI Create Completed!` y deja la
NAND lista para `build/emu425/harness.Camara(nand=…)`. Sin esto la reanudación usaría la WBI del 4.25 (la /usr vieja en RAM) y el parche no
entraría en juego.

El ajuste («Focus Bracket» = 3 y paso «Grueso») se escribe **en el volcado, antes de `provision.sh`**: los desplazamientos de `partinf.conf`
(`nflasha2` = `/setting`) solo valen para el volcado crudo; la NAND emulada ya provisionada usa la tabla MUMIN de fábrica y ahí no se puede
escribir `/setting` por desplazamiento (medido: `0x640000` queda a cero y la FAT vive en otro sitio). Así la emulada arranca con el Backup ya
puesto, como si el menú se hubiera usado antes, y la prueba cabe en **un solo arranque**.

Uso: $P scripts/g57/prepara_nand_fb.py [build/g57-f2]
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/emu"), str(ROOT / "build/emu425")]
from completa import escalera
from harness import bloqueo

PAQUETE = ROOT / "build/cfw428-SA2/pkg-4.28/package-4.28/firmware_packed.dat"
# el volcado de la cámara real no está en el worktree: se toma del repo principal
DUMP = next((d for d in (ROOT / "analysis/camera-dumps/nand-20261020/dev_nflasha.bin",
                        ROOT.parent.parent / "sony-a6000-electronic-shutter/analysis/camera-dumps/nand-20261020/dev_nflasha.bin")
             if d.exists()), None)


def paquete_escalera(carpeta: Path) -> Path:
    """`firmware.tar` del 4.25 con las tres piezas del 4.28: `nflasha15`, `nflasha3` y `part_image.sum`.

    El paquete del CFW se construye **sin WBI** (`build_cfw_film` con `sin_wbi`), así que no lleva `nflasha5` —los `0x40000` B de cabecera
    `invl` que arrancan la escalera BIS en el peldaño 0— ni el `DmmConfig.bin` corregido, y sin ellos la emulada reanuda la WBI del 4.27
    (`LD3: Load Image WBI1 MODE#11 (RMEM lost)`) en vez de recorrer los cuatro arranques. Los dos se toman del 4.25, que es la base del
    4.28 y la receta con la que la escalera ya sella (`build/emu425/escalera/escalera.json`).
    """
    import tempfile

    from e25_05.build_packages import unpack
    from e25_27 import tarball

    with tempfile.TemporaryDirectory(dir=carpeta) as t:
        unpack(PAQUETE, Path(t))
        mi428 = {e.name: e.data for e in tarball.parse((Path(t) / "firmware.tar").read_bytes())[0]}
    piezas = ("0700_part_image/dev/nflasha15", "0700_part_image/dev/nflasha3", "0701_part_image_sum/part_image.sum")
    datos, _ = tarball.rebuild((ROOT / "build/cfw425/firmware.tar").read_bytes(), {n: mi428[n] for n in piezas})
    destino = carpeta / "paquete-escalera.tar"
    destino.write_bytes(datos)
    return destino


def backup_del_volcado(dump: Path) -> bytes:
    """`/setting/Backup.bin` del volcado de la cámara, leído de la FAT de `nflasha2` con la tabla de `partinf.conf`."""
    import subprocess
    import tempfile

    from instala_paquete_nand import PARTINF_321, particiones

    inicio, tam = particiones(PARTINF_321.read_bytes().decode("latin1"))["nflasha2"]
    with dump.open("rb") as f:
        f.seek(inicio)
        fat = f.read(tam)
    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "setting.img"
        img.write_bytes(fat)
        subprocess.run(["mcopy", "-i", str(img), "::/Backup.bin", str(Path(t) / "Backup.bin")], check=True,
                       capture_output=True)
        return (Path(t) / "Backup.bin").read_bytes()


def volcado_con_ajuste(carpeta: Path) -> tuple[Path, dict]:
    """Volcado de la cámara con «Focus Bracket» = 3 («Grueso») en `/setting/Backup.bin`, más el diagnóstico del cambio."""
    import prueba_emulador_fb as PRU
    from instala_paquete_nand import instala

    antes = backup_del_volcado(DUMP)
    nuevo, diag = PRU.fija_backup(antes, {PRU.FB_N: PRU.IDX_N[3], PRU.FB_PASO: PRU.IDX_GRUESO})
    ajuste = carpeta / "ajuste"                  # `instala` copia los `extra` a /setting con su propio nombre
    ajuste.mkdir(parents=True, exist_ok=True)
    (ajuste / "Backup.bin").write_bytes(nuevo)
    destino = carpeta / "volcado-fb.bin"
    diag["instala"] = instala(DUMP, None, destino, [ajuste / "Backup.bin"])
    diag["en_el_volcado"] = {hex(k): (PRU.C.Backup(backup_del_volcado(destino)).get(k) or b"").hex()
                            for k in (PRU.FB_N, PRU.FB_PASO)}
    return destino, diag


def main(carpeta: Path) -> dict:
    carpeta = carpeta.resolve()   # `Sesion` abre el monitor con ruta relativa y QEMU falla (medido 03-12)
    carpeta.mkdir(parents=True, exist_ok=True)
    paquete = paquete_escalera(carpeta)
    volcado, res_ajuste = volcado_con_ajuste(carpeta)
    minutos = float(os.environ.get("A6000_FB_MINUTOS") or 45)   # la del 4.25 tardó ~28 min (mtime de su escalera.nand)
    with bloqueo():
        res = escalera(paquete, carpeta, minutos=minutos, dump=volcado)
    res["ajuste"] = res_ajuste
    (carpeta / "prepara.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/g57-f2"), indent=1, ensure_ascii=False))
