"""F3 (SA-5) — el grano de Film, de la fila del menú al JPEG: regresiones de la cadena.

Cubre los eslabones que la auditoría del 03-12 dejó abiertos (`reports/camara-auditoria-funciones-20261203.md`, punto 3):

1. la tabla del menú se ve en el JPEG (`test_la_tabla_...`): con 0/3/7/12 el «Fuerte» quedaba por debajo del ruido de la
   recompresión JPEG (+2,6 % de alta frecuencia frente a +1,7 % del propio recodificado);
2. `films.c` escribe la intensidad en `/tmp/film_grano` como texto decimal, con tres dígitos (`test_films_...`), probado con
   el hilo real en Unicorn;
3. `lutdcim.sh` la pasa a `lutjpg -t`, con `-r` (`test_lutdcim_pasa_...`), sin textura cuando el grano es Off;
4. cambiar el grano rehace la foto: la ruta de salida lleva el grano, así que no se omite por existir la copia anterior
   (`test_lutdcim_rehace_...`), y sin memoria el lote lo dice en vez de dejar un JPEG sin grano;
5. de punta a punta con el binario ARM real (`test_cadena_completa_...`): `lutdcim.sh` → `lutjpg` (qemu-arm) → JPEG con grano.

Uso: pytest tests/lut/test_grano_cadena.py
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut"), str(ROOT / "scripts/gui"), str(ROOT / "scripts")]
import film_userland as FU
import textura as T

SCRIPT = ROOT / "scripts/lut/userland/lutdcim.sh"
FOTO = ROOT / "analysis/camera-dumps/20261026-T024-darwin-tipo0/fotos/DSC03085.JPG"
AVCAM = ROOT / "analysis/rea-independent/input/av-cam.bin"
NPZ = ROOT / "analysis/lut/g97/looks.npz"
# Subida mínima de alta frecuencia por opción, medida sobre la foto de referencia: +5,2 / +25,6 / +79,9 %
# (con la tabla de G123 era +1,7 / +1,8 / +2,6 %, que es lo que da el propio recodificado a q=98).
UMBRAL = {"Suave": 0.04, "Medio": 0.20, "Fuerte": 0.50}


def _hp(px: np.ndarray, r: int = 4) -> np.ndarray:
    """Paso alto por canal: el píxel menos la media de su ventana 9×9 (donde vive el grano de 1 px)."""
    a = np.asarray(px, float)
    return a - np.stack([T._box(a[:, :, c], r) for c in range(a.shape[2])], axis=2)


# ------------------------------------------------------------------ 1. la tabla del menú se ve

def test_la_tabla_del_menu_se_ve_sobre_una_foto_de_la_camara():
    """Regresión F3: la intensidad de cada opción deja el grano POR ENCIMA del ruido de la recompresión JPEG.

    Con la tabla de G123 (0/3/7/12) el JPEG salía con grano en los bytes y sin grano a la vista: «Fuerte» movía +0,94 LSB de
    media y +2,6 % la alta frecuencia, lo mismo que el propio recodificado a q=98 (+1,7 %). Con 0/20/50/100 son +1,8/+3,6/+7,1 LSB
    y +5,2/+25,6/+79,9 %. Se mide sobre una foto real de la cámara (recorte de 1500×1000) con `textura.py`, gemelo exacto de
    `textura.c` (G120 §3).
    """
    if not FOTO.exists():
        pytest.skip(f"falta la foto de referencia {FOTO}")
    from PIL import Image
    px = np.asarray(Image.open(FOTO).convert("RGB"))[1500:2500, 2200:3700]
    base = _hp(px)[:, :, 0].std()
    valores = dict(FU.GRANO)
    assert valores == {"Off": 0, "Suave": 20, "Medio": 50, "Fuerte": 100}
    crecido = {k: _hp(T.aplica(px, grano=valores[k]))[:, :, 0].std() / base - 1 for k in UMBRAL}
    assert crecido["Suave"] < crecido["Medio"] < crecido["Fuerte"]          # monótona: cada opción granula más
    for etiqueta, minimo in UMBRAL.items():
        assert crecido[etiqueta] >= minimo, f"{etiqueta}: +{100 * crecido[etiqueta]:.1f} % (mínimo {100 * minimo:.0f} %)"


# ------------------------------------------------------------------ 2. films.c → /tmp/film_grano

def test_films_deja_la_intensidad_en_el_fichero_con_tres_digitos():
    """El hilo real (`films.c` en Unicorn) escribe el texto decimal sin ceros delante: «0», «20», «50», «100»."""
    if not (NPZ.exists() and AVCAM.exists()):
        pytest.skip("falta looks.npz o av-cam.bin")
    compilado = FU.compila(NPZ)
    esperado = {3: b"100\n", 2: b"50\n", 1: b"20\n", 0: b"0\n"}
    for indice, texto in esperado.items():
        bk = FU.emula(FU.Backup(), compilado,
                      [None, lambda b, i=indice: b.ids.update({FU.ID_GRANO: bytes([i]) + bytes(7)}), None])
        assert bk.fich["/tmp/film_grano"] == texto
        assert [bk.lee(a.backup)[0] for a in FU.ajustes()[:4]] == [0, 0, 0, 0]   # el grano no cambia la película


# ------------------------------------------------------------------ 3-4. lutdcim.sh en el PC (SD simulada)

def _sd(tmp_path: Path, grano: str | None = "100\n", fotos: int = 1,
        memoria: str = "MemAvailable:  900000 kB\n") -> tuple[Path, dict]:
    """SD simulada con `LUT/`, el lote y N fotos; un `lutjpg` de mentira apunta sus argumentos en `argv.txt`."""
    sd = tmp_path / "sd"
    (sd / "LUT").mkdir(parents=True, exist_ok=True)
    (sd / "LUT/LUT1.cube").write_text('TITLE "t"\nLUT_3D_SIZE 2\n' + "0 0 0\n" * 8)
    (sd / "DCIM/100MSDCF").mkdir(parents=True, exist_ok=True)
    for i in range(fotos):
        (sd / f"DCIM/100MSDCF/DSC0000{i + 1}.JPG").write_bytes(b"\xff\xd8original")
    stub = tmp_path / "stub.sh"
    stub.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "' + str(tmp_path / "argv.txt") + '"\n'
                    'for ultimo; do :; done\n: > "$ultimo"\n')
    stub.chmod(0o755)
    shutil.copyfile(stub, sd / "LUT/lutjpg")
    (sd / "LUT/lutjpg").chmod(0o755)
    (tmp_path / "grano").write_text(grano) if grano is not None else None
    (tmp_path / "meminfo").write_text(memoria)
    return sd, {"LUT_SD": str(sd), "LUTJPG_BIN": str(tmp_path / "lutjpg"),
                "FILM_GRANO": str(tmp_path / "grano"), "MEMINFO": str(tmp_path / "meminfo")}


def _lanza(env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(SCRIPT), *args], env=os.environ | env, capture_output=True, text=True, check=False)


def test_lutdcim_pasa_el_grano_y_usa_el_modo_rapido(tmp_path):
    """El lote pasa a `lutjpg` la intensidad vigente (`-t 100,0,0,0`), el tamaño por defecto (`-n 1`) y el modo rápido (`-r`)."""
    sd, env = _sd(tmp_path)
    r = _lanza(env)
    assert r.returncode == 0, r.stderr
    linea = (tmp_path / "argv.txt").read_text().splitlines()[-1]
    assert linea.startswith("-r -n 1 -q 98 -t 100,0,0,0 ")
    assert (sd / "LUT_OUT/LUT1/g100/100MSDCF_DSC00001.JPG").is_file()
    assert r.stdout.startswith("1 fotos")


def test_lutdcim_ajusta_el_tamano_del_grano_por_entorno(tmp_path):
    """FILM-16: el tamaño del grano va por `FILM_GRANO_TAM` y se pasa en `-n`; un valor absurdo cae al de la emulsión."""
    for tam, esperado in (("8", "-n 8 "), ("4", "-n 4 "), ("99", "-n 1 "), ("xx", "-n 1 ")):
        _sd_dir, env = _sd(tmp_path / tam, grano="100\n")
        r = _lanza(env | {"FILM_GRANO_TAM": tam})
        assert r.returncode == 0, r.stderr
        linea = (tmp_path / tam / "argv.txt").read_text().splitlines()[-1]
        assert esperado in linea, (tam, linea)


def test_lutdcim_sin_grano_no_pasa_textura_ni_cambia_la_ruta(tmp_path):
    """Off (o sin `/tmp/film_grano`) se comporta como G91: sin `-t` y en `LUT_OUT/<lut>/`."""
    for caso, grano in (("sin", None), ("cero", "0\n")):
        sd, env = _sd(tmp_path / caso, grano=grano)
        r = _lanza(env)
        assert r.returncode == 0, r.stderr
        assert "-t" not in (tmp_path / caso / "argv.txt").read_text()
        assert (sd / "LUT_OUT/LUT1/100MSDCF_DSC00001.JPG").is_file()


def test_lutdcim_rehace_la_foto_cuando_cambia_el_grano(tmp_path):
    """Regresión F3: antes, la copia existente omitía la foto aunque el grano fuese otro; ahora la ruta lleva el grano."""
    sd, env = _sd(tmp_path, grano="20\n")
    assert _lanza(env).returncode == 0
    (tmp_path / "grano").write_text("100\n")
    r = _lanza(env)
    assert r.returncode == 0, r.stderr
    assert (sd / "LUT_OUT/LUT1/g20/100MSDCF_DSC00001.JPG").is_file()
    assert (sd / "LUT_OUT/LUT1/g100/100MSDCF_DSC00001.JPG").is_file()
    assert len((tmp_path / "argv.txt").read_text().splitlines()) == 2
    assert r.stdout.startswith("1 fotos")                       # la segunda vez vuelve a procesar: no «0 fotos»


def test_lutdcim_no_procesa_si_no_hay_memoria_para_la_textura(tmp_path):
    """Con textura hacen falta ~120 MB; si no hay, el lote lo dice y sale con error en vez de dejar un JPEG sin grano."""
    _, env = _sd(tmp_path, memoria="MemAvailable:  100000 kB\n")
    r = _lanza(env)
    assert r.returncode == 2 and "sin memoria" in r.stderr
    assert not (tmp_path / "argv.txt").exists()


def test_lutdcim_ultima_solo_procesa_la_mas_reciente(tmp_path):
    """`ultima` = la foto más reciente, para lanzarlo justo después de un disparo."""
    sd, env = _sd(tmp_path, fotos=2)
    os.utime(sd / "DCIM/100MSDCF/DSC00001.JPG", (1_000_000_000, 1_000_000_000))
    os.utime(sd / "DCIM/100MSDCF/DSC00002.JPG", (2_000_000_000, 2_000_000_000))
    r = _lanza(env, "LUT/LUT1.cube", "98", "ultima")
    assert r.returncode == 0, r.stderr
    usado = (tmp_path / "argv.txt").read_text()
    assert "DSC00002.JPG" in usado and "DSC00001.JPG" not in usado


# ------------------------------------------------------------------ 5. de punta a punta con el binario ARM

def test_cadena_completa_con_el_binario_arm(tmp_path):
    """`lutdcim.sh` → `lutjpg` ARM (qemu-arm) → JPEG con grano medible frente al original.

    Es el mismo binario estático que corre en la cámara. Si no hay zig, libjpeg estática o qemu-arm, se omite: la prueba de la
    máquina completa con SD es la del informe.
    """
    import cube_a6000 as C
    import lutjpg as J
    if not J.disponible():
        pytest.skip("sin zig/libjpeg estática/qemu-arm")
    if not FOTO.exists():
        pytest.skip(f"falta la foto de referencia {FOTO}")
    from PIL import Image
    sd = tmp_path / "sd"
    (sd / "LUT").mkdir(parents=True)
    (sd / "DCIM/100MSDCF").mkdir(parents=True)
    Image.open(FOTO).convert("RGB").crop((2200, 1500, 3700, 2500)).save(sd / "DCIM/100MSDCF/DSC00001.JPG", quality=98)
    C.escribe_cube(sd / "LUT/LUT1.cube", lambda x: x, 17, "identidad")
    shutil.copyfile(J.compila(), sd / "LUT/lutjpg")
    shutil.copyfile(SCRIPT, sd / "LUT/lutdcim.sh")
    # el binario es ARM y aquí corre sobre x86: el «lutjpg de la cámara» es un envoltorio de qemu-arm (ya ejecutable, así el
    # lote no lo copia y el camino es el mismo: `$BIN -r -q 98 -t 100,0,0,0 LUT foto salida`)
    (tmp_path / "lutjpg").write_text(f'#!/bin/sh\nexec qemu-arm "{J.compila()}" "$@"\n')
    (tmp_path / "lutjpg").chmod(0o755)
    (tmp_path / "grano").write_text("100\n")
    (tmp_path / "meminfo").write_text("MemAvailable:  900000 kB\n")
    env = {"LUT_SD": str(sd), "LUTJPG_BIN": str(tmp_path / "lutjpg"),
           "FILM_GRANO": str(tmp_path / "grano"), "MEMINFO": str(tmp_path / "meminfo")}
    r = _lanza(env)
    assert r.returncode == 0, r.stderr
    original = np.asarray(Image.open(sd / "DCIM/100MSDCF/DSC00001.JPG").convert("RGB"))
    salida = sd / "LUT_OUT/LUT1/g100/100MSDCF_DSC00001.JPG"
    con = np.asarray(Image.open(salida).convert("RGB"))
    assert con.shape == original.shape
    assert 100 * (_hp(con)[:, :, 0].std() / _hp(original)[:, :, 0].std() - 1) >= 50     # el grano llega al JPEG
    assert np.abs(con.astype(int) - original.astype(int)).max() > 5                      # y se ve, no es recompresión
    assert (sd / "DCIM/100MSDCF/DSC00001.JPG").read_bytes()[:2] == b"\xff\xd8"           # el original sigue siendo un JPEG
