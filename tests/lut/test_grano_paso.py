"""G125 — contrato del grano interno en la cueva de Film: `film_patch.grano_paso` y la rutina `grano`.

Fija tres cosas, que es lo que necesita el agente que enganche el grano en el bucle de tono:

1. **El binario de siempre no cambia**: `film_patch.codigo()` (sin `grano=True`) da el mismo sha256 que
   antes de este contrato, así que el paquete del 4.28 y su `verificacion.json` siguen valiendo.
2. **La rutina se añade detrás**: `codigo(grano=True)` conserva el prefijo byte a byte (las entradas
   `lut0`, `lut1`, `maquina` y `curva` no se mueven) y expone `ent["grano"]` dentro de `ZONA_G18`.
3. **Modelo y máquina coinciden**: la rutina compilada, ejecutada en Unicorn, da el mismo píxel que
   `grano_paso` para la misma entrada, y con intensidad 0 no toca ni un byte (no-op exacto, por sha256).
"""
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/gui"), str(ROOT / "scripts/lut")]

#: sha256 de `film_patch.codigo()[0]`: el código de la cueva tal como estaba antes del grano.
SHA_CUEVA = "39979e808ab97e51e5ed8aec7e921059a363cf290c19a855490e94f28ce0b3d3"
#: Amplitud máxima del grano (LSB), la que documenta `film_patch.GRANO_MAX`.
GRANO_MAX = 26


@pytest.fixture(scope="module")
def F():
    """`film_patch` (el ciclo avcam_dinamico ↔ min_ss_patch se rompe importando antes `cfw_ajustes`)."""
    import cfw_ajustes  # noqa: F401
    import film_patch

    return film_patch


def sha(pxs) -> str:
    return hashlib.sha256(bytes(v for p in pxs for v in p)).hexdigest()


def test_binario_sin_grano_no_cambia(F):
    c, ent = F.codigo()
    assert hashlib.sha256(c).hexdigest() == SHA_CUEVA
    assert "grano" not in ent


def test_la_rutina_se_anade_detras_sin_mover_las_entradas(F):
    c0, e0 = F.codigo()
    c1, e1 = F.codigo(grano=True)
    assert c1.startswith(c0), "la cueva de siempre tiene que quedar como prefijo intacto"
    assert len(c1) > len(c0)
    for k in ("lut0", "lut1", "maquina", "curva"):
        assert e0[k] == e1[k], f"{k} no puede moverse"
    assert e1["grano"] >= F.CODIGO + len(c0) - 4
    assert e1["grano"] < F.D.ZONA_G18[1], "la rutina tiene que caber en ZONA_G18"


def test_intensidad_sale_del_blob(F):
    for valor, esperado in ((0, 0), (20, 20), (50, 50), (100, 100), (255, 100)):
        blob = bytearray(64)
        blob[F.GRANO_BLOB] = valor
        assert F.grano_intensidad(bytes(blob)) == esperado
    assert F.grano_intensidad(b"") == 0, "sin blob no hay grano"


def test_intensidad_cero_es_noop_por_sha256(F):
    pxs = [(r, g, b) for r in range(0, 256, 9) for g in range(0, 256, 37) for b in (0, 64, 128, 200, 255)]
    fuera = [F.grano_paso({"x": i % 640, "y": i // 640, "intensidad": 0}, p) for i, p in enumerate(pxs)]
    assert sha(fuera) == sha(pxs)
    # y con el blob a 0 (la ruta real: Films deja blob[10] a cero cuando el grano está en Off)
    blob = bytearray(64)
    assert all(F.grano_paso({"x": 3, "y": 9, "intensidad": F.grano_intensidad(bytes(blob))}, p) == p
               for p in pxs[:64])


def test_misma_delta_en_rgb_y_croma_intacto(F):
    """El grano es ruido sobre Y: la misma delta a R, G y B ⇒ `R−G` y `G−B` no cambian."""
    pxs = [(60 + (i * 7) % 120, 70 + (i * 11) % 110, 80 + (i * 13) % 90) for i in range(500)]
    movidos, deltas = 0, set()
    for i, px in enumerate(pxs):
        for intensidad in (20, 50, 100):
            r, g, b = F.grano_paso({"x": i, "y": i // 29, "intensidad": intensidad}, px)
            assert (r - px[0]) == (g - px[1]) == (b - px[2]), "la delta tiene que ser la misma en RGB"
            assert abs(r - px[0]) <= GRANO_MAX
            assert (r - g) == (px[0] - px[1]) and (g - b) == (px[1] - px[2]), "croma intacto"
            deltas.add(r - px[0])
            movidos += (r, g, b) != px
    assert len(deltas) > 3, "el patrón tiene que dar más de un valor de delta"
    assert movidos > len(pxs) * 3 * 0.6, "con intensidad > 0 tiene que mover la mayoría de los píxeles"


def test_rutina_compilada_igual_al_modelo(F):
    """Unicorn: la rutina de la cueva y el modelo de Python dan el mismo píxel (y 0 = no-op)."""
    from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
    from unicorn.arm_const import (
        UC_ARM_REG_LR,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_R3,
        UC_ARM_REG_SP,
    )

    c, ent = F.codigo(grano=True)
    base = F.CODIGO & ~0xFFF
    px_va, stack, fin = 0x30000000, 0x40000000, 0x50000000
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for a, s in ((base, 0x3000), (px_va, 0x1000), (stack, 0x10000), (fin, 0x1000)):
        mu.mem_map(a, s)
    mu.mem_write(F.CODIGO, c)

    casos = [(p, x, y, i)
             for i in (0, 20, 50, 100)
             for x, y in ((0, 0), (1, 0), (7, 13), (320, 240), (639, 479))
             for p in ((0, 0, 0), (255, 255, 255), (16, 128, 200), (128, 128, 128), (60, 70, 80))]
    for (r, g, b), x, y, i in casos:
        mu.mem_write(px_va, bytes((r, g, b)))
        mu.reg_write(UC_ARM_REG_R0, px_va)
        mu.reg_write(UC_ARM_REG_R1, x)
        mu.reg_write(UC_ARM_REG_R2, y)
        mu.reg_write(UC_ARM_REG_R3, i)
        mu.reg_write(UC_ARM_REG_SP, stack + 0x8000)
        mu.reg_write(UC_ARM_REG_LR, fin)
        mu.emu_start(ent["grano"] | 1, fin, count=5000)
        assert mu.reg_read(UC_ARM_REG_R0) == px_va, "la rutina devuelve el mismo puntero"
        assert tuple(mu.mem_read(px_va, 3)) == F.grano_paso({"x": x, "y": y, "intensidad": i}, (r, g, b)), (
            f"máquina y modelo difieren en px=({r},{g},{b}) x={x} y={y} i={i}")


def test_noop_de_la_rutina_compilada_por_sha256(F):
    """La rutina, con intensidad 0, deja un fotograma entero igual: mismo sha256 antes y después."""
    from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
    from unicorn.arm_const import (
        UC_ARM_REG_LR,
        UC_ARM_REG_R0,
        UC_ARM_REG_R1,
        UC_ARM_REG_R2,
        UC_ARM_REG_R3,
        UC_ARM_REG_SP,
    )

    c, ent = F.codigo(grano=True)
    base = F.CODIGO & ~0xFFF
    px_va, stack, fin = 0x30000000, 0x40000000, 0x50000000
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for a, s in ((base, 0x3000), (px_va, 0x10000), (stack, 0x10000), (fin, 0x1000)):
        mu.mem_map(a, s)
    mu.mem_write(F.CODIGO, c)
    ancho, alto = 64, 32
    foto = bytes(v for y in range(alto) for x in range(ancho)
                 for v in ((x * 4) % 256, (y * 8) % 256, ((x + y) * 2) % 256))
    mu.mem_write(px_va, foto)
    antes = hashlib.sha256(foto).hexdigest()
    for y in range(alto):
        for x in range(ancho):
            mu.reg_write(UC_ARM_REG_R0, px_va + 3 * (y * ancho + x))
            mu.reg_write(UC_ARM_REG_R1, x)
            mu.reg_write(UC_ARM_REG_R2, y)
            mu.reg_write(UC_ARM_REG_R3, 0)
            mu.reg_write(UC_ARM_REG_SP, stack + 0x8000)
            mu.reg_write(UC_ARM_REG_LR, fin)
            mu.emu_start(ent["grano"] | 1, fin, count=2000)
    assert hashlib.sha256(bytes(mu.mem_read(px_va, len(foto)))).hexdigest() == antes
