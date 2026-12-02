"""FN-PP-1: el modo `pp_fn_verifica` reproduce el fallo en el av-cam de la 4.21 y lo da por corregido en el de la 4.22 (LIRO VM, sin cámara)."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TARS = {"4.21": ROOT / "build/wbi_propio/cfw-421-bis-sin-wbi/firmware.tar", "4.22": ROOT / "build/wbi_propio/cfw-422-w-fuera-de-film/firmware.tar"}
pytest.importorskip("unicorn")
pytest.importorskip("keystone")


LIBOBJ = ROOT / "build/cfw_film415/files/lib/libObj.so"     # el /usr de la 4.21 y el de la 4.22 son el mismo (solo cambia nflasha3)


def veredicto(tar: Path, tmp: Path, cadena: bool) -> int:
    av = tmp / "av-cam.bin"
    subprocess.run([sys.executable, str(ROOT / "scripts/gui/avcam/avcam_fuente.py"), str(tar), str(av)], check=True, capture_output=True)
    cmd = [sys.executable, str(ROOT / "scripts/gui/avcam" / ("pp_fn_cadena.py" if cadena else "pp_fn_verifica.py"))] + ([str(LIBOBJ)] if cadena else []) + [str(av)]
    return subprocess.run(cmd, capture_output=True).returncode


@pytest.mark.parametrize("cadena", (False, True), ids=("liro", "libobj+liro"))
@pytest.mark.parametrize("version,esperado", (("4.21", 1), ("4.22", 0)))
def test_verificador_distingue_421_de_422(version, esperado, cadena, tmp_path):
    if not TARS[version].is_file() or (cadena and not LIBOBJ.is_file()):
        pytest.skip("faltan los paquetes de build")
    assert veredicto(TARS[version], tmp_path, cadena) == esperado
