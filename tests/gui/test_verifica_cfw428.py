"""SA-6 — el verificador por bytes del 4.28: lo que tiene que cazar y lo que tiene que dejar pasar.

El 4.28 va sobre `build/cfw425/firmware.tar` (el 4.27 instalado) y solo puede cambiar `nflasha3`,
`nflasha15` y `part_image.sum`; dentro, cada parche byte a byte, cuevas sin solapes, sin núcleo ISO y con
el `.uxc` de imágenes que aprobó el emulador. Este fichero prueba:

1. las piezas puras (intervalos, solapes, lista blanca de `/usr`);
2. que un paquete con un miembro de más **no** pasa el verificador (se falsea el tar del 4.28);
3. que un `.uxc` con otro SHA **no** pasa (se falsa el sello del emulador);
4. sobre el 4.28 construido, si está: los veredictos de verdad (`build/cfw428/firmware.tar`);
5. que la construcción de `/usr` es reproducible: `files/` del árbol == lo que viaja en `nflasha15`.

Los puntos 2–5 necesitan los artefactos de `build/` (no versionados): si no están, se omiten.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/gui"), str(ROOT / "scripts"), str(ROOT / "scripts/lut"),
                str(ROOT / "scripts/g57")]

import verifica_cfw428 as V
from e25_27 import tarball

PAQUETE = ROOT / "build/cfw428/firmware.tar"
BASE = ROOT / "build/cfw425/firmware.tar"
FILES = ROOT / "build/cfw428/files"


# --------------------------------------------------------------------- piezas puras

def test_intervalos_pega_y_separa():
    assert V.intervalos({1, 2, 3, 10}) == [(1, 4), (10, 11)]
    assert V.intervalos(set()) == []


def test_solape_entre_conjuntos_y_rangos():
    assert V.solape({1, 2, 3}, {3, 4}) == {3}
    assert V.solape(range(10), {5, 99}) == {5}
    assert V.pares_solapados({1, 2}, {2, 3}, {7}) == ["0~1"]


def test_lista_blanca_de_usr_cubre_lo_previsto_y_nada_mas():
    for ruta in ("/lib/libObj.so", "/lib/viewUnified2.so", "/lib/CautionConfig.so", "/lib/libmprctrl.so",
                 "/lib/viewUnified4.so", "/share/app/string_english.uxc", "/share/app/image_cmn_169.uxc"):
        assert V.previsto(ruta) is not None, ruta
    for ruta in ("/bin/im.elf", "/lib/libupdaterufp.so", "/share/app/image_Fn_Menu_169.uxc", "/share/app/other.uxc"):
        assert V.previsto(ruta) is None, ruta


# --------------------------------------------------------------------- artefactos

@pytest.fixture(scope="module")
def miembros_428() -> dict[str, bytes]:
    if not PAQUETE.is_file() or not BASE.is_file():
        pytest.skip("hace falta build/cfw428/firmware.tar y build/cfw425/firmware.tar")
    return {e.name: e.data for e in tarball.parse(PAQUETE.read_bytes())[0]}


@pytest.fixture(scope="module")
def miembros_base() -> dict[str, bytes]:
    if not BASE.is_file():
        pytest.skip("hace falta build/cfw425/firmware.tar")
    return {e.name: e.data for e in tarball.parse(BASE.read_bytes())[0]}


def test_el_paquete_solo_cambia_los_miembros_previstos(miembros_428, miembros_base):
    """`nflasha15` y su suma cambian; `nflasha3` puede coincidir con el de la base si el av-cam no cambia."""
    cambiados = sorted(k for k in miembros_base if miembros_base[k] != miembros_428.get(k))
    assert set(cambiados) <= {V.N3, V.N15, V.build.PART_SUM}, cambiados
    assert V.N15 in cambiados
    assert set(miembros_base) == set(miembros_428)


def test_verificador_rechaza_un_miembro_de_mas(miembros_428, tmp_path):
    """Un tar con `0640_darwin/darwin_core.bin` cambiado a mano tiene que salir con `todo_ok` falso."""
    falso = dict(miembros_428)
    nombre = "0640_darwin/darwin_core.bin"
    assert nombre in falso
    falso[nombre] = falso[nombre][:-1] + bytes([falso[nombre][-1] ^ 1])
    tar = tmp_path / "firmware.tar"
    nuevo, _ = tarball.rebuild(PAQUETE.read_bytes(), {nombre: falso[nombre]})
    tar.write_bytes(nuevo)
    res = V.verifica(tar, BASE, completo=False)
    assert not res["todo_ok"]
    assert not res["miembros_previstos"]
    assert nombre in res["miembros_cambiados"]


def test_verificador_rechaza_un_uxc_que_no_es_el_aprobado(miembros_428, monkeypatch):
    """Con otro SHA en el sello del emulador, el `.uxc` que viaja deja de estar en la lista blanca."""
    sello = V.R.aprobados()
    otro = json.loads(json.dumps(sello))
    otro[V.UXC]["sha256"] = hashlib.sha256(b"otro").hexdigest()
    monkeypatch.setattr(V.R, "aprobados", lambda *a, **k: otro)
    r = V.uxc_checks(miembros_428[V.N15])
    assert not r["uxc.en_la_lista_blanca"] and not r["uxc.ok"]


def test_el_uxc_que_viaja_es_el_aprobado_por_el_emulador(miembros_428):
    r = V.uxc_checks(miembros_428[V.N15])
    assert r["uxc.ok"], {k: v for k, v in r.items() if not v}
    assert r["uxc.sha256"] == V.R.aprobados()[V.UXC]["sha256"]


def test_libobj_lleva_la_serie_sin_solapes(miembros_428, miembros_base):
    r = V.libobj_checks(miembros_base[V.N15], miembros_428[V.N15])
    assert r["libObj.serie"] and r["libObj.sin_solapes"], {k: v for k, v in r.items() if not v}


def test_avcam_byte_a_byte_sin_iso_y_sin_solapes(miembros_428, miembros_base):
    r = V.avcam_checks(V.avcam(miembros_428[V.N3]), V.avcam(miembros_base[V.N3]))
    assert r["avcam.bytes_en_el_paquete"], {k: v for k, v in r.items() if not v}
    assert r["avcam.sin_solapes"] and r["avcam.cuevas_sin_solape"] and r["avcam.cuevas_en_zona_g18"]
    assert r["avcam.sin_nucleo_iso"] and r["avcam.sin_opengate"]


def test_el_dat_descomprime_al_tar_verificado(miembros_428):
    """Lo que se instala es el `.dat`: tiene que dar el mismo `firmware.tar` que se verifica."""
    dat = ROOT / "build/cfw428/package-4.28/firmware_packed.dat"
    if not dat.is_file() or not PAQUETE.is_file():
        pytest.skip("hace falta el .dat del 4.28")
    r = V.dat_checks(dat, PAQUETE)
    assert r["dat.igual_al_tar"], r
    assert r["dat.miembros"] == len(miembros_428)


def test_los_files_del_arbol_son_los_que_viajan(miembros_428):
    if not FILES.is_dir() or not (FILES / "MANIFEST.json").is_file():
        pytest.skip("hace falta build/cfw428/files/ (lo deja build_cfw_film)")
    r = V.compara_files(miembros_428[V.N15], FILES)
    assert r["reconstruye.iguales"], r["reconstruye.distintos"]
