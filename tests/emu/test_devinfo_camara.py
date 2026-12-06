"""El `devinfo` NAND del emulador tiene que ser el de la cámara, comprobado por bytes.

Origen: la misión «emulador byte a byte» pidió reconciliar los parches
`111-nand-devinfo-camara` y `112-nand-devinfo-escalera`. La verdad está en el volcado
genuino de la WBI 4.11 (`analysis/camera-dumps/20261128-411-wbi1`): sus 8 partes, que suman
los 60 MiB de `nflasha5`, llevan el bloque de 13 palabras en PA `0x4cff9f40` — el `.bss` de
`lld.ko` a `+0x9f40` — y **no** llevan en ninguna sección los valores que el emulador tenía
antes (0x800, 0x2e, 0xc350, 0, 4). Ver `docs/reports/emu-fidelidad.md` §2.1.

Estas pruebas no ejecutan QEMU: leen el parche aplicado (y, si está, el volcado) y comparan.
La que sí arranca la escalera hasta el sellado es `test_devinfo_escalera.py` (opt-in).
"""
from __future__ import annotations

import io
import re
import struct
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DEFECTO_VIEJO = "113-nand-devinfo-defecto-escalera.patch"
MAQUINA = RAIZ / "scripts/emu/maquina"
PARCHE = MAQUINA / "111-nand-devinfo-camara.patch"
ORDEN = MAQUINA / "orden.txt"

# Los 13 u32 medidos en la WBI 4.11 de la cámara (PA 0x4cff9f40) — ver docs/reports/emu-fidelidad.md §2.1.
CAMARA = (0x00000000, 0xC0000C00, 0x00000006, 0x00000001, 0x00001000,
          0x00000056, 0x00000005, 0x000186A0, 0x00000001, 0, 0, 0, 0x00000001)
# Valores que el emulador tenía antes del 111 y a los que volvía el 112: del emulador, no de la cámara.
VIEJOS = (0x00000000, 0xC0000C00, 0x00000006, 0x00000001, 0x00000800,
          0x0000002E, 0x00000005, 0x0000C350, 0, 0, 0, 0, 0x00000004)


def devinfo_del_parche(texto: str) -> tuple[int, ...]:
    """Las 13 palabras que el parche deja en el árbol (líneas `+` del array `nand_devinfo`)."""
    texto = "\n".join(ln for ln in texto.splitlines() if not ln.startswith("-"))
    m = re.search(r"uint32_t nand_devinfo\[13\] = \{(.*?)\};", texto, re.DOTALL)
    assert m, "el parche no declara nand_devinfo[13]"
    palabras = [int(x, 0) for x in re.findall(r"0x[0-9A-Fa-f]+|\b\d+\b", m.group(1))]
    assert len(palabras) == 13, palabras
    return tuple(palabras)


def test_el_parche_lleva_los_bytes_de_la_camara():
    assert devinfo_del_parche(PARCHE.read_text()) == CAMARA


def test_el_parche_no_repite_la_justificacion_refutada():
    """La palabra 4 es la cota de bloques por die, no el tamaño de página (tema-71 §6.3)."""
    texto = PARCHE.read_text()
    assert "contradicted this model's 4096 B page" not in texto
    assert "no section of" in texto and "0x4cff9f40" in texto


def test_el_revert_112_no_esta_en_la_pila():
    """112 devolvía los valores del emulador y atribuía la WBI de la cámara a esos bytes: falso."""
    assert not (MAQUINA / "112-nand-devinfo-escalera.patch").exists()
    assert "112-nand-devinfo-escalera.patch" not in ORDEN.read_text()


def test_la_palanca_de_biseccion_existe():
    """`A6K_DEVINFO` permite probar otro juego de palabras sin recompilar (bisecado del frío)."""
    texto = PARCHE.read_text()
    assert 'getenv("A6K_DEVINFO")' in texto


def test_la_pila_no_deja_el_devinfo_en_los_valores_viejos():
    """Ningún parche de la pila puede devolver el array a los valores del emulador.

    Única excepción, medida: `113-nand-devinfo-defecto-escalera.patch` (06-12-2026). Con los bytes de
    la cámara el invitado no arranca el CFW en este modelo (D-19: pide otro bloque físico en la
    segunda lectura de la tabla de particiones) y la imagen solo es coherente con las palabras viejas,
    así que el **defecto** vuelve a ellas mientras `111` conserva los bytes reales documentados y
    `A6K_DEVINFO` permite bisecar. La orden sigue en `orden.txt` (113 justo detrás de 111).
    """
    for nombre in ORDEN.read_text().splitlines():
        if not nombre or nombre.startswith("#"):
            continue
        ruta = MAQUINA / nombre
        assert ruta.exists(), nombre
        texto = ruta.read_text(errors="replace")
        if "nand_devinfo[13] = {" in texto and devinfo_del_parche(texto) == VIEJOS:
            assert nombre == DEFECTO_VIEJO, f"{nombre} devuelve el devinfo a los valores del emulador"


def _volcado_wbi(candidatos: list[Path]) -> bytes | None:
    for carpeta in candidatos:
        partes = sorted(carpeta.glob("part0*.bin")) if carpeta.is_dir() else []
        if len(partes) == 8:
            return b"".join(p.read_bytes() for p in partes)
    return None


def test_el_devinfo_se_rederiva_del_volcado_de_la_camara():
    """Comprobación cruzada contra el volcado (se salta si los `.bin` no están: no se versionan)."""
    casa = Path.home() / "Documents/a6000/sony-a6000-electronic-shutter"
    crudo = _volcado_wbi([RAIZ / "analysis/camera-dumps/20261128-411-wbi1",
                          casa / "analysis/camera-dumps/20261128-411-wbi1"])
    if crudo is None:
        pytest.skip("falta el volcado 20261128-411-wbi1/part0*.bin (no versionado)")
    sys.path.insert(0, str(RAIZ / "scripts/wbi"))
    import snapram  # type: ignore[import-not-found]

    fwtool = Path.home() / "Documents/a6000/sony-a6000-electronic-shutter/references/fwtool"
    if not (fwtool / "fwtool").is_dir():
        pytest.skip("falta references/fwtool (no versionado): no se puede descomprimir la WBI")
    sys.path.insert(0, str(fwtool))
    from fwtool.sony import wbi as _wbi  # type: ignore[import-not-found]

    ram = snapram.Ram.__new__(snapram.Ram)          # sin fichero: le pasamos los bytes ya unidos
    ram.header, ram.secs = crudo[:44], sorted(
        (c.physicalAddr - 0x40000000, c.contents.read())
        for c in _wbi.readWbi(io.BytesIO(crudo)))
    ram.starts = [s for s, _ in ram.secs]
    cabecera = struct.pack("<4I", 0, 0xC0000C00, 6, 1)
    sitios = list(ram.finds(cabecera))
    assert sitios, "el volcado no lleva la cabecera del devinfo"
    leidos = [struct.unpack("<13I", ram.read(a, 52)) for a in sitios]
    assert CAMARA in leidos, [tuple(hex(x) for x in v) for v in leidos]
    assert VIEJOS not in leidos
