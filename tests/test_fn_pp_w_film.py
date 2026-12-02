"""FN-PP-1 (causa): la copia de trabajo de la curva de tono de PP no puede pisar el código de Film (PP2 = Gamma Still reconstruye la curva en cada cambio)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("unicorn")
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "scripts/gui"), str(ROOT / "scripts"), str(ROOT / "scripts/lut")]
import avcam_dinamico as D  # noqa: E402
import build_cfw_film as BF  # noqa: E402
import build_cfw_completo as C  # noqa: E402
import test_g33_pp_tone as T  # noqa: E402
from e25_27 import build, fatimg, tarball, tpzl  # noqa: E402

pytestmark = pytest.mark.skipif(not Path(C.BASE_TAR).is_file(), reason="falta la base 3.38 con tres estados")


def avcam_base() -> bytes:
    entries, _ = tarball.parse(Path(C.BASE_TAR).read_bytes())
    part = tpzl.TpzlImage.parse({e.name: e.data for e in entries}[build.NFLASHA3])
    return fatimg.Fat16.parse(part.decompressed()).read(build.AVCAM_NAME)


@pytest.fixture(scope="module")
def cam():
    img = BF.bionz_de(BF.POR_DEFECTO | {"pp"})(avcam_base())
    return T.Cam(img)


def test_pp2_still_no_toca_la_zona_de_film(cam):
    z0, z1 = D.ZONA_G18
    antes = bytes(cam.mu.mem_read(z0, z1 - z0))
    p = cam.ptr(10, 1)
    for sel in (4, 3):                        # Movie/ITU709 neutros: no escriben
        cam.pp(sel=sel, kmax=4, ksens=1)
        cam.curva(p, 21)
    cam.pp(sel=5, kmax=4, ksens=1)            # Gamma Still: reconstruye la curva
    w = cam.curva(p, 21)
    assert not (z0 <= w < z1) and not (z0 < w + 0x101A <= z1), "W cae dentro de la zona de Film"
    assert bytes(cam.mu.mem_read(z0, z1 - z0)) == antes, "pp_curve pisó la zona de Film"
