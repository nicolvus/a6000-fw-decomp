"""Vigilante del de-squeeze (`LUT/desqueeze_watch.sh`): lo que tiene que hacer solo en la cámara.

SD falsa en el host (carpetas normales) y el binario ARM real bajo `qemu-arm`, el mismo que va a la
tarjeta. Fija tres cosas:

1. arranca **antes** de que exista la SD y la espera (no muere ni hay `sleep` ciego en el arranque);
2. pone el `pasp` al clip que aparece y **no** toca el que se está escribiendo (fecha reciente);
3. no repite lo ya puesto (una sola llamada al binario) y su estado no crece en la tarjeta, vive en `/tmp`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/video")]
import desqueeze as D
import valida_pasp as V

VIGILANTE = ROOT / "scripts/video/userland/desqueeze_watch.sh"
FALTAN = [n for n, hay in (("zig/qemu-arm", D.disponible()), ("ffmpeg", bool(shutil.which("ffmpeg"))),
                           ("ffprobe", bool(shutil.which("ffprobe")))) if not hay]
pytestmark = pytest.mark.skipif(bool(FALTAN), reason=f"falta {' y '.join(FALTAN)}")


# ------------------------------------------------------------------ utilidades

@pytest.fixture(scope="module")
def binario() -> Path:
    return D.compila()


@pytest.fixture(scope="module")
def clip(tmp_path_factory, binario) -> Path:
    """MP4 1920×1080 sin `pasp`, como el de la cámara (Sony no lo escribe)."""
    d = tmp_path_factory.mktemp("watch")
    crudo = d / "crudo.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i",
                    "testsrc2=size=1920x1080:rate=25", "-t", "1", "-c:v", "libx264", "-preset", "ultrafast",
                    "-crf", "30", "-pix_fmt", "yuv420p", str(crudo)], check=True, capture_output=True)
    assert D.ejecuta(crudo, restaurar=True, binario=binario).returncode == 0    # le quita el 1:1 de x264
    assert not V.valida(crudo, None, None)[0]
    return crudo


def _probe(archivo: Path) -> tuple[str, str]:
    def campo(c: str) -> str:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            f"stream={c}", "-of", "default=nw=1:nk=1", str(archivo)],
                           capture_output=True, text=True, check=True)
        return r.stdout.strip()
    return campo("sample_aspect_ratio"), campo("display_aspect_ratio")


def _sd(raiz: Path, clip: Path, binario: Path, *nombres: str, edad: float = 60) -> Path:
    """SD falsa con `LUT/` (binario + lote) y los clips pedidos, con la fecha `edad` segundos atrás."""
    (raiz / "LUT").mkdir(parents=True, exist_ok=True)
    (raiz / "DCIM/100MSDCF").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "scripts/video/userland/desqueeze.sh", raiz / "LUT/desqueeze.sh")
    shutil.copyfile(binario, raiz / "LUT/desqueeze")
    (raiz / "LUT/desqueeze").chmod(0o755)      # en la tarjeta va ejecutable (copyfile no trae el modo)
    for n in nombres:
        shutil.copyfile(clip, raiz / "DCIM/100MSDCF" / n)
        os.utime(raiz / "DCIM/100MSDCF" / n, (time.time() - edad, time.time() - edad))
    return raiz


@pytest.fixture
def entorno(tmp_path, binario):
    """Env del vigilante: contador de llamadas al binario en vez del binario, para ver cuántas veces entra."""
    cuenta = tmp_path / "llamadas"
    envoltorio = tmp_path / "desqueeze"
    envoltorio.write_text(f'#!/bin/sh\necho "$@" >> "{cuenta}"\nexec qemu-arm "{binario}" "$@"\n')
    envoltorio.chmod(0o755)
    env = os.environ | {"DESQ_SD": str(tmp_path / "sd"), "DESQ_BIN": str(envoltorio),
                        "DESQ_ESTADO": str(tmp_path / "estado"), "DESQ_CADA": "1", "DESQ_VUELTAS": "3"}
    return env, cuenta


def _vigila(env: dict, vueltas: int = 3) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/sh", str(VIGILANTE)], env=env | {"DESQ_VUELTAS": str(vueltas)},
                          capture_output=True, text=True, timeout=120, check=False)


# ------------------------------------------------------------------ 1. espera a la SD

def test_espera_a_la_sd_y_procesa_el_clip_que_aparece(tmp_path, clip, binario, entorno):
    """Arranca sin SD: no muere, no procesa nada y en cuanto la tarjeta existe pone el `pasp`."""
    env, cuenta = entorno
    p = subprocess.Popen(["/bin/sh", str(VIGILANTE)], env=env | {"DESQ_VUELTAS": "5"},
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(1.5)                                     # sin SD todavía
    sd = _sd(tmp_path / "sd", clip, binario, "C0001.MP4")
    salida = p.communicate(timeout=120)[0]
    assert p.returncode == 0, salida
    assert "watch: inicio" in salida
    assert cuenta.read_text().count("\n") == 1, cuenta.read_text()
    assert V.valida(sd / "DCIM/100MSDCF/C0001.MP4", (27, 32), None)[0] == []
    assert _probe(sd / "DCIM/100MSDCF/C0001.MP4") == ("27:32", "3:2")


# ------------------------------------------------------------------ 2. el que se graba y lo ya puesto

def test_no_toca_el_clip_recien_escrito_y_no_repite(tmp_path, clip, binario, entorno):
    env, cuenta = entorno
    sd = _sd(tmp_path / "sd", clip, binario, "viejo.MP4", edad=60)
    shutil.copyfile(clip, sd / "DCIM/100MSDCF/grabando.MP4")       # fecha de ahora: se está grabando
    r = _vigila(env, 4)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _probe(sd / "DCIM/100MSDCF/viejo.MP4") == ("27:32", "3:2")
    assert _probe(sd / "DCIM/100MSDCF/grabando.MP4") == ("1:1", "16:9")      # intacto
    assert cuenta.read_text().count("\n") == 1, cuenta.read_text()
    assert len((tmp_path / "estado").read_text().splitlines()) == 1
    _vigila(env, 3)                                                          # otra tanda: nada nuevo
    assert cuenta.read_text().count("\n") == 1, cuenta.read_text()
    os.utime(sd / "DCIM/100MSDCF/grabando.MP4", (time.time() - 60, time.time() - 60))   # ya no se graba
    _vigila(env, 3)
    assert _probe(sd / "DCIM/100MSDCF/grabando.MP4") == ("27:32", "3:2")
    assert cuenta.read_text().count("\n") == 2, cuenta.read_text()


# ------------------------------------------------------------------ 3. el estado no va a la tarjeta

def test_estado_en_tmp_y_nada_escrito_en_la_sd(tmp_path, clip, binario, entorno):
    env, _ = entorno
    sd = _sd(tmp_path / "sd", clip, binario, "C0001.MP4")
    antes = {p for p in sd.rglob("*") if p.is_file()}
    env = env | {"DESQ_ESTADO": "/tmp/desqueeze_watch.estado"}       # la ruta por defecto de la cámara
    _vigila(env, 2)
    despues = {p for p in sd.rglob("*") if p.is_file()}
    assert despues - antes == {sd / "LUT/desqueeze.log"}             # lo único que se escribe: el log del lote
    assert (sd / "LUT/desqueeze.log").stat().st_size < 200
    assert Path("/tmp/desqueeze_watch.estado").is_file()
    assert "EST=${DESQ_ESTADO:-/tmp/desqueeze_watch.estado}" in VIGILANTE.read_text()
    Path("/tmp/desqueeze_watch.estado").unlink(missing_ok=True)


# ------------------------------------------------------------------ 4. un fallo no se repite cada ronda

def test_un_clip_que_falla_no_se_reintenta_cada_ronda(tmp_path, clip, binario, entorno):
    """Si el binario falla (tarjeta llena, fichero raro) queda visto: ni bucle ni log que crezca."""
    env, _ = entorno
    roto = tmp_path / "roto"
    roto.write_text("#!/bin/sh\nexit 1\n")
    roto.chmod(0o755)
    sd = _sd(tmp_path / "sd", clip, binario, "C0001.MP4")
    antes = (sd / "DCIM/100MSDCF/C0001.MP4").read_bytes()
    r = _vigila(env | {"DESQ_BIN": str(roto)}, 4)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "watch: fallo" in r.stdout
    assert (sd / "DCIM/100MSDCF/C0001.MP4").read_bytes() == antes            # intacto
    assert len((tmp_path / "estado").read_text().splitlines()) == 1
    assert "0 clips, 1 fallos" in (sd / "LUT/desqueeze.log").read_text()


# --------------------------------------------- 5. lo que el busybox de la cámara NO tiene
#
# Los tests de arriba corren el vigilante con el `/bin/sh` del host y su `grep`, que sí tiene `-x`. El busybox
# de la cámara (1.13.4) **no** (`Usage: grep [-HhrilLnqvsoeFEABC]`): con `grep -qxF` devolvía 2 y el vigilante
# reprocesaba todos los clips en cada vuelta — medido en el chroot con el busybox real, que es lo que corre
# `tests/video/test_gancho_arranque.py`. Aquí queda el guardián barato, sin qemu ni chroot.

def test_no_usa_opciones_de_grep_que_el_busybox_de_la_camara_no_tiene():
    import re
    for linea in VIGILANTE.read_text().splitlines():
        if linea.lstrip().startswith("#") or "grep" not in linea:
            continue
        for opciones in re.findall(r"grep\s+-([A-Za-z]+)", linea):
            assert "x" not in opciones, f"`grep -{opciones}` no existe en el busybox de la cámara: {linea.strip()}"
