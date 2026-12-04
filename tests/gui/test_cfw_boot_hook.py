"""G127 / FILM-16 — los ganchos de arranque de los vigilantes de la SD en `s_start_android.sh`.

Lo que fija, sin emulador:

1. cada gancho entra **una sola vez** (y no se aplica dos veces: el `assert` salta) y el del grano va **pegado**
   al del de-squeeze, delante del ancla;
2. el resto del fichero queda **idéntico byte a byte** al de Sony (se les quitan las líneas y es el original);
3. las líneas no rompen el arranque cuando falta la SD (en el host, `sh` no encuentra el script, se queja al log
   y el script sigue con su código de salida);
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


def test_el_gancho_del_grano_va_pegado_y_una_sola_vez():
    texto = "#!/bin/sh\n" + H.ANCLA + "\necho hola\n"
    una = H.con_vigilantes(texto)
    assert una.count("desqueeze_watch.sh") == 1 and una.count("grano_watch.sh") == 1
    assert una.index("desqueeze_watch") < una.index("grano_watch") < una.index(H.ANCLA)
    with pytest.raises(AssertionError):
        H.con_vigilantes(una)                        # no se aplica dos veces
    with pytest.raises(AssertionError):
        H.con_gancho_grano(texto)                    # el del grano exige el del de-squeeze delante


@needs
def test_los_dos_ganchos_dejan_el_resto_identico_byte_a_byte():
    original = ORIGINAL.read_text()
    una = H.con_vigilantes(original)
    assert una.replace(H.GANCHO_WATCH, "", 1).replace(H.GANCHO_GRANO, "", 1) == original
    assert una.count(H.ANCLA) == 1
    assert len(una.encode()) - len(original.encode()) == len((H.GANCHO_WATCH + H.GANCHO_GRANO).encode())


@pytest.mark.parametrize("gancho", [H.GANCHO_WATCH, H.GANCHO_GRANO], ids=["de-squeeze", "grano"])
def test_sin_sd_no_rompe_el_arranque(tmp_path, gancho):
    """La línea, con la SD ausente: el script padre sigue y devuelve su propio código."""
    linea = gancho.splitlines()[1].replace("/tmp/", str(tmp_path / "log-")).replace("_watch.log", ".log")
    guion = f"#!/bin/sh\n{linea}\nexit 7\n"
    r = subprocess.run(["/bin/sh", "-c", guion], capture_output=True, text=True, timeout=60, check=False)
    assert r.returncode == 7, (r.returncode, r.stdout, r.stderr)     # el padre sigue: la línea va en segundo plano
    log = next(tmp_path.glob("log-*"))
    for _ in range(40):                                              # el hijo escribe el error un instante después
        if log.is_file() and log.read_text().strip():
            break
        time.sleep(0.05)
    assert "_watch.sh" in log.read_text()                            # el fallo queda en el log, no en la consola
    assert not log.read_text().startswith("exec")


@pytest.mark.skipif(not PAQUETE.is_file(), reason="falta build/cfw428-auto (paquete no versionado)")
def test_el_paquete_lleva_esas_lineas_en_nflasha15():
    import reempaqueta_cfw as R
    import verifica_cfw428 as V
    viaja = R.fichero(V.miembros(PAQUETE)[N15], "bin/s_start_android.sh")
    assert viaja == H.con_vigilantes(ORIGINAL.read_text()).encode()
    assert viaja.count(b"desqueeze_watch.sh") == 1 and viaja.count(b"grano_watch.sh") == 1
