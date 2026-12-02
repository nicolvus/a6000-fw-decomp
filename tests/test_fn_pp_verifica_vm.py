"""FN-PP-1: el modo `pp_fn_verifica` reproduce el fallo en el av-cam de la 4.21 y lo da por corregido en el de la 4.22 (LIRO VM, sin cámara)."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TARS = {"4.21": ROOT / "build/wbi_propio/cfw-421-bis-sin-wbi/firmware.tar", "4.22": ROOT / "build/wbi_propio/cfw-422-w-fuera-de-film/firmware.tar"}
pytest.importorskip("unicorn")
pytest.importorskip("keystone")


def veredicto(tar: Path, tmp: Path) -> int:
    av = tmp / "av-cam.bin"
    subprocess.run([sys.executable, str(ROOT / "scripts/gui/avcam/avcam_fuente.py"), str(tar), str(av)], check=True, capture_output=True)
    return subprocess.run([sys.executable, str(ROOT / "scripts/gui/avcam/pp_fn_verifica.py"), str(av)], capture_output=True).returncode


@pytest.mark.parametrize("version,esperado", (("4.21", 1), ("4.22", 0)))
def test_verificador_distingue_421_de_422(version, esperado, tmp_path):
    if not TARS[version].is_file():
        pytest.skip(f"falta {TARS[version]}")
    assert veredicto(TARS[version], tmp_path) == esperado
