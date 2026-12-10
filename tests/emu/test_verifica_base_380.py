"""La referencia 3.80 del paso `verifica` de `aceptar.py`: qué tar es, de dónde sale y cuándo se bloquea.

`verifica_cfw428` saca de `analysis/gui/g22/base-380.tar` (`build_cfw_completo.BASE_TAR`) el `av-cam` de
origen de los parches, así que sin él el paso no puede decir ni sí ni no. Ese tar **no está versionado**
(212 MB, deriva de firmware de Sony) y antes de esta prueba el paso se quedaba bloqueado con razón.

Lo que se vigila, sin QEMU y sin la cámara:

1. la base 3.80 se rehace del 3.38 integrado con `scripts/g22/build_base_tar.py` y sale **con la huella
   que declara** `scripts/gui/base_380.py` (105 miembros, `nflasha3` con el `av-cam` del 3.38 más los tres
   estados y la `part_image.sum` que cuadra);
2. un fichero que no es ese tar **no** pasa por la base (ni un symlink roto ni un tar de otro tamaño);
3. si no hay base ni artefactos para rehacerla, el paso sale BLOQUEADO con la ruta exacta y el sha256 que
   tendría que salir — nunca verde, y nunca un «no se encuentra» sin nombre.

Los artefactos del 3.38 y la base no están versionados: donde falten, cada prueba se omite diciéndolo.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/gui")]
if str(RAIZ / "scripts/e25_27") not in sys.path:      # `g22.patch_tristate` importa `e25_24`, que vive ahí
    sys.path.append(str(RAIZ / "scripts/e25_27"))

import base_380
from aceptar import verifica  # type: ignore[import-not-found]


def test_el_tar_base_declara_lo_que_espera_el_verificador():
    """El 3.80 es el 3.38 integrado con los tres estados: 105 miembros, `nflasha3` y la WBI de Sony."""
    if not base_380.RUTA.is_file():
        pytest.skip(f"no está {base_380.RUTA}: rehazla con `python3 scripts/gui/base_380.py --rehace`")
    from e25_27 import build, fatimg, sums, tarball, tpzl
    from g22 import patch_tristate as P

    assert base_380.RUTA.stat().st_size == base_380.BYTES
    assert base_380.esta_bien(), f"{base_380.RUTA} no tiene el sha256 {base_380.SHA256_BASE}"
    m = {e.name: e.data for e in tarball.parse(base_380.RUTA.read_bytes())[0]}
    assert len(m) == 105
    wbi, usr = "0700_part_image/dev/nflasha5", "0700_part_image/dev/nflasha15"
    assert wbi in m and usr in m, "el tar base tiene que llevar la WBI y el /usr de Sony"
    fat = fatimg.Fat16.parse(tpzl.TpzlImage.parse(m[build.NFLASHA3]).decompressed()).read(build.AVCAM_NAME)
    artefactos = base_380.artefactos()
    if artefactos is None:
        pytest.skip("sin los artefactos del 3.38 no se puede comprobar el origen del av-cam")
    bionz, sitios = P.apply_bytes((artefactos / "av-cam.integrated.bin").read_bytes())
    assert fat == bionz, "el av-cam de la base no es el del 3.38 con los tres estados"
    assert len(sitios) == 105
    assert sums.verify(m[build.PART_SUM].decode("ascii"), build.PART_ENTRY, m[build.NFLASHA3])


def test_un_fichero_que_no_es_la_base_no_cuenta(tmp_path):
    """`is_file()` a secas engañaba (los dos worktrees tenían un symlink roto): ahora manda el sha256."""
    otro = tmp_path / "base-380.tar"
    otro.write_bytes(b"no soy el tar del 3.80")
    assert not base_380.esta_bien(otro)
    roto = tmp_path / "roto.tar"
    roto.symlink_to(tmp_path / "no-existe.tar")
    assert not base_380.esta_bien(roto)


def test_sin_base_ni_artefactos_el_paso_queda_bloqueado_con_la_ruta(monkeypatch, tmp_path):
    """Lo que no se puede medir sale BLOQUEADO y con nombre: ruta que falta, sha256 y cómo rehacerla."""
    monkeypatch.setattr(base_380, "RUTA", tmp_path / "analysis/gui/g22/base-380.tar")
    monkeypatch.setattr(base_380, "candidatos", list)
    paso = verifica(tmp_path / "paquete.tar", tmp_path)
    assert paso["bloqueado"] is True and paso["ok"] is False
    causa = paso["causa"]
    assert str(tmp_path / "analysis/gui/g22/base-380.tar") in causa
    assert base_380.SHA256_338_TAR in causa and base_380.SHA256_338_AVCAM in causa
    assert "base_380.py --rehace" in causa and base_380.SHA256_BASE[:16] in causa


def test_el_paso_verifica_usa_la_base_resuelta():
    """La base no se da por buena por existir: se rehace/comprueba, y el verificador lo dice igual."""
    aceptar = (RAIZ / "scripts/emu/aceptar.py").read_text()
    assert "referencia = base_380.asegura()" in aceptar
    assert 'return {"ok": False, "bloqueado": True, "causa": base_380.causa()}' in aceptar
    assert "no está versionada)" not in aceptar, "el bloqueo ya no es «no está versionada»: se rehace"
    verificador = (RAIZ / "scripts/gui/verifica_cfw428.py").read_text()
    assert "if base_380.asegura() is None:" in verificador
