"""El gancho del arranque **tal como viaja en el firmware**: `/usr/bin/s_start_android.sh` del `nflasha15`
del paquete lanza el vigilante de la SD, con el `busybox` real de la cámara y el `desqueeze` del lote, bajo
`qemu-arm` y un `chroot` sin privilegios (`unshare -r -m` + `binfmt_misc` privado).

Qué fija, sin órdenes externas después del arranque:

1. el script del paquete lleva el bloque del generador **una** vez y arranca el vigilante solo
   (`/tmp/desqueeze_watch.log` con `watch: inicio`);
2. el vigilante **sobrevive** a que el script padre termine y a un `SIGHUP` (`trap '' HUP`);
3. el clip que ya estaba en la SD queda en SAR **27:32** / DAR **3:2** con los fotogramas idénticos, y un
   clip copiado después también, sin que nadie lo pida;
4. el clip con fecha de ahora (recién escrito) **no** se toca, y las vueltas siguientes no repiten el lote.

La prueba completa (y sus medidas) está en `scripts/video/prueba_gancho_arranque.py`; este módulo solo la
lanza y comprueba el veredicto. Sin `qemu-arm`, `unshare`, `chroot`, `ffmpeg`/`ffprobe`, `debugfs`, el busybox
del rootfs (`firmware/extracted/fw321/…/nflasha7`) o el paquete 4.28, se omite con el motivo.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/video")]
import prueba_gancho_arranque as P

FALTAN = [n for n, hay in (
    ("qemu-arm", bool(shutil.which("qemu-arm"))),
    ("unshare", bool(shutil.which("unshare"))),
    ("chroot", bool(shutil.which("chroot"))),
    ("debugfs", bool(shutil.which("debugfs"))),
    ("ffmpeg", bool(shutil.which("ffmpeg"))),
    ("ffprobe", bool(shutil.which("ffprobe"))),
    ("el paquete 4.28", P.DAT.is_file()),
    ("el rootfs de la cámara (nflasha7)", P.N7.is_file()),
) if not hay]
pytestmark = pytest.mark.skipif(bool(FALTAN), reason=f"falta {' y '.join(FALTAN)}")


def test_el_gancho_del_paquete_arranca_el_vigilante_y_procesa_los_clips(tmp_path):
    salida = tmp_path / "evidencia"
    r = subprocess.run([sys.executable, str(ROOT / "scripts/video/prueba_gancho_arranque.py"),
                        "--salida", str(salida)], capture_output=True, text=True, timeout=600, check=False)
    assert (salida / "gancho-chroot.json").is_file(), r.stdout[-3000:] + r.stderr[-3000:]
    res = json.loads((salida / "gancho-chroot.json").read_text())
    fallan = [k for k, v in res["comprobaciones"].items() if not v]
    assert res["ok"], f"comprobaciones que fallan: {fallan}\n" + (salida / "gancho-chroot.txt").read_text()[-4000:]
    assert res["medidas"]["clip_despues"]["sar"] == "27:32"
    # el `pasp` entra en el hueco libre del `moov` (x264 lo deja): mismo tamaño, bytes distintos
    assert res["medidas"]["clip_despues"]["sha256"] != res["medidas"]["clip_antes"]["sha256"]
    assert res["medidas"]["clip_diferido"]["sar"] == "27:32"
    assert res["medidas"]["clip_recien"]["sar"] == "1:1"
