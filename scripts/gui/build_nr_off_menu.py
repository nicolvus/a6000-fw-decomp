#!/usr/bin/env python3
"""Modo «OFF (total)» en el ajuste de reducción de ruido de la A6000 fw3.21 (solo ficheros; no toca la cámara).

El ajuste **High ISO NR** (`StillHighISONR`, ProcessId `0x1c`, modelo `@M00F`, escritura `0x1e`, lectura
`0x20`, claves `0x17c`/`0x17e`) es el control de NR del disparo que la A6000 muestra en el menú y el único que
viaja al BIONZ como `PARAMID_HIGH_ISO_NR_MODE` (`libObj.CamMsgConv` → `MSGID_SET_HIGH_ISO_NR_MODE_CMD`). Su
opción «Off» ya lleva el valor 3, que es exactamente el que las funciones de NR de `av-cam`
(`FUN_4389f900`, `FUN_438a0058`) tratan como «sin parámetros de NR». Este script **renombra esa opción** a
«OFF (total)» para que el modo sea explícito en pantalla y lo empareja con el parche `nr_avcam_patch.py`, que
fija la rama de ceros y añade los ceros que faltaban (`FUN_4389f834`).

  lib/CautionConfig.so  etiqueta de `cmnViewSettingPropertyListStillHighISONROff`: 0xE109 («Off»/«Desactivar»)
                        → ranura libre con «OFF (total)». Nada más cambia: 6 tripletas, valores 0xf/0x10 = 3.
  share/app/string_*.uxc  «OFF (total)» en una ranura libre de cada idioma que se puede reescribir

Sin `viewUnified2.so`: el descriptor, el número de opciones y la tabla opción→valor quedan como los de Sony
(es la vía que el arnés arranca y pinta; la quinta opción añadida en la primera versión dejaba la vista en
blanco, ver G117 §5).

Uso: build_nr_off_menu.py DIR_DEV_A6000 SALIDA
"""
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import uxc_strings

ETIQUETA = "OFF (total)"
TEXTO_VIEJO = 0xE109                      # «Off» / «Desactivar» en la opción de fábrica
LISTA = "cmnViewSettingPropertyListStillHighISONROff"
RES = 0x0204_0000
EXCLUIR = {0xF3E8, 0xF515, 0xF56A}        # ranuras de build_silent_menu_test (G09)


def free_id(dev: Path, extra=frozenset()) -> int:
    """Ranura vacía en todos los idiomas reescribibles y sin referencia 0x0204xxxx en las bibliotecas."""
    ocupadas, heads = set(extra), []
    for f in (dev / "share/app").glob("string_*.uxc"):
        if f.name.endswith("_guide.uxc"):
            continue
        try:
            head, _, recs = uxc_strings.parse(f.read_bytes())
            assert uxc_strings.build(head, recs) == f.read_bytes()
        except AssertionError:
            continue
        ocupadas |= set(recs)
        heads.append(len(head))
    refs = set()
    for so in (dev / "lib").glob("*.so*"):
        b = so.read_bytes()
        refs |= {w & 0xFFFF for (w,) in struct.iter_unpack("<I", b[: len(b) // 4 * 4]) if w >> 16 == 0x0204}
    ini = min(heads)
    for i in range(0xF745, 0xE000, -1):
        if i not in ocupadas and i not in refs and i not in EXCLUIR and i - 0xE000 < (ini - 0x10) // 2:
            return i
    raise SystemExit("sin ranuras libres")


def _va(lib: Path, nombre: str) -> int:
    out = subprocess.run(["nm", "-D", lib], capture_output=True, text=True, check=True).stdout
    return {f[2]: int(f[0], 16) for f in (l.split() for l in out.splitlines()) if len(f) == 3}[nombre]


def patch_caution(data: bytes, lib: Path, id_texto: int) -> bytes:
    out = bytearray(data)
    va = _va(lib, LISTA)
    assert struct.unpack_from("<I", data, va + 8)[0] == RES | TEXTO_VIEJO, hex(struct.unpack_from("<I", data, va + 8)[0])
    struct.pack_into("<I", out, va + 8, RES | id_texto)
    return bytes(out)


def main(dev: Path, dest: Path) -> None:
    dev, dest = Path(dev) / "nflasha15_unpacked_unpacked", Path(dest)
    (dest / "lib").mkdir(parents=True, exist_ok=True)
    (dest / "share/app").mkdir(parents=True, exist_ok=True)
    man = {"originales": {}, "parcheados": {}, "idiomas": [], "ids": {}}
    id_texto = free_id(dev)
    man["ids"]["etiqueta"] = hex(id_texto)
    rel = "lib/CautionConfig.so"
    orig = (dev / rel).read_bytes()
    nuevo = patch_caution(orig, dev / rel, id_texto)
    (dest / rel).write_bytes(nuevo)
    man["originales"][rel] = hashlib.sha256(orig).hexdigest()
    man["parcheados"][rel] = hashlib.sha256(nuevo).hexdigest()
    for f in sorted((dev / "share/app").glob("string_*.uxc")):
        if f.name.endswith("_guide.uxc"):
            continue
        try:
            head, _, recs = uxc_strings.parse(f.read_bytes())
            assert uxc_strings.build(head, recs) == f.read_bytes()
        except AssertionError:
            continue
        assert id_texto not in recs, f"ranura ocupada en {f.name}"
        recs[id_texto] = ETIQUETA
        (dest / "share/app" / f.name).write_bytes(uxc_strings.build(head, recs))
        man["idiomas"].append(f.name)
    (dest / "MANIFEST.json").write_text(json.dumps(man, indent=1, sort_keys=True))
    (dest / "SHA256SUMS").write_text("".join(f"{h}  {r}\n" for r, h in man["parcheados"].items()))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
