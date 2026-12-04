"""FILM-16 — el grano **sin PC**: el gancho del arranque del paquete lanza el vigilante y la copia con grano
aparece sola en `LUT_OUT`, con el busybox real de la cámara y el `lutjpg` ARM bajo `qemu-arm`.

Qué fija, sin órdenes externas después del arranque:

1. el `/usr/bin/s_start_android.sh` **del `.dat`** lleva los dos ganchos y arranca `grano_watch.sh` solo;
2. el vigilante sobrevive a que el script padre termine y a un `SIGHUP` (`trap '' HUP`);
3. la copia `LUT_OUT/LUT1/g7/100MSDCF_FOTO.JPG` aparece sola y es **byte a byte** la misma que produce el
   binario con `-t 7,0,0,0` en el host (control con la LUT identidad: sin grano la diferencia es 0);
4. el original no cambia, una foto recién escrita no se toca y las vueltas siguientes no repiten;
5. sin `/tmp/film_grano` (intensidad 0) no hace **nada**: ni copia, ni `LUT_OUT`, ni estado.

Además, un guardián estático: los scripts de la SD no pueden usar órdenes que la cámara no trae (`head`, `tr`,
`awk`, `find`, `setsid`, `nohup`) — medido: el busybox es de 91 applets y en `/usr/bin` del paquete no están.

Sin `qemu-arm`, `unshare`, `chroot`, `debugfs`, `PIL`, `numpy`, el paquete 4.28, el rootfs (`nflasha7`) o el
binario `build/lutjpg/lutjpg`, se omite con el motivo.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts/video")]
import prueba_grano_arranque as G

DRIVER = ROOT / "scripts/lut/prueba_grano_arranque.py"
SCRIPTS_SD = [ROOT / "scripts/lut/userland/lutdcim.sh", ROOT / "scripts/lut/userland/grano_watch.sh"]
NO_ESTAN = ("head", "tr", "awk", "find", "setsid", "nohup")


def _hay(modulo: str) -> bool:
    try:
        __import__(modulo)
        return True
    except ImportError:
        return False


FALTAN = [n for n, hay in (
    ("qemu-arm", bool(shutil.which("qemu-arm"))),
    ("unshare", bool(shutil.which("unshare"))),
    ("chroot", bool(shutil.which("chroot"))),
    ("debugfs", bool(shutil.which("debugfs"))),
    ("numpy", _hay("numpy")),
    ("PIL", _hay("PIL")),
    ("el paquete 4.28", G.P.DAT.is_file()),
    ("el rootfs de la cámara (nflasha7)", G.P.N7.is_file()),
    ("el lutjpg ARM (build/lutjpg/lutjpg)", (ROOT / "build/lutjpg/lutjpg").is_file()),
) if not hay]


@pytest.mark.parametrize("guion", SCRIPTS_SD, ids=lambda p: p.name)
def test_los_scripts_de_la_sd_no_usan_ordenes_que_la_camara_no_tiene(guion):
    """El busybox de la cámara (1.13.4, 91 applets) no trae `head` ni `tr`; `/usr/bin` del paquete tampoco.
    `lutdcim.sh` los usaba (`tr -dc`, `head -n 1`) y en la cámara se quedaba sin grano o sin foto."""
    for linea in guion.read_text().splitlines():
        limpia = re.sub(r"#.*$", "", linea)
        for orden in NO_ESTAN:
            assert not re.search(rf"(^|[\s|;&(]){orden}(\s|$)", limpia), f"`{orden}` no está en la cámara: {linea.strip()}"


@pytest.mark.skipif(bool(FALTAN), reason=f"falta {' y '.join(FALTAN)}")
def test_el_gancho_del_grano_deja_la_copia_sin_pc(tmp_path):
    salida = tmp_path / "evidencia"
    r = subprocess.run([sys.executable, str(DRIVER), "--salida", str(salida)],
                       capture_output=True, text=True, timeout=900, check=False)
    assert (salida / "grano-chroot.json").is_file(), r.stdout[-3000:] + r.stderr[-3000:]
    res = json.loads((salida / "grano-chroot.json").read_text())
    fallan = [k for k, v in res["comprobaciones"].items() if not v]
    assert res["ok"], f"comprobaciones que fallan: {fallan}\n" + (salida / "grano-chroot.txt").read_text()[-4000:]
    assert res["medidas"]["copia_despues"]["sha256"] == res["medidas"]["referencia_g7"]["sha256"]
    assert res["medidas"]["copia_despues"]["sha256"] != res["medidas"]["referencia_sin_grano"]["sha256"]
    assert res["medidas"]["carpeta_g7"] == ["100MSDCF_FOTO.JPG"]


@pytest.mark.skipif(bool(FALTAN), reason=f"falta {' y '.join(FALTAN)}")
def test_sin_film_grano_no_hace_nada(tmp_path):
    salida = tmp_path / "evidencia"
    r = subprocess.run([sys.executable, str(DRIVER), "--sin-grano", "--salida", str(salida)],
                       capture_output=True, text=True, timeout=900, check=False)
    assert (salida / "grano-chroot.json").is_file(), r.stdout[-3000:] + r.stderr[-3000:]
    res = json.loads((salida / "grano-chroot.json").read_text())
    assert res["comprobaciones"]["sin_film_grano_no_hace_nada"], res["comprobaciones"]
    assert res["comprobaciones"]["el_vigilante_arranca_solo_y_escribe_su_log"]
    assert res["ok"], [k for k, v in res["comprobaciones"].items() if not v]
