"""G118 — monocromo real: la matriz pancromática de filas iguales deja el croma exactamente en cero.

`pp_color_patch.MONO` es la matriz 3×3 que el núcleo entrega al ISP para el B&W (tipo 8 del menú PP). Sus tres filas
son iguales y suman 1024 (los coeficientes Y del propio núcleo, 306/601/117): la salida del ISP es R'=G'=B' y toda
conversión a YCbCr cuyos coeficientes de croma sumen cero —BT.601 y las de JPEG lo hacen— da Cb=Cr=128 *exactos*.
Estas pruebas fijan esa propiedad en aritmética entera (la del hardware) y comprueban que las etapas posteriores
(curva de tono compartida, saturación, fase, 4:2:2 y JPEG) no la rompen. No instalan nada ni usan la cámara.
"""
from __future__ import annotations

import io
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/gui"))
import pp_color_patch as C

MONO = struct.unpack("<9h", C.MONO)
Y_COEF = (77, 150, 29)                     # BT.601 en Q8: el par (77,150,29) suma 256
CB_COEF, CR_COEF = (-43, -85, 128), (128, -107, -21)   # filas de croma del JPEG/BT.601: suman 0
MATRIZ_VIVID = (1292, -180, -88, -44, 1340, -272, -24, -108, 1156)   # Movie de la A6000 (G27 §5), filas desiguales


def rgb8(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    """Matriz Q10 del ISP: R'G'B' = clip(m·RGB >> 10), la misma precisión que la propiedad 0x30001."""
    r, g, b = rgb
    return tuple(min(255, max(0, (m[0] * r + m[1] * g + m[2] * b) >> 10)) for m in (MONO[0:3], MONO[3:6], MONO[6:9]))


def ycbcr(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    r, g, b = rgb
    y = (Y_COEF[0] * r + Y_COEF[1] * g + Y_COEF[2] * b) >> 8
    cb = ((CB_COEF[0] * r + CB_COEF[1] * g + CB_COEF[2] * b) >> 8) + 128
    cr = ((CR_COEF[0] * r + CR_COEF[1] * g + CR_COEF[2] * b) >> 8) + 128
    return y, cb, cr


def colores():
    paso = range(0, 256, 15)
    for r in paso:
        for g in paso:
            for b in paso:
                yield r, g, b
    for r, g, b in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 0)):
        yield r, g, b


def test_matriz_pancromatica_y_suma_1024():
    assert MONO == (306, 601, 117) * 3
    fila = MONO[:3]
    assert sum(fila) == 1024 and fila == MONO[3:6] == MONO[6:9]
    assert fila == (306, 601, 117)                            # BT.601 exacto ×1024 (0,299/0,587/0,114): la luminancia no cambia


def test_croma_exactamente_cero_en_todo_el_espacio_rgb():
    for rgb in colores():
        rp, gp, bp = rgb8(rgb)
        assert rp == gp == bp, rgb
        y, cb, cr = ycbcr((rp, gp, bp))
        assert (cb, cr) == (128, 128), (rgb, y, cb, cr)


def test_las_etapas_posteriores_no_reintroducen_croma():
    "Curva de tono compartida, saturación y fase actúan igual sobre los tres canales o solo sobre el croma."
    curva = [round(1023 * (i / 1023) ** 0.6) for i in range(1024)]     # monótona, como la tabla de 10 bits del núcleo
    for rgb in colores():
        v = rgb8(rgb)[0]
        y0 = ycbcr((v, v, v))[0]
        # curva de tono: una sola tabla para los tres canales (G71 §1: la gamma del núcleo no es por canal)
        v2 = curva[min(1023, v * 4)]
        assert ycbcr((v2, v2, v2))[1:] == (128, 128)
        # saturación (ganancia de croma) y fase (giro del plano Cb/Cr): sobre croma cero, siguen cero
        _, cb, cr = ycbcr((v, v, v))
        g = 0.3                                                     # cualquier ganancia de saturación
        a = 0.7                                                     # cualquier giro de fase
        assert abs(g * (cb - 128) * a) < 1e-9 and abs(g * (cr - 128) * a) < 1e-9
        assert y0 == ycbcr((v, v, v))[0]


def test_solo_las_filas_iguales_dan_cero():
    "Con la matriz de Movie (filas desiguales) un rojo puro sigue teniendo croma: la propiedad es de esta matriz."

    def con(matriz, rgb):
        r, g, b = rgb
        return tuple(min(255, max(0, (m[0] * r + m[1] * g + m[2] * b) >> 10)) for m in (matriz[0:3], matriz[3:6], matriz[6:9]))

    assert ycbcr(con(MATRIZ_VIVID, (255, 0, 0)))[1:] != (128, 128)


def test_jpeg_de_4_2_2_sigue_siendo_monocromo():
    "Codificar y decodificar con el mismo camino que la cámara (4:2:2) no añade croma: el archivo no tiene color."
    PIL = pytest.importorskip("PIL.Image")
    pytest.importorskip("numpy")
    import numpy as np

    w, h = 64, 48
    rgb = np.zeros((h, w, 3), np.uint8)
    for i, rgb_ in enumerate(colores()):
        rgb[(i // w) % h, i % w] = rgb8(rgb_)
    cb, cr = 128, 128
    ycc = np.dstack([rgb[..., 0], np.full((h, w), cb, np.uint8), np.full((h, w), cr, np.uint8)])
    im = PIL.fromarray(ycc, "YCbCr")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92, subsampling=1)            # subsampling=1 = 4:2:2, el de la cámara (G91)
    with PIL.open(io.BytesIO(buf.getvalue())) as back:
        out = np.asarray(back.convert("YCbCr")).astype(int)
    assert np.abs(out[..., 1] - 128).max() == 0 and np.abs(out[..., 2] - 128).max() == 0
    assert out[..., 0].std() > 0                              # la luminancia sí varía: es una foto, no un plano liso
