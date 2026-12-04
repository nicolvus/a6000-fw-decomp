"""FILM-16 — el grano de Film tiene que parecerse al grano fotográfico, no a ruido blanco.

Tres propiedades medibles, las tres del modelo de grano de película (Selwyn; Newson et al., *Film grain synthesis for
AV1*, 2017 — ruido de banda limitada con la energía en las frecuencias bajas/medias):

1. **σ(l)**: el grano vive en los medios tonos y desaparece en sombras y luces (en la emulsión, σ depende de la
   exposición). El modelo anterior (`plano`) tenía forma parabólica pero no caía a cero en los extremos.
2. **Espectro de banda limitada**: la potencia cae con la frecuencia (los granos tienen tamaño y se agrupan), no es
   plana como el ruido blanco. Se mide la pendiente del espectro radial y el ancho de autocorrelación.
3. **Sin croma inventado**: el grano fotográfico es de luminancia; la misma Δ en R, G y B deja Cb y Cr intactos.

Las cifras de referencia están medidas con `scripts/lut/textura.py` (informe `reports/grano-f3-real-20261205.md`):
`pelicula` da pico 15,02 LSB, 0,11 en l=16/240, pendiente −3,31 (0,08-0,45) y −0,95 (0,02-0,12), ancho 2,0 px;
`plano` da 15,01, 0,25/0,21, pendiente 0,01/−0,03 y ancho 1,0 px. Los umbrales de abajo separan los dos modelos con
margen y siguen holgados respecto de la medida.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/lut")]
import textura as T


def _resto(modelo: str = "pelicula", grano: int = 100, n: int = 128, l: int = 128, tam=None) -> np.ndarray:
    """Δ aplicada por el grano a un plano de luma `l` (canal 0), como int64."""
    img = np.full((n, n, 3), l, np.uint8)
    return T.aplica(img, grano=grano, modelo=modelo, tam=tam)[:, :, 0].astype(np.int64) - l


def _sigma_l(modelo: str = "pelicula", grano: int = 100, n: int = 128, tam=None) -> dict:
    """σ del grano en cada nivel de luma, de 8 en 8 (32 planos de 128×128: rápido)."""
    return {l: float(_resto(modelo, grano, n, l, tam).std()) for l in range(0, 256, 8)}


def _pendiente(modelo: str = "pelicula", grano: int = 100, n: int = 512, f0: float = 0.08, f1: float = 0.45,
               tam=None) -> float:
    """Pendiente de log(PSD) frente a log(f) en el anillo f0…f1 cyc/px (ruido blanco → 0; película → negativa)."""
    y = _resto(modelo, grano, n, 128, tam).astype(float)
    F = np.abs(np.fft.fftshift(np.fft.fft2(y))) ** 2
    fy, fx = np.mgrid[-n // 2:n // 2, -n // 2:n // 2]
    fr = np.sqrt((fy / n) ** 2 + (fx / n) ** 2)
    bordes = np.linspace(0.02, 0.5, 25)
    fs = np.array([(bordes[i] + bordes[i + 1]) / 2 for i in range(len(bordes) - 1)])
    psd = np.array([F[(fr >= bordes[i]) & (fr < bordes[i + 1])].mean() for i in range(len(bordes) - 1)])
    m = (fs > f0) & (fs < f1)
    return float(np.polyfit(np.log(fs[m]), np.log(psd[m]), 1)[0])


def _ancho(modelo: str = "pelicula", grano: int = 100, n: int = 256, tam=None) -> float:
    """Distancia (px) a la que la autocorrelación cae a 1/2: el tamaño del grano."""
    y = _resto(modelo, grano, n, 128, tam).astype(float)
    y -= y.mean()
    ac = np.real(np.fft.ifft2(np.abs(np.fft.fft2(y)) ** 2))
    ac /= ac[0, 0]
    fila = ac[0, :n // 2]
    return float(np.argmax(fila < 0.5))


# ---------- 1. σ(l): curva con pico en medios tonos y caída en los extremos ----------

def test_la_sigma_del_grano_tiene_pico_en_medios_y_cae_en_los_extremos():
    """Pico ≈ GRANO_SIGMA (15 LSB a grano 100), meseta en medios y casi nada en sombras y luces."""
    s = _sigma_l()
    pico = max(s.values())
    assert pico == pytest.approx(T.GRANO_SIGMA, abs=1.5)
    for l in (96, 112, 128, 144, 160):
        assert s[l] >= 0.95 * pico, (l, s[l])
    for l in (16, 240):
        assert s[l] <= 0.15 * pico, (l, s[l])
    assert s[16] == pytest.approx(s[240], abs=0.5)          # curva simétrica: el negativo y el positivo pesan igual
    assert s[8] < s[32] < s[64] < s[96] <= pico             # monótona hasta la meseta


def test_el_modelo_plano_no_cumple_la_curva_de_pelicula():
    """La regresión tiene que **fallar** con el modelo antiguo: por eso existe (si no, no vigila nada)."""
    s = _sigma_l("plano")
    pico = max(s.values())
    fallos = [l for l in (16, 240) if s[l] > 0.15 * pico]
    assert fallos == [16, 240], s


# ---------- 2. tamaño y agrupamiento: ruido de banda limitada ----------

def test_el_espectro_es_de_banda_limitada_y_no_ruido_blanco():
    """Ley de Selwyn: la potencia cae con la frecuencia (baja frecuencia con grumos) y el grano mide ~2 px."""
    assert _pendiente() <= -2.0, "alta frecuencia plana: ruido blanco, no grano"
    assert _pendiente(f0=0.02, f1=0.12) <= -0.6, "sin energía en baja frecuencia: no hay grumos"
    assert 1.5 <= _ancho() <= 4.0, "un grano de 1 px es ruido del sensor, no de la emulsión"


def test_el_modelo_plano_es_ruido_blanco():
    assert abs(_pendiente("plano")) < 0.5 and abs(_pendiente("plano", f0=0.02, f1=0.12)) < 0.3
    assert _ancho("plano") == 1.0


def test_el_tamano_del_grano_es_un_parametro():
    """`tam` (difuminados del campo fino) agranda el grano y baja la frecuencia: ajustable por película."""
    anchos = [_ancho(tam=t) for t in (1, 2, 4)]
    pendientes = [_pendiente(tam=t) for t in (1, 2, 4)]
    assert anchos == sorted(anchos) and anchos[2] > anchos[0]
    assert pendientes == sorted(pendientes, reverse=True) and pendientes[2] < pendientes[0]


# ---------- 3. sin croma inventado ----------

def test_el_grano_es_solo_de_luminancia():
    """La misma Δ en los tres canales: Cb y Cr no cambian, y la alta frecuencia del croma es exactamente 0."""
    px = np.full((96, 96, 3), 118, np.uint8)
    px[:16] = 20
    px[80:] = 230
    out = T.aplica(px, grano=100).astype(np.int64)
    d = out - px.astype(np.int64)
    assert np.array_equal(d[:, :, 0], d[:, :, 1]) and np.array_equal(d[:, :, 1], d[:, :, 2])
    ycc = np.empty_like(d)
    ycc[:, :, 0] = (77 * d[:, :, 0] + 150 * d[:, :, 1] + 29 * d[:, :, 2]) >> 8
    ycc[:, :, 1] = d[:, :, 2] - ycc[:, :, 0]
    ycc[:, :, 2] = d[:, :, 0] - ycc[:, :, 0]
    alto = lambda a: float(np.abs(a - np.roll(a, 1, 0) - np.roll(a, 1, 1) + np.roll(np.roll(a, 1, 0), 1, 1)).mean())
    assert alto(ycc[:, :, 0]) > 1.0 and alto(ycc[:, :, 1]) == 0.0 and alto(ycc[:, :, 2]) == 0.0


# ---------- 4. sin grano, bytes de fábrica ----------

def test_con_grano_cero_no_se_toca_ni_un_byte():
    """Grano Off: la imagen sale como entró (el camino de la SD no puede dejar huella cuando no se pide)."""
    rng = np.random.default_rng(17)
    px = rng.integers(0, 256, (77, 123, 3), dtype=np.uint8)
    for modelo in ("pelicula", "plano"):
        assert np.array_equal(T.aplica(px, grano=0, modelo=modelo), px)
    assert np.array_equal(T.aplica(px, grano=0, halation=0, bloom=0, vineta=0), px)


# ---------- 5. foto real de la cámara ----------

DUMP = sorted((ROOT / "analysis/camera-dumps").glob("*/fotos/DSC03085.JPG")) or sorted((ROOT / "analysis/camera-dumps").glob("*/*.jpg"))


@pytest.mark.skipif(not DUMP, reason="sin JPEG de la cámara")
def test_la_foto_real_gana_grano_de_pelicula_sin_salirse_de_rango():
    """Sobre un JPEG real (4× reducido por coste): sube la σ del paso alto, no hay croma y nada se sale de 0…255."""
    from PIL import Image
    src = next((p for p in DUMP if p.stat().st_size > 0), None)
    assert src is not None
    try:
        im = Image.open(src)
        im.load()
    except OSError:
        pytest.skip(f"JPEG truncado: {src.name}")
    px = np.asarray(im.convert("RGB"))[::4, ::4]
    out = T.aplica(px, grano=100)
    d = out.astype(np.int64) - px.astype(np.int64)
    assert d[:, :, 0].std() > 3                                                  # el grano se ve
    assert out.min() >= 0 and out.max() <= 255
    hp = lambda a: np.abs(a - np.roll(a, 1, 0) - np.roll(a, 1, 1) + np.roll(np.roll(a, 1, 0), 1, 1))
    ycc = np.empty_like(d)
    ycc[:, :, 0] = (77 * d[:, :, 0] + 150 * d[:, :, 1] + 29 * d[:, :, 2]) >> 8
    ycc[:, :, 1] = d[:, :, 2] - ycc[:, :, 0]
    assert hp(ycc[:, :, 1]).mean() < 0.05 * hp(ycc[:, :, 0]).mean()              # croma intacto
    assert np.array_equal(T.aplica(px, grano=100), out)                          # reproducible
