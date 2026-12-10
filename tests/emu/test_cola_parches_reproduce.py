"""La cola de parches del motor (scripts/emu/maquina/orden.txt) aplica entera, con `--fuzz=0`, sobre a6k-emulator 28455f9.

Antes del 10-12-2026 el 204 y el 208 no aplicaban desde cero (contexto de un árbol ya modificado y cabecera sin `qemu/`) y el motor
llevaba cambios sin parche: `EMU-COLA-PARCHES-204`.  Si falta la referencia (otro worktree) la prueba se omite.
"""
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
MAQUINA = RAIZ / "scripts/emu/maquina"
REF = next((p for p in (RAIZ / "references/external/a6k-emulator",
                        RAIZ.parents[1] / "sony-a6000-electronic-shutter/references/external/a6k-emulator")
            if (p / ".git").exists()), None)
MOTOR = Path.home() / ".cache/a6000-emu/emu-fidelidad/a6000-qemu"
BASE = "28455f9"
FICHEROS = ("qemu/hw/arm/sony_a6000.c", "qemu/hw/misc/cxd90014_opd.c", "qemu/hw/misc/cxd90014_regfile.c")


@pytest.mark.skipif(REF is None, reason="falta references/external/a6k-emulator")
def test_la_cola_aplica_desde_cero_y_da_el_motor_en_uso(tmp_path):
    existe = subprocess.run(["git", "-C", str(REF), "cat-file", "-t", BASE], capture_output=True, text=True, check=False)
    if existe.returncode:
        pytest.skip(f"a6k-emulator sin el commit {BASE}")
    tar = subprocess.run(["git", "-C", str(REF), "archive", BASE, "a6000-qemu"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(tmp_path)], input=tar, check=True)
    arbol = tmp_path / "a6000-qemu"
    nombres = [x.strip() for x in (MAQUINA / "orden.txt").read_text().splitlines() if x.strip() and not x.startswith("#")]
    for nombre in nombres:
        r = subprocess.run(["patch", "-p1", "-N", "-s", "--fuzz=0"], cwd=arbol, stdin=(MAQUINA / nombre).open("rb"),
                           capture_output=True, check=False)
        assert r.returncode == 0, f"{nombre} no aplica en orden: {r.stdout.decode()[-300:]}"
    if (MOTOR / FICHEROS[0]).is_file():
        distintos = [f for f in FICHEROS if (arbol / f).read_bytes() != (MOTOR / f).read_bytes()]
        assert not distintos, f"la cola no da el motor en uso en {distintos}"
