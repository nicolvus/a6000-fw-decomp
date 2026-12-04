"""EMU-WBI-100 tema 25 — integración de la pila de parches del emulador.

Comprueba, sin arrancar QEMU, que la pila de `scripts/emu/maquina/` aplica entera y en el
mismo orden que usa `scripts/emu/montar.sh` sobre un árbol **recién extraído** de
`references/external/a6k-emulator` en el commit fijado (28455f9):

1. `orden.txt` nombra todos los `*.patch` del directorio exactamente una vez, sin nombres
   huérfanos (así un parche nuevo no se puede colar ni quedar fuera de la pila).
2. Ningún parche escribe fuera del árbol de a6k-emulator: los `.py` del repositorio
   (`scripts/wbi/…`, `scripts/emu/…`) se integran como cambios del repo, no como parche de
   máquina (fue el caso del antiguo `112-bloque-anadido-autorrelativo.patch`).
3. Cada parche pasa `git apply -p1 --check` **y** `patch -p1 --dry-run --fuzz=0` sobre el
   árbol acumulado, y `patch -p1 --fuzz=0` real no deja hunks rechazados ni `.rej`.
4. Al final de la pila el árbol tiene los ficheros nuevos (`tools/traza.py`, a6k_traza.h) y
   las marcas de cada familia de parches; `tools/traza.py` es Python válido (el bit de
   ejecución lo pone `montar.sh`: EMU-19-D).
5. `montar.sh` lee `orden.txt`, aplica con `--fuzz=0` y hace `chmod +x tools/traza.py`.

Si falta la copia de referencia (`references/external/a6k-emulator`) las pruebas se omiten.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAQUINA = ROOT / "scripts/emu/maquina"
ORDEN = MAQUINA / "orden.txt"
REF = ROOT / "references/external/a6k-emulator"
COMMIT = "28455f9"

# Lo que la pila tiene que dejar en el árbol (una marca por familia de parche).
MARCAS = {
    "qemu/hw/arm/sony_a6000.c": [
        "A6K_SUBMICRO_ACK",           # 11-submicro-vivo
        "0xc0000c00",                 # 111-nand-devinfo-camara (palabras de devinfo)
        "thermal-codes",              # 13-termicos
        "darwin-upd",                 # 118-darwin-sio-real
        "pack-npfw50",                # 12-bateria-ib
        "a6k_wbi_boot",               # 01-loader3-escalera-wbi
        "A6K_BOOTTIME_LOG",           # 15-upm-boot-factor
        "A6KLogWin",                  # 121-anillo-boottime-etapa
        "\"trazas\"",                 # 119-estrictez
        "\"estricto\"",
        "a6k_regfile_vigila",         # 126-bloque-f2a
        "pmic_r_req",                 # 116-pmic
        "cec-standby",                # 117-cec-standby
        "a6k_ld3_",                   # 17-loader3-fiel
    ],
    "qemu/hw/timer/cxd4115_timer.c": ["cxd4115_wdt_reset_requested"],   # 116-pmic
    "qemu/hw/misc/cxd90014_sysctl.c": ['a6k_traza("reset_soc"'],        # 119-estrictez
    "qemu/hw/misc/arm_l2x0.c": ["0x02050000"],                          # 113-contexto-cpu
    "qemu/hw/block/cxd90014_nand.c": ["A6KFallo",                       # 114-nand-fiel
                                      "nand_marcas_fabrica"],          # 127-nand-huecos
    "qemu/hw/misc/cxd90014_sa.c": ["CMPR_INDEX"],                       # 115-escalera-compresor
    "qemu/hw/misc/cxd90014_regfile.c": ["RF_VIG_TOPE"],                 # 126-bloque-f2a
    "provision/a6kcopy.c": ["bkchk"],                                   # 16-backup-modelo
}


def _lista() -> list[str]:
    nombres = [l.strip() for l in ORDEN.read_text(encoding="utf-8").splitlines()
               if l.strip() and not l.strip().startswith("#")]
    return nombres


def test_orden_cubre_la_pila() -> None:
    """orden.txt y el directorio dicen lo mismo: ni parches fuera ni nombres inventados."""
    nombres = _lista()
    assert nombres, "orden.txt está vacío"
    assert len(nombres) == len(set(nombres)), "orden.txt repite algún parche"
    en_disco = sorted(p.name for p in MAQUINA.glob("*.patch"))
    assert sorted(nombres) == en_disco, (
        f"sobran en orden.txt: {sorted(set(nombres) - set(en_disco))}; "
        f"faltan: {sorted(set(en_disco) - set(nombres))}")
    for n in nombres:
        assert (MAQUINA / n).is_file(), n
    assert nombres[0] == "01-loader3-escalera-wbi.patch", "la máquina base va primero"


def test_ningun_parche_sale_del_arbol_del_emulador() -> None:
    """Un parche de maquina/ solo puede tocar el árbol de a6k-emulator (patch -p1 en $A6000_COMPLETO/a6000-qemu)."""
    # `provision.sh` está en la raíz del árbol del emulador (programa la NAND en fábrica): cuenta como suyo
    del_emulador = ("qemu/", "qemu-overlay/", "provision/", "tools/", "escalera.sh", "vuelca_wbi.sh",
                    "provision.sh")
    for n in _lista():
        for linea in (MAQUINA / n).read_text(encoding="utf-8", errors="replace").splitlines():
            if not linea.startswith("+++ b/"):
                continue
            ruta = linea[6:].split("\t")[0].strip()
            assert ruta.startswith(del_emulador), f"{n}: {ruta} no está en el árbol de a6k-emulator"


def _sitio_temporal() -> Path:
    """Dónde extraer el árbol (~180 MB): `A6000_TEST_TMP`, o el caché del proyecto si /tmp no cabe.

    /tmp es una tmpfs pequeña y compartida con otros agentes del arnés; llenarla tumba sus pruebas.
    """
    for base in (Path(os.environ["A6000_TEST_TMP"]) if os.environ.get("A6000_TEST_TMP") else None,
                 Path.home() / ".cache/a6000-emu", Path(tempfile.gettempdir())):
        if base is None:
            continue
        base.mkdir(parents=True, exist_ok=True)
        libre = shutil.disk_usage(base).free
        if libre > 600 * 1024 * 1024:
            return Path(tempfile.mkdtemp(prefix="a6000-t25-", dir=base))
    pytest.skip("sin sitio para extraer el árbol de a6k-emulator (~180 MB)")


@pytest.mark.skipif(not (REF / ".git").exists(), reason="falta references/external/a6k-emulator")
def test_la_pila_aplica_entera_sobre_28455f9() -> None:
    """La prueba de verdad: árbol recién extraído del commit fijado y todos los parches, en orden."""
    head = subprocess.run(["git", "-C", str(REF), "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    if head != COMMIT:
        pytest.skip(f"la copia de referencia no está en {COMMIT} (está en {head})")
    tmp_path = _sitio_temporal()
    tar = tmp_path / "a6000-qemu.tar"
    with tar.open("wb") as f:
        subprocess.run(["git", "-C", str(REF), "archive", COMMIT, "a6000-qemu"], check=True, stdout=f)
    destino = tmp_path / "arbol"
    destino.mkdir()
    with tarfile.open(tar) as t:
        try:
            t.extractall(destino, filter="data")
        except TypeError:                       # Python < 3.12
            t.extractall(destino)
    try:
        _aplica(destino / "a6000-qemu")
    finally:
        shutil.rmtree(tmp_path, ignore_errors=True)


def _aplica(arbol: Path) -> None:
    assert (arbol / "qemu/hw/arm/sony_a6000.c").is_file(), "el árbol extraído no es a6k-emulator"

    # `patch` y `git` escriben sus temporales en TMPDIR, y la /tmp de esta máquina es una tmpfs
    # pequeña compartida con los demás agentes: se apunta al mismo sitio del árbol extraído.
    entorno = dict(os.environ, TMPDIR=str(arbol.parent))
    for i, n in enumerate(_lista(), 1):
        parche = MAQUINA / n
        chk = subprocess.run(["git", "apply", "-p1", "--check", str(parche)],
                             cwd=arbol, capture_output=True, text=True, env=entorno, check=False)
        assert chk.returncode == 0, f"{i}. {n}: git apply --check falla\n{chk.stdout}{chk.stderr}"
        seco = subprocess.run(["patch", "-p1", "--dry-run", "-N", "-s", "--fuzz=0", "-i", str(parche)],
                              cwd=arbol, capture_output=True, text=True, env=entorno, check=False)
        assert seco.returncode == 0, f"{i}. {n}: patch --dry-run falla\n{seco.stdout}{seco.stderr}"
        real = subprocess.run(["patch", "-p1", "-N", "-s", "--fuzz=0", "-i", str(parche)],
                              cwd=arbol, capture_output=True, text=True, env=entorno, check=False)
        assert real.returncode == 0, f"{i}. {n}: patch falla\n{real.stdout}{real.stderr}"
        assert "fuzz" not in real.stdout.lower(), f"{i}. {n}: aplicado con fuzz\n{real.stdout}"

    rechazados = sorted(str(p.relative_to(arbol)) for p in arbol.rglob("*.rej"))
    assert rechazados == [], f"hunks rechazados: {rechazados}"

    # ficheros nuevos de la pila
    traza = arbol / "tools/traza.py"
    assert traza.is_file() and traza.read_text(encoding="utf-8").startswith("#!/usr/bin/env python3")
    compile(traza.read_text(encoding="utf-8"), str(traza), "exec")
    assert (arbol / "qemu/include/hw/arm/a6k_traza.h").is_file()
    assert not traza.stat().st_mode & 0o111, "patch no conserva el modo: lo pone montar.sh"

    # cada familia de parches ha dejado su marca
    for ruta, agujas in MARCAS.items():
        texto = (arbol / ruta).read_text(encoding="utf-8", errors="replace")
        for aguja in agujas:
            assert aguja in texto, f"{ruta}: falta {aguja!r} tras la pila"

    # y las dos propiedades de estrictez siguen siendo opcionales por omisión
    arm = (arbol / "qemu/hw/arm/sony_a6000.c").read_text(encoding="utf-8", errors="replace")
    assert re.search(r"if \(s->estricto\) \{", arm), "estricto sin condición: dejaría de ser opcional"
    assert re.search(r"if \(s->trazas\) \{", arm), "trazas sin condición: dejaría de ser opcional"
    assert "A6K_ESTRICTO_NO" in arm, "falta el modo por omisión de estrictez"


def test_montar_usa_la_lista_y_deja_ejecutable_la_traza() -> None:
    montar = (ROOT / "scripts/emu/montar.sh").read_text(encoding="utf-8")
    assert "maquina/orden.txt" in montar, "montar.sh no lee orden.txt"
    assert "no está en orden.txt" in montar, "montar.sh no comprueba los parches sin listar"
    assert "--fuzz=0" in montar, "montar.sh aplicaría con fuzz"
    assert "tools/traza.py" in montar, "EMU-19-D: montar.sh no hace chmod +x tools/traza.py"
    plano = montar.replace("\\\n", " ")
    chmod = " ".join(l for l in plano.splitlines() if l.lstrip().startswith("chmod +x"))
    assert "tools/traza.py" in chmod, "el chmod de tools/traza.py no está"
