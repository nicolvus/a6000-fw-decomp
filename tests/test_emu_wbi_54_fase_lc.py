"""Tema 54 — la fase del LC respecto de `ACT_ALL` y el estado sellado que la separa (o no).

Comprueba, sobre ficheros del repo y sin QEMU:
  1. los anillos de la cámara: el `LC start.` de la 4.11 (su sello) va **antes** de `ACT_ALL`, y el de la
     4.19/4.20 (sello del PC) **después** (1 474-1 677 ms);
  2. los seis miembros del tar que difieren entre el 4.11 y el 4.20 (T53-3);
  3. el GIC `enable[5]` sellado (PA `0x80393F80`, palabra 5): `0xe0000403` en la cámara y `0xe0001c03` en el
     PC (bits 11/12 = NANDC 172 y LDEC 171);
  4. el carril ORIL de av-cam (`PA 0x834C0000`-`0x84141000`) **no está en ninguna** de las dos WBI.

Informe: `reports/emu-wbi-100/tema-54-fase-lc.md`. Todo sale de volcados y paquetes ya en disco.
"""
from __future__ import annotations

import importlib.util
import sys
import tarfile
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WBI_CAM = ROOT / "analysis/camera-dumps/20261128-411-wbi1"
TAR_411 = ROOT / "build/wbi_propio/candidato-bis-411/firmware.tar"
TAR_420 = ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/firmware.tar"
ANILLOS = {
    "4.11": ROOT / "analysis/camera-dumps/20261128-411-bis/bt-encendio.bin",
    "4.19": ROOT / "analysis/camera-dumps/20261130-419-reflash/lectura/0001-203730/bt.bin",
    "4.20": ROOT / "analysis/camera-dumps/20261130-420-instalacion/lectura/0001-211628/bt.bin",
}
CARRIL = (0x834C0000, 0x84141000)


def _extrae_hitos():
    """Carga `analysis/emu-wbi-100/tema-53/extrae_hitos.py` por ruta: es la única implementación del anillo."""
    ruta = ROOT / "analysis/emu-wbi-100/tema-53/extrae_hitos.py"
    spec = importlib.util.spec_from_file_location("extrae_hitos53", ruta)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _hitos(ruta: Path) -> dict[str, list[float]]:
    """`{hito: [ms, …]}` del ciclo que trae `ACT_ALL` (la reanudación BIS), con las marcas del anillo."""
    X = _extrae_hitos()
    _hdr, regs = X.registros(ruta)
    for ciclo in X.ciclos(regs):
        hs = X.hitos(ciclo)
        if hs.get("ACT_ALL") and hs.get("LC start"):
            return {k: [X.ms(t) for t, _txt in v] for k, v in hs.items()}
    raise AssertionError(f"{ruta.name}: ningún ciclo con ACT_ALL y LC start")


@pytest.mark.parametrize("version,ventana", [("4.11", (-1_000.0, -800.0)),
                                             ("4.19", (1_400.0, 1_700.0)),
                                             ("4.20", (1_400.0, 1_700.0))])
def test_fase_del_lc_respecto_de_act_all(version: str, ventana: tuple[float, float]) -> None:
    hitos = _hitos(ANILLOS[version])
    lc, act = hitos["LC start"][0], hitos["ACT_ALL"][0]
    assert ventana[0] <= lc - act <= ventana[1], f"{version}: LC-ACT_ALL = {lc - act:.3f} ms"
    # el factor 19 solo aparece en los sellados del PC, y 36 ms después de la LC
    if version == "4.11":
        assert not hitos.get("add_off_factor") and not hitos.get("SUS_ERROR")
    else:
        assert hitos.get("add_off_factor")
        primero = min(hitos["add_off_factor"])
        assert 30.0 <= primero - lc <= 45.0, f"{version}: 0x13 − LC = {primero - lc:.3f} ms"
        assert hitos.get("SUS_ERROR"), "la 4.19/4.20 termina en SUS_ERROR"


def test_los_seis_miembros_del_tar() -> None:
    """T53-3: el sellado del PC no lleva el mismo invitado (6 miembros del tar distintos)."""

    def miembros(p: Path) -> dict[str, tuple[int, str]]:
        out: dict[str, tuple[int, str]] = {}
        with tarfile.open(p) as t:
            for e in t.getmembers():
                if e.isfile():
                    f = t.extractfile(e)
                    assert f is not None
                    out[e.name] = (e.size, str(hash(f.read())))
        return out

    a, b = miembros(TAR_411), miembros(TAR_420)
    assert list(a) == list(b)
    distintos = sorted(n for n in a if a[n] != b[n])
    assert distintos == ["0640_darwin/darwin_core.bin", "0641_darwin_sum/darwin.sum",
                         "0700_part_image/dev/nflasha15", "0700_part_image/dev/nflasha3",
                         "0700_part_image/dev/nflasha5", "0701_part_image_sum/part_image.sum"], distintos
    # el kernel/initrd de `nflasha3` no cambia de tamaño; la WBI de la cámara es solo la cabecera `invl`
    assert a["0700_part_image/dev/nflasha5"][0] == 262144


@pytest.fixture(scope="module")
def secciones():
    """Secciones (PA, tamaño, bytes) de la WBI de la cámara y de la del paquete 4.20."""
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts/wbi")]
    import diff_ram as D  # type: ignore[import-not-found]

    with tempfile.TemporaryDirectory(dir=ROOT / "build") as t:
        tmp = Path(t)
        out = {}
        for et, spec in (("cam", WBI_CAM),
                         ("pc", ROOT / "build/wbi_propio/cfw-420-sellada-pc-a5/package-4.20/firmware_packed.dat")):
            datos, _ = D.carga(spec, tmp)
            out[et] = list(D.secciones(datos))
        return out


def test_gic_enable5_del_sellado(secciones) -> None:
    def palabra(secs, pa: int) -> int:
        for base, tam, c in secs:
            if base <= pa < base + tam:
                off = pa - base
                return int.from_bytes(c[off:off + 4], "little")
        raise AssertionError(f"{pa:#x} no está en la imagen")

    # `enable[5]` es la palabra 5 del bloque que dejó el GIC: 0xe0000403 (171/172 enmascaradas, cámara)
    # frente a 0xe0001c03 (en vuelo, PC). Lo mide el tema 45 y lo usa el parche 145.
    assert palabra(secciones["cam"], 0x80393F80 + 5 * 4) == 0xE0000403
    assert palabra(secciones["pc"], 0x80393F80 + 5 * 4) == 0xE0001C03


def test_el_carril_de_av_cam_no_se_sella(secciones) -> None:
    for et, secs in secciones.items():
        for base, tam, _c in secs:
            assert not (base < CARRIL[1] and CARRIL[0] < base + tam), f"{et}: sección {base:#x}+{tam:#x} pisa el carril"
        assert not any(base == 0x834C0000 for base, _t, _c in secs)
