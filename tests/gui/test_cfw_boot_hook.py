"""G127 — el gancho de arranque del vigilante del de-squeeze en `s_start_android.sh`.

Lo que fija, sin emulador:

1. el gancho entra **una sola vez** (y no se aplica dos veces: el `assert` salta);
2. el resto del fichero queda **idéntico byte a byte** al de Sony (se le quita la línea y es el original);
3. la línea no rompe el arranque cuando falta la SD (en el host, `sh` no la encuentra, se queja al log y el
   script sigue con su código de salida);
4. si está el paquete construido (`build/cfw428-auto/firmware.tar`), lo que viaja en su `nflasha15` dentro de
   `/usr/bin/s_start_android.sh` es **exactamente** este texto (bytes, no reconstrucción).
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts")]

import build_cfw_hooks as H

ORIGINAL = ROOT / "firmware/extracted/fw321/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked_unpacked/bin/s_start_android.sh"
PAQUETE = ROOT / "build/cfw428-auto/firmware.tar"
N15 = "0700_part_image/dev/nflasha15"
needs = pytest.mark.skipif(not ORIGINAL.is_file(), reason="falta el firmware 3.21 descomprimido")


def test_gancho_una_sola_vez_y_repetirlo_salta():
    texto = "#!/bin/sh\n" + H.ANCLA + "\necho hola\n"
    una = H.con_gancho_desqueeze(texto)
    assert una.count("desqueeze_watch.sh") == 1
    assert una.count("trap '' HUP") == 1
    with pytest.raises(AssertionError):
        H.con_gancho_desqueeze(una)                      # no se aplica dos veces
    with pytest.raises(AssertionError):
        H.con_gancho_desqueeze("# sin el ancla\n")       # ancla única obligatoria


@needs
def test_el_resto_del_fichero_es_identico_byte_a_byte():
    original = ORIGINAL.read_text()
    una = H.con_gancho_desqueeze(original)
    assert una.replace(H.GANCHO_WATCH, "", 1) == original
    assert una.count(H.ANCLA) == 1                   # el ancla sigue donde estaba, detrás del gancho
    assert una.index("desqueeze_watch") < una.index(H.ANCLA)


def test_sin_sd_no_rompe_el_arranque(tmp_path):
    """La línea, con la SD ausente: el script padre sigue y devuelve su propio código."""
    linea = H.GANCHO_WATCH.splitlines()[1].replace("/tmp/desqueeze_watch.log", str(tmp_path / "log"))
    guion = f"#!/bin/sh\n{linea}\nexit 7\n"
    r = subprocess.run(["/bin/sh", "-c", guion], capture_output=True, text=True, timeout=60, check=False)
    assert r.returncode == 7, (r.returncode, r.stdout, r.stderr)     # el padre sigue: la línea va en segundo plano
    for _ in range(40):                                              # el hijo escribe el error un instante después
        if (tmp_path / "log").is_file() and (tmp_path / "log").read_text().strip():
            break
        time.sleep(0.05)
    assert "desqueeze_watch.sh" in (tmp_path / "log").read_text()    # el fallo queda en el log, no en la consola
    assert not (tmp_path / "log").read_text().startswith("exec")


@pytest.mark.skipif(not PAQUETE.is_file(), reason="falta build/cfw428-auto (paquete no versionado)")
def test_el_paquete_lleva_esa_linea_en_nflasha15():
    import reempaqueta_cfw as R
    import verifica_cfw428 as V
    viaja = R.fichero(V.miembros(PAQUETE)[N15], "bin/s_start_android.sh")
    assert viaja == H.con_gancho_desqueeze(ORIGINAL.read_text()).encode()
