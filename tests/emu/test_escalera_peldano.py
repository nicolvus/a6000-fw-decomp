"""EMU-434-FALLOS / E1 — la tabla de peldaños de la escalera BIS no se puede desviar.

Por qué existe: E1 (la escalera se repite en cada arranque) se decide **solo** por dos datos, y el
emulador los modela en un Loader3 sustituto escrito a mano. Si alguien cambia la tabla del sustituto,
o si el Loader3 real no dice lo que creemos, la reproducción deja de predecir la cámara y nadie se
entera. Estas pruebas fijan las dos orillas, sin QEMU (milisegundos):

1. **Loader3 real** (`bootloader.bin` del volcado del actualizador): las cuatro firmas que decide
   están en `0xc01f2db4` (`invl`, `prof`, `WBI1`, `WBI0`) y `chk_ssboot` (`0xc01f281e`) consulta la
   propiedad `0x00510027` (literal `0x00510018` + `0xf`).
2. **Loader3 sustituto** (`scripts/emu/maquina/01-loader3-escalera-wbi.patch`, `loader.sh`): `invl` y
   `prof` → modo `0c` (BIS), `WBI0`/`WBI1` → modo `0b`, y lee la misma propiedad con `-bkget`.
3. La tabla de peldaños de `scripts/emu_pruebas/barrido_escalera.py` es la de
   `scripts/cam/reinicia_escalera.py` (firma + vector `+0x0C`).
4. El lector del log nombra el peldaño por el vector de la cabecera; con la RAM perdida, por la firma
   (el vector que imprime entonces es el del aparcado del modelo, no el de la cabecera).

El binario del actualizador no se versiona: si no está, las pruebas que lo leen se saltan.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
VECINO = Path.home() / "Documents/a6000/sony-a6000-electronic-shutter"
LOADER3 = RAIZ / "analysis/camera-dumps/updater-20261020-175427/bootloader.bin"
LOADER3_VECINO = VECINO / "analysis/camera-dumps/updater-20261020-175427/bootloader.bin"
# VA = offset − 0x22800 + 0xc01f0000 (informe film-pb-1-wbi-horneado-auditoria-20261129 §2)
BASE = 0xc01cd800


def _loader3() -> bytes:
    for p in (LOADER3, LOADER3_VECINO):
        if p.is_file():
            return p.read_bytes()
    pytest.skip("falta bootloader.bin (volcado no versionado)")


def _va(datos: bytes, va: int, n: int) -> bytes:
    return datos[va - BASE: va - BASE + n]


def test_firmas_de_loader3() -> None:
    """Las cuatro firmas que Loader3 compara, en el orden en que las referencia el código."""
    datos = _loader3()
    assert _va(datos, 0xC01F2DB4, 16) == b"invl\0\0\0\0prof\0\0\0\0"
    assert _va(datos, 0xC01F2DC4, 8) == b"WBI1\0\0\0\0"
    assert _va(datos, 0xC01F2DCC, 4) == b"WBI0"
    # `chk_ssboot` (0xc01f281e) lee un literal y le suma 0xf: 0x00510018 + 0xf = 0x00510027
    assert int.from_bytes(_va(datos, 0xC01F2888, 4), "little") == 0x00510018
    # y las tres funciones de firma son `cmp` con esos literales (0xc01f2b84 / 2ba6 / 2be6)
    for va in (0xC01F2B84, 0xC01F2BA6, 0xC01F2BE6):
        assert _va(datos, va, 2)[0] in (0x00, 0x1A, 0x10, 0xE8, 0x05, 0x03), hex(va)


def test_sustituto_elige_modo_por_firma_y_propiedad() -> None:
    """El `loader.sh` del modelo tiene que conservar la tabla de Loader3 (modo 12 / modo 11)."""
    parche = (RAIZ / "scripts/emu/maquina/01-loader3-escalera-wbi.patch").read_text(errors="replace")
    assert "-bkget 0x00510027" in parche
    m = re.search(r"case \"\$WBI\" in\n(.*?)\+esac", parche, re.DOTALL)
    assert m, "el parche ya no trae el `case` de la firma"
    cuerpo = m.group(1)
    assert re.search(r"invl\).*MODE=0c", cuerpo)
    assert re.search(r"prof\).*MODE=0c; RESUME=1", cuerpo)
    assert re.search(r"WBI0\|WBI1\) MODE=0b; RESUME=1", cuerpo)


def test_peldanos_de_barrido_son_los_de_reinicia_escalera() -> None:
    """La tabla del barrido y la del script de recuperación no pueden separarse."""
    sys_path = RAIZ / "scripts/emu_pruebas"
    assert sys_path.is_dir()
    import sys

    sys.path.insert(0, str(sys_path))
    try:
        import barrido_escalera as B
    finally:
        sys.path.remove(str(sys_path))
    reinicia = (RAIZ / "scripts/cam/reinicia_escalera.py").read_text(errors="replace").lower()
    for firma, vector in B.PELDANOS:
        # `reinicia_escalera.ESTADOS` indexa `invl` con `None`: con esa firma no se reanuda nada
        esperado = '(b"invl", none)' if firma == b"invl" else f'(b"{firma.decode()}", {vector:#010x})'
        assert esperado.lower() in reinicia, firma


def test_lector_del_log_nombra_el_peldano() -> None:
    """Con RAM retenida manda el vector de la cabecera; con RAM perdida, la firma."""
    import sys

    sys.path.insert(0, str(RAIZ / "scripts/emu_pruebas"))
    try:
        import barrido_escalera as B
    finally:
        sys.path.remove(str(RAIZ / "scripts/emu_pruebas"))
    kept = ("qemu-a6000-audit: info: sony-a6000: LD3: Load Image prof MODE#12 (RMEM kept): "
            "1370 sections, 0x9963000 bytes, resume vector 0x800523a4")
    assert B.peldano(kept)["vector"] == "0x800523a4"
    assert "paso 0" in B.peldano(kept)["peldano"]
    lost = kept.replace("(RMEM kept)", "(RMEM lost)").replace("0x800523a4", "0x80026800")
    assert "aparca" in B.peldano(lost)["peldano"]
    assert B.peldano("sin LD3")["firma"] is None
