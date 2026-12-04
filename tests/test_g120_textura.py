"""G120/FILM-3 — textura de película sobre el JPEG: equivalencia exacta entre la referencia numpy y el C que corre en cámara,
propiedades de cada etapa y post-proceso de un JPEG real de la cámara."""
import ctypes
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/lut"))
import textura as T

C = ROOT / "scripts/lut/userland/textura.c"
DUMP = sorted((ROOT / "analysis/camera-dumps").glob("*/*.jpg"))


class P(ctypes.Structure):
    _fields_ = [("grano", ctypes.c_int), ("halation", ctypes.c_int), ("bloom", ctypes.c_int), ("vineta", ctypes.c_int),
                ("semilla", ctypes.c_uint32), ("rapido", ctypes.c_int), ("grano_tam", ctypes.c_int), ("grano_modelo", ctypes.c_int)]


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    if not (shutil.which("clang") and C.exists()):
        pytest.skip("sin clang o sin textura.c")
    so = tmp_path_factory.mktemp("tx") / "libtx.so"
    r = subprocess.run(["clang", "-O2", "-shared", "-fPIC", "-I", str(C.parent), str(C), "-o", str(so)], check=False, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    lib = ctypes.CDLL(str(so))
    lib.textura_aplica.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(P)]
    return lib


def _en_c(lib, img: np.ndarray, *args) -> np.ndarray:
    a = np.ascontiguousarray(img).copy()
    h, w = a.shape[:2]
    p = P(*(tuple(args) + (0,) * (8 - len(args))))   # campos que faltan a cero: rápido, tamaño 1 y modelo `pelicula`
    lib.textura_aplica(a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)), w, h, 1 if a.ndim == 2 else a.shape[2], ctypes.byref(p))
    return a


def _en_py(img: np.ndarray, *args) -> np.ndarray:
    """Los mismos ocho campos de `textura_params`, en los nombres de `textura.aplica` (el modelo va por nombre)."""
    g, ha, bl, vi, se, _ra, tam, mo = tuple(args) + (0,) * (8 - len(args))
    return T.aplica(img, grano=g, halation=ha, bloom=bl, vineta=vi, semilla=se, tam=(tam or None),
                    modelo=("plano" if mo else "pelicula"))


@pytest.mark.parametrize("forma,params", [((37, 53, 3), (30, 60, 40, 30, 7)), ((64, 64, 3), (50, 0, 0, 0, 1)),
                                          ((40, 30, 3), (0, 0, 0, 60, 1)), ((21, 19), (30, 40, 20, 25, 3)),
                                          ((31, 47, 3), (100, 100, 100, 100, 12345)),
                                          ((64, 64, 3), (70, 0, 0, 0, 3, 0, 8)),        # modelo película con la escala gruesa
                                          ((48, 40, 3), (40, 0, 0, 0, 2, 0, 3)),        # tamaño de grano intermedio
                                          ((32, 32, 3), (60, 0, 0, 0, 1, 0, 1, 1)),     # modelo plano por el mismo camino
                                          ((32, 32, 3), (60, 0, 0, 0, 1, 1, 1, 1))])    # plano y rápido (tile ya preparado)
def test_la_referencia_numpy_y_el_c_dan_el_mismo_byte(lib, forma, params):
    """Una diferencia de un solo LSB entre las dos implementaciones sería un look distinto en cámara y en el PC."""
    rng = np.random.default_rng(3)
    img = rng.integers(0, 256, forma, dtype=np.uint8)
    img[: forma[0] // 4] = 250                                                    # luces para halation/bloom
    a, b = _en_c(lib, img, *params), _en_py(img, *params)
    assert a.dtype == b.dtype and a.shape == b.shape and np.array_equal(a, b)


def test_sin_parametros_la_imagen_no_se_toca():
    px = np.random.default_rng(5).integers(0, 256, (16, 16, 3), dtype=np.uint8)
    assert np.array_equal(T.aplica(px), px)


def test_el_grano_pesa_mas_en_los_medios_que_en_los_extremos():
    """Emulsión: sin grano en negro ni en blanco (amplitud ∝ l·(255−l)), máximo en medios tonos."""
    px = np.zeros((60, 60, 3), np.uint8)
    px[:20], px[20:40], px[40:] = 6, 128, 249
    out = T.aplica(px, grano=60).astype(int)
    d = (out - px.astype(int))[:, :, 0]
    s = [d[:20].std(), d[20:40].std(), d[40:].std()]
    assert s[1] > 4 * max(s[0], s[2]) and s[1] > 3 and max(s[0], s[2]) < 1
    assert np.array_equal(out[:, :, 0], out[:, :, 1]) and np.array_equal(out[:, :, 1], out[:, :, 2])   # sin croma
    assert np.array_equal(T.aplica(px, grano=60), T.aplica(px, grano=60))                             # reproducible


def test_halation_y_bloom_solo_salen_de_las_luces():
    px = np.zeros((80, 80, 3), np.uint8)
    px[:, :40], px[:, 40:] = 80, 230                                          # 230: sobre los dos umbrales y sin saturar
    for k, efecto in ((60, "halation"), (60, "bloom")):
        out = T.aplica(px, **{efecto: k}).astype(int)
        d = out - px.astype(int)
        assert d[:, 40:].mean() > 1 and d[:, :40].mean() < d[:, 40:].mean()      # la luz ilumina su entorno, no al revés
        assert d.min() >= 0
    calido = (T.aplica(px, halation=40).astype(int) - px)[:, 40:]
    assert calido[:, :, 0].mean() > calido[:, :, 1].mean() > calido[:, :, 2].mean()   # halation cálida


def test_la_vineta_cae_hacia_las_esquinas_y_respeta_el_centro():
    px = np.full((101, 101, 3), 200, np.uint8)
    out = T.aplica(px, vineta=60).astype(int)
    assert np.array_equal(out[50, 50], [200, 200, 200])
    assert out[0, 0, 0] < out[0, 50, 0] < out[50, 50, 0]
    assert out[0, 0, 0] >= 200 * (1 - 0.6)                                        # 60 % de caída en la esquina
    assert np.array_equal(out[:, :, 0], out[:, :, 2])


def test_presets_de_las_tres_familias_son_plausibles():
    assert set(T.PRESETS) == {"dia", "neg", "bn"}
    for p in T.PRESETS.values():
        assert len(p) == 4 and all(0 <= v <= 100 for v in p)
    assert T.PRESETS["bn"][0] > T.PRESETS["neg"][0] > T.PRESETS["dia"][0]         # el B/N es el de grano más grueso


@pytest.mark.skipif(not DUMP, reason="sin JPEG de la cámara")
def test_jpeg_real_de_la_camara_gana_textura_y_no_rompe_el_rango(tmp_path):
    """Post-proceso sobre un JPEG de la cámara: el grano crece, nada se sale de rango y el coste es de segundos, no de minutos."""
    from PIL import Image
    src = next((p for p in DUMP if p.stat().st_size > 0), None)
    assert src is not None
    try:
        im = Image.open(src)
        im.load()
    except OSError:
        pytest.skip(f"JPEG truncado: {src.name}")
    px = np.asarray(im.convert("RGB"))[::4, ::4]                                 # 4× menos para el test
    out = T.aplica(px, *T.PRESETS["bn"])
    assert out.dtype == np.uint8 and out.shape == px.shape
    ruido = lambda x: (x.astype(int) - x.mean(axis=2, keepdims=True).astype(int))[:, :, 0].std()
    assert (out.astype(int) - px.astype(int)).std() > 1
    assert 0 <= out.min() and out.max() <= 255
    assert ruido(out) > 0 and np.isfinite(ruido(out))
    Image.fromarray(out).save(tmp_path / "salida.jpg", quality=92)
    assert (tmp_path / "salida.jpg").stat().st_size > 0


def test_coste_por_megapixel_se_puede_medir():
    m = T.mide(240, 320)
    assert m["mp"] == pytest.approx(0.0768, abs=0.01) and 0 < m["s_por_mp"] < 60


def test_g121_techos_de_los_mecanismos_estan_medidos_y_son_coherentes():
    """G121: el informe compara los mecanismos con el mismo juez; si el ajuste óptimo de un mecanismo empeorase, la conclusión cambiaría."""
    import json
    d = json.loads((ROOT / "analysis/lut/g97/techo_mecanismos.json").read_text())
    assert len(d) == 15 and {"cfw_real", "lut5x9x9+curva", "cube33", "matriz3x3+curva", "wb+sat+curva", "curva"} <= set(next(iter(d.values())))
    m = {c: sum(v[c] for v in d.values()) / len(d) for c in next(iter(d.values()))}
    assert m["cfw_real"] < 0.8 and m["cfw_real"] >= 0.9 * m["lut5x9x9+curva"]        # el look real está en el techo de su vía
    assert m["cube33"] < 0.2 < m["matriz3x3+curva"] < m["wb+sat+curva"] < m["curva"] < 5.0


def test_g122_auditoria_de_la_cadena_es_coherente():
    """G122: la auditoría dice que el error viene de la rejilla y que el JPEG es el peaje de la vía software; si cambiara, la propuesta no valdría."""
    import json
    a = json.loads((ROOT / "analysis/lut/g97/auditoria_cadena.json").read_text())
    m = {c: sum(v[c] for v in a["looks"].values()) / len(a["looks"]) for c in next(iter(a["looks"].values()))}
    assert 0.4 < m["cadena_isp"] < 0.8 and m["cadena_isp"] > 3 * m["cube33"]        # la rejilla pesa, el cubo apenas
    assert 0.2 < m["bits8"] < 0.35 < a["jpeg"]["jpeg_q100"] < 0.8                    # 8 bits y recompresión son los suelos
    assert a["jpeg"]["jpeg_q95"] > a["jpeg"]["jpeg_q100"]
    dl = json.loads((ROOT / "analysis/lut/g97/doble_lut.json").read_text())
    media = lambda k: sum(v[k] for v in dl.values()) / len(dl)
    assert media("dos") < 0.8 * media("una") and media("dos_inf") <= media("dos")     # dos LUTs en serie mejoran


def test_g122_la_version_de_coste_minimo_da_lo_mismo(lib):
    """Todo en cámara y con el mínimo cálculo: grano y viñeta salen **idénticos** (el mosaico de 512 es el mismo patrón que usa la versión normal y la
    viñeta es separable), y el halo a 1/8 solo se desvía en una imagen realista (en alta frecuencia el muestreo 1/64 no puede seguir el detalle)."""
    yy, xx = np.mgrid[0:240, 0:320].astype(float)
    suave = np.clip(70 + 120 * (0.5 + 0.5 * np.sin(xx / 37)) * (0.6 + 0.4 * np.cos(yy / 53)), 0, 255).astype(np.uint8)
    img = np.stack([suave, (suave * 0.8).astype(np.uint8), (suave * 0.6).astype(np.uint8)], -1)
    img[40:90, 60:140] = 250                                   # una luz para la halation
    for args, tol in (((30, 0, 0, 0, 7), 0), ((0, 0, 0, 60, 7), 0), ((0, 60, 40, 0, 7), 8), ((30, 60, 40, 30, 7), 8)):
        a, b = _en_c(lib, img, *args), _en_c(lib, img, *args, 1)
        assert np.abs(a.astype(int) - b.astype(int)).max() <= tol, args
