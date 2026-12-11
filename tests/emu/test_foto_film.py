"""D-45 — la foto del look de Film en el anfitrión (`scripts/emu_pruebas/foto_film.py`): la cadena y lo que garantiza.

Lo barato, sin QEMU: **Off no toca nada**; monotonía y rango de la gamma y de la T; dos looks distintos dan fotos
distintas (ΔE > 0); la gamma sola reproduce `tabla_hw.curva_2048` y las tres copias de las 96 palabras del firmware
coinciden; el **orden** gamma → T → LUT importa (LUT antes que T da otra cosa); el **blob del invitado** (`0x150005`,
tabla a 21 bits en `+16` y T en `0x1000`) lleva las tablas del catálogo, y el paquete de 21 bits ida y vuelta es
exacto; y el JSON dice lo que **no** modela y trae los sha256 y el ΔE.

La de punta a punta es **opt-in** por variable de entorno `A6000_FOTO_FILM_EMU`: una **ruta** usa esa sesión ya viva
(`A6000_FOTO_FILM_EMU=/ruta/sesion`, lo que se midió el 11-12-2026 con la NAND sellada del CFW con OF) y `1` arranca
una desde el paquete con `arranca_paquete.py` bajo `flock /tmp/emu.lock` — vía que ese día se quedó en `stage 1
(loader)` (D-35) y por eso no publica el blob: si no llega, la prueba lo dice y se omite.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts/emu_pruebas"), str(RAIZ / "scripts/lut"), str(RAIZ / "scripts"),
                str(RAIZ / "scripts/emu"), str(RAIZ / "scripts/gui"), str(RAIZ / "scripts/gui/isp")]

import foto_film as F
import tabla_hw

NPZ = RAIZ / "analysis/lut/g97/looks.npz"
sin_npz = pytest.mark.skipif(not NPZ.is_file(), reason="falta analysis/lut/g97/looks.npz (dato del catálogo)")
PY = sys.executable


def escena(lado: int = 96) -> np.ndarray:
    """Escena sintética con color: rampa de grises, tres parches saturados y un degradado de croma (barata y repetible)."""
    g = np.linspace(0, 1, lado)
    x = np.stack(np.meshgrid(g, g, indexing="ij"), -1)
    x = np.repeat(x[..., :1], 3, -1)
    x[: lado // 3, : lado // 3] = (0.85, 0.15, 0.12)
    x[: lado // 3, -lado // 3:] = (0.10, 0.55, 0.80)
    x[-lado // 3:, : lado // 3] = (0.20, 0.70, 0.25)
    x[-lado // 3:, -lado // 3:] = (0.90, 0.85, 0.20)
    return np.clip(x, 0, 1)


def looks() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(q de un look con T, q de otro, T del primero) del catálogo."""
    z = np.load(NPZ, allow_pickle=True)
    i = [str(v) for v in z["ids"]].index("kodak_ektachrome_100")
    j = [str(v) for v in z["ids"]].index("fujifilm_velvia_100")
    return z["q"][i].astype(np.int8), z["q"][j].astype(np.int8), z["T"][i].astype(float)


# ---------- Off y rango ----------
def test_off_devuelve_la_entrada_sin_tocar() -> None:
    """Sin look (Off) no se aplica ni la gamma: el JPEG del emulador ya sale así."""
    x8 = (escena() * 255 + 0.5).astype(np.uint8)
    assert np.array_equal(F.aplica_isp(x8), x8 / 255)                    # en coma flotante, exacto
    assert np.array_equal(F.a_bytes(F.aplica_isp(x8)), x8)               # y de vuelta a bytes, idéntico
    assert np.array_equal(F.aplica_isp(x8, T=None, lut=None), F.aplica_isp(x8))


def test_monotonia_y_rango_de_las_etapas() -> None:
    """La gamma y la T son monótonas (0→0, 1→1 en la gamma) y la cadena entera se queda en 0…1."""
    curva = F.gamma_curva(F.GAMMA_96)
    assert curva.shape == (2048,) and np.all(np.diff(curva) >= 0)
    rampa = np.linspace(0, 1, 2048)[:, None].repeat(3, 1)
    g = F.aplica_gamma(rampa, curva)
    assert np.all(np.diff(g[:, 0]) >= 0) and abs(g[0, 0]) < 1e-12 and abs(g[-1, 0] - 1) < 1e-12
    _, _, T = looks()
    t = F.aplica_t(rampa, T)
    assert np.all(np.diff(t[:, 0]) >= 0) and 0 <= t.min() and t.max() <= 1
    q, _, T = looks()
    y = F.aplica_isp(escena(), gamma=F.GAMMA_96, T=T, lut=q)
    assert y.dtype == np.float64 and 0 <= y.min() and y.max() <= 1 and y.shape == (96, 96, 3)


# ---------- gamma = la del firmware ----------
def test_la_gamma_sola_reproduce_tabla_hw_curva_2048() -> None:
    """Aplicar solo la gamma a una rampa de 2048 puntos tiene que devolver la curva del firmware, punto por punto."""
    curva = tabla_hw.curva_2048(list(F.GAMMA_96))
    assert np.allclose(F.gamma_curva(F.GAMMA_96), curva)
    assert np.allclose(F.aplica_gamma(np.linspace(0, 1, 2048), curva), curva, atol=1e-12)
    _, _, T = looks()
    solo_gamma = F.aplica_isp(escena(), T=None, lut=None)                # Off: sin gamma, tal cual
    con_gamma = F.aplica_isp(escena(), T=None, lut=None, gamma=F.GAMMA_96)
    assert np.array_equal(solo_gamma, con_gamma)                         # Off manda: la gamma no entra sola
    rampa = np.linspace(0, 1, 64)[:, None].repeat(3, 1)
    assert not np.allclose(F.aplica_isp(rampa, T=T), F.aplica_isp(rampa, T=T, gamma=None))   # con look, la gamma está


def test_las_96_palabras_son_las_medidas() -> None:
    """Las tres copias de la tabla del firmware (`foto_film`, `audita_camara`, `test_parche_213_poke`) son la misma."""
    assert len(F.GAMMA_96) == 96 and F.GAMMA_96[0] == 10 and F.GAMMA_96[-1] == 1023
    assert all(b >= a for a, b in zip(F.GAMMA_96, F.GAMMA_96[1:]))
    spec = importlib.util.spec_from_file_location("_p213", RAIZ / "tests/emu/test_parche_213_poke.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert tuple(m.GAMMA_MEDIDO) == F.GAMMA_96
    import audita_camara as A
    assert tuple(A.GAMMA_96) == F.GAMMA_96


# ---------- el look manda ----------
@sin_npz
def test_dos_looks_dan_fotos_distintas() -> None:
    """La salida depende del look: dos looks del catálogo, el mismo origen, fotos distintas y ΔE > 0."""
    q1, q2, T = looks()
    x = escena()
    a = F.aplica_isp(x, T=T, lut=q1)
    b = F.aplica_isp(x, T=T, lut=q2)
    de = F.de_entre(F.a_bytes(a), F.a_bytes(b))
    assert not np.array_equal(F.a_bytes(a), F.a_bytes(b))
    assert de["de_medio"] > 0.5 and de["de_max"] > 1 and de["identicas"] is False
    assert np.array_equal(a, F.aplica_isp(x, T=T, lut=q1))               # y la misma entrada da la misma foto


@sin_npz
def test_el_orden_de_las_etapas_importa() -> None:
    """T antes de la LUT no es lo mismo que la LUT antes de T: si se cambia el orden, la foto cambia."""
    q, _, T = looks()
    x = escena()
    bien = F.aplica_isp(x, gamma=F.GAMMA_96, T=T, lut=q)
    mal = np.clip(F.aplica_lut(F.aplica_isp(x, gamma=F.GAMMA_96), q), 0, 1)
    mal = np.clip(F.aplica_t(mal, T), 0, 1)
    de = F.de_entre(F.a_bytes(bien), F.a_bytes(mal))
    assert float(np.abs(bien - mal).max()) > 0.01
    assert de["de_medio"] > 0.5


# ---------- las tablas del invitado ----------
@sin_npz
def test_el_blob_del_invitado_lleva_las_tablas_del_catalogo() -> None:
    """`tablas_de_blob` (21 bits en +16, T en 0x1000) devuelve exactamente el q y la T del `looks.npz`."""
    import film_userland as FU
    z = np.load(NPZ, allow_pickle=True)
    pos = {str(v): k for k, v in enumerate(z["ids"])}
    orden = FU.orden()
    for n in (1, 41):
        blob = FU.blob_esperado(n, NPZ)
        t = F.tablas_de_blob(blob)
        k = pos[orden[n - 1]]
        assert np.array_equal(np.asarray(t["lut"], np.int8), z["q"][k].astype(np.int8))
        assert t["T"] is not None and np.array_equal(np.round(t["T"]), z["T"][k])
        assert t["look"] == n and t["sha256_blob"] == hashlib.sha256(blob).hexdigest()


def test_el_paquete_de_21_bits_va_y_vuelve() -> None:
    """`desempaqueta_21` es la inversa exacta de `avcam_dinamico.empaqueta_21` (s7 de −64…63, ida y vuelta)."""
    import struct

    import avcam_dinamico as D
    import cube_a6000 as C
    rng = np.random.default_rng(45)
    q = rng.integers(-64, 64, (F.N_LUT, 3)).astype(np.int8)
    q[0] = (-64, 63, 0)
    img = C.BIN.read_bytes()
    perm = list(struct.unpack_from("<405H", img, C.PERM - C.BASE))
    empaquetada = D.empaqueta_21(C.empaqueta_hw(q, img), perm)
    assert len(empaquetada) == F.TAM_LUT_21
    assert np.array_equal(F.desempaqueta_21(empaquetada), q)


# ---------- las fotos y el JSON (sin QEMU) ----------
@sin_npz
def test_las_dos_fotos_y_el_json_se_escriben(tmp_path: Path) -> None:
    """El camino del guion completo con las tablas del catálogo: dos JPEG, sha256 de entrada y salida, ΔE y `no_modela`."""
    origen = tmp_path / "escena.png"
    from PIL import Image
    Image.fromarray(F.a_bytes(escena(120))).save(origen)
    out = F.fotos(tmp_path / "fotos", [1, 4], origen=origen, npz=NPZ)
    (tmp_path / "fotos/foto-film.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    j = json.loads((tmp_path / "fotos/foto-film.json").read_text())
    assert len(j["fotos"]) == 2 and len(j["de"]) == 1
    assert all(f["sha256_entrada"] and f["sha256_salida"] and f["sha256_jpeg"] for f in j["fotos"])
    assert j["fotos"][0]["sha256_salida"] != j["fotos"][1]["sha256_salida"]
    assert j["de"][0]["de_medio"] > 0 and j["de"][0]["identicas"] is False
    assert j["orden"] == ["gamma", "curva T", "LUT 5×9×9"] and j["es_una_cota"]
    texto = " ".join(j["no_modela"])
    for trozo in ("matriz de color", "D-43g", "grano", "DRO", "viñeta", "NR"):
        assert trozo in texto
    assert (tmp_path / "fotos/01_kodak_ektachrome_100.jpg").is_file()


# ---------- punta a punta (opt-in, con QEMU) ----------
@pytest.mark.skipif(not os.environ.get("A6000_FOTO_FILM_EMU"),
                    reason="punta a punta: A6000_FOTO_FILM_EMU=1 (arranca la sesión) o A6000_FOTO_FILM_EMU=<sesión viva>")
def test_punta_a_punta_dos_looks_en_la_sesion(tmp_path: Path) -> None:
    """La sesión del emulador con el CFW que lleva OF: dos looks por la lista única y dos fotos distintas.

    Con una ruta (`A6000_FOTO_FILM_EMU=/ruta/sesion`) usa esa sesión ya viva y **no** la para: es la vía que se midió
    el 11-12-2026 (`build/d45/of-e2e`, NAND sellada del CFW con OF). Con `1` arranca una desde el paquete bajo
    `flock /tmp/emu.lock` y la para; si el arranque se queda en `stage 1 (loader)` (D-35), la prueba se omite.
    """
    v = os.environ["A6000_FOTO_FILM_EMU"]
    seg = Path(v) if v not in {"1", "sí", "si", "yes"} else None
    if seg is not None:                                   # sesión ya arrancada por quien lanzó la prueba
        sesion, looks_n = seg, [1, 42]
    else:
        sesion = tmp_path / "sesion"
        paquete = RAIZ / "build/cfw-of/film-of/pkg-4.35"
        if not paquete.is_dir():
            pytest.skip(f"falta el paquete con OF ({paquete})")
        npz = RAIZ / "analysis/lut/of6k/looks-todos.npz"
        entorno = dict(os.environ, A6000_FILM_OF=str(RAIZ / "analysis/lut/of6k/catalogo.json"),
                       SENSOR=str(RAIZ / "analysis/camera-dumps/20261026-235154-T025-barrido-velocidades/1_250.jpg"))
        orden = ["flock", "/tmp/emu.lock", "sh", str(RAIZ / "scripts/agent/pesado.sh"), "-m", "5G", PY,
                 str(RAIZ / "scripts/emu_pruebas/arranca_paquete.py"), str(paquete), str(sesion),
                 "--looks", str(npz), "--json", str(sesion / "arranca_paquete.json")]
        r = subprocess.run(orden, check=False, cwd=RAIZ, env=entorno, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0:                           # el arranque desde el paquete puede quedarse en stage 1 (D-35)
            pytest.skip(f"arranca_paquete.py no llegó a la cámara viva: {r.stderr[-400:]}")
        looks_n = [1, 42]
    orden = [PY, str(RAIZ / "scripts/emu_pruebas/foto_film.py"), "--sesion", str(sesion),
             "--looks", ",".join(str(n) for n in looks_n), "--npz", str(RAIZ / "analysis/lut/of6k/looks-todos.npz")]
    try:
        r = subprocess.run(orden, check=False, cwd=RAIZ, env=dict(os.environ), capture_output=True, text=True, timeout=1800)
        assert r.returncode == 0, r.stderr[-2000:]
        j = json.loads((sesion / "foto-film/foto-film.json").read_text())
        assert [f["look_n"] for f in j["fotos"]] == looks_n
        assert j["fotos"][0]["sha256_jpeg"] != j["fotos"][1]["sha256_jpeg"]
        assert j["de"][0]["de_medio"] > 0 and j["de"][0]["identicas"] is False
        assert all(f["tabla"]["procedencia"].startswith("invitado") for f in j["fotos"])
        assert j["es_una_cota"] and "D-43g" in " ".join(j["no_modela"])
    finally:
        if seg is None:                                   # la sesión la arrancó esta prueba: se para
            import api
            try:
                api.cliente(str(sesion / "api.sock"), {"cmd": "parar"}, tope=120)
            except OSError:
                pass
