"""La NAND de referencia es una sola y es la que sella `184`.

`runs/esc-usb/escalera.nand` era la NAND sellada de antes del parche `184`, con 4096 B de página: el
modelo actual **no la abre**. Diez scripts la seguían usando por defecto (y uno de ellos se llevó por
delante una corrida entera con un `FileNotFoundError`), así que la ruta vive ahora en
`completa.SELLADA_NAND` —con `completa.nand_sellada()`, que falla con un mensaje claro— y esto impide
que vuelva a aparecer escrita en un script.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / "scripts"


def test_ningun_script_usa_la_nand_anterior_a_184():
    culpables = {p.relative_to(RAIZ).as_posix(): i
                 for p in SCRIPTS.rglob("*.py")
                 for i, linea in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
                 if "esc-usb/escalera.nand" in linea}
    assert not culpables, culpables


def test_la_referencia_es_la_sellada_con_184():
    fuente = (SCRIPTS / "emu/completa.py").read_text(encoding="utf-8")
    ruta = re.search(r'^SELLADA_NAND = MAQ / "([^"]+)"', fuente, re.MULTILINE)
    assert ruta, "completa.SELLADA_NAND ha desaparecido"
    assert ruta.group(1) == "runs/esc184/escalera.nand"
    assert "def nand_sellada()" in fuente


def test_los_scripts_piden_la_nand_a_completa():
    """Cada script que toma la NAND sellada por defecto la pide con `K.nand_sellada()`."""
    # `prueba_snapshot.py` mide sobre el perfil «cámara en uso» y delega en `completa.snapshot_prueba`,
    # que copia la maestra con `copia_perfil` (D-23): no pide la NAND sellada y por eso no está aquí.
    who = ["probe_menu.py", "explora_menu.py", "prueba_reanudar.py",
           "caliente.py", "prepara_arranque.py", "prueba_d33_rearranque.py", "prueba_d33_bk4.py",
           "prueba_d33_apagado.py", "prueba_d33_smem.py", "prueba_d33_ram.py", "prueba_d33_intro.py",
           "prueba_cfw_nuevo_pide_fecha.py"]
    faltan = [f for f in who if "nand_sellada()" not in (SCRIPTS / "emu" / f).read_text(encoding="utf-8")]
    assert not faltan, faltan
