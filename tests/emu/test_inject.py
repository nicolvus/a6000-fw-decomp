"""`emu inject` tiene que dejar la NAND igual que un `.dat` instalado.

Dos pruebas, una de mecánica y otra contra la cámara real:

1. Mecánica: un paquete con **un solo** miembro se escribe en el principio de su partición y no toca
   ninguna otra (comparación de hashes por partición antes/después). El fichero se crea disperso en
   la caché del emulador (en `/tmp` serían 500 MiB de RAM: `tmpfs`).
2. Golden de la cámara: el miembro `nflasha3` (y `nflasha15`) del paquete **oficial 3.21** es byte a
   byte el prefijo de la partición volcada de la cámara (`nand-20261020/dev_nflasha3.bin`). Inyectar
   ese paquete en la NAND tiene que reproducir esos bytes en su sitio. La referencia es el volcado de
   la cámara, no otro fichero generado aquí.

Los ficheros grandes (`firmware.tar`, `dev_nflasha*.bin`) no están versionados: la prueba 2 se salta
si no están, y **no** los sustituye por una NAND sintética.
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu")]

import emu as E  # type: ignore[import-not-found]
import instala_paquete_nand as I  # type: ignore[import-not-found]

CASA = Path.home() / "Documents/a6000/sony-a6000-electronic-shutter"
OFICIAL = CASA / "firmware/extracted/fw321/firmware.tar"
VOLCADO = CASA / "analysis/camera-dumps/nand-20261020"
CACHE = Path(os.environ.get("A6000_COMPLETO") or Path.home() / ".cache/a6000-emu/completo")


def _nand_dispersa(destino: Path, tabla: dict[str, tuple[int, int]]) -> Path:
    """NAND de ceros del tamaño del dispositivo lógico (dispersa: no ocupa disco)."""
    fin = max(inicio + tam for inicio, tam in tabla.values())
    with destino.open("wb") as f:
        f.truncate(fin)
    return destino


def test_un_solo_miembro_escribe_solo_su_particion():
    if not OFICIAL.exists():
        pytest.skip("falta firmware.tar (no versionado)")
    from e25_27 import tarball  # type: ignore[import-not-found]

    tabla = I.particiones(I.PARTINF_321.read_text(encoding="latin1"))
    datos = OFICIAL.read_bytes()
    nombres = [e.name for e in tarball.parse(datos)[0]]
    # un tar con SOLO el miembro de nflasha3 (todos los demás fuera, incluido /setting)
    solo_uno = tarball.rebuild(datos, {n: None for n in nombres
                                       if n != "0700_part_image/dev/nflasha3"})[0]
    CACHE.mkdir(parents=True, exist_ok=True)
    base = _nand_dispersa(CACHE / "test-inject-base.nand", tabla)
    salida = CACHE / "test-inject-salida.nand"
    tar = CACHE / "test-inject-uno.tar"
    try:
        tar.write_bytes(solo_uno)
        antes = E.hashes(base)
        res = E.inject(base, tar, salida)
        assert res["cambiadas"] == ["nflasha3"], res["cambiadas"]
        for nombre, h in antes.items():
            if nombre != "nflasha3":
                assert res["hashes"][nombre] == h, nombre
    finally:
        for p in (base, salida, tar):
            p.unlink(missing_ok=True)


@pytest.mark.skipif(not OFICIAL.exists() or not (VOLCADO / "dev_nflasha3.bin").exists(),
                    reason="faltan el paquete oficial o el volcado de la cámara (no versionados)")
def test_inyectar_el_paquete_oficial_reproduce_las_particiones_de_la_camara():
    """Golden: lo inyectado en `nflasha3`/`nflasha15` es lo que la cámara tiene en su volcado."""
    from e25_27 import tarball  # type: ignore[import-not-found]

    datos = OFICIAL.read_bytes()
    miembros = {e.name: e.data for e in tarball.parse(datos)[0]}
    # sin los ficheros de /setting: la FAT de la cámara está llena (0x1043) y la copia falla — eso es
    # comportamiento real, no lo que mide esta prueba.
    solo_dev = tarball.rebuild(datos, {n: None for n in miembros if n.startswith("0800_appli/")})[0]
    tabla = I.particiones(I.PARTINF_321.read_text(encoding="latin1"))
    CACHE.mkdir(parents=True, exist_ok=True)
    base = _nand_dispersa(CACHE / "test-inject-base2.nand", tabla)
    salida = CACHE / "test-inject-salida2.nand"
    tar = CACHE / "test-inject-dev.tar"
    try:
        tar.write_bytes(solo_dev)
        E.inject(base, tar, salida)
        with salida.open("rb") as f:
            for nombre in ("nflasha3", "nflasha15"):
                inicio, _ = tabla[nombre]
                f.seek(inicio)
                escrito = f.read(len(miembros[f"0700_part_image/dev/{nombre}"]))
                camara = (VOLCADO / f"dev_{nombre}.bin").read_bytes()
                assert (hashlib.sha256(escrito).digest()
                        == hashlib.sha256(camara[:len(escrito)]).digest()), nombre
    finally:
        for p in (base, salida, tar):
            p.unlink(missing_ok=True)


def test_snap_guarda_y_restaura_el_almacenamiento_sin_perder_bytes(tmp_path):
    """`emu snap` es una foto del almacenamiento: restaurar devuelve los mismos hashes por partición."""
    tabla = I.particiones(I.PARTINF_321.read_text(encoding="latin1"))
    nand = _nand_dispersa(tmp_path / "nand.img", tabla)
    inicio, _ = tabla["nflasha3"]
    with nand.open("r+b") as f:                                  # una marca dentro de nflasha3
        f.seek(inicio + 0x100)
        f.write(b"ANTES")
    E.snap_guardar(nand, tmp_path / "snap")
    with nand.open("r+b") as f:
        f.seek(inicio + 0x100)
        f.write(b"DESPUES")
    assert E.hashes(nand)["nflasha3"] != E.hashes(tmp_path / "snap/nand.img")["nflasha3"]
    res = E.snap_restaurar(tmp_path / "snap", tmp_path / "restaurada.img")
    assert res["hashes_iguales"] is True
    assert E.hashes(tmp_path / "restaurada.img") == E.hashes(tmp_path / "snap/nand.img")


def test_las_llamadas_a_mtools_no_heredan_la_entrada_estandar():
    """mtools pregunta por stdin si la imagen no le cuadra: sin `DEVNULL` se cuelga.

    Medido el 05-12: un `mmd ::/updater` se quedó bloqueado más de cinco minutos dentro de la
    instalación y la escalera no llegaba a arrancar; `mcopy -s` (que crea las carpetas solo) más
    `DEVNULL` y `timeout` lo cierran. Aquí no se ejecuta nada: se exige que la única llamada de
    `instala_paquete_nand.py` lleve `stdin=subprocess.DEVNULL`, `-s` y `timeout`, y que no haya `mmd`.
    """
    texto = (RAIZ / "scripts/emu/instala_paquete_nand.py").read_text()
    assert texto.count("subprocess.run(") == 1, "aparecieron llamadas nuevas: revísalas"
    assert texto.count("stdin=subprocess.DEVNULL") == 1
    assert texto.count("timeout=120") == 1
    assert texto.count('"-s"') == 1
    assert "\"mmd\"" not in texto, "vuelve a usarse `mmd`: se cuelga con `::/updater`"
    assert texto.count('"MTOOLS_SKIP_CHECK": "1"') == 1


def test_los_miembros_que_no_se_escriben_se_avisan():
    """D-11: `instala()` no escribe los `.sum` (ni `part_image.sum`) y antes lo callaba.

    El 08-12 se creyó durante un rato que la NAND inyectada con el paquete de OpenGate estaba bien: el
    paquete trae `0701_part_image_sum/part_image.sum`, que es lo que el actualizador valida antes de saltar
    a la partición 5, y `instala()` lo dejaba fuera sin decirlo. Ahora la clasificación es una función con
    prueba propia (`miembros_no_escritos`) y `instala()` la apunta en `SIN_ESCRIBIR` y avisa.
    """
    miembros = {
        "0700_part_image/dev/nflasha3": b"x",
        "0800_appli/setting/kemco.txt": b"y",
        "0701_part_image_sum/part_image.sum": b"z",
        "0101_config_sum/config.sum": b"w",
        "0801_appli_sum/appli.sum": b"v",
        "0701_part_image_sum/": b"",          # las carpetas no cuentan
    }
    fuera = I.miembros_no_escritos(miembros)
    assert "0701_part_image_sum/part_image.sum" in fuera, fuera
    assert "0101_config_sum/config.sum" in fuera, fuera
    assert "0801_appli_sum/appli.sum" in fuera, fuera
    assert "0700_part_image/dev/nflasha3" not in fuera, fuera
    assert "0800_appli/setting/kemco.txt" not in fuera, fuera
    assert "0701_part_image_sum/" not in fuera, fuera
    # y `instala()` lo deja apuntado y lo dice por stderr (no se lo calla, que fue el fallo de D-11)
    texto = (RAIZ / "scripts/emu/instala_paquete_nand.py").read_text()
    assert "SIN_ESCRIBIR.clear()" in texto and "SIN_ESCRIBIR.extend(miembros_no_escritos(miembros))" in texto
    assert "NO se escriben en la NAND" in texto
